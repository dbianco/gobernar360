"""Records who created and changed tenant data."""

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text

from gobernar360.platform.access import RequestContext
from gobernar360.platform.models import AuditLog


def _author(ctx: RequestContext) -> uuid.UUID | None:
    """Who is changing the data; None for a command (`access.system_context`)."""
    return ctx.user.id if ctx.user else None


def insert_many(ctx: RequestContext, model: type, rows: list[dict[str, Any]]) -> None:
    """Insert rows of the municipality in one statement, when they may be thousands.

    The rows are plain JSON: decimals, dates and ids as text, which the database reads into
    the columns' own types. Row-level security applies as to any other insert.
    """
    if not rows:
        return
    table = model.__tablename__
    names = ["municipality_id", *dict.fromkeys(name for row in rows for name in row)]
    columns = ", ".join(f'"{name}"' for name in names)
    shared = {"municipality_id": str(ctx.municipality_id)}
    ctx.db.execute(
        text(
            f'INSERT INTO "{table}" ({columns}) SELECT {columns} '
            f'FROM jsonb_populate_recordset(NULL::"{table}", CAST(:rows AS jsonb))'
        ),
        {"rows": json.dumps([shared | row for row in rows])},
    )


def record_changes(
    ctx: RequestContext, entries: list[tuple[str, Any, dict[str, Any] | None]]
) -> None:
    """`record_change` for many entities at once: (action, entity, changes)."""
    insert_many(
        ctx,
        AuditLog,
        [
            {
                # The columns' own defaults are not applied to rows given as a set.
                "id": str(uuid.uuid4()),
                "user_id": None if ctx.user is None else str(ctx.user.id),
                "action": action,
                "entity_type": entity.__tablename__,
                "entity_id": str(entity.id),
                "changes": changes,
            }
            for action, entity, changes in entries
        ],
    )


def record_change(
    ctx: RequestContext, action: str, entity: Any, changes: dict[str, Any] | None = None
) -> None:
    """Append an audit entry for `entity`, which must already have its id."""
    ctx.db.add(
        AuditLog(
            municipality_id=ctx.municipality_id,
            user_id=_author(ctx),
            action=action,
            entity_type=entity.__tablename__,
            entity_id=str(entity.id),
            changes=changes,
        )
    )


def apply_audit_fields(ctx: RequestContext, entity: Any, creating: bool) -> None:
    if creating:
        entity.created_by = _author(ctx)
    entity.updated_by = _author(ctx)
    entity.updated_at = datetime.now(UTC)
