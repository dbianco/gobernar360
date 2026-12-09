"""Tables of the jobs dashboard. All are tenant data protected by row-level security."""

import uuid
from datetime import date

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from gobernar360.core.db import AuditMixin, Base, TenantMixin, uuid_pk
from gobernar360.platform.models import Person
from gobernar360.platform.subjects import SubjectMixin, subject_check

OPEN, FILLED, CLOSED = "open", "filled", "closed"
OFFER_STATES = (OPEN, FILLED, CLOSED)
# Open in the table, and past its closing date.
EXPIRED = "expired"

APPLIED, CALLED, HIRED, DISCARDED = "applied", "called", "hired", "discarded"
APPLICATION_STATES = (APPLIED, CALLED, HIRED, DISCARDED)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


def _long_text() -> Mapped[str]:
    return mapped_column(Text, nullable=False, default="", server_default="")


class JobsSettings(TenantMixin, AuditMixin, Base):
    """What the public page tells whoever wants to apply. One row for each municipality."""

    __tablename__ = "jobs_settings"
    __table_args__ = (UniqueConstraint("municipality_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    how_to_apply: Mapped[str] = _long_text()


class Offer(SubjectMixin, TenantMixin, AuditMixin, Base):
    """A job somebody offers. The subject is the employer, a party of another dashboard."""

    __tablename__ = "jobs_offers"
    __table_args__ = (
        CheckConstraint(_in("state", OFFER_STATES), name="state_valid"),
        CheckConstraint("(state = 'open') = (ended_on IS NULL)", name="ended_has_date"),
        CheckConstraint("openings > 0", name="openings_positive"),
        CheckConstraint("subject_ref IS NOT NULL", name="subject_present"),
        subject_check(),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = _long_text()
    requirements: Mapped[str] = _long_text()
    # How many people they are looking for.
    openings: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    opened_on: Mapped[date] = mapped_column(Date, nullable=False)
    # Last day to apply; None when there is no date.
    closes_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    state: Mapped[str] = mapped_column(String(10), nullable=False)
    # When it was filled or closed.
    ended_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    def state_on(self, day: date) -> str:
        """The state to show: what nobody closed in time is not open."""
        late = self.state == OPEN and self.closes_on is not None and self.closes_on < day
        return EXPIRED if late else self.state


class Applicant(TenantMixin, AuditMixin, Base):
    """A person of the municipality's registry who is looking for a job.

    Applications point at this row rather than at the registry, so the dashboard only ever reaches
    people it incorporated.
    """

    __tablename__ = "jobs_people"
    __table_args__ = (UniqueConstraint("person_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    person_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("people.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # What they can do and are looking for, in few words.
    profile: Mapped[str] = _long_text()

    person: Mapped[Person] = relationship(lazy="joined")


class Application(TenantMixin, AuditMixin, Base):
    """Somebody who wants a job that is offered, and how it went."""

    __tablename__ = "jobs_applications"
    __table_args__ = (
        UniqueConstraint("offer_id", "applicant_id"),
        CheckConstraint(_in("state", APPLICATION_STATES), name="state_valid"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # An offer with applicants is closed, not deleted.
    offer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("jobs_offers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # Gone with whoever leaves the dashboard.
    applicant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("jobs_people.id", ondelete="CASCADE"), nullable=False, index=True
    )
    applied_on: Mapped[date] = mapped_column(Date, nullable=False)
    state: Mapped[str] = mapped_column(String(10), nullable=False)
    # Since when it is in that state: for a hired one, the day it counts.
    state_on: Mapped[date] = mapped_column(Date, nullable=False)

    offer: Mapped[Offer] = relationship(lazy="joined")
    applicant: Mapped[Applicant] = relationship(lazy="joined")
