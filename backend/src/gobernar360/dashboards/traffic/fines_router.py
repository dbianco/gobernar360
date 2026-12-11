"""How many fines of each kind were made in a month, and the kinds of infraction.

Loading the counts needs editor access; the kinds, dashboard admin.
"""

import uuid

from fastapi import APIRouter, Response
from sqlalchemy import func, select

from gobernar360.dashboards.traffic.access import Admin, Editor, Viewer
from gobernar360.dashboards.traffic.models import FineCount, Infraction
from gobernar360.dashboards.traffic.schemas import (
    FineCountIn,
    FineCountOut,
    InfractionIn,
    InfractionOut,
    InfractionWithUses,
)
from gobernar360.platform import usage
from gobernar360.platform.api_types import Year
from gobernar360.platform.tenant_crud import (
    create_entity,
    delete_entity,
    get_or_404,
    resolve,
    update_entity,
)

router = APIRouter()


@router.get("/infractions")
def list_infractions(ctx: Viewer) -> list[InfractionWithUses]:
    rows = ctx.db.scalars(
        select(Infraction).order_by(func.unaccent(Infraction.name), Infraction.id)
    ).all()
    return usage.listed(ctx.db, Infraction, rows)


@router.post("/infractions", status_code=201)
def create_infraction(payload: InfractionIn, ctx: Admin) -> InfractionOut:
    return create_entity(ctx, Infraction(**payload.model_dump()), payload.model_dump())


@router.patch("/infractions/{infraction_id}")
def update_infraction(infraction_id: uuid.UUID, payload: InfractionIn, ctx: Admin) -> InfractionOut:
    return update_entity(ctx, get_or_404(ctx, Infraction, infraction_id), payload.model_dump())


@router.delete("/infractions/{infraction_id}", status_code=204)
def delete_infraction(infraction_id: uuid.UUID, ctx: Admin) -> None:
    delete_entity(ctx, get_or_404(ctx, Infraction, infraction_id))


@router.get("/fines")
def list_fines(ctx: Viewer, year: Year) -> list[FineCountOut]:
    return ctx.db.scalars(
        select(FineCount)
        .where(FineCount.year == year)
        .order_by(FineCount.infraction_id, FineCount.month)
    ).all()


@router.put("/fines", response_model=FineCountOut)
def set_fines(payload: FineCountIn, ctx: Editor):
    """Store a month's count of one kind, replacing any previous one; null clears it."""
    infraction = resolve(ctx, Infraction, payload.infraction_id, "infraction_id")
    existing = ctx.db.scalar(
        select(FineCount).where(
            FineCount.infraction_id == infraction.id,
            FineCount.year == payload.year,
            FineCount.month == payload.month,
        )
    )
    if payload.count is None:
        if existing is not None:
            delete_entity(ctx, existing)
        return Response(status_code=204)
    if existing is None:
        return create_entity(ctx, FineCount(**payload.model_dump()), payload.model_dump())
    return update_entity(ctx, existing, {"count": payload.count})
