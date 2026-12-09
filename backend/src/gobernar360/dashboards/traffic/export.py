"""CSV downloads of the incidents and the fines of a year."""

from fastapi import APIRouter, Response
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from gobernar360.dashboards.traffic.access import Viewer, sees_detail
from gobernar360.dashboards.traffic.geography import in_year
from gobernar360.dashboards.traffic.incidents_router import severity_of
from gobernar360.dashboards.traffic.models import FineCount, Incident, Infraction
from gobernar360.platform.api_types import Year
from gobernar360.platform.clock import Today
from gobernar360.platform.csv_export import csv_response, safe_text
from gobernar360.platform.geo.export import LOCATION_COLUMNS, Places, location_cells, places_of

router = APIRouter()

INCIDENT_COLUMNS = ("date", "time", "kind", "severity", "injured", "killed", "vehicles")
DETAIL_COLUMNS = ("address", *LOCATION_COLUMNS, "circumstances")
FINE_COLUMNS = ("year", "month", "infraction", "fines")


@router.get("/export/incidents.csv")
def export_incidents(ctx: Viewer, today: Today, year: Year | None = None) -> Response:
    """Where each one was and its circumstances are columns only for those who may know."""
    year = year or today.year
    detail = sees_detail(ctx)
    query = select(Incident).where(in_year(year)).order_by(Incident.date, Incident.id)
    if detail:
        query = query.options(selectinload(Incident.zones))
    incidents = ctx.db.scalars(query).all()
    places: Places = places_of(ctx.db, Incident, [row.id for row in incidents]) if detail else {}

    def row(incident: Incident) -> tuple[object, ...]:
        cells: tuple[object, ...] = (
            incident.date,
            incident.time or "",
            incident.kind,
            severity_of(incident),
            incident.injured,
            incident.killed,
            ";".join(incident.vehicles),
        )
        if not detail:
            return cells
        return (
            *cells,
            safe_text(incident.address),
            *location_cells(incident, places),
            safe_text(incident.circumstances),
        )

    columns = (*INCIDENT_COLUMNS, *DETAIL_COLUMNS) if detail else INCIDENT_COLUMNS
    return csv_response(f"traffic-incidents-{year}.csv", columns, map(row, incidents))


@router.get("/export/fines.csv")
def export_fines(ctx: Viewer, today: Today, year: Year | None = None) -> Response:
    year = year or today.year
    query = (
        select(FineCount.year, FineCount.month, Infraction.name, FineCount.count)
        .join(Infraction, FineCount.infraction_id == Infraction.id)
        .where(FineCount.year == year)
        .order_by(FineCount.month, func.unaccent(Infraction.name), Infraction.id)
    )
    rows = ((of, month, safe_text(name), count) for of, month, name, count in ctx.db.execute(query))
    return csv_response(f"traffic-fines-{year}.csv", FINE_COLUMNS, rows)
