"""Field work: the visits somebody has to make and what they saw. Routes need only a
member: what a record lets them do is decided by `platform.subjects`."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from gobernar360.platform import field, photos
from gobernar360.platform.access import Context
from gobernar360.platform.clock import Now, Today
from gobernar360.platform.field_schemas import (
    InspectionIn,
    InspectionOut,
    OrderIn,
    VisitIn,
    VisitOut,
)
from gobernar360.platform.subjects import Subject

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


@router.put("/inspections/{inspection_id}", status_code=201)
def put_inspection(
    inspection_id: uuid.UUID,
    payload: InspectionIn,
    ctx: Context,
    now: Now,
    today: Today,
    response: Response,
) -> InspectionOut:
    """Made by the phone, which chooses the id: sending it again answers what was stored."""
    inspection, created = field.record(ctx, inspection_id, payload, now, today)
    if not created:
        response.status_code = 200
    return field.inspections_out(ctx, [inspection])[0]


@router.get("/inspections")
def list_inspections(ctx: Context, dashboard_key: str, kind: str, ref: str) -> list[InspectionOut]:
    """What was seen at a record, newest first."""
    rows = field.history(ctx, Subject(dashboard_key, kind, ref))
    return field.inspections_out(ctx, rows)


async def _read_photo(request: Request) -> bytes:
    """Read before the visit begins: a phone with a bad signal takes its time, and would have
    a connection to the database waiting all along."""
    return await photos.read(request.stream())


@router.put(
    "/inspections/{inspection_id}/photos/{photo_id}",
    status_code=201,
    openapi_extra={"requestBody": {"required": True, "content": {"image/*": {}}}},
)
def put_photo(
    inspection_id: uuid.UUID,
    photo_id: uuid.UUID,
    body: Annotated[bytes, Depends(_read_photo)],
    ctx: Context,
    response: Response,
) -> None:
    # Before its turn, because it takes a while.
    clean = photos.clean(body)
    if not field.add_photo(ctx, inspection_id, photo_id, clean):
        response.status_code = 200


@router.get("/inspections/{inspection_id}/photos/{photo_id}", response_class=Response)
def get_photo(inspection_id: uuid.UUID, photo_id: uuid.UUID, ctx: Context) -> Response:
    return Response(field.photo_of(ctx, inspection_id, photo_id).body, media_type=photos.MEDIA_TYPE)
