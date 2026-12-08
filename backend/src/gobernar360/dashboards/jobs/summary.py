"""Offers, applications and people hired, and the indicators for the overview. Counts only."""

from collections import defaultdict
from datetime import date

from fastapi import APIRouter
from sqlalchemy import ColumnElement, extract, func, select

from gobernar360.dashboards.jobs.access import Viewer
from gobernar360.dashboards.jobs.models import EXPIRED, HIRED, OPEN, Application, Offer
from gobernar360.dashboards.jobs.offers_router import still_open
from gobernar360.dashboards.jobs.schemas import EmployerRow, MonthRow, SummaryOut
from gobernar360.dashboards.registry import IndicatorDefinition, SummaryIndicator
from gobernar360.platform import parties
from gobernar360.platform.access import RequestContext
from gobernar360.platform.api_types import Year
from gobernar360.platform.clock import Today

router = APIRouter()

# Employers named in the summary: those with most offers.
MOST_EMPLOYERS = 10
HIRED_ONE = Application.state == HIRED


def _year(year: int) -> tuple[date, date]:
    return date(year, 1, 1), date(year, 12, 31)


def count(ctx: RequestContext, column, *conditions: ColumnElement[bool]) -> int:
    return ctx.db.scalar(select(func.count(column)).where(*conditions))


def _per_month(ctx: RequestContext, column, *conditions: ColumnElement[bool]) -> dict[int, int]:
    month = extract("month", column)
    query = select(month, func.count()).where(*conditions).group_by(month)
    return {int(number): total for number, total in ctx.db.execute(query)}


def _monthly(ctx: RequestContext, first: date, last: date) -> list[MonthRow]:
    offers = _per_month(ctx, Offer.opened_on, Offer.opened_on.between(first, last))
    applications = _per_month(
        ctx, Application.applied_on, Application.applied_on.between(first, last)
    )
    hired = _per_month(
        ctx, Application.state_on, HIRED_ONE, Application.state_on.between(first, last)
    )
    return [
        MonthRow(
            month=month,
            offers=offers.get(month, 0),
            applications=applications.get(month, 0),
            hired=hired.get(month, 0),
        )
        for month in range(1, 13)
    ]


def _employers(ctx: RequestContext, first: date, last: date) -> list[EmployerRow]:
    """Who offered jobs in the year, and how many of those have somebody hired so far."""
    groups = defaultdict(list)
    for offer in ctx.db.scalars(select(Offer).where(Offer.opened_on.between(first, last))):
        groups[offer.subject].append(offer)
    per_offer = (
        select(Application.offer_id, func.count(Application.id))
        .where(HIRED_ONE)
        .group_by(Application.offer_id)
    )
    hired = {offer_id: count for offer_id, count in ctx.db.execute(per_offer)}
    shown = parties.present(ctx, groups)
    rows = [
        EmployerRow(
            employer=shown[employer],
            offers=len(offers),
            openings=sum(offer.openings for offer in offers),
            hired=sum(hired.get(offer.id, 0) for offer in offers),
        )
        for employer, offers in groups.items()
    ]
    rows.sort(key=lambda row: (-row.offers, -row.openings, (row.employer.name or "").lower()))
    return rows[:MOST_EMPLOYERS]


def summary_of_year(ctx: RequestContext, year: int, today: date) -> SummaryOut:
    first, last = _year(year)
    monthly = _monthly(ctx, first, last)
    now = ctx.db.scalars(select(Offer).where(Offer.state == OPEN)).all()
    expired = [offer for offer in now if offer.state_on(today) == EXPIRED]
    return SummaryOut(
        year=year,
        open_offers=len(now) - len(expired),
        openings=sum(offer.openings for offer in now if offer not in expired),
        expired=len(expired),
        offers=sum(row.offers for row in monthly),
        applications=sum(row.applications for row in monthly),
        applicants=count(
            ctx, Application.applicant_id.distinct(), Application.applied_on.between(first, last)
        ),
        hired=sum(row.hired for row in monthly),
        monthly=monthly,
        employers=_employers(ctx, first, last),
    )


@router.get("/summary")
def get_year_summary(ctx: Viewer, today: Today, year: Year | None = None) -> SummaryOut:
    return summary_of_year(ctx, year or today.year, today)


INDICATORS = (
    # How it stood on a past day depends on what was closed since.
    IndicatorDefinition("jobs.open_offers", name="Ofertas de empleo abiertas", aggregate=True),
    IndicatorDefinition(
        "jobs.applications_year",
        # Many may be good news for the service and bad for the town.
        higher_is_better=None,
        reconstructible=True,
        name="Postulaciones del año",
        aggregate=True,
    ),
    IndicatorDefinition(
        "jobs.hired_year",
        reconstructible=True,
        name="Personas contratadas en el año",
        aggregate=True,
    ),
)


def get_summary(ctx: RequestContext, today: date) -> list[SummaryIndicator]:
    """Indicators of the year up to a day."""
    if ctx.db.scalar(select(Offer.id).limit(1)) is None:
        return []
    first = date(today.year, 1, 1)
    return [
        SummaryIndicator("jobs.open_offers", count(ctx, Offer.id, still_open(today))),
        SummaryIndicator(
            "jobs.applications_year",
            count(ctx, Application.id, Application.applied_on.between(first, today)),
        ),
        SummaryIndicator(
            "jobs.hired_year",
            count(ctx, Application.id, HIRED_ONE, Application.state_on.between(first, today)),
        ),
    ]
