"""How the budget is going: execution against the plan, by area, by month and in total."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from gobernar360.core.errors import not_found
from gobernar360.dashboards.budget.access import Viewer
from gobernar360.dashboards.budget.figures import (
    DECEMBER,
    ZERO,
    Totals,
    area_classification,
    budget_of,
    by_category,
    by_month,
    figures_out,
    last_loaded_month,
    line_totals,
    total,
)
from gobernar360.dashboards.budget.models import (
    COLLECTED,
    COMMITTED,
    ESTIMATED,
    EXPENSE,
    PAID,
    RESOURCE,
    Budget,
    Category,
    Classification,
)
from gobernar360.dashboards.budget.schemas import (
    BudgetOut,
    GroupOut,
    Kind,
    MonthTotals,
    SummaryOut,
)
from gobernar360.dashboards.registry import IndicatorDefinition, SummaryIndicator
from gobernar360.platform.access import RequestContext
from gobernar360.platform.api_types import Year
from gobernar360.platform.clock import Today
from gobernar360.platform.tenant_crud import get_or_404

router = APIRouter()

# Every month and every modification carries its own date, so past months can be rebuilt. The
# amounts themselves are in the summary: a target or a comparison of pesos of two years would
# say more about prices than about management.
INDICATORS = (
    IndicatorDefinition(
        "budget.committed_ratio",
        "ratio",
        reconstructible=True,
        name="Presupuesto comprometido",
        aggregate=True,
    ),
    IndicatorDefinition(
        "budget.paid_ratio",
        "ratio",
        reconstructible=True,
        name="Presupuesto pagado",
        aggregate=True,
    ),
    IndicatorDefinition(
        "budget.collected_ratio",
        "ratio",
        reconstructible=True,
        name="Recursos recaudados",
        aggregate=True,
    ),
    IndicatorDefinition(
        "budget.exceeded_lines",
        higher_is_better=False,
        reconstructible=True,
        name="Partidas excedidas",
        aggregate=True,
    ),
)


def group_out(category: Category | None, totals: Totals, kind: str) -> GroupOut:
    return GroupOut(
        id=category.id if category else None,
        code=category.code if category else "",
        name=category.name if category else "",
        lines=totals.lines,
        figures=figures_out(totals, kind),
    )


def summarise(ctx: RequestContext, budget: Budget, through: int) -> SummaryOut:
    """The figures of a budget up to the end of a month."""
    lines = line_totals(ctx, budget, through)
    areas = area_classification(ctx)
    months = by_month(ctx, budget)
    estimates = any(ESTIMATED in phases for phases in months.values())
    return SummaryOut(
        budget=BudgetOut.model_validate(budget),
        month=through,
        last_loaded_month=last_loaded_month(ctx, budget),
        expenses=figures_out(total(lines.values(), EXPENSE), EXPENSE),
        resources=figures_out(total(lines.values(), RESOURCE), RESOURCE),
        exceeded_lines=sum(line.exceeded for line in lines.values()),
        months=[
            MonthTotals(
                month=month,
                committed=phases.get(COMMITTED, ZERO),
                paid=phases.get(PAID, ZERO),
                estimated=phases.get(ESTIMATED, ZERO) if estimates else None,
                collected=phases.get(COLLECTED, ZERO),
            )
            for month, phases in months.items()
        ],
        by_area=[]
        if areas is None
        else [
            group_out(category, totals, EXPENSE)
            for category, totals in by_category(ctx, budget, areas, lines, EXPENSE)
        ],
    )


Through = Annotated[int | None, Query(ge=1, le=DECEMBER)]


def month_shown(ctx: RequestContext, budget: Budget, through: int | None) -> int:
    """The month asked for; otherwise the last one loaded, or the whole year while none is:
    its modifications count from the start."""
    return through or last_loaded_month(ctx, budget) or DECEMBER


def _budget(ctx: RequestContext, year: int) -> Budget:
    budget = budget_of(ctx, year)
    if budget is None:
        raise not_found("There is no budget for that year.")
    return budget


@router.get("/summary")
def get_year_summary(
    ctx: Viewer, today: Today, year: Year | None = None, through: Through = None
) -> SummaryOut:
    """The budget of a year, or the latest one up to this year, up to the end of a month."""
    if year is None:
        latest = select(func.max(Budget.year))
        year = (
            ctx.db.scalar(latest.where(Budget.year <= today.year))
            or ctx.db.scalar(latest)
            or today.year
        )
    budget = _budget(ctx, year)
    return summarise(ctx, budget, month_shown(ctx, budget, through))


@router.get("/summary/by/{classification_id}")
def get_breakdown(
    classification_id: uuid.UUID,
    ctx: Viewer,
    year: Year,
    kind: Kind = EXPENSE,
    through: Through = None,
) -> list[GroupOut]:
    """The budget of a year by the entries of any of the municipality's classifications."""
    classification = get_or_404(ctx, Classification, classification_id)
    budget = _budget(ctx, year)
    lines = line_totals(ctx, budget, month_shown(ctx, budget, through))
    return [
        group_out(category, totals, kind)
        for category, totals in by_category(ctx, budget, classification, lines, kind)
    ]


def get_summary(ctx: RequestContext, today: date) -> list[SummaryIndicator]:
    """Indicators for the general overview: the year's budget up to the date's month."""
    budget = budget_of(ctx, today.year)
    if budget is None:
        return []
    lines = line_totals(ctx, budget, today.month)
    expenses = figures_out(total(lines.values(), EXPENSE), EXPENSE)
    resources = figures_out(total(lines.values(), RESOURCE), RESOURCE)
    return [
        SummaryIndicator("budget.committed_ratio", expenses.executed_ratio, "ratio"),
        SummaryIndicator("budget.paid_ratio", expenses.paid_ratio, "ratio"),
        SummaryIndicator("budget.collected_ratio", resources.executed_ratio, "ratio"),
        SummaryIndicator("budget.exceeded_lines", sum(line.exceeded for line in lines.values())),
    ]
