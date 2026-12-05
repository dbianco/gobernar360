"""What residents can be shown of the budget: which years, which views and which areas.

An administrator chooses each of the three. Only the chosen areas are added up, so nothing
about the others can be worked out from a total, and the page says when some are missing.
Resources, lines, suppliers and any other classification are never part of it.
"""

import uuid
from decimal import ROUND_DOWN, Decimal
from typing import Any

from sqlalchemy import func, select

from gobernar360.dashboards.budget.figures import (
    DECEMBER,
    ZERO,
    LineTotals,
    Totals,
    area_classification,
    by_category,
    last_loaded_month,
    line_totals,
    ratio,
    total,
)
from gobernar360.dashboards.budget.models import (
    COMMITTED,
    EXPENSE,
    PAID,
    Budget,
    Category,
    Line,
    LineCategory,
)
from gobernar360.dashboards.registry import PublicChoice, PublicChoiceGroup, PublicContent
from gobernar360.platform.access import RequestContext
from gobernar360.platform.texts import text

# The views, in the order they are offered and shown.
CITIZEN, APPROVED, EXECUTION = "citizen", "approved", "execution"
VIEWS = (CITIZEN, APPROVED, EXECUTION)
# "Of every $100": what the citizen's budget shares out.
HUNDRED = 100


def _view_key(view: str) -> str:
    return f"view:{view}"


# By id, not by year or name: a budget deleted and loaded again, or another area called the
# same, must be chosen again to be published.
def _budget_key(budget: Budget) -> str:
    return f"budget:{budget.id}"


def _area_key(area_id: uuid.UUID) -> str:
    return f"area:{area_id}"


def _areas(ctx: RequestContext) -> list[Category]:
    """The areas with some expense in any year."""
    classification = area_classification(ctx)
    if classification is None:
        return []
    used = (
        select(LineCategory.category_id)
        .join(Line, LineCategory.line_id == Line.id)
        .where(Line.kind == EXPENSE)
    )
    return list(
        ctx.db.scalars(
            select(Category)
            .where(Category.classification_id == classification.id, Category.id.in_(used))
            .order_by(func.unaccent(func.lower(Category.name)), Category.code)
        )
    )


def _budgets(ctx: RequestContext) -> list[Budget]:
    return list(ctx.db.scalars(select(Budget).order_by(Budget.year.desc())))


def choices(ctx: RequestContext) -> list[PublicChoiceGroup]:
    def group(name: str, options: list[PublicChoice]) -> PublicChoiceGroup:
        return PublicChoiceGroup(
            title=text(f"budget.public.{name}.title"),
            hint=text(f"budget.public.{name}.hint"),
            choices=tuple(options),
        )

    return [
        group(
            "years",
            [PublicChoice(_budget_key(budget), str(budget.year)) for budget in _budgets(ctx)],
        ),
        group(
            "views",
            [PublicChoice(_view_key(view), text(f"budget.public.views.{view}")) for view in VIEWS],
        ),
        group("areas", [PublicChoice(_area_key(area.id), area.name) for area in _areas(ctx)]),
    ]


def of_every_hundred(amounts: list[Decimal]) -> list[int]:
    """How many whole pesos of every $100 go to each amount. They add up to exactly 100: what
    rounding down leaves over goes to the largest remainders."""
    whole = sum(amounts, ZERO)
    if whole <= 0:
        return [0] * len(amounts)
    exact = [amount * HUNDRED / whole for amount in amounts]
    shares = [int(share.to_integral_value(ROUND_DOWN)) for share in exact]
    by_remainder = sorted(
        range(len(amounts)), key=lambda index: (shares[index] - exact[index], index)
    )
    for index in by_remainder[: HUNDRED - sum(shares)]:
        shares[index] += 1
    return shares


def _money(amount: Decimal) -> str:
    return f"{amount:.2f}"


def _execution(totals: Totals) -> dict[str, Any]:
    committed, paid = totals.phases[COMMITTED], totals.phases[PAID]
    return {
        "current": _money(totals.current),
        "committed": _money(committed),
        "paid": _money(paid),
        "committed_ratio": ratio(committed, totals.current),
        "paid_ratio": ratio(paid, totals.current),
    }


Rows = list[tuple[Category, Totals]]


def _of_areas(
    ctx: RequestContext, budget: Budget, chosen: frozenset[str], through: int
) -> tuple[Rows, dict[uuid.UUID, LineTotals]]:
    """The chosen areas up to a month, and every line, to tell whether some are missing."""
    lines = line_totals(ctx, budget, through)
    rows = by_category(ctx, budget, area_classification(ctx), lines, EXPENSE)
    return [
        (area, totals) for area, totals in rows if area is not None and _area_key(area.id) in chosen
    ], lines


def _add(rows: Rows) -> Totals:
    result = Totals()
    for _, totals in rows:
        result.add(totals)
    return result


def _quarters(
    ctx: RequestContext, budget: Budget, chosen: frozenset[str], last: int
) -> list[dict[str, Any]]:
    """Each quarter that has something loaded: what it moved, and the year up to its end."""
    quarters = []
    before = Totals()
    for number in range(1, 5):
        first = 3 * number - 2
        if first > last:
            break
        through = min(3 * number, last)
        rows, _ = _of_areas(ctx, budget, chosen, through)
        to_date = _add(rows)
        quarters.append(
            {
                "quarter": number,
                # Less than the quarter's last month while it is still being loaded.
                "through": through,
                "committed": _money(to_date.phases[COMMITTED] - before.phases[COMMITTED]),
                "paid": _money(to_date.phases[PAID] - before.phases[PAID]),
                "to_date": _execution(to_date),
            }
        )
        before = to_date
    return quarters


def _budget(ctx: RequestContext, budget: Budget, chosen: frozenset[str]) -> dict[str, Any] | None:
    """The chosen views of a budget, or None when there is nothing to show in any."""
    approved, lines = _of_areas(ctx, budget, chosen, DECEMBER)
    approved.sort(key=lambda row: (-row[1].approved, row[0].name))
    published = _add(approved)
    views: dict[str, Any] = {}
    if _view_key(CITIZEN) in chosen and published.approved > 0:
        shares = of_every_hundred([totals.approved for _, totals in approved])
        views[CITIZEN] = [
            {"name": area.name, "description": area.description, "share": share}
            for (area, _), share in zip(approved, shares, strict=True)
        ]
    if _view_key(APPROVED) in chosen and approved:
        views[APPROVED] = {
            "total": _money(published.approved),
            "areas": [
                {"name": area.name, "approved": _money(totals.approved)}
                for area, totals in approved
            ],
        }
    last = last_loaded_month(ctx, budget)
    if _view_key(EXECUTION) in chosen and approved and last is not None:
        to_date, _ = _of_areas(ctx, budget, chosen, last)
        views[EXECUTION] = {
            "through": last,
            "quarters": _quarters(ctx, budget, chosen, last),
            "areas": [{"name": area.name} | _execution(totals) for area, totals in to_date],
        }
    if not views:
        return None
    return {
        "year": budget.year,
        "currency": budget.currency,
        "ordinance": budget.ordinance,
        # Whether these areas are all the budget's expenses.
        "complete": published.lines == total(lines.values(), EXPENSE).lines,
    } | views


def build(ctx: RequestContext, chosen: frozenset[str]) -> dict[str, Any] | None:
    if area_classification(ctx) is None:
        return None
    budgets = [
        content
        for budget in _budgets(ctx)
        if _budget_key(budget) in chosen and (content := _budget(ctx, budget, chosen)) is not None
    ]
    return {"budgets": budgets} if budgets else None


CONTENT = PublicContent(choices=choices, build=build)
