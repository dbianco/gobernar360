"""Which tables hold a municipality's data, worked out from the models."""

import uuid

from sqlalchemy import ColumnElement, Table, select

from gobernar360.core.db import Base

_TENANT = "municipality_id"


def _parents(table: Table) -> set[Table]:
    return {key.column.table for key in table.foreign_keys if key.column.table is not table}


def municipality_tables() -> list[Table]:
    """Those with a municipality and those that hang from one of them (the permissions of a
    member), each after the ones it points at."""
    included: list[Table] = []
    for table in Base.metadata.sorted_tables:
        if _TENANT in table.c or any(_TENANT in parent.c for parent in _parents(table)):
            included.append(table)
    return included


def exported_tables() -> list[Table]:
    return [table for table in municipality_tables() if not table.info.get("not_exported")]


def belongs_to(table: Table, municipality_id: uuid.UUID) -> ColumnElement[bool]:
    """The rows of a municipality. Row-level security says the same for tenant tables, but
    not for the platform's."""
    if _TENANT in table.c:
        return table.c[_TENANT] == municipality_id
    key = next(key for key in table.foreign_keys if _TENANT in key.column.table.c)
    parent = key.column.table
    return key.parent.in_(select(key.column).where(parent.c[_TENANT] == municipality_id))


def points_at_itself(table: Table) -> bool:
    return any(key.column.table is table for key in table.foreign_keys)
