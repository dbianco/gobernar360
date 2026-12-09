"""Delete a municipality for good."""

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from gobernar360.core.errors import (
    municipality_not_exported,
    municipality_not_suspended,
    name_mismatch,
)
from gobernar360.platform.lifecycle.models import EXPORTED, PlatformEvent
from gobernar360.platform.lifecycle.tables import belongs_to, municipality_tables
from gobernar360.platform.models import Municipality


def last_export(db: Session, municipality: Municipality) -> datetime | None:
    return db.scalar(
        select(PlatformEvent.at)
        .where(PlatformEvent.municipality == municipality.id, PlatformEvent.action == EXPORTED)
        .order_by(PlatformEvent.at.desc())
        .limit(1)
    )


def delete_municipality(db: Session, municipality: Municipality, typed_name: str) -> int:
    """Every row of the municipality, whose id the transaction is set to; how many they were.

    Accounts stay, also of whoever belonged only to it: they may belong to others, or have
    signed things in them.
    """
    db.refresh(municipality, with_for_update=True)
    if municipality.suspended_at is None:
        raise municipality_not_suspended()
    exported_at = last_export(db, municipality)
    # One made while people could still work may lack what they did after it.
    if exported_at is None or exported_at < municipality.suspended_at:
        raise municipality_not_exported()
    if typed_name.strip() != municipality.name:
        raise name_mismatch()
    rows = 0
    for table in reversed(municipality_tables()):
        rows += db.execute(delete(table).where(belongs_to(table, municipality.id))).rowcount
    db.execute(delete(Municipality).where(Municipality.id == municipality.id))
    return rows
