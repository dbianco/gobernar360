"""What the budget dashboard adds to a month's report: the execution by area to the month."""

from datetime import date

from gobernar360.dashboards.budget.figures import (
    Totals,
    area_classification,
    budget_of,
    by_category,
    line_totals,
    ratio,
    total,
)
from gobernar360.dashboards.budget.models import COMMITTED, EXPENSE, PAID
from gobernar360.dashboards.registry import ReportColumn, ReportTable
from gobernar360.platform.access import RequestContext
from gobernar360.platform.formatting import month_name

WITHOUT_AREA = "Sin área"
TOTAL = "Total"


def _row(name: str, totals: Totals) -> tuple[str | float | None, ...]:
    committed, paid = totals.phases[COMMITTED], totals.phases[PAID]
    return (
        name,
        f"{totals.current:.2f}",
        f"{committed:.2f}",
        ratio(committed, totals.current),
        f"{paid:.2f}",
        ratio(paid, totals.current),
    )


def report_tables(ctx: RequestContext, first: date, last: date) -> list[ReportTable]:
    """The year's expenses up to the end of the month: what each area has, committed and paid.

    Names of areas and amounts, nothing about people.
    """
    budget = budget_of(ctx, last.year)
    if budget is None:
        return []
    lines = line_totals(ctx, budget, last.month)
    areas = area_classification(ctx)
    rows = [
        _row(category.name if category else WITHOUT_AREA, totals)
        for category, totals in (
            by_category(ctx, budget, areas, lines, EXPENSE) if areas is not None else []
        )
    ]
    return [
        ReportTable(
            key="budget.execution_by_area",
            title=f"Ejecución por área hasta {month_name(last.month).lower()} ({budget.currency})",
            columns=(
                ReportColumn("Área"),
                ReportColumn("Presupuesto vigente", "money"),
                ReportColumn("Comprometido", "money"),
                ReportColumn("% comp.", "ratio"),
                ReportColumn("Pagado", "money"),
                ReportColumn("% pag.", "ratio"),
            ),
            rows=[*rows, _row(TOTAL, total(lines.values(), EXPENSE))],
        )
    ]
