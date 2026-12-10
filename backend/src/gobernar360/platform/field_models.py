"""Tables of field work: the visits somebody is given, the inspections they record and the
photos of each. All are tenant data protected by row-level security."""

import datetime as dt
import uuid
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gobernar360.core.db import AuditMixin, Base, TenantMixin, uuid_pk
from gobernar360.platform.subjects import SubjectMixin, subject_check

VISIT_STATES = ("open", "done", "dropped")
MAX_PHOTOS = 6
VISIT_NOTE_MAX = 500
NOTE_MAX = 1000


# The column helpers run once, while the models are imported, where mutation testing cannot
# reach them; tests/test_models_match_migrations.py checks the schema they build.
def _fk(
    target: str, ondelete: str = "RESTRICT", nullable: bool = False
) -> Mapped[uuid.UUID]:  # pragma: no mutate block
    return mapped_column(Uuid, ForeignKey(target, ondelete=ondelete), nullable=nullable, index=True)


def _given_id() -> Mapped[uuid.UUID]:  # pragma: no mutate block
    """Made by whoever sends the row, so that sending it twice finds it again."""
    return mapped_column(Uuid, primary_key=True)


def _in(column: str, values: tuple[str, ...]) -> str:  # pragma: no mutate block
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


class FieldVisit(SubjectMixin, TenantMixin, AuditMixin, Base):
    """Something a member has to visit: a record, given to them by somebody who may edit it."""

    __tablename__ = "field_visits"
    __table_args__ = (
        CheckConstraint(_in("state", VISIT_STATES), name="state_valid"),
        subject_check(),
        Index("ix_field_visits_assignee", "municipality_id", "assignee_id", "state"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    assignee_id: Mapped[uuid.UUID] = _fk("users.id")
    # Where it goes in the assignee's own list.
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str] = mapped_column(String(VISIT_NOTE_MAX), nullable=False, default="")
    state: Mapped[str] = mapped_column(
        String(20), nullable=False, default="open", server_default="open"
    )
    done_on: Mapped[dt.date | None] = mapped_column(Date, nullable=True)


class FieldInspection(SubjectMixin, TenantMixin, AuditMixin, Base):
    """What somebody saw at a record. It is never changed: another one corrects it."""

    __tablename__ = "field_inspections"
    __table_args__ = (
        subject_check(),
        Index(
            "ix_field_inspections_subject",
            "municipality_id",
            "subject_dashboard",
            "subject_kind",
            "subject_ref",
        ),
    )

    id: Mapped[uuid.UUID] = _given_id()
    visit_id: Mapped[uuid.UUID | None] = _fk("field_visits.id", "SET NULL", nullable=True)
    inspector_id: Mapped[uuid.UUID] = _fk("users.id")
    note: Mapped[str] = mapped_column(String(NOTE_MAX), nullable=False, default="")
    # The phone's clock and the server's: a wrong clock must show.
    recorded_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # A GeoJSON point the phone said, checked as every typed location is.
    location: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    corrects_id: Mapped[uuid.UUID | None] = _fk("field_inspections.id", nullable=True)


class FieldPhoto(TenantMixin, AuditMixin, Base):
    """A photo of an inspection, as `platform.photos` made it again."""

    __tablename__ = "field_photos"
    __table_args__ = (UniqueConstraint("inspection_id", "position"),)

    id: Mapped[uuid.UUID] = _given_id()
    inspection_id: Mapped[uuid.UUID] = _fk("field_inspections.id", "CASCADE")
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    # In the database, so that isolation, backups and archives cover it like everything else.
    body: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
