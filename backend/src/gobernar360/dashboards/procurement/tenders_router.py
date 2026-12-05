"""Contracting processes: their data, their states, and the direct purchases already made.

Reading needs viewer access and writing needs editor access. Every write leaves an entry in the
process's history and, if the process is published, changes what is published.
"""

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter
from sqlalchemy import Select, select

from gobernar360.core.errors import process_state, validation_error
from gobernar360.dashboards.procurement import history
from gobernar360.dashboards.procurement.access import Editor, Viewer, sees_reserved
from gobernar360.dashboards.procurement.history import Change
from gobernar360.dashboards.procurement.models import (
    ACTIVE,
    AWARD,
    BUDGET_LINE,
    COMPLETE,
    CREATED,
    DIRECT,
    LINK_ROLES,
    MOVED,
    PENDING,
    PLANNING,
    PROJECT,
    TENDER,
    UPDATED,
    WITHDRAWN,
    Award,
    Event,
    Link,
    Offer,
    Tender,
)
from gobernar360.dashboards.procurement.processes import (
    awards_of,
    changed,
    detail_out,
    locked,
    next_number,
    rows_out,
)
from gobernar360.dashboards.procurement.rules import (
    FINISHED,
    TENDER_MOVES,
    check_call,
    check_dates,
    check_move,
    check_not_future,
    check_order,
)
from gobernar360.dashboards.procurement.schemas import (
    Category,
    ChangeOut,
    DirectPurchaseIn,
    EventOut,
    Method,
    MoveIn,
    ProcessFields,
    TenderDetail,
    TenderIn,
    TenderPatch,
    TenderRow,
    TenderStatus,
)
from gobernar360.platform import parties, subjects
from gobernar360.platform.access import RequestContext
from gobernar360.platform.clock import Now, Today
from gobernar360.platform.listing import Page, PagingParams, SearchText, every_word, page_of
from gobernar360.platform.subjects import Subject, SubjectIn
from gobernar360.platform.tenant_crud import (
    create_entity,
    delete_entity,
    get_or_404,
    update_entity,
)

router = APIRouter()

# The conditions of a link, by its role: only money can pay for a purchase.
LINK_RULES = {BUDGET_LINE: {"funds": True}, PROJECT: {"project": True}}


def query_tenders(
    q: str | None = None,
    year: int | None = None,
    status: str | None = None,
    method: str | None = None,
    category: str | None = None,
) -> Select[Any]:
    """The processes that match, the latest first."""
    query = (
        select(Tender)
        .where(*every_word(q, Tender.title, Tender.reference, Tender.description))
        .order_by(Tender.year.desc(), Tender.number.desc())
    )
    for column, value in (
        (Tender.year, year),
        (Tender.status, status),
        (Tender.method, method),
        (Tender.category, category),
    ):
        if value is not None:
            query = query.where(column == value)
    return query


@router.get("/tenders")
def list_tenders(
    ctx: Viewer,
    now: Now,
    paging: PagingParams,
    q: SearchText = None,
    year: int | None = None,
    status: TenderStatus | None = None,
    method: Method | None = None,
    category: Category | None = None,
) -> Page[TenderRow]:
    page = page_of(ctx, query_tenders(q, year, status, method, category), paging)
    return Page(items=rows_out(ctx, page["items"], now), total=page["total"])


def _set_link(
    ctx: RequestContext, tender: Tender, role: str, sent: SubjectIn | None, today: date
) -> Change | None:
    """Link the process, or take the link away. The history says that it changed and not to
    what: the name of a record is told by its own dashboard, to whoever may know it."""
    wanted = sent and subjects.resolve(ctx, sent, today, role, **LINK_RULES[role])
    link = next((entry for entry in tender.links if entry.role == role), None)
    if (link and link.subject) == wanted:
        return None
    if link is not None and wanted is None:
        tender.links.remove(link)
    elif link is not None:
        link.subject = wanted
    else:
        link = Link(municipality_id=ctx.municipality_id, role=role)
        link.subject = wanted
        tender.links.append(link)
    return Change(role, None, None)


def _create(
    ctx: RequestContext, tender: Tender, payload: ProcessFields, today: date, since: date
) -> Tender:
    check_dates(tender)
    for role in LINK_ROLES:
        _set_link(ctx, tender, role, getattr(payload, role), today)
    tender.number = next_number(ctx)
    create_entity(ctx, tender, payload.model_dump(mode="json") | {"number": tender.number})
    history.record(ctx, tender.id, TENDER, CREATED, tender.id, status=tender.status, day=since)
    return tender


@router.post("/tenders", status_code=201)
def create_tender(payload: TenderIn, ctx: Editor, today: Today, now: Now) -> TenderDetail:
    """A process that begins, in planning."""
    fields = payload.model_dump(exclude=set(LINK_ROLES))
    tender = _create(ctx, Tender(**fields, status=PLANNING), payload, today, today)
    return changed(ctx, tender, now)


@router.post("/direct-purchases", status_code=201)
def create_direct_purchase(
    payload: DirectPurchaseIn, ctx: Editor, today: Today, now: Now
) -> TenderDetail:
    """A direct purchase already made: the process, complete, and its award."""
    check_not_future("date", payload.date, today)
    supplier = parties.resolve(ctx, payload.supplier, "supplier")
    fields = payload.model_dump(exclude={*LINK_ROLES, "supplier", "date"})
    tender = Tender(**fields, status=COMPLETE, method=DIRECT)
    _create(ctx, tender, payload, today, payload.date)
    award = Award(
        tender_id=tender.id,
        status=ACTIVE,
        date=payload.date,
        value=payload.value,
        took_effect=True,
    )
    award.subject = supplier
    create_entity(
        ctx,
        award,
        payload.model_dump(mode="json", include={"supplier", "date", "value"}),
    )
    history.record(
        ctx,
        tender.id,
        AWARD,
        CREATED,
        award.id,
        party=supplier,
        status=ACTIVE,
        day=payload.date,
        changes=[Change("value", None, history.plain(payload.value))],
    )
    return changed(ctx, tender, now)


@router.get("/tenders/{tender_id}")
def get_tender(tender_id: uuid.UUID, ctx: Viewer, now: Now) -> TenderDetail:
    return detail_out(ctx, get_or_404(ctx, Tender, tender_id), now)


def _check_correction(ctx: RequestContext, tender: Tender, fields: dict[str, Any]) -> None:
    """What else depends on the data being corrected."""
    awards = awards_of(ctx, [tender.id])[tender.id]
    if fields.get("currency", tender.currency) != tender.currency and (
        awards or ctx.db.scalar(select(Offer.id).where(Offer.tender_id == tender.id).limit(1))
    ):
        raise validation_error("currency cannot change: there are amounts in it.")
    closes_on = fields.get("closes_on", tender.closes_on)
    for award in awards:
        check_order("closes_on", closes_on, "an award", award.date)


@router.patch("/tenders/{tender_id}")
def update_tender(
    tender_id: uuid.UUID, payload: TenderPatch, ctx: Editor, today: Today, now: Now
) -> TenderDetail:
    tender = locked(ctx, tender_id)
    if tender.status == WITHDRAWN:
        raise process_state("A withdrawn process does not change.")
    sent = payload.model_fields_set
    fields = payload.model_dump(exclude_unset=True, exclude={*LINK_ROLES, "reason"})
    _check_correction(ctx, tender, fields)
    changes = history.compared(tender, fields)
    for role in LINK_ROLES:
        if role in sent:
            changes.append(_set_link(ctx, tender, role, getattr(payload, role), today))
    changes = [change for change in changes if change is not None]
    for name, value in fields.items():
        setattr(tender, name, value)
    check_dates(tender)
    if changes:
        update_entity(ctx, tender, {}, payload.model_dump(mode="json", exclude_unset=True))
        history.record(
            ctx,
            tender.id,
            TENDER,
            UPDATED,
            tender.id,
            reason=payload.reason,
            changes=changes,
        )
    return changed(ctx, tender, now) if changes else detail_out(ctx, tender, now)


@router.delete("/tenders/{tender_id}", status_code=204)
def delete_tender(tender_id: uuid.UUID, ctx: Editor) -> None:
    """Delete a process nobody has heard of yet. Its number is not given to another."""
    tender = locked(ctx, tender_id)
    if tender.status != PLANNING:
        raise process_state("Only a process in planning can be deleted.")
    delete_entity(ctx, tender)


@router.post("/tenders/{tender_id}/moves")
def move_tender(
    tender_id: uuid.UUID, payload: MoveIn, ctx: Editor, today: Today, now: Now
) -> TenderDetail:
    """Change the state of a process, as of a day that may be past."""
    tender = locked(ctx, tender_id)
    check_move(TENDER_MOVES, tender.status, payload.status)
    move_to(ctx, tender, payload.status, payload.date, payload.reason, today)
    return changed(ctx, tender, now)


def move_to(
    ctx: RequestContext, tender: Tender, status: str, day: date, reason: str, today: date
) -> None:
    """Move it once it is known that it can: what is left is what the new state needs."""
    check_not_future("date", day, today)
    last = history.last_state(ctx, tender)
    # When it was typed says nothing about when it began: an old purchase may be loaded today.
    if last.action == MOVED:
        check_order("the last change of state", last.date, "date", day)
    awards = awards_of(ctx, [tender.id])[tender.id]
    standing = [award for award in awards if award.status in (PENDING, ACTIVE)]
    if status == COMPLETE:
        if not any(award.status == ACTIVE for award in awards):
            raise process_state("Without an award it is not complete.")
        if any(award.status == PENDING for award in awards):
            raise process_state("There is an award still to be decided.")
    elif status in FINISHED and standing:
        raise process_state("It has an award: cancel that first.")
    if status == ACTIVE:
        tender.opens_on = tender.opens_on or (day if tender.closes_on else None)
        check_call(tender)
        check_order("opens_on", tender.opens_on, "closes_on", tender.closes_on)
    tender.status = status
    fields = {"status": status, "date": day.isoformat(), "reason": reason}
    update_entity(ctx, tender, {}, fields)
    history.record(ctx, tender.id, TENDER, MOVED, tender.id, status=status, day=day, reason=reason)


@router.get("/tenders/{tender_id}/history")
def get_history(tender_id: uuid.UUID, ctx: Viewer, paging: PagingParams) -> Page[EventOut]:
    """What happened in the process, the latest first. Whoever only reads gets its states,
    without their reasons: the rest would tell them of the offers before time."""
    get_or_404(ctx, Tender, tender_id)
    reserved = sees_reserved(ctx)
    query = select(Event).where(Event.tender_id == tender_id)
    if not reserved:
        query = query.where(Event.target == TENDER, Event.action.in_((CREATED, MOVED)))
    page = page_of(ctx, query.order_by(Event.happened_at.desc(), Event.id), paging)
    shown = parties.present(
        ctx, {event.subject for event in page["items"] if event.subject is not None}
    )
    return Page(
        items=[_event_out(event, shown, reserved) for event in page["items"]],
        total=page["total"],
    )


def _event_out(event: Event, shown: dict[Subject, parties.PartyOut], reserved: bool) -> EventOut:
    return EventOut(
        id=event.id,
        happened_at=event.happened_at,
        author=event.author,
        target=event.target,
        action=event.action,
        label=event.label,
        party=shown.get(event.subject),
        status=event.status,
        date=event.date,
        reason=event.reason if reserved else "",
        changes=[ChangeOut(**change) for change in event.changes],
    )
