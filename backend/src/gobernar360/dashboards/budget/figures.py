"""What a budget has, moved and has left, up to a month. Everything is in decimals.

The current amount of a line is what was approved plus its modifications up to the end of the
month; what it executed is the sum of its months. Percentages are the only floats, and they
are worked out last.
"""

import uuid
from calendar import monthrange
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select

from gobernar360.dashboards.budget.models import (
    ADMINISTRATIVE,
    COLLECTED,
    COMMITTED,
    ESTIMATED,
    EXPENSE,
    PAID,
    Amount,
    Budget,
    Category,
    Classification,
    Line,
    LineCategory,
    Modification,
)
from gobernar360.dashboards.budget.schemas import FiguresOut
from gobernar360.platform.access import RequestContext

ZERO = Decimal("0")
DECEMBER = 12


@dataclass
class Totals:
    """The figures of a line, or of several added up."""

    approved: Decimal = ZERO
    modifications: Decimal = ZERO
    phases: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: ZERO))
    lines: int = 0

    @property
    def current(self) -> Decimal:
        return self.approved + self.modifications

    def add(self, other: "Totals") -> None:
        self.approved += other.approved
        self.modifications += other.modifications
        self.lines += other.lines
        for phase, amount in other.phases.items():
            self.phases[phase] += amount


@dataclass
class LineTotals(Totals):
    id: uuid.UUID | None = None
    kind: str = EXPENSE

    @property
    def exceeded(self) -> bool:
        """Whether more was committed than the line has."""
        return self.kind == EXPENSE and self.phases[COMMITTED] > self.current


def ratio(part: Decimal, whole: Decimal) -> float | None:
    """A share of the whole; None when there is no whole to compare with."""
    return round(float(part / whole), 4) if whole > 0 else None


def figures_out(totals: Totals, kind: str) -> FiguresOut:
    current = totals.current
    executed = totals.phases[COMMITTED if kind == EXPENSE else COLLECTED]
    paid = totals.phases[PAID] if kind == EXPENSE else None
    return FiguresOut(
        approved=totals.approved,
        modifications=totals.modifications,
        current=current,
        executed=executed,
        paid=paid,
        available=current - executed,
        executed_ratio=ratio(executed, current),
        paid_ratio=None if paid is None else ratio(paid, current),
    )


def month_end(year: int, month: int) -> date:
    return date(year, month, monthrange(year, month)[1])


def budget_of(ctx: RequestContext, year: int) -> Budget | None:
    return ctx.db.scalar(select(Budget).where(Budget.year == year))


def last_loaded_month(ctx: RequestContext, budget: Budget) -> int | None:
    """The last month something was executed in. An estimate is not an execution."""
    return ctx.db.scalar(
        select(func.max(Amount.month))
        .join(Line, Amount.line_id == Line.id)
        .where(Line.budget_id == budget.id, Amount.phase != ESTIMATED)
    )


def line_totals(
    ctx: RequestContext,
    budget: Budget,
    through: int = DECEMBER,
    line_ids: Iterable[uuid.UUID] | None = None,
) -> dict[uuid.UUID, LineTotals]:
    """The figures of the budget's lines up to the end of a month, by the line's id."""
    lines = select(Line.id, Line.kind, Line.approved).where(Line.budget_id == budget.id)
    modified = (
        select(Modification.line_id, func.sum(Modification.amount))
        .join(Line, Modification.line_id == Line.id)
        .where(Line.budget_id == budget.id, Modification.date <= month_end(budget.year, through))
        .group_by(Modification.line_id)
    )
    moved = (
        select(Amount.line_id, Amount.phase, func.sum(Amount.amount))
        .join(Line, Amount.line_id == Line.id)
        .where(Line.budget_id == budget.id, Amount.month <= through)
        .group_by(Amount.line_id, Amount.phase)
    )
    if line_ids is not None:
        wanted = list(line_ids)
        lines, modified, moved = (
            query.where(Line.id.in_(wanted)) for query in (lines, modified, moved)
        )
    totals = {
        line_id: LineTotals(id=line_id, kind=kind, approved=approved, lines=1)
        for line_id, kind, approved in ctx.db.execute(lines)
    }
    for line_id, amount in ctx.db.execute(modified):
        totals[line_id].modifications = amount
    for line_id, phase, amount in ctx.db.execute(moved):
        totals[line_id].phases[phase] = amount
    return totals


def total(lines: Iterable[LineTotals], kind: str) -> Totals:
    result = Totals()
    for line in lines:
        if line.kind == kind:
            result.add(line)
    return result


def area_classification(ctx: RequestContext) -> Classification | None:
    """The classification whose entries are "the areas": the first administrative level."""
    return ctx.db.scalar(
        select(Classification)
        .where(Classification.concept == ADMINISTRATIVE)
        .order_by(Classification.level)
        .limit(1)
    )


def by_category(
    ctx: RequestContext,
    budget: Budget,
    classification: Classification,
    lines: dict[uuid.UUID, LineTotals],
    kind: str,
) -> list[tuple[Category | None, Totals]]:
    """The lines of a kind added up by their entry of a classification, the largest first;
    the lines without one go together at the end."""
    entry_of = dict(
        ctx.db.execute(
            select(LineCategory.line_id, LineCategory.category_id)
            .join(Line, LineCategory.line_id == Line.id)
            .where(Line.budget_id == budget.id, LineCategory.classification_id == classification.id)
        ).all()
    )
    groups: dict[uuid.UUID | None, Totals] = {}
    for line_id, line in lines.items():
        if line.kind == kind:
            groups.setdefault(entry_of.get(line_id), Totals()).add(line)
    entries = {
        entry.id: entry
        for entry in ctx.db.scalars(select(Category).where(Category.id.in_(groups.keys() - {None})))
    }
    rows = [(entries.get(key) if key else None, totals) for key, totals in groups.items()]
    return sorted(
        rows,
        key=lambda row: (
            row[0] is None,
            -row[1].current,
            row[0].name if row[0] else "",
            row[0].code if row[0] else "",
        ),
    )


def by_month(
    ctx: RequestContext, budget: Budget, line_ids: Iterable[uuid.UUID] | None = None
) -> dict[int, dict[str, Decimal]]:
    """What was moved in each month of the year, in each phase."""
    query = (
        select(Amount.month, Amount.phase, func.sum(Amount.amount))
        .join(Line, Amount.line_id == Line.id)
        .where(Line.budget_id == budget.id)
        .group_by(Amount.month, Amount.phase)
    )
    if line_ids is not None:
        query = query.where(Line.id.in_(list(line_ids)))
    months: dict[int, dict[str, Decimal]] = {month: {} for month in range(1, DECEMBER + 1)}
    for month, phase, amount in ctx.db.execute(query):
        months[month][phase] = amount
    return months
