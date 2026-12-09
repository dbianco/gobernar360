"""Writes what an import brings, remembering enough to undo it.

Records go in batches, not one by one: a year's execution is thousands of them. Each one
still gets its author and its entry in the audit log, as if it had been typed.
"""

import uuid
from collections.abc import Callable, Iterable
from datetime import date
from decimal import Decimal
from itertools import batched, groupby
from typing import Any

from sqlalchemy import delete, inspect, select
from sqlalchemy.exc import IntegrityError

from gobernar360.core.db import Base
from gobernar360.core.errors import import_changed
from gobernar360.platform.access import RequestContext
from gobernar360.platform.audit import apply_audit_fields, insert_many, record_changes
from gobernar360.platform.imports.contract import CREATED, UPDATED
from gobernar360.platform.imports.models import DataImport, DataImportChange

BATCH = 1000
# Who created and changed a record, and when, is not part of what it says.
BOOKKEEPING = {"municipality_id", "created_at", "updated_at", "created_by", "updated_by"}


def _ignore(position: int) -> None:
    """Nobody asked how far it got."""


def _plain(value: Any) -> Any:
    """A column's value as JSON that compares exactly: decimals as text, never as floats."""
    if isinstance(value, Decimal):
        return f"{value:f}"
    if isinstance(value, date):
        return value.isoformat()
    return str(value) if isinstance(value, uuid.UUID) else value


def _columns(entity: Any) -> list[str]:
    return [
        attribute.key
        for attribute in inspect(type(entity)).column_attrs
        if attribute.key not in BOOKKEEPING
    ]


def _state(entity: Any, names: Iterable[str] | None = None) -> dict[str, Any]:
    return {name: _plain(getattr(entity, name)) for name in names or _columns(entity)}


# A record, what was done to it, and its columns before and after.
_Change = tuple[Any, str, dict[str, Any] | None, dict[str, Any]]


class Writer:
    """Given to `ImportPlan.write`. Records created together must not point at each other:
    those pointed at are created in an earlier call."""

    def __init__(
        self, ctx: RequestContext, record: DataImport, advance: Callable[[int], None] = _ignore
    ) -> None:
        self._ctx = ctx
        self._import = record
        self._position = 0
        # Told how many records are written, every so often.
        self._advance = advance

    def _remember(self, entries: list[_Change]) -> None:
        """The trace of each record and what is needed to undo it."""
        record_changes(
            self._ctx,
            [
                ("create" if action == CREATED else "update", entity, after)
                for entity, action, _, after in entries
            ],
        )
        insert_many(
            self._ctx,
            DataImportChange,
            [
                {
                    "id": str(uuid.uuid4()),
                    "import_id": str(self._import.id),
                    "position": self._position + index,
                    "entity_type": entity.__tablename__,
                    "entity_id": str(entity.id),
                    "action": action,
                    "before": before,
                    "after": after,
                }
                for index, (entity, action, before, after) in enumerate(entries)
            ],
        )
        self._position += len(entries)
        self._advance(self._position)

    def create(self, entities: list[Any]) -> None:
        """Insert new records, all of the same kind and with their id. They are not added to
        the session: the rest of the file refers to them by that id."""
        for group in batched(entities, BATCH):
            self._create(list(group))

    def _create(self, entities: list[Any]) -> None:
        states = [_state(entity) for entity in entities]
        author = str(self._ctx.user.id)
        authors = (
            {"created_by": author, "updated_by": author}
            if hasattr(entities[0], "created_by")
            else {}
        )
        insert_many(self._ctx, type(entities[0]), [state | authors for state in states])
        self._remember(
            [(entity, CREATED, None, state) for entity, state in zip(entities, states, strict=True)]
        )

    def update(self, changes: list[tuple[Any, dict[str, Any]]]) -> None:
        for group in batched(changes, BATCH):
            self._update(list(group))

    def _update(self, changes: list[tuple[Any, dict[str, Any]]]) -> None:
        entries: list[_Change] = []
        for entity, values in changes:
            before = _state(entity, values)
            for name, value in values.items():
                setattr(entity, name, value)
            if hasattr(entity, "updated_by"):
                apply_audit_fields(self._ctx, entity, creating=False)
            entries.append((entity, UPDATED, before, _state(entity, values)))
        self._ctx.db.flush()
        self._remember(entries)


def _models() -> dict[str, type]:
    return {mapper.class_.__tablename__: mapper.class_ for mapper in Base.registry.mappers}


def _restored(entity: Any, before: dict[str, Any]) -> dict[str, Any]:
    """The stored JSON back as the values the columns take."""
    types = inspect(type(entity)).columns
    values = {}
    for name, value in before.items():
        python_type = types[name].type.python_type
        if value is not None and python_type in (Decimal, uuid.UUID):
            value = python_type(value)
        elif value is not None and python_type is date:
            value = date.fromisoformat(value)
        values[name] = value
    return values


def undo(ctx: RequestContext, record: DataImport, advance: Callable[[int], None] = _ignore) -> None:
    """Take back everything an import wrote, or refuse and change nothing: a record edited,
    deleted or used since belongs to whoever did that."""
    models = _models()
    changes = ctx.db.scalars(
        select(DataImportChange)
        .where(DataImportChange.import_id == record.id)
        .order_by(DataImportChange.position.desc())
    )
    done = 0
    try:
        # Backwards and by groups: what points at others goes before them.
        for (name, action), group in groupby(
            changes, key=lambda change: (change.entity_type, change.action)
        ):
            for some in batched(group, BATCH):
                _undo_group(ctx, models[name], action, list(some))
                done += len(some)
                advance(done)
    except IntegrityError as error:
        raise import_changed() from error


def _undo_group(
    ctx: RequestContext, model: type, action: str, changes: list[DataImportChange]
) -> None:
    ids = [change.entity_id for change in changes]
    entities = {
        entity.id: entity
        for entity in ctx.db.scalars(select(model).where(model.id.in_(ids))).unique()
    }
    for change in changes:
        entity = entities.get(change.entity_id)
        if entity is None or _state(entity, change.after) != change.after:
            raise import_changed()
    if action == CREATED:
        record_changes(ctx, [("delete", entity, None) for entity in entities.values()])
        ctx.db.execute(
            delete(model).where(model.id.in_(ids)), execution_options={"synchronize_session": False}
        )
        for entity in entities.values():
            ctx.db.expunge(entity)
        return
    for change in changes:
        entity = entities[change.entity_id]
        for name, value in _restored(entity, change.before).items():
            setattr(entity, name, value)
        if hasattr(entity, "updated_by"):
            apply_audit_fields(ctx, entity, creating=False)
    ctx.db.flush()
    record_changes(
        ctx, [("update", entities[change.entity_id], change.before) for change in changes]
    )
