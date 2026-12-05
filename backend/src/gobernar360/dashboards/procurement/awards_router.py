"""Who offers and who gets it. Offers, and awards still to be decided, are reserved until there
is an award (`processes.detail_out`)."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy.exc import IntegrityError

from gobernar360.core.errors import in_use, offer_exists, process_state, validation_error
from gobernar360.dashboards.procurement import history
from gobernar360.dashboards.procurement.access import Editor
from gobernar360.dashboards.procurement.history import Change
from gobernar360.dashboards.procurement.models import (
    ACTIVE,
    AWARD,
    CANCELLED,
    COMPLETE,
    CREATED,
    DELETED,
    MOVED,
    OFFER,
    PENDING,
    UPDATED,
    VALID,
    Award,
    Offer,
    Tender,
)
from gobernar360.dashboards.procurement.processes import (
    awards_of,
    changed,
    contracts_of,
    locked,
    offers_of,
    reread,
)
from gobernar360.dashboards.procurement.rules import (
    AWARD_MOVES,
    check_move,
    check_not_future,
    check_order,
)
from gobernar360.dashboards.procurement.schemas import (
    AwardIn,
    AwardMoveIn,
    AwardPatch,
    OfferIn,
    OfferPatch,
    TenderDetail,
)
from gobernar360.dashboards.procurement.tenders_router import move_to
from gobernar360.platform import parties
from gobernar360.platform.access import RequestContext
from gobernar360.platform.clock import Now, Today
from gobernar360.platform.listing import SearchText
from gobernar360.platform.parties import PartyOut
from gobernar360.platform.subjects import Subject
from gobernar360.platform.tenant_crud import (
    create_entity,
    delete_entity,
    get_or_404,
    update_entity,
)

router = APIRouter()


@router.get("/parties")
def search_parties(
    ctx: Editor, q: SearchText = None, limit: Annotated[int, Query(ge=1, le=50)] = 20
) -> list[PartyOut]:
    """Who an offer or an award can be of, by name or CUIT."""
    return parties.search(ctx, q or "", limit)


def _check_active(tender: Tender) -> None:
    if tender.status != ACTIVE:
        raise process_state("The process is not under way.")


# Offers


def _check_received(tender: Tender, day: date, today: date) -> None:
    check_not_future("received_on", day, today)
    check_order("opens_on", tender.opens_on, "received_on", day)


@router.post("/tenders/{tender_id}/offers", status_code=201)
def create_offer(
    tender_id: uuid.UUID, payload: OfferIn, ctx: Editor, today: Today, now: Now
) -> TenderDetail:
    tender = locked(ctx, tender_id)
    _check_active(tender)
    _check_received(tender, payload.received_on, today)
    tenderer = parties.resolve(ctx, payload.tenderer, "tenderer")
    offer = Offer(tender_id=tender.id, **payload.model_dump(exclude={"tenderer"}))
    offer.subject = tenderer
    try:
        create_entity(ctx, offer, payload.model_dump(mode="json"))
    except IntegrityError as error:
        raise offer_exists() from error
    amounts = [Change("amount", None, history.plain(offer.amount))] if offer.amount else []
    history.record(ctx, tender.id, OFFER, CREATED, offer.id, party=tenderer, changes=amounts)
    return changed(ctx, tender, now)


def _offer(ctx: RequestContext, offer_id: uuid.UUID) -> tuple[Offer, Tender]:
    offer = get_or_404(ctx, Offer, offer_id)
    tender = locked(ctx, offer.tender_id)
    _check_active(tender)
    return reread(ctx, offer), tender


def _check_not_awarded(ctx: RequestContext, offer: Offer) -> None:
    for award in awards_of(ctx, [offer.tender_id])[offer.tender_id]:
        if award.subject == offer.subject and award.status in (PENDING, ACTIVE):
            raise in_use("The offer was awarded.")


@router.patch("/offers/{offer_id}")
def update_offer(
    offer_id: uuid.UUID, payload: OfferPatch, ctx: Editor, today: Today, now: Now
) -> TenderDetail:
    offer, tender = _offer(ctx, offer_id)
    fields = payload.model_dump(exclude_unset=True)
    _check_received(tender, fields.get("received_on", offer.received_on), today)
    if fields.get("status", VALID) != VALID:
        _check_not_awarded(ctx, offer)
    changes = history.compared(offer, fields)
    update_entity(ctx, offer, fields, payload.model_dump(mode="json", exclude_unset=True))
    if changes:
        history.record(
            ctx, tender.id, OFFER, UPDATED, offer.id, party=offer.subject, changes=changes
        )
    return changed(ctx, tender, now)


@router.delete("/offers/{offer_id}")
def delete_offer(offer_id: uuid.UUID, ctx: Editor, now: Now) -> TenderDetail:
    """Take out an offer loaded by mistake. One that its maker took back is `withdrawn`."""
    offer, tender = _offer(ctx, offer_id)
    _check_not_awarded(ctx, offer)
    history.record(
        ctx,
        tender.id,
        OFFER,
        DELETED,
        offer.id,
        party=offer.subject,
        changes=[Change("amount", history.plain(offer.amount), None)] if offer.amount else [],
    )
    delete_entity(ctx, offer)
    return changed(ctx, tender, now)


# Awards


def _check_award_date(tender: Tender, day: date, today: date) -> None:
    """Nobody wins before the offers are in: from that day they are not reserved."""
    check_not_future("date", day, today)
    check_order("opens_on", tender.opens_on, "date", day)
    check_order("closes_on", tender.closes_on, "date", day)


def _check_offered(ctx: RequestContext, tender: Tender, supplier: Subject) -> None:
    offers = offers_of(ctx, [tender.id])[tender.id]
    if offers and not any(offer.subject == supplier and offer.status == VALID for offer in offers):
        raise validation_error("supplier did not make a valid offer.")


@router.post("/tenders/{tender_id}/awards", status_code=201)
def create_award(
    tender_id: uuid.UUID, payload: AwardIn, ctx: Editor, today: Today, now: Now
) -> TenderDetail:
    """Award the process, or a part of it; as a proposal while it is `pending`."""
    tender = locked(ctx, tender_id)
    _check_active(tender)
    _check_award_date(tender, payload.date, today)
    supplier = parties.resolve(ctx, payload.supplier, "supplier")
    _check_offered(ctx, tender, supplier)
    award = Award(
        tender_id=tender.id,
        took_effect=payload.status == ACTIVE,
        **payload.model_dump(exclude={"supplier", "completes"}),
    )
    award.subject = supplier
    create_entity(ctx, award, payload.model_dump(mode="json"))
    history.record(
        ctx,
        tender.id,
        AWARD,
        CREATED,
        award.id,
        label=award.description[:200],
        party=supplier,
        status=award.status,
        day=award.date,
        changes=[Change("value", None, history.plain(award.value))],
    )
    if payload.completes:
        move_to(ctx, tender, COMPLETE, payload.date, "", today)
    return changed(ctx, tender, now)


def _award(ctx: RequestContext, award_id: uuid.UUID) -> tuple[Award, Tender]:
    award = get_or_404(ctx, Award, award_id)
    tender = locked(ctx, award.tender_id)
    return reread(ctx, award), tender


@router.patch("/awards/{award_id}")
def update_award(
    award_id: uuid.UUID, payload: AwardPatch, ctx: Editor, today: Today, now: Now
) -> TenderDetail:
    """Correct an award. Who won does not change: that is another award."""
    award, tender = _award(ctx, award_id)
    if award.status not in (PENDING, ACTIVE):
        raise process_state("The award is no longer in force.")
    fields = payload.model_dump(exclude_unset=True, exclude={"reason"})
    _check_award_date(tender, fields.get("date", award.date), today)
    for contract in contracts_of(ctx, [award])[award.id]:
        check_order("date", fields.get("date"), "signed_on", contract.signed_on)
    changes = history.compared(award, fields)
    update_entity(ctx, award, fields, payload.model_dump(mode="json", exclude_unset=True))
    if changes:
        history.record(
            ctx,
            tender.id,
            AWARD,
            UPDATED,
            award.id,
            label=award.description[:200],
            party=award.subject,
            reason=payload.reason,
            changes=changes,
        )
    return changed(ctx, tender, now)


@router.post("/awards/{award_id}/moves")
def move_award(
    award_id: uuid.UUID, payload: AwardMoveIn, ctx: Editor, today: Today, now: Now
) -> TenderDetail:
    """Confirm a proposal, or end an award: cancelled, or unsuccessful if it came to nothing."""
    award, tender = _award(ctx, award_id)
    _check_active(tender)
    check_move(AWARD_MOVES, award.status, payload.status)
    fields = {"status": payload.status}
    if payload.status == ACTIVE:
        _check_award_date(tender, payload.date, today)
        _check_offered(ctx, tender, award.subject)
        fields |= {"date": payload.date, "took_effect": True}
    else:
        check_not_future("date", payload.date, today)
        check_order("the award", award.date, "date", payload.date)
        if any(contract.status != CANCELLED for contract in contracts_of(ctx, [award])[award.id]):
            raise in_use("The award has a contract.")
        fields |= {"ended_on": payload.date}
    update_entity(ctx, award, fields, payload.model_dump(mode="json"))
    history.record(
        ctx,
        tender.id,
        AWARD,
        MOVED,
        award.id,
        label=award.description[:200],
        party=award.subject,
        status=payload.status,
        day=payload.date,
        reason=payload.reason,
    )
    return changed(ctx, tender, now)
