"""Tables of the purchases dashboard. All are tenant data protected by row-level security.

Names and codes are those of the Open Contracting Data Standard (OCDS 1.1.5), so exporting is
writing the same thing in another shape: a process is a tender, with its awards, their contracts
and what was paid and delivered of each. `docs/standards/README.md` has the code lists.
"""

import uuid
from datetime import date as Day
from datetime import datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from gobernar360.core.db import AuditMixin, Base, TenantMixin, uuid_pk
from gobernar360.platform.subjects import SubjectMixin, subject_check

# tenderStatus.csv
PLANNING, PLANNED, ACTIVE = "planning", "planned", "active"
CANCELLED, UNSUCCESSFUL, COMPLETE = "cancelled", "unsuccessful", "complete"
WITHDRAWN = "withdrawn"
TENDER_STATUSES = (PLANNING, PLANNED, ACTIVE, CANCELLED, UNSUCCESSFUL, COMPLETE, WITHDRAWN)
# method.csv
OPEN, DIRECT = "open", "direct"
METHODS = (OPEN, "selective", "limited", DIRECT)
# procurementCategory.csv
CATEGORIES = ("goods", "works", "services")
# awardStatus.csv and contractStatus.csv
PENDING, TERMINATED = "pending", "terminated"
AWARD_STATUSES = (PENDING, ACTIVE, CANCELLED, UNSUCCESSFUL)
CONTRACT_STATUSES = (PENDING, ACTIVE, CANCELLED, TERMINATED)
# Those of the OCDS bid extension that an offer already received can have.
VALID, DISQUALIFIED = "valid", "disqualified"
OFFER_STATUSES = (VALID, DISQUALIFIED, WITHDRAWN)

# What a process is linked to in other dashboards.
BUDGET_LINE, PROJECT = "budget_line", "project"
LINK_ROLES = (BUDGET_LINE, PROJECT)

# What an entry of the history is about, and what happened to it.
TENDER, OFFER, AWARD, CONTRACT = "tender", "offer", "award", "contract"
PAYMENT, MILESTONE = "payment", "milestone"
EVENT_TARGETS = (TENDER, OFFER, AWARD, CONTRACT, PAYMENT, MILESTONE)
CREATED, UPDATED, DELETED, MOVED = "created", "updated", "deleted", "moved"
EVENT_ACTIONS = (CREATED, UPDATED, DELETED, MOVED)

TABLE_NAMES = (
    "procurement_settings",
    "procurement_tenders",
    "procurement_links",
    "procurement_offers",
    "procurement_awards",
    "procurement_contracts",
    "procurement_payments",
    "procurement_milestones",
    "procurement_events",
)


# The column helpers below run once, while the models are imported, where mutation testing
# cannot reach them (hence the pragmas); tests/test_models_match_migrations.py checks the
# schema they build against the migrations.
def _fk(target: str, ondelete: str = "RESTRICT") -> Mapped[uuid.UUID]:  # pragma: no mutate block
    return mapped_column(Uuid, ForeignKey(target, ondelete=ondelete), nullable=False, index=True)


def _in(column: str, values: tuple[str, ...]) -> str:  # pragma: no mutate block
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


def _text(length: int) -> Mapped[str]:  # pragma: no mutate block
    return mapped_column(String(length), nullable=False, default="", server_default="")


def _long_text() -> Mapped[str]:  # pragma: no mutate block
    return mapped_column(Text, nullable=False, default="", server_default="")


def _status() -> Mapped[str]:  # pragma: no mutate block
    return mapped_column(String(20), nullable=False)


def _money(nullable: bool = False) -> Mapped:  # pragma: no mutate block
    # Exact, in the process's currency.
    return mapped_column(Numeric(18, 2), nullable=nullable)


def _date(nullable: bool = True) -> Mapped:  # pragma: no mutate block
    return mapped_column(Date, nullable=nullable)


class Settings(TenantMixin, AuditMixin, Base):
    """How the municipality buys: one row, made when it is first needed."""

    __tablename__ = "procurement_settings"
    __table_args__ = (
        UniqueConstraint("municipality_id"),
        CheckConstraint("closing_alert_days BETWEEN 0 AND 60", name="closing_alert_days_range"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # The number of the last process. They are never given twice, not even a deleted one's:
    # they are part of its public identifier.
    last_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # The buyer, as open data names it. Empty: the municipality's name, and no CUIT.
    buyer_name: Mapped[str] = _text(200)
    buyer_tax_id: Mapped[str] = _text(11)
    # How many days before a call closes its alert goes out.
    closing_alert_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=3, server_default="3"
    )


class Tender(TenantMixin, AuditMixin, Base):
    """A contracting process, from the need to the last payment: a public tender, a comparison
    of prices or a direct purchase."""

    __tablename__ = "procurement_tenders"
    __table_args__ = (
        UniqueConstraint("municipality_id", "number"),
        CheckConstraint(_in("status", TENDER_STATUSES), name="status_valid"),
        CheckConstraint(_in("method", METHODS), name="method_valid"),
        CheckConstraint(_in("category", CATEGORIES), name="category_valid"),
        CheckConstraint("value >= 0", name="value_not_negative"),
        CheckConstraint("closes_on >= opens_on", name="dates_ordered"),
        CheckConstraint("closes_at IS NULL OR closes_on IS NOT NULL", name="time_has_day"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    # The year it belongs to, as the municipality numbers its files.
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    # How the municipality calls it: "Licitación Pública 3/2026".
    reference: Mapped[str] = _text(100)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = _long_text()
    status: Mapped[str] = _status()
    method: Mapped[str] = _status()
    # The method's own name in the municipality's rules, and why it was used.
    method_details: Mapped[str] = _text(100)
    method_rationale: Mapped[str] = _long_text()
    category: Mapped[str] = _status()
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # What it is expected to cost.
    value: Mapped[Decimal | None] = _money(nullable=True)
    # Why it is needed (planning.rationale).
    rationale: Mapped[str] = _long_text()
    # When offers are received.
    opens_on: Mapped[Day | None] = _date()
    closes_on: Mapped[Day | None] = _date()
    closes_at: Mapped[time | None] = mapped_column(Time, nullable=True)
    # Never leaves the dashboard, and only editors read it.
    internal_notes: Mapped[str] = _long_text()

    links: Mapped[list["Link"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="Link.role"
    )


class Link(SubjectMixin, TenantMixin, Base):
    """What pays for a process or what it is part of: a budget line, a project."""

    __tablename__ = "procurement_links"
    __table_args__ = (
        UniqueConstraint("tender_id", "role"),
        CheckConstraint(_in("role", LINK_ROLES), name="role_valid"),
        CheckConstraint("subject_ref IS NOT NULL", name="subject_present"),
        subject_check(),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tender_id: Mapped[uuid.UUID] = _fk("procurement_tenders.id", ondelete="CASCADE")
    role: Mapped[str] = _status()


class Offer(SubjectMixin, TenantMixin, AuditMixin, Base):
    """What somebody offered. Reserved until there is an award; the subject is the tenderer."""

    __tablename__ = "procurement_offers"
    __table_args__ = (
        UniqueConstraint("tender_id", "subject_dashboard", "subject_kind", "subject_ref"),
        CheckConstraint(_in("status", OFFER_STATUSES), name="status_valid"),
        CheckConstraint("amount >= 0", name="amount_not_negative"),
        CheckConstraint("subject_ref IS NOT NULL", name="subject_present"),
        subject_check(),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tender_id: Mapped[uuid.UUID] = _fk("procurement_tenders.id")
    received_on: Mapped[Day] = _date(nullable=False)
    # None when it has no single price.
    amount: Mapped[Decimal | None] = _money(nullable=True)
    status: Mapped[str] = _status()
    notes: Mapped[str] = _text(500)


class Award(SubjectMixin, TenantMixin, AuditMixin, Base):
    """Who gets the contract, or a part of it. The subject is the supplier."""

    __tablename__ = "procurement_awards"
    __table_args__ = (
        CheckConstraint(_in("status", AWARD_STATUSES), name="status_valid"),
        CheckConstraint("value >= 0", name="value_not_negative"),
        CheckConstraint(
            f"(ended_on IS NOT NULL) = ({_in('status', (CANCELLED, UNSUCCESSFUL))})",
            name="end_matches_status",
        ),
        CheckConstraint("subject_ref IS NOT NULL", name="subject_present"),
        subject_check(),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tender_id: Mapped[uuid.UUID] = _fk("procurement_tenders.id")
    # What is awarded, when it is only a part: "Renglones 1 a 4".
    description: Mapped[str] = _text(500)
    status: Mapped[str] = _status()
    # When it was made or, while pending, proposed.
    date: Mapped[Day] = _date(nullable=False)
    value: Mapped[Decimal] = _money()
    # Whether it was ever in force: a proposal that came to nothing was not.
    took_effect: Mapped[bool] = mapped_column(Boolean, nullable=False)
    ended_on: Mapped[Day | None] = _date()

    tender: Mapped[Tender] = relationship(lazy="joined")


class Contract(TenantMixin, AuditMixin, Base):
    """What was signed for an award: a contract or a purchase order."""

    __tablename__ = "procurement_contracts"
    __table_args__ = (
        CheckConstraint(_in("status", CONTRACT_STATUSES), name="status_valid"),
        CheckConstraint("value >= 0", name="value_not_negative"),
        CheckConstraint("ends_on >= starts_on", name="dates_ordered"),
        CheckConstraint(
            f"signed_on IS NOT NULL OR status IN ('{PENDING}', '{CANCELLED}')",
            name="signed_when_in_force",
        ),
        CheckConstraint(
            f"(ended_on IS NOT NULL) = ({_in('status', (CANCELLED, TERMINATED))})",
            name="end_matches_status",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    award_id: Mapped[uuid.UUID] = _fk("procurement_awards.id")
    # "Orden de compra 118/2026".
    reference: Mapped[str] = _text(100)
    description: Mapped[str] = _text(500)
    status: Mapped[str] = _status()
    signed_on: Mapped[Day | None] = _date()
    starts_on: Mapped[Day | None] = _date()
    ends_on: Mapped[Day | None] = _date()
    value: Mapped[Decimal] = _money()
    # When it was cancelled or came to its end.
    ended_on: Mapped[Day | None] = _date()

    award: Mapped[Award] = relationship(lazy="joined")


class Payment(TenantMixin, AuditMixin, Base):
    """Money paid to the supplier for a contract."""

    __tablename__ = "procurement_payments"
    __table_args__ = (CheckConstraint("amount > 0", name="amount_positive"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    contract_id: Mapped[uuid.UUID] = _fk("procurement_contracts.id")
    date: Mapped[Day] = _date(nullable=False)
    amount: Mapped[Decimal] = _money()
    # "Orden de pago 4512". Internal: open data has the payment, not its paper.
    reference: Mapped[str] = _text(100)

    contract: Mapped[Contract] = relationship(lazy="joined")


class ContractMilestone(TenantMixin, AuditMixin, Base):
    """Something the supplier has to deliver by a date."""

    __tablename__ = "procurement_milestones"

    id: Mapped[uuid.UUID] = uuid_pk()
    contract_id: Mapped[uuid.UUID] = _fk("procurement_contracts.id")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    due_on: Mapped[Day] = _date(nullable=False)
    met_on: Mapped[Day | None] = _date()

    contract: Mapped[Contract] = relationship(lazy="joined")


class Event(SubjectMixin, TenantMixin, Base):
    """Who did what in a process, and when. Only ever added to.

    The changes of state have their own date, besides when they were typed: from them the state
    of any past day is known. The subject is the party, for an offer or an award.
    """

    __tablename__ = "procurement_events"
    __table_args__ = (
        CheckConstraint(_in("target", EVENT_TARGETS), name="target_valid"),
        CheckConstraint(_in("action", EVENT_ACTIONS), name="action_valid"),
        CheckConstraint(
            "action <> 'moved' OR (status IS NOT NULL AND date IS NOT NULL)", name="move_complete"
        ),
        subject_check(),
        Index("ix_procurement_events_tender", "tender_id", "happened_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tender_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("procurement_tenders.id", ondelete="CASCADE"), nullable=False
    )
    # Of the moment and not of the transaction: two of one request keep their order.
    happened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.clock_timestamp()
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # Their name that day: it stays when the account goes.
    author: Mapped[str] = _text(200)
    target: Mapped[str] = _status()
    action: Mapped[str] = _status()
    # The offer, the award... it is about, which may be gone.
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    # What tells it apart from the others of its kind, when something does: a contract's
    # reference, a milestone's title.
    label: Mapped[str] = _text(200)
    # For a change of state: the new one and since when.
    status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    date: Mapped[Day | None] = _date()
    # Why, in somebody's words. Internal.
    reason: Mapped[str] = _text(500)
    # [{"field", "before", "after"}], values as text; null when there was none.
    changes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
