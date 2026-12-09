"""Field work: the visits somebody has to make and what they saw. Routes need only a
member: what a record lets them do is decided by `platform.subjects`."""

import uuid

from fastapi import APIRouter, Response

from gobernar360.platform import field
from gobernar360.platform.access import Context
from gobernar360.platform.clock import Today
from gobernar360.platform.field_schemas import OrderIn, VisitIn, VisitOut

router = APIRouter(prefix="/field", tags=["field"])


@router.get("/visits")
def list_visits(ctx: Context) -> list[VisitOut]:
    """The caller's own: nobody reads another member's list."""
    return field.present(ctx, field.own(ctx))


@router.post("/visits", status_code=201)
def give_visit(payload: VisitIn, ctx: Context, today: Today) -> VisitOut:
    visit = field.give(ctx, payload, today)
    return field.present(ctx, [visit])[0]


@router.put("/visits/order", status_code=204)
def order_visits(payload: OrderIn, ctx: Context) -> Response:
    field.reorder(ctx, payload)
    return Response(status_code=204)


@router.delete("/visits/{visit_id}", status_code=204)
def drop_visit(visit_id: uuid.UUID, ctx: Context) -> Response:
    field.drop(ctx, visit_id)
    return Response(status_code=204)
