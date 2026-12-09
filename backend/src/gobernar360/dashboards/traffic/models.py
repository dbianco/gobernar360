"""Tables of the traffic dashboard. All are tenant data protected by row-level security.

They hold counts and kinds. There is no place in them for a name, a document or a plate, of who
drove or of who was hurt, and none must be added without deciding it first
(`docs/tasks/25-road-incidents-and-fines.md`).
"""

import uuid
from datetime import date

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from gobernar360.core.db import AuditMixin, Base, TenantMixin, uuid_pk
from gobernar360.platform.geo.located import LocatedMixin

KINDS = ("collision", "run_over", "fall", "other")
VEHICLES = ("car", "motorcycle", "bicycle", "pickup", "truck", "bus", "farm", "other")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


class Infraction(TenantMixin, AuditMixin, Base):
    """A kind of infraction, as the municipality names them."""

    __tablename__ = "traffic_infractions"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)


class FineCount(TenantMixin, AuditMixin, Base):
    """How many fines of a kind were made in a month."""

    __tablename__ = "traffic_fines"
    __table_args__ = (
        UniqueConstraint("infraction_id", "year", "month"),
        CheckConstraint("month BETWEEN 1 AND 12", name="month_range"),
        CheckConstraint("count >= 0", name="count_not_negative"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    infraction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("traffic_infractions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    count: Mapped[int] = mapped_column(Integer, nullable=False)

    infraction: Mapped[Infraction] = relationship(lazy="joined")


class Incident(LocatedMixin, TenantMixin, AuditMixin, Base):
    """Something that happened on the road. Of those involved, only how many were hurt."""

    __tablename__ = "traffic_incidents"
    __table_args__ = (
        CheckConstraint(_in("kind", KINDS), name="kind_valid"),
        CheckConstraint("injured >= 0 AND killed >= 0", name="people_not_negative"),
        CheckConstraint(
            f"vehicles <@ ARRAY[{', '.join(repr(value) for value in VEHICLES)}]::varchar[]",
            name="vehicles_valid",
        ),
        CheckConstraint("time ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'", name="time_valid"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    # HH:MM. None when nobody knows it.
    time: Mapped[str | None] = mapped_column(String(5), nullable=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    injured: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    killed: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    # The kinds of vehicle, each once however many there were.
    vehicles: Mapped[list[str]] = mapped_column(ARRAY(String(20)), nullable=False)
    address: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    # Reserved: what happened, in free text.
    circumstances: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
