"""Road incidents. Reading needs viewer access; loading them needs editor access.

Where one was and what was written about it are for editors and above: every response goes
through `present`.
"""

import uuid
from collections.abc import Iterable
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from gobernar360.core.errors import forbidden, validation_error
from gobernar360.dashboards.traffic.access import Editor, Viewer, sees_detail
from gobernar360.dashboards.traffic.geography import IncidentFilters, incident_conditions
from gobernar360.dashboards.traffic.models import Incident
from gobernar360.dashboards.traffic.schemas import (
    IncidentIn,
    IncidentOut,
    IncidentPatch,
    Severity,
    ZoneRef,
)
from gobernar360.platform.access import RequestContext
from gobernar360.platform.clock import Today
from gobernar360.platform.listing import Page, PagingParams, page_of
from gobernar360.platform.tenant_crud import (
    create_entity,
    delete_entity,
    get_or_404,
    update_entity,
)

router = APIRouter()


def severity_of(incident: Incident) -> Severity:
    if incident.killed:
        return "fatal"
    return "injured" if incident.injured else "damage"


def _for_audit(changes: dict[str, Any]) -> dict[str, Any]:
    """What the audit trail keeps: that the circumstances were written, not what they say.

    The trail outlives the record, and reserved text must not survive there.
    """
    if "circumstances" in changes:
        changes = changes | {"circumstances": "[reserved]"}
    return jsonable_encoder(changes)


def present(ctx: RequestContext, incidents: Iterable[Incident]) -> list[IncidentOut]:
    """Incidents as this reader may see them."""
    detail = sees_detail(ctx)
    return [
        IncidentOut(
            id=incident.id,
            date=incident.date,
            time=incident.time,
            kind=incident.kind,
            severity=severity_of(incident),
            injured=incident.injured,
            killed=incident.killed,
            vehicles=incident.vehicles,
            address=incident.address if detail else None,
            zones=[ZoneRef.model_validate(zone) for zone in incident.zones] if detail else None,
            circumstances=incident.circumstances if detail else None,
        )
        for incident in incidents
    ]


def _happened(day: date | None, today: date) -> None:
    if day is not None and day > today:
        raise validation_error("date is in the future.")


@router.get("/incidents")
def list_incidents(
    ctx: Viewer, paging: PagingParams, filters: Annotated[IncidentFilters, Query()]
) -> Page[IncidentOut]:
    if filters.q and filters.q.strip() and not sees_detail(ctx):
        # What a search finds would tell where it was.
        raise forbidden("You do not have access to the place of an incident.")
    query = (
        select(Incident)
        .options(selectinload(Incident.zones))
        .where(*incident_conditions(filters))
        .order_by(Incident.date.desc(), Incident.time.desc().nulls_last(), Incident.id)
    )
    page = page_of(ctx, query, paging)
    return {"items": present(ctx, page["items"]), "total": page["total"]}


@router.get("/incidents/{incident_id}")
def get_incident(incident_id: uuid.UUID, ctx: Viewer) -> IncidentOut:
    return present(ctx, [get_or_404(ctx, Incident, incident_id)])[0]


@router.post("/incidents", status_code=201)
def create_incident(payload: IncidentIn, ctx: Editor, today: Today) -> IncidentOut:
    _happened(payload.date, today)
    changes = payload.model_dump()
    incident = create_entity(ctx, Incident(**changes), _for_audit(changes))
    return present(ctx, [incident])[0]


@router.patch("/incidents/{incident_id}")
def update_incident(
    incident_id: uuid.UUID, payload: IncidentPatch, ctx: Editor, today: Today
) -> IncidentOut:
    incident = get_or_404(ctx, Incident, incident_id)
    _happened(payload.date, today)
    changes = payload.model_dump(exclude_unset=True)
    update_entity(ctx, incident, changes, trace=_for_audit(changes))
    return present(ctx, [incident])[0]


@router.delete("/incidents/{incident_id}", status_code=204)
def delete_incident(incident_id: uuid.UUID, ctx: Editor) -> None:
    delete_entity(ctx, get_or_404(ctx, Incident, incident_id))
