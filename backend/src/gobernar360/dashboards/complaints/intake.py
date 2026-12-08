"""What residents do from the public page, without an account: complain and follow it.

One who signed in with CiDi and whose identity it verified can complain with the name CiDi gives
(`resident_router`). It is never needed.

Anybody in the world can call these routes (`platform.public_door`). They never show a complaint
found by its number or its id, only the one whose code the resident has, and of that one nothing
the employees wrote for each other, nor who it belongs to, nor its photos.
"""

import secrets
import unicodedata
import uuid
from datetime import datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator
from sqlalchemy import func, select

from gobernar360.core.config import get_settings
from gobernar360.core.errors import (
    not_found,
    photos_closed,
    resident_without_name,
    submission_refused,
    too_many_complaints,
    validation_error,
)
from gobernar360.core.security import hash_token
from gobernar360.dashboards.complaints.access import KEY
from gobernar360.dashboards.complaints.cases import add_event, lock_complaint, next_number
from gobernar360.dashboards.complaints.lifecycle import CREATED, RECEIVED, TRANSITION
from gobernar360.dashboards.complaints.models import (
    WEB,
    Complaint,
    ComplaintEvent,
    ComplaintPhoto,
    ComplaintType,
    Intake,
    Zone,
)
from gobernar360.dashboards.complaints.purge import contact_days
from gobernar360.dashboards.complaints.schemas import Address, NamedRef, State
from gobernar360.dashboards.complaints.summary import normalise_address
from gobernar360.platform import municipality_settings, photos
from gobernar360.platform.access import RequestContext, enabled_dashboard_keys
from gobernar360.platform.clock import Now
from gobernar360.platform.geo import backgrounds, zones
from gobernar360.platform.geo.background_router import BackgroundOut
from gobernar360.platform.geo.geojson import location_geometry
from gobernar360.platform.geo.models import ZoneVersion
from gobernar360.platform.public_door import Visit, address_of, visitor_of
from gobernar360.platform.public_router import limit_rate
from gobernar360.platform.residents import VerifiedResident
from gobernar360.platform.schemas import Phone
from gobernar360.platform.tenant_crud import create_entity
from gobernar360.platform.visitor_limit import Limit, count

router = APIRouter(dependencies=[Depends(limit_rate)])
resident_router = APIRouter(dependencies=[Depends(limit_rate)])

Visitor = Annotated[Visit, Depends(visitor_of(KEY), scope="function")]

MAX_PHOTOS = 3
# They are sent right after the complaint, with its code. A code shared later adds nothing.
PHOTOS_FOR = timedelta(hours=1)

# Without those that look alike, for a code that is copied by hand or said on the phone.
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 10


def new_code() -> str:
    """Some 800 million million codes: at the pace the routes allow, one is not guessed."""
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def hash_code(code: str) -> str:
    """As it was given, whatever way it was written."""
    return hash_token("".join(char for char in code.upper() if char in ALPHABET))


class FormOut(BaseModel):
    """What the form needs to be shown."""

    slug: str
    name: str
    kind: str
    # Whether a complaint can be sent. What was sent can be followed anyway.
    is_open: bool
    notice: str
    types: list[NamedRef]
    # West, south, east and north of the municipality's zones; null when it has drawn none.
    bounds: tuple[float, float, float, float] | None
    background: BackgroundOut
    max_photos: int
    # How long what they say of themselves is kept once it is over.
    contact_days: int


# Stricter than that of the accounts, which an administrator types: whoever fills in the form must
# not make the municipality write to several addresses, nor put anything else in an email.
ContactEmail = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=320,
        pattern=r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$",
    ),
]


def _without_controls(value: Any) -> Any:
    """Only what is seen and the line breaks: the database does not take some of the rest."""
    if not isinstance(value, str):
        return value
    return "".join(char for char in value if char in "\n\t" or unicodedata.category(char) != "Cc")


class VerifiedSubmissionIn(BaseModel):
    """Without a name: it is the one CiDi gave."""

    model_config = ConfigDict(extra="forbid")

    type_id: uuid.UUID
    address: Address
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    # A GeoJSON point.
    location: dict[str, Any] | None = None
    # Only if they want to be told.
    contact_email: ContactEmail | None = None
    contact_phone: Phone = ""
    # Not for people, who do not see it: what fills in every field fills in this one.
    website: Annotated[str, StringConstraints(max_length=500)] = ""

    _clean = field_validator("address", "description", "contact_phone", mode="before")(
        _without_controls
    )


class SubmissionIn(VerifiedSubmissionIn):
    # Nobody has to say who they are.
    contact_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""

    _clean_name = field_validator("contact_name", mode="before")(_without_controls)


class SubmittedOut(BaseModel):
    number: int
    # Told once: only its hash is kept.
    code: str


class StepOut(BaseModel):
    state: State
    at: datetime
    # What an employee wrote for the resident.
    message: str


class TrackedOut(BaseModel):
    number: int
    type: str
    received_at: datetime
    state: State
    photos: int
    steps: list[StepOut]


class PhotosOut(BaseModel):
    photos: int


def _offered():
    """The types residents choose from."""
    return select(ComplaintType).where(ComplaintType.is_active, ComplaintType.is_public)


def _background(ctx: RequestContext) -> BackgroundOut:
    """The municipality's, unless it needs its key, which is not for the whole world."""
    chosen = municipality_settings.background_in_use(
        municipality_settings.find(ctx.db, ctx.municipality_id)
    )
    if chosen.provider:
        chosen = backgrounds.in_use(backgrounds.DEFAULT)
    return BackgroundOut.model_validate(chosen)


def _bounds(ctx: RequestContext) -> tuple[float, float, float, float] | None:
    box = func.ST_Extent(ZoneVersion.boundary)
    west, south, east, north = ctx.db.execute(
        select(func.ST_XMin(box), func.ST_YMin(box), func.ST_XMax(box), func.ST_YMax(box)).where(
            zones.is_current()
        )
    ).one()
    return None if west is None else (west, south, east, north)


@router.get("")
def get_form(visit: Visitor) -> FormOut:
    ctx = visit.ctx
    intake = ctx.db.scalar(select(Intake))
    types = ctx.db.scalars(
        _offered().order_by(func.unaccent(func.lower(ComplaintType.name)), ComplaintType.id)
    ).all()
    is_open = intake is not None and intake.is_open and bool(types)
    return FormOut(
        slug=visit.slug,
        name=visit.name,
        kind=visit.kind,
        is_open=is_open,
        notice=intake.notice if is_open else "",
        types=types if is_open else [],
        bounds=_bounds(ctx),
        background=_background(ctx),
        max_photos=MAX_PHOTOS,
        contact_days=contact_days(ctx),
    )


def _limits() -> tuple[Limit, ...]:
    settings = get_settings()
    return (
        Limit(settings.complaints_per_address, timedelta(hours=1), by_address=True),
        Limit(settings.complaints_per_municipality, timedelta(days=1), by_address=False),
    )


def _zone_of(ctx: RequestContext, complaint: Complaint) -> Zone | None:
    """The one of the dashboard's list called like a zone of the map the point is in, for the
    municipalities that have the same ones in both."""
    names = {normalise_address(zone.name) for zone in complaint.zones}
    known = ctx.db.scalars(select(Zone).order_by(Zone.name, Zone.id))
    return next((zone for zone in known if normalise_address(zone.name) in names), None)


def _receive(
    visit: Visit, payload: VerifiedSubmissionIn, name: str, name_verified: bool, now: datetime
) -> SubmittedOut:
    """A complaint received now, as any other: routed to the type's area, with its target."""
    ctx = visit.ctx
    if payload.website:
        raise submission_refused()
    intake = ctx.db.scalar(select(Intake))
    if intake is None or not intake.is_open:
        raise not_found()
    complaint_type = ctx.db.scalar(_offered().where(ComplaintType.id == payload.type_id))
    if complaint_type is None:
        raise validation_error("type_id is not one of the types offered.")
    location = (
        location_geometry(payload.location, Complaint.location_kinds) if payload.location else None
    )
    count(visit, KEY, now, _limits(), too_many_complaints)
    number = next_number(ctx)

    code = new_code()
    fields = {
        "type_id": complaint_type.id,
        "area_id": complaint_type.area_id,
        "address": payload.address,
        "description": payload.description,
        "location": location,
        "state": RECEIVED,
        "target_days": complaint_type.target_days,
        "origin": WEB,
    }
    complaint = Complaint(
        number=number,
        received_at=now,
        tracking_hash=hash_code(code),
        contact_name=name,
        name_verified=name_verified,
        contact_email=payload.contact_email or "",
        contact_phone=payload.contact_phone,
        **fields,
    )
    # The audit trail is kept for good, and is not where a resident's phone should stay.
    create_entity(ctx, complaint, fields | {"number": number})
    complaint.zone = _zone_of(ctx, complaint)
    add_event(
        ctx,
        complaint,
        CREATED,
        now,
        to_state=RECEIVED,
        to_area_id=complaint_type.area_id,
        to_type_id=complaint_type.id,
    )
    return SubmittedOut(number=number, code=code)


@router.post("", status_code=201)
def submit(payload: SubmissionIn, visit: Visitor, now: Now) -> SubmittedOut:
    return _receive(visit, payload, payload.contact_name, False, now)


@resident_router.post("", status_code=201)
def submit_verified(
    payload: VerifiedSubmissionIn, resident: VerifiedResident, request: Request, now: Now
) -> SubmittedOut:
    """With the name CiDi gave of whoever is signed in, and never one that comes in the request."""
    ctx = resident.ctx
    if KEY not in enabled_dashboard_keys(ctx.db, ctx.municipality_id):
        raise not_found()
    if not resident.full_name:
        # CiDi did not say it: they can still complain as anybody does.
        raise resident_without_name()
    visit = Visit(ctx, resident.slug, resident.name, "", address_of(request))
    return _receive(visit, payload, resident.full_name, True, now)


# In a header and not in the address, which is what ends up written in logs and histories.
Code = Annotated[str, Header(alias="X-Tracking-Code", min_length=1, max_length=40)]


def _followed(visit: Visitor, code: Code) -> Complaint:
    complaint = visit.ctx.db.scalar(
        select(Complaint).where(Complaint.tracking_hash == hash_code(code))
    )
    if complaint is None:
        raise not_found()
    return complaint


Followed = Annotated[Complaint, Depends(_followed, scope="function")]


def _count_photos(ctx: RequestContext, complaint: Complaint) -> int:
    return ctx.db.scalar(
        select(func.count(ComplaintPhoto.id)).where(ComplaintPhoto.complaint_id == complaint.id)
    )


@router.get("/tracking")
def follow(visit: Visitor, complaint: Followed) -> TrackedOut:
    """How the complaint with this code is going: its states and what the resident was told."""
    steps = visit.ctx.db.scalars(
        select(ComplaintEvent)
        .where(
            ComplaintEvent.complaint_id == complaint.id,
            ComplaintEvent.kind.in_((CREATED, TRANSITION)),
        )
        .order_by(ComplaintEvent.position)
    )
    return TrackedOut(
        number=complaint.number,
        type=complaint.type.name,
        received_at=complaint.received_at,
        state=complaint.state,
        photos=_count_photos(visit.ctx, complaint),
        steps=[StepOut(state=step.to_state, at=step.at, message=step.message) for step in steps],
    )


async def _read_photo(request: Request) -> bytes:
    """Read before the visit begins, unlike the files of members: a phone with a bad signal takes
    its time, and would have a connection to the database waiting all along."""
    return await photos.read(request.stream())


@router.post(
    "/tracking/photos",
    status_code=201,
    openapi_extra={"requestBody": {"required": True, "content": {"image/*": {}}}},
)
def add_photo(
    body: Annotated[bytes, Depends(_read_photo)],
    visit: Visitor,
    complaint: Followed,
    now: Now,
) -> PhotosOut:
    """A photo of the complaint just sent. One that cannot be read does not lose the complaint,
    which is why they come after it."""
    ctx = visit.ctx
    # Before its turn, because it takes a while.
    clean = photos.clean(body)
    complaint = lock_complaint(ctx, complaint.id)
    kept, last = ctx.db.execute(
        select(func.count(), func.max(ComplaintPhoto.position)).where(
            ComplaintPhoto.complaint_id == complaint.id
        )
    ).one()
    if kept >= MAX_PHOTOS or complaint.received_at <= now - PHOTOS_FOR:
        raise photos_closed()
    position = 0 if last is None else last + 1
    create_entity(ctx, ComplaintPhoto(complaint_id=complaint.id, position=position, body=clean), {})
    return PhotosOut(photos=kept + 1)
