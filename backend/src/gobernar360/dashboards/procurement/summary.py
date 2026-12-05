"""How the municipality is buying: what is called, what was awarded and how."""

from collections import Counter, defaultdict
from collections.abc import Callable, Hashable
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import extract, select, union

from gobernar360.dashboards.procurement import history
from gobernar360.dashboards.procurement.access import Viewer
from gobernar360.dashboards.procurement.figures import (
    PESOS,
    awarded,
    awards_between,
    in_currency,
    open_share,
    share,
)
from gobernar360.dashboards.procurement.models import (
    ACTIVE,
    CANCELLED,
    CATEGORIES,
    METHODS,
    WITHDRAWN,
    Award,
    ContractMilestone,
    Tender,
)
from gobernar360.dashboards.procurement.processes import contracts_of, deliveries_of
from gobernar360.dashboards.procurement.rules import is_overdue, is_receiving
from gobernar360.dashboards.procurement.schemas import (
    ClosingOut,
    GroupOut,
    SummaryOut,
    SupplierGroupOut,
)
from gobernar360.dashboards.registry import IndicatorDefinition, SummaryIndicator
from gobernar360.platform import parties
from gobernar360.platform.access import RequestContext
from gobernar360.platform.api_types import Year
from gobernar360.platform.clock import Now

router = APIRouter()

# The largest suppliers shown.
SUPPLIERS = 10

# Every change of state and every award has its own date, so past months can be rebuilt. More
# calls, or more money, is not better or worse in itself.
INDICATORS = (
    IndicatorDefinition(
        "procurement.open_tenders",
        higher_is_better=None,
        reconstructible=True,
        name="Procesos en curso",
        aggregate=True,
    ),
    IndicatorDefinition(
        "procurement.awarded_year",
        "money",
        higher_is_better=None,
        reconstructible=True,
        name="Adjudicado en el año",
        aggregate=True,
    ),
    IndicatorDefinition(
        "procurement.open_share",
        "ratio",
        reconstructible=True,
        name="Adjudicado por licitación pública",
        aggregate=True,
    ),
)


def get_summary(ctx: RequestContext, today: date) -> list[SummaryIndicator]:
    """As of the end of the day. What was awarded is in pesos and since the 1st of January."""
    states = history.states_on(ctx, today)
    awards = in_currency(awards_between(ctx, date(today.year, 1, 1), today), PESOS)
    return [
        SummaryIndicator(
            "procurement.open_tenders", sum(state == ACTIVE for state in states.values())
        ),
        SummaryIndicator("procurement.awarded_year", float(awarded(awards)), "money"),
        SummaryIndicator("procurement.open_share", open_share(awards), "ratio"),
    ]


def _years(ctx: RequestContext, current: int) -> list[int]:
    found = ctx.db.scalars(
        union(
            select(Tender.year),
            select(extract("year", Award.date)).where(Award.status == ACTIVE),
        )
    )
    return sorted({current, *map(int, found)}, reverse=True)


def _closing(ctx: RequestContext, now: Now) -> list[ClosingOut]:
    """The calls that receive offers, the first to close first."""
    tenders = ctx.db.scalars(
        select(Tender)
        .where(Tender.status == ACTIVE, Tender.closes_on >= now.date())
        .order_by(Tender.closes_on, Tender.closes_at.asc().nulls_last(), Tender.number)
    )
    return [
        ClosingOut.model_validate(tender, from_attributes=True)
        for tender in tenders
        if is_receiving(tender, now)
    ]


def _grouped[K: Hashable](
    awards: list[Award], key: Callable[[Award], K]
) -> list[tuple[K, int, Decimal, float | None]]:
    """Awards together, with how many there are, what they add up to and their share."""
    groups: dict[K, list[Award]] = defaultdict(list)
    for award in awards:
        groups[key(award)].append(award)
    whole = awarded(awards)
    return [
        (group, len(rows), awarded(rows), share(awarded(rows), whole))
        for group, rows in groups.items()
    ]


def _by_code(awards: list[Award], codes: tuple[str, ...], key: Callable[[Award], str]):
    """By method or by category, in the standard's order; those without awards are left out."""
    found = {
        code: GroupOut(key=code, awards=count, awarded=value, share=part)
        for code, count, value, part in _grouped(awards, key)
    }
    return [found[code] for code in codes if code in found]


def _by_supplier(ctx: RequestContext, awards: list[Award]) -> list[SupplierGroupOut]:
    groups = sorted(
        _grouped(awards, lambda award: award.subject), key=lambda group: (-group[2], group[0].ref)
    )[:SUPPLIERS]
    shown = parties.present(ctx, (group[0] for group in groups))
    return [
        SupplierGroupOut(supplier=shown[supplier], awards=count, awarded=value, share=part)
        for supplier, count, value, part in groups
    ]


@router.get("/summary")
def summary(
    ctx: Viewer,
    now: Now,
    year: Year | None = None,
    currency: Annotated[str | None, Query(max_length=3)] = None,
) -> SummaryOut:
    """What was bought in a year, in one currency: pesos, unless there is only another."""
    chosen = year or now.year
    every = awards_between(ctx, date(chosen, 1, 1), date(chosen, 12, 31))
    currencies = sorted({award.tender.currency for award in every}, key=lambda c: (c != PESOS, c))
    shown = currency or (currencies[0] if currencies else PESOS)
    awards = in_currency(every, shown)
    contracts = [
        contract
        for group in contracts_of(ctx, awards).values()
        for contract in group
        if contract.status != CANCELLED
    ]
    payments, _ = deliveries_of(ctx, contracts)
    statuses = Counter(
        ctx.db.scalars(
            select(Tender.status).where(Tender.year == chosen, Tender.status != WITHDRAWN)
        )
    )
    pending = ctx.db.scalars(
        select(ContractMilestone).where(
            ContractMilestone.met_on.is_(None), ContractMilestone.due_on < now.date()
        )
    )
    return SummaryOut(
        year=chosen,
        years=_years(ctx, now.year),
        currency=shown,
        currencies=currencies,
        statuses=dict(statuses),
        closing=_closing(ctx, now),
        awarded=awarded(awards),
        awards=len(awards),
        contracted=sum((contract.value for contract in contracts), Decimal("0.00")),
        paid=sum(
            (payment.amount for group in payments.values() for payment in group), Decimal("0.00")
        ),
        overdue_milestones=sum(
            is_overdue(milestone, milestone.contract, now.date()) for milestone in pending
        ),
        by_method=_by_code(awards, METHODS, lambda award: award.tender.method),
        by_category=_by_code(awards, CATEGORIES, lambda award: award.tender.category),
        by_supplier=_by_supplier(ctx, awards),
    )
