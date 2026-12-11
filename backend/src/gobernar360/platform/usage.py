"""How many records use each item of a catalog (a sector, a category, an axis...).

The count comes from the foreign keys that point at the item's table, found in the models
themselves, so a table that starts to point at a catalog is counted without editing this.
Run inside the request's tenant session, it only sees the municipality's own rows.
"""

import uuid
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel
from sqlalchemy import Column, func, select
from sqlalchemy.orm import Session


class UsesMixin(BaseModel):
    """For the output of a catalog list: how many records use the item."""

    uses: int = 0


def _referencing_columns(model: type) -> list[Column[Any]]:
    """Columns, in any table of the models' metadata, with a foreign key to the model's key."""
    table = model.__table__  # type: ignore[attr-defined]
    return [
        column
        for other in table.metadata.tables.values()
        for column in other.columns
        if any(key.column.table is table for key in column.foreign_keys)
    ]


def annotate(db: Session, model: type, rows: Sequence[Any]) -> None:
    """Set `uses` on each row: the records that point at it, in every table that can."""
    if not rows:
        return
    ids = [row.id for row in rows]
    totals: dict[uuid.UUID, int] = dict.fromkeys(ids, 0)
    for column in _referencing_columns(model):
        counted = db.execute(
            select(column, func.count()).where(column.in_(ids)).group_by(column)
        ).all()
        for target, count in counted:
            totals[target] += count
    for row in rows:
        row.uses = totals[row.id]


def listed[T](db: Session, model: type, rows: Sequence[T]) -> Sequence[T]:
    """The rows of a catalog list, each with `uses` set."""
    annotate(db, model, rows)
    return rows
