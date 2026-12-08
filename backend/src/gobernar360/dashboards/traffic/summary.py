"""Road incidents and fines of a year, and the indicators for the overview."""

from calendar import isleap
from collections.abc import Iterable
from datetime import date

from fastapi import APIRouter
from sqlalchemy import ColumnElement, extract, func, select, tuple_
from sqlalchemy.sql.elements import ColumnClause

from gobernar360.dashboards.registry import IndicatorDefinition, SummaryIndicator
from gobernar360.dashboards.traffic.access import Viewer
from gobernar360.dashboards.traffic.geography import between, in_year
from gobernar360.dashboards.traffic.models import KINDS, VEHICLES, FineCount, Incident, Infraction
from gobernar360.dashboards.traffic.schemas import (
    BandRow,
    InfractionRow,
    KindRow,
    MonthRow,
    SummaryOut,
    Toll,
    VehicleRow,
)
from gobernar360.platform.access import RequestContext
from gobernar360.platform.api_types import Year
from gobernar360.platform.clock import Today

router = APIRouter()

# From which hour each one is.
BANDS = (("dawn", "00:00"), ("morning", "06:00"), ("afternoon", "12:00"), ("night", "19:00"))
MONTHS = range(1, 13)


def toll(ctx: RequestContext, *conditions: ColumnElement[bool]) -> Toll:
    """How many incidents there were, and how many people were hurt and killed in them."""
    incidents, injured, killed = ctx.db.execute(
        select(
            func.count(Incident.id),
            func.coalesce(func.sum(Incident.injured), 0),
            func.coalesce(func.sum(Incident.killed), 0),
        ).where(*conditions)
    ).one()
    return Toll(incidents=incidents, injured=injured, killed=killed)


def by_kind(ctx: RequestContext, *conditions: ColumnElement[bool]) -> list[KindRow]:
    """The same for every kind, in their order."""
    rows = [(kind, toll(ctx, Incident.kind == kind, *conditions)) for kind in KINDS]
    return [KindRow(kind=kind, **found.model_dump()) for kind, found in rows]


def a_year_before(day: date) -> date:
    leap_day = (day.month, day.day) == (2, 29) and not isleap(day.year - 1)
    return day.replace(year=day.year - 1, day=28 if leap_day else day.day)


def _count_by(
    ctx: RequestContext, column: ColumnElement | ColumnClause, *conditions: ColumnElement[bool]
) -> dict[object, int]:
    query = select(column, func.count(Incident.id)).where(*conditions).group_by(column)
    return {key: count for key, count in ctx.db.execute(query)}


def _per_month(ctx: RequestContext, year: int) -> dict[object, int]:
    return _count_by(ctx, extract("month", Incident.date), in_year(year))


def _by_vehicle(ctx: RequestContext, year: int) -> list[VehicleRow]:
    """An incident counts once in each kind of vehicle it had."""
    rows = []
    for kind in VEHICLES:
        found = toll(ctx, in_year(year), Incident.vehicles.contains([kind]))
        if found.incidents:
            rows.append(VehicleRow(vehicle=kind, incidents=found.incidents))
    return sorted(rows, key=lambda row: -row.incidents)


def _band(time: str | None) -> str:
    if time is None:
        return "unknown"
    return next(band for band, start in reversed(BANDS) if time >= start)


def _by_band(times: Iterable[str | None]) -> list[BandRow]:
    found = [_band(time) for time in times]
    rows = [BandRow(band=band, incidents=found.count(band)) for band, _ in BANDS]
    unknown = found.count("unknown")
    return [*rows, BandRow(band="unknown", incidents=unknown)] if unknown else rows


def fines_of_year(ctx: RequestContext, year: int) -> list[InfractionRow]:
    """By kind, those with most first; only the kinds with something loaded."""
    total = func.sum(FineCount.count)
    query = (
        select(Infraction.name, total)
        .join(FineCount, FineCount.infraction_id == Infraction.id)
        .where(FineCount.year == year)
        .group_by(Infraction.id)
        .order_by(total.desc(), func.unaccent(Infraction.name), Infraction.id)
    )
    return [InfractionRow(infraction=name, fines=count) for name, count in ctx.db.execute(query)]


def summary_of_year(ctx: RequestContext, year: int, today: date) -> SummaryOut:
    """This year is compared with the same days of the last one; a past year, whole."""
    last = min(date(year, 12, 31), today) if year <= today.year else date(year, 12, 31)
    months, months_before = _per_month(ctx, year), _per_month(ctx, year - 1)
    loaded = (
        select(FineCount.month, func.sum(FineCount.count))
        .where(FineCount.year == year)
        .group_by(FineCount.month)
    )
    fines = {month: count for month, count in ctx.db.execute(loaded)}
    infractions = fines_of_year(ctx, year)
    return SummaryOut(
        year=year,
        compared_to=last,
        totals=toll(ctx, in_year(year)),
        before=toll(ctx, between(date(year - 1, 1, 1), a_year_before(last))),
        by_kind=by_kind(ctx, in_year(year)),
        by_vehicle=_by_vehicle(ctx, year),
        by_band=_by_band(ctx.db.scalars(select(Incident.time).where(in_year(year)))),
        monthly=[
            MonthRow(
                month=month,
                incidents=months.get(month, 0),
                incidents_before=months_before.get(month, 0),
                fines=fines.get(month),
            )
            for month in MONTHS
        ],
        fines=sum(row.fines for row in infractions),
        by_infraction=infractions,
    )


@router.get("/summary")
def get_year_summary(ctx: Viewer, today: Today, year: Year | None = None) -> SummaryOut:
    return summary_of_year(ctx, year or today.year, today)


# Incidents and counts say which day or month they are of.
INDICATORS = (
    IndicatorDefinition(
        "traffic.incidents_year",
        higher_is_better=False,
        reconstructible=True,
        name="Siniestros viales del año",
        aggregate=True,
    ),
    IndicatorDefinition(
        "traffic.injured_year",
        higher_is_better=False,
        reconstructible=True,
        name="Personas heridas en siniestros del año",
        aggregate=True,
    ),
    IndicatorDefinition(
        "traffic.killed_year",
        higher_is_better=False,
        reconstructible=True,
        name="Personas fallecidas en siniestros del año",
        aggregate=True,
    ),
    # More of them is neither good nor bad: it may be more control or more infractions.
    IndicatorDefinition(
        "traffic.fines_month",
        higher_is_better=None,
        reconstructible=True,
        name="Multas del último mes cargado",
        aggregate=True,
    ),
)


def _fines_of_last_month(ctx: RequestContext, today: date) -> int | None:
    """Of the last month somebody loaded: the current one is known when it ends."""
    month = (
        select(FineCount.year, FineCount.month, func.sum(FineCount.count))
        .where(tuple_(FineCount.year, FineCount.month) <= (today.year, today.month))
        .group_by(FineCount.year, FineCount.month)
        .order_by(FineCount.year.desc(), FineCount.month.desc())
        .limit(1)
    )
    found = ctx.db.execute(month).first()
    return None if found is None else found[2]


def get_summary(ctx: RequestContext, today: date) -> list[SummaryIndicator]:
    """Indicators of the year up to a day."""
    fines = _fines_of_last_month(ctx, today)
    recorded = ctx.db.scalar(select(Incident.id).where(Incident.date <= today).limit(1))
    if fines is None and recorded is None:
        return []
    year = toll(ctx, between(date(today.year, 1, 1), today))
    return [
        SummaryIndicator("traffic.incidents_year", year.incidents),
        SummaryIndicator("traffic.injured_year", year.injured),
        SummaryIndicator("traffic.killed_year", year.killed),
        SummaryIndicator("traffic.fines_month", fines),
    ]
