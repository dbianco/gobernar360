"""The history of a line: who changed what, when and how.

Every way a line changes goes through here: a form (`record`) and a spreadsheet, applied or
undone (`record_import`). Values are kept as text, exactly as they were, so an entry reads the
same whatever happens to the line, its entries or its author afterwards.
"""

import uuid
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from gobernar360.dashboards.budget.models import (
    IMPORT,
    MANUAL,
    UNDO,
    Amount,
    Category,
    Classification,
    Line,
    LineCategory,
    LineEvent,
)
from gobernar360.platform.access import RequestContext
from gobernar360.platform.audit import insert_many
from gobernar360.platform.imports.contract import CREATED, Loaded

# What of a line itself is followed. Amounts of a month go by their phase.
LINE_FIELDS = ("code", "name", "approved")
CATEGORY, MODIFICATION = "category", "modification"


@dataclass(frozen=True)
class Change:
    """One value before and after. Null: there was none, or there is none any more."""

    # `LINE_FIELDS`, a phase, `CATEGORY` or `MODIFICATION`.
    field: str
    before: str | None
    after: str | None
    # Which one, when there are several: the month's number, or the classification's name.
    detail: str = ""


def plain(value: Decimal | str | None) -> str | None:
    """A value as the history keeps it."""
    return f"{value:.2f}" if isinstance(value, Decimal) else value


def modification_text(day: date, amount: Decimal, reference: str) -> str:
    """ "2026-04-15 | 200.00 | Decreto 31": the screen writes it the Argentine way."""
    return f"{day.isoformat()} | {amount:.2f} | {reference}"


def entries_of(line: Line) -> dict[str, str]:
    """The entry a line has in each classification, by their names."""
    return {
        link.category.classification.name: _entry(link.category.code, link.category.name)
        for link in line.categories
    }


def _entry(code: str, name: str) -> str:
    return f"{code} {name}".strip()


def compared(before: dict[str, str], after: dict[str, str]) -> list[Change]:
    """The classifications whose entry is not the same."""
    return [
        Change(CATEGORY, before.get(name), after.get(name), name)
        for name in sorted(before.keys() | after.keys())
        if before.get(name) != after.get(name)
    ]


def record(
    ctx: RequestContext,
    line_id: uuid.UUID,
    changes: list[Change],
    created: bool = False,
    reason: str = "",
) -> None:
    """Add what somebody just changed by hand. A form saved as it was leaves nothing."""
    if not changes and not created:
        return
    ctx.db.add(
        LineEvent(
            municipality_id=ctx.municipality_id,
            line_id=line_id,
            user_id=ctx.user.id,
            author=ctx.user.full_name,
            source=MANUAL,
            reason=reason,
            created=created,
            changes=[asdict(change) for change in changes],
        )
    )
    ctx.db.flush()


def record_import(ctx: RequestContext, loaded: Loaded) -> None:
    """Add what a spreadsheet did to each line, or what undoing it took back."""
    changes: dict[uuid.UUID, list[Change]] = defaultdict(list)
    created: set[uuid.UUID] = set()
    of_table: dict[str, list] = defaultdict(list)
    for entry in loaded.changes:
        of_table[entry.entity_type].append(entry)

    def values(entry) -> tuple[dict, dict]:
        # Undone, what was after is before; and what was created is gone.
        before, after = entry.before or {}, entry.after
        return (after, before) if loaded.undone else (before, after)

    for entry in of_table[Line.__tablename__]:
        if entry.action == CREATED:
            created.add(entry.entity_id)
        before, after = values(entry)
        changes[entry.entity_id] += [
            Change(name, before.get(name), after.get(name))
            for name in LINE_FIELDS
            if before.get(name) != after.get(name)
        ]
    _add_categories(ctx, of_table[LineCategory.__tablename__], loaded, values, changes)
    _add_amounts(ctx, of_table[Amount.__tablename__], values, changes)
    # A line that undoing deletes takes its history with it.
    gone = created if loaded.undone else set()
    insert_many(
        ctx,
        LineEvent,
        [
            {
                "id": str(uuid.uuid4()),
                "line_id": str(line_id),
                "user_id": str(ctx.user.id),
                "author": ctx.user.full_name,
                "source": UNDO if loaded.undone else IMPORT,
                "file_name": loaded.file_name,
                "created": line_id in created,
                "changes": [asdict(change) for change in lines_changes],
            }
            for line_id, lines_changes in changes.items()
            if line_id not in gone
        ],
    )


def _owners(ctx: RequestContext, model: type, entries: list, *columns: str) -> dict:
    """The columns that say whose a record is: in what the import wrote when it created it,
    and otherwise in the record, which is still there."""
    known = {entry.entity_id: entry.after for entry in entries if entry.action == CREATED}
    others = [entry.entity_id for entry in entries if entry.entity_id not in known]
    if others:
        for row in ctx.db.scalars(select(model).where(model.id.in_(others))):
            known[row.id] = {name: getattr(row, name) for name in columns}
    return known


def _add_amounts(ctx: RequestContext, entries: list, values, changes) -> None:
    owners = _owners(ctx, Amount, entries, "line_id", "month", "phase")
    rows = [
        (owners[entry.entity_id], *(side.get("amount") for side in values(entry)))
        for entry in entries
    ]
    for owner, before, after in sorted(rows, key=lambda row: (row[0]["month"], row[0]["phase"])):
        changes[uuid.UUID(str(owner["line_id"]))].append(
            Change(owner["phase"], before, after, str(owner["month"]))
        )


def _add_categories(ctx: RequestContext, entries: list, loaded: Loaded, values, changes) -> None:
    owners = _owners(ctx, LineCategory, entries, "line_id")
    # Entries the file itself brought are read from it: undone, they are no longer anywhere.
    labels = {
        str(entry.entity_id): (
            _entry(entry.after["code"], entry.after["name"]),
            entry.after["classification_id"],
        )
        for entry in loaded.changes
        if entry.entity_type == Category.__tablename__
    }
    if entries:
        for row in ctx.db.scalars(select(Category)):
            labels[str(row.id)] = (_entry(row.code, row.name), str(row.classification_id))
    names = {str(row.id): row.name for row in ctx.db.scalars(select(Classification))}
    for entry in entries:
        before, after = (labels.get(side.get("category_id")) for side in values(entry))
        _, classification = before or after
        changes[uuid.UUID(str(owners[entry.entity_id]["line_id"]))].append(
            Change(
                CATEGORY,
                before[0] if before else None,
                after[0] if after else None,
                names[classification],
            )
        )
