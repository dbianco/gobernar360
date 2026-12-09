"""Field work: the visits somebody is given. Who gives one, to whom and who sees it is decided
here, on top of `platform.subjects`, which says who may know a record."""

import datetime as dt
import uuid
from collections.abc import Sequence
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from gobernar360.core.errors import (
    forbidden,
    inspection_photos_closed,
    invalid_reference,
    not_found,
    visit_closed,
)
from gobernar360.platform import directory, subjects
from gobernar360.platform.access import RequestContext
from gobernar360.platform.field_models import (
    MAX_PHOTOS,
    FieldInspection,
    FieldPhoto,
    FieldVisit,
)
from gobernar360.platform.field_schemas import (
    InspectionIn,
    InspectionOut,
    OrderIn,
    VisitIn,
    VisitOut,
)
from gobernar360.platform.geo.geojson import location_geometry
from gobernar360.platform.models import Membership, User
from gobernar360.platform.subjects import MONTH, Subject
from gobernar360.platform.tenant_crud import create_entity, update_entity


def _user(ctx: RequestContext) -> User:
    assert ctx.user is not None
    return ctx.user


def give(ctx: RequestContext, payload: VisitIn, today: date) -> FieldVisit:
    """A visit to a record the caller may edit, for a member who may know what it is."""
    if payload.subject.kind == MONTH:
        raise invalid_reference("subject does not reference an existing record.")
    subject = subjects.resolve(ctx, payload.subject, today)
    if not subjects.can_edit(ctx, subject):
        raise forbidden()
    assignee = directory.resolve_member(ctx, payload.assignee_id, "assignee_id")
    membership = ctx.db.scalar(
        select(Membership).where(
            Membership.user_id == assignee.id, Membership.municipality_id == ctx.municipality_id
        )
    )
    if not subjects.knows(ctx, subject, membership):
        raise invalid_reference("assignee_id does not reference a member who may know the record.")
    last = ctx.db.scalar(
        select(func.max(FieldVisit.position)).where(FieldVisit.assignee_id == assignee.id)
    )
    visit = FieldVisit(
        assignee_id=assignee.id,
        position=0 if last is None else last + 1,
        note=payload.note,
        state="open",
    )
    visit.subject = subject
    return create_entity(ctx, visit, payload.model_dump(mode="json"))


def own(ctx: RequestContext) -> Sequence[FieldVisit]:
    """The caller's visits, open ones first in the order they chose; dropped ones are gone."""
    return ctx.db.scalars(
        select(FieldVisit)
        .where(FieldVisit.assignee_id == _user(ctx).id, FieldVisit.state != "dropped")
        .order_by(
            (FieldVisit.state != "open"), FieldVisit.position, FieldVisit.created_at, FieldVisit.id
        )
    ).all()


def present(ctx: RequestContext, visits: Sequence[FieldVisit]) -> list[VisitOut]:
    """The visits as the caller may see them: a record they may no longer know is not named."""
    wanted = [visit.subject for visit in visits if visit.subject is not None]
    shown = subjects.present(ctx, wanted)
    places = subjects.place_of(ctx, wanted)
    givers = {
        user.id: user.full_name
        for user in ctx.db.scalars(
            select(User).where(User.id.in_({v.created_by for v in visits if v.created_by}))
        )
    }
    return [
        VisitOut(
            id=visit.id,
            subject=shown[visit.subject],
            note=visit.note,
            state=visit.state,
            position=visit.position,
            assignee_id=visit.assignee_id,
            given_by=givers.get(visit.created_by, ""),
            place=places.get(visit.subject),
            done_on=visit.done_on,
        )
        for visit in visits
    ]


def reorder(ctx: RequestContext, payload: OrderIn) -> None:
    """Put these open visits first, in this order; the rest keep theirs after them."""
    open_visits = [visit for visit in own(ctx) if visit.state == "open"]
    by_id = {visit.id: visit for visit in open_visits}
    if len(set(payload.ids)) != len(payload.ids) or not set(payload.ids) <= set(by_id):
        raise invalid_reference("ids does not reference open visits of the caller.")
    named = set(payload.ids)
    ordered = [by_id[visit_id] for visit_id in payload.ids]
    ordered += [visit for visit in open_visits if visit.id not in named]
    # The order of one's own list is not worth an entry of the audit log each time.
    for position, visit in enumerate(ordered):
        visit.position = position
    ctx.db.flush()


def drop(ctx: RequestContext, visit_id: uuid.UUID) -> None:
    """Whoever gave it, or has it, takes it off the list. Dropping it again changes nothing."""
    visit = ctx.db.get(FieldVisit, visit_id)
    user = _user(ctx)
    if visit is None or user.id not in (visit.assignee_id, visit.created_by):
        raise not_found()
    if visit.state == "done":
        raise visit_closed()
    if visit.state == "open":
        update_entity(ctx, visit, {"state": "dropped"})


# How far the phone's clock may be from the server's before the time is not to be trusted:
# a record is sent some minutes after it is made, never before.
CLOCK_BEHIND = dt.timedelta(minutes=10)
CLOCK_AHEAD = dt.timedelta(minutes=5)


def clock_off(recorded_at: dt.datetime, received_at: dt.datetime) -> bool:
    return recorded_at < received_at - CLOCK_BEHIND or recorded_at > received_at + CLOCK_AHEAD


def _own_visit(ctx: RequestContext, visit_id: uuid.UUID, subject: Subject) -> FieldVisit:
    visit = ctx.db.get(FieldVisit, visit_id)
    if (
        visit is None
        or visit.assignee_id != _user(ctx).id
        or visit.state != "open"
        or visit.subject != subject
    ):
        raise invalid_reference("visit_id does not reference an open visit of the caller.")
    return visit


def _corrected(ctx: RequestContext, corrects_id: uuid.UUID, subject: Subject) -> None:
    earlier = ctx.db.get(FieldInspection, corrects_id)
    if earlier is None or earlier.subject != subject:
        raise invalid_reference("corrects_id does not reference an inspection of the record.")


def _existing(ctx: RequestContext, model, row_id: uuid.UUID, mine) -> object | None:
    """The row with this id if it is the caller's; the same answer for an id that is not."""
    row = ctx.db.get(model, row_id)
    if row is None:
        return None
    if not mine(row):
        raise not_found()
    return row


def record(
    ctx: RequestContext,
    inspection_id: uuid.UUID,
    payload: InspectionIn,
    now: dt.datetime,
    today: date,
) -> tuple[FieldInspection, bool]:
    """Store what somebody saw; sending it again answers what was stored and changes nothing."""
    user = _user(ctx)

    def mine(row: FieldInspection) -> bool:
        return row.inspector_id == user.id

    found = _existing(ctx, FieldInspection, inspection_id, mine)
    if found is not None:
        return found, False
    if payload.subject.kind == MONTH:
        raise invalid_reference("subject does not reference an existing record.")
    subject = subjects.resolve(ctx, payload.subject, today)
    visit = None if payload.visit_id is None else _own_visit(ctx, payload.visit_id, subject)
    if payload.corrects_id is not None:
        _corrected(ctx, payload.corrects_id, subject)
    place = None if payload.location is None else location_geometry(payload.location, ("Point",))
    inspection = FieldInspection(
        id=inspection_id,
        visit_id=payload.visit_id,
        inspector_id=user.id,
        note=payload.note,
        recorded_at=payload.recorded_at,
        received_at=now,
        location=place,
        accuracy_m=payload.accuracy_m,
        corrects_id=payload.corrects_id,
    )
    inspection.subject = subject
    try:
        # A savepoint: the id may be taken by another municipality, whose rows are not seen
        # from here, or by this same request sent a second time at once.
        with ctx.db.begin_nested():
            create_entity(ctx, inspection, payload.model_dump(mode="json"))
    except IntegrityError as error:
        ctx.db.expire_all()
        winner = ctx.db.get(FieldInspection, inspection_id)
        if winner is None or not mine(winner):
            raise not_found() from error
        return winner, False
    if visit is not None:
        update_entity(ctx, visit, {"state": "done", "done_on": today})
    return inspection, True


def _may_know(ctx: RequestContext, inspection: FieldInspection) -> bool:
    return inspection.subject is not None and subjects.knows(ctx, inspection.subject)


def inspections_out(ctx: RequestContext, rows: Sequence[FieldInspection]) -> list[InspectionOut]:
    """Inspections as the caller may see them, with their photos in the order they were added."""
    shown = subjects.present(ctx, [row.subject for row in rows])
    names = {
        user.id: user.full_name
        for user in ctx.db.scalars(select(User).where(User.id.in_({r.inspector_id for r in rows})))
    }
    photo_ids: dict[uuid.UUID, list[uuid.UUID]] = {}
    for inspection_id, photo_id in ctx.db.execute(
        select(FieldPhoto.inspection_id, FieldPhoto.id)
        .where(FieldPhoto.inspection_id.in_([row.id for row in rows]))
        .order_by(FieldPhoto.position)
    ):
        photo_ids.setdefault(inspection_id, []).append(photo_id)
    return [
        InspectionOut(
            id=row.id,
            subject=shown[row.subject],
            visit_id=row.visit_id,
            inspector=names.get(row.inspector_id, ""),
            note=row.note,
            recorded_at=row.recorded_at,
            received_at=row.received_at,
            clock_off=clock_off(row.recorded_at, row.received_at),
            location=row.location,
            accuracy_m=row.accuracy_m,
            corrects_id=row.corrects_id,
            photo_ids=photo_ids.get(row.id, []),
        )
        for row in rows
    ]


def history(ctx: RequestContext, subject: Subject) -> list[FieldInspection]:
    """What was seen at a record, newest first; 404 for whoever may not know what it is."""
    if not subjects.knows(ctx, subject):
        raise not_found()
    return list(
        ctx.db.scalars(
            select(FieldInspection)
            .where(
                FieldInspection.subject_dashboard == subject.dashboard_key,
                FieldInspection.subject_kind == subject.kind,
                FieldInspection.subject_ref == subject.ref,
            )
            .order_by(FieldInspection.received_at.desc(), FieldInspection.id)
        )
    )


def add_photo(
    ctx: RequestContext, inspection_id: uuid.UUID, photo_id: uuid.UUID, clean: bytes
) -> bool:
    """Keep a photo already made again by `platform.photos`; True when it is a new one."""
    user = _user(ctx)
    inspection = ctx.db.get(FieldInspection, inspection_id, with_for_update=True)
    if inspection is None or inspection.inspector_id != user.id:
        raise not_found()
    already = ctx.db.get(FieldPhoto, photo_id)
    if already is not None:
        if already.inspection_id != inspection_id:
            raise not_found()
        return False
    kept, last = ctx.db.execute(
        select(func.count(), func.max(FieldPhoto.position)).where(
            FieldPhoto.inspection_id == inspection_id
        )
    ).one()
    if kept >= MAX_PHOTOS:
        raise inspection_photos_closed()
    photo = FieldPhoto(
        id=photo_id,
        inspection_id=inspection_id,
        position=0 if last is None else last + 1,
        body=clean,
    )
    try:
        with ctx.db.begin_nested():
            create_entity(ctx, photo, {"inspection_id": str(inspection_id)})
    except IntegrityError as error:
        # The id belongs to a municipality that is not this one.
        raise not_found() from error
    return True


def photo_of(ctx: RequestContext, inspection_id: uuid.UUID, photo_id: uuid.UUID) -> FieldPhoto:
    """A photo, for whoever may know the record it is of."""
    inspection = ctx.db.get(FieldInspection, inspection_id)
    photo = ctx.db.get(FieldPhoto, photo_id)
    if (
        inspection is None
        or photo is None
        or photo.inspection_id != inspection_id
        or not _may_know(ctx, inspection)
    ):
        raise not_found()
    return photo


def drop_visits_of(ctx: RequestContext, user_id: uuid.UUID) -> None:
    """Whoever leaves the municipality has no list: what they were to visit is dropped.
    What they saw stays, as it does for every other record they wrote."""
    for visit in ctx.db.scalars(
        select(FieldVisit).where(FieldVisit.assignee_id == user_id, FieldVisit.state == "open")
    ):
        update_entity(ctx, visit, {"state": "dropped"})
