"""Tables of the budget dashboard. All are tenant data protected by row-level security.

How a municipality classifies its budget is data, not columns: each one keeps its own
classifications (`Classification`: by area, by function, by object of expense...) with their
entries (`Category`), and a line has at most one entry of each. The phases an amount goes
through are rows too (`Amount.phase`), so one more (accrued) needs no new column.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from gobernar360.core.db import AuditMixin, Base, TenantMixin, uuid_pk

EXPENSE, RESOURCE = "expense", "resource"
LINE_KINDS = (EXPENSE, RESOURCE)

COMMITTED, PAID = "committed", "paid"
ESTIMATED, COLLECTED = "estimated", "collected"
# What is recorded month by month, besides the approved amount. A municipality whose accounts
# tell accrued from committed needs one more name here and in the check below, nothing else.
PHASES = {EXPENSE: (COMMITTED, PAID), RESOURCE: (ESTIMATED, COLLECTED)}
ALL_PHASES = PHASES[EXPENSE] + PHASES[RESOURCE]

# The fiscal concept a classification stands for, whatever the municipality calls it. It is
# what lets a budget be exported and compared without knowing its classifier.
ADMINISTRATIVE = "administrative"
FUNCTIONAL = "functional"
CONCEPTS = (
    # Who spends: secretaries, departments. Its first level is "the area" everywhere.
    ADMINISTRATIVE,
    "programme",
    # Purpose and function.
    FUNCTIONAL,
    # What is bought: object of expense.
    "object",
    # Current, capital, financial.
    "economic",
    "funding",
    # Where resources come from: taxes, fees, transfers.
    "revenue",
    "other",
)
APPLIES_TO = (EXPENSE, RESOURCE, "both")
# Divisions of the United Nations' Classification of the Functions of Government.
COFOG_DIVISIONS = ("01", "02", "03", "04", "05", "06", "07", "08", "09", "10")

TABLE_NAMES = (
    "budget_classifications",
    "budget_categories",
    "budget_budgets",
    "budget_lines",
    "budget_line_categories",
    "budget_modifications",
    "budget_amounts",
    "budget_line_events",
)

# How a line came to change.
MANUAL, IMPORT, UNDO = "manual", "import", "undo"
EVENT_SOURCES = (MANUAL, IMPORT, UNDO)


# The column helpers below run once, while the models are imported, where mutation testing
# cannot reach them (hence the pragmas); tests/test_models_match_migrations.py checks the
# schema they build against the migrations.
def _fk(target: str) -> Mapped[uuid.UUID]:  # pragma: no mutate block
    return mapped_column(Uuid, ForeignKey(target, ondelete="RESTRICT"), nullable=False, index=True)


def _in(column: str, values: tuple[str, ...]) -> str:  # pragma: no mutate block
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


def _name() -> Mapped[str]:  # pragma: no mutate block
    return mapped_column(String(200), nullable=False)


def _money() -> Mapped[Decimal]:  # pragma: no mutate block
    # Pesos and cents, exact. The currency is the budget's.
    return mapped_column(Numeric(18, 2), nullable=False)


class Classification(TenantMixin, AuditMixin, Base):
    """One of the ways the municipality classifies its budget, e.g. "Objeto del gasto"."""

    __tablename__ = "budget_classifications"
    __table_args__ = (
        UniqueConstraint("municipality_id", "name"),
        CheckConstraint(_in("concept", CONCEPTS), name="concept_valid"),
        CheckConstraint(_in("applies_to", APPLIES_TO), name="applies_to_valid"),
        CheckConstraint("level BETWEEN 1 AND 9", name="level_range"),
        # "Other" may repeat: it stands for no concept in particular.
        Index(
            "uq_budget_classifications_concept_level",
            "municipality_id",
            "concept",
            "level",
            unique=True,
            postgresql_where=text("concept <> 'other'"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = _name()
    concept: Mapped[str] = mapped_column(String(20), nullable=False)
    # Within the concept: 1 for the purpose and 2 for the function, for example.
    level: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    applies_to: Mapped[str] = mapped_column(String(10), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class Category(TenantMixin, AuditMixin, Base):
    """An entry of a classification: an area, a function, a source of funding."""

    __tablename__ = "budget_categories"
    __table_args__ = (
        # Lets a line's entry be tied to its classification by the database.
        UniqueConstraint("id", "classification_id"),
        CheckConstraint(_in("cofog", COFOG_DIVISIONS), name="cofog_valid"),
        Index(
            "uq_budget_categories_code",
            "classification_id",
            "code",
            unique=True,
            postgresql_where=text("code <> ''"),
        ),
        # Some classifiers have no codes: names tell their entries apart.
        Index(
            "uq_budget_categories_name_without_code",
            "classification_id",
            "name",
            unique=True,
            postgresql_where=text("code = ''"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    classification_id: Mapped[uuid.UUID] = _fk("budget_classifications.id")
    code: Mapped[str] = mapped_column(String(50), nullable=False, default="", server_default="")
    name: Mapped[str] = _name()
    # What it does, in words for residents: shown in the citizen's budget.
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    # The international function it belongs to, for comparisons.
    cofog: Mapped[str | None] = mapped_column(String(2), nullable=True)

    classification: Mapped[Classification] = relationship(lazy="joined")


class Budget(TenantMixin, AuditMixin, Base):
    """The budget of a fiscal year, which for a municipality is the calendar year."""

    __tablename__ = "budget_budgets"
    __table_args__ = (
        UniqueConstraint("municipality_id", "year"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_valid"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    # ISO 4217. Every amount of the budget is in it.
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="ARS", server_default="ARS"
    )
    # The ordinance that approved it, e.g. "Ordenanza 45/2025".
    ordinance: Mapped[str] = mapped_column(
        String(200), nullable=False, default="", server_default=""
    )


class Line(TenantMixin, AuditMixin, Base):
    """A line of a budget: an expense authorised or a resource expected."""

    __tablename__ = "budget_lines"
    __table_args__ = (
        UniqueConstraint("budget_id", "kind", "code"),
        CheckConstraint(_in("kind", LINE_KINDS), name="kind_valid"),
        CheckConstraint("approved >= 0", name="approved_not_negative"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    budget_id: Mapped[uuid.UUID] = _fk("budget_budgets.id")
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = _name()
    # As the ordinance approved it. What changed afterwards is in the modifications.
    approved: Mapped[Decimal] = _money()

    budget: Mapped[Budget] = relationship(lazy="joined")
    categories: Mapped[list["LineCategory"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, lazy="selectin"
    )


class LineCategory(TenantMixin, Base):
    """The entry a line has in one classification."""

    __tablename__ = "budget_line_categories"
    __table_args__ = (
        UniqueConstraint("line_id", "classification_id"),
        ForeignKeyConstraint(
            ["category_id", "classification_id"],
            ["budget_categories.id", "budget_categories.classification_id"],
            name="fk_budget_line_categories_category",
            ondelete="RESTRICT",
        ),
        Index("ix_budget_line_categories_category_id", "category_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    line_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("budget_lines.id", ondelete="CASCADE"), nullable=False
    )
    classification_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    category_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)

    category: Mapped[Category] = relationship(lazy="joined")


class Modification(TenantMixin, AuditMixin, Base):
    """An increase or a cut of a line during the year, by the act that decided it."""

    __tablename__ = "budget_modifications"
    __table_args__ = (CheckConstraint("amount <> 0", name="amount_not_zero"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    line_id: Mapped[uuid.UUID] = _fk("budget_lines.id")
    date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = _money()
    # The ordinance or decree, e.g. "Decreto 12/2026".
    reference: Mapped[str] = mapped_column(
        String(200), nullable=False, default="", server_default=""
    )


class Amount(TenantMixin, AuditMixin, Base):
    """What a line moved in one month, in one phase.

    It is the month's movement, not the year to date. It can be negative: a commitment that
    was released is subtracted in the month it was.
    """

    __tablename__ = "budget_amounts"
    __table_args__ = (
        UniqueConstraint("line_id", "month", "phase"),
        CheckConstraint("month BETWEEN 1 AND 12", name="month_valid"),
        CheckConstraint(_in("phase", ALL_PHASES), name="phase_valid"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    line_id: Mapped[uuid.UUID] = _fk("budget_lines.id")
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    phase: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[Decimal] = _money()


class LineEvent(TenantMixin, Base):
    """Who changed a line, when, how, and each value before and after. Only ever added to.

    The audit log keeps what was sent, for whoever operates the platform; this is what the
    municipality reads on the line's page (`history.py` writes it).
    """

    __tablename__ = "budget_line_events"
    __table_args__ = (
        CheckConstraint(_in("source", EVENT_SOURCES), name="source_valid"),
        CheckConstraint("(source = 'manual') = (file_name = '')", name="file_unless_manual"),
        Index("ix_budget_line_events_line", "line_id", "happened_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    line_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("budget_lines.id", ondelete="CASCADE"), nullable=False
    )
    happened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # Their name that day: it stays when the account goes.
    author: Mapped[str] = mapped_column(String(200), nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False)
    # The spreadsheet it came from, or that was undone.
    file_name: Mapped[str] = mapped_column(
        String(200), nullable=False, default="", server_default=""
    )
    # Why, in the words of whoever corrected it by hand; a file has its name.
    reason: Mapped[str] = mapped_column(String(300), nullable=False, default="", server_default="")
    # Whether it is how the line began.
    created: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # [{"field", "detail", "before", "after"}], values as text; see `history.Change`.
    changes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
