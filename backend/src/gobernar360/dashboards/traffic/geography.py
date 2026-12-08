"""Road incidents on the map, and the filters their list and their map share.

Where one was is shown to editors and above; the rest get how many there were in each zone.
"""

from datetime import date

from pydantic import BaseModel
from sqlalchemy import ColumnElement, func

from gobernar360.dashboards.traffic.access import INCIDENT_DETAIL
from gobernar360.dashboards.traffic.models import Incident
from gobernar360.dashboards.traffic.schemas import Kind, Severity
from gobernar360.platform.access import RequestContext
from gobernar360.platform.api_types import Year
from gobernar360.platform.geo.contract import LocatedRecord, ZoneMetric
from gobernar360.platform.listing import SearchText, contains

SEVERITIES: dict[str, ColumnElement[bool]] = {
    "fatal": Incident.killed > 0,
    "injured": (Incident.killed == 0) & (Incident.injured > 0),
    "damage": (Incident.killed == 0) & (Incident.injured == 0),
}


class IncidentFilters(BaseModel):
    """`q` matches the address, and never the reserved text."""

    q: SearchText = None
    year: Year | None = None
    kind: Kind | None = None
    severity: Severity | None = None


def between(first: date, last: date) -> ColumnElement[bool]:
    return Incident.date.between(first, last)


def in_year(year: int) -> ColumnElement[bool]:
    return between(date(year, 1, 1), date(year, 12, 31))


def incident_conditions(filters: IncidentFilters) -> list[ColumnElement[bool]]:
    conditions = [contains(Incident.address, word) for word in (filters.q or "").split()]
    if filters.year is not None:
        conditions.append(in_year(filters.year))
    if filters.kind is not None:
        conditions.append(Incident.kind == filters.kind)
    if filters.severity is not None:
        conditions.append(SEVERITIES[filters.severity])
    return conditions


def _conditions(
    ctx: RequestContext, today: date, filters: IncidentFilters
) -> list[ColumnElement[bool]]:
    return incident_conditions(filters)


def _of_year(today: date, filters: IncidentFilters) -> ColumnElement[bool]:
    return in_year(filters.year or today.year)


incidents = LocatedRecord(
    key="incidents",
    model=Incident,
    title=func.concat_ws(
        " · ", func.to_char(Incident.date, "DD/MM/YYYY"), func.nullif(Incident.address, "")
    ),
    filters=IncidentFilters,
    conditions=_conditions,
    # Of the year asked for, or of this one: members who get only counts cannot filter them.
    metrics=(
        ZoneMetric(
            "incidents",
            lambda today, filters: func.count(Incident.id).filter(_of_year(today, filters)),
        ),
        ZoneMetric(
            "hurt",
            lambda today, filters: func.coalesce(
                func.sum(Incident.injured + Incident.killed).filter(_of_year(today, filters)), 0
            ),
        ),
    ),
    individual_level=INCIDENT_DETAIL,
)
