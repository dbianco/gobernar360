"""Field work: the visits somebody is given. Who gives one, to whom and who sees it is decided
here, on top of `platform.subjects`, which says who may know a record."""

import uuid
from collections.abc import Sequence
from datetime import date

from sqlalchemy import func, select

from gobernar360.core.errors import forbidden, invalid_reference, not_found, visit_closed
from gobernar360.platform import directory, subjects
from gobernar360.platform.access import RequestContext
from gobernar360.platform.field_models import FieldVisit
from gobernar360.platform.field_schemas import OrderIn, VisitIn, VisitOut
from gobernar360.platform.models import Membership, User
from gobernar360.platform.subjects import MONTH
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
