"""Job offers. Reading needs viewer access; writing, editor access.

The employer is a party of another dashboard (`platform.parties`): an organisation is named to
whoever sees the offer, and a person only to whoever may open their registry. Every write ends with
`publishing.refresh`, because residents may be reading it.
"""

import uuid
from collections.abc import Iterable, Sequence
from datetime import date
from typing import Literal

from fastapi import APIRouter
from sqlalchemy import ColumnElement, and_, func, or_, select

from gobernar360.core.errors import validation_error
from gobernar360.dashboards.jobs import publishing
from gobernar360.dashboards.jobs.access import Editor, Viewer
from gobernar360.dashboards.jobs.models import EXPIRED, OPEN, Application, Offer
from gobernar360.dashboards.jobs.schemas import (
    ApplicationCounts,
    OfferIn,
    OfferOut,
    OfferPatch,
)
from gobernar360.platform import parties
from gobernar360.platform.access import RequestContext
from gobernar360.platform.clock import Today
from gobernar360.platform.listing import Page, PagingParams, SearchText, every_word, page_of
from gobernar360.platform.tenant_crud import (
    create_entity,
    delete_entity,
    get_or_404,
    update_entity,
)

router = APIRouter()


def still_open(day: date) -> ColumnElement[bool]:
    return and_(Offer.state == OPEN, or_(Offer.closes_on.is_(None), Offer.closes_on >= day))


def _in_state(state: str | None, day: date) -> list[ColumnElement[bool]]:
    if state == OPEN:
        return [still_open(day)]
    if state == EXPIRED:
        return [Offer.state == OPEN, Offer.closes_on < day]
    return [] if state is None else [Offer.state == state]


def count_applications(
    ctx: RequestContext, column, ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, ApplicationCounts]:
    """How many there are of each offer, or of each applicant, and how they went."""
    counts = {key: ApplicationCounts() for key in ids}
    query = (
        select(column, Application.state, func.count(Application.id))
        .where(column.in_(ids))
        .group_by(column, Application.state)
    )
    for key, state, count in ctx.db.execute(query):
        counts[key].total += count
        if state in ApplicationCounts.model_fields:
            setattr(counts[key], state, count)
    return counts


def present(ctx: RequestContext, offers: Iterable[Offer], today: date) -> list[OfferOut]:
    """Offers as this reader may see them. Of whoever applied, only how many they are."""
    offers = list(offers)
    employers = parties.present(ctx, {offer.subject for offer in offers})
    counts = count_applications(ctx, Application.offer_id, [offer.id for offer in offers])
    return [
        OfferOut(
            id=offer.id,
            employer=employers[offer.subject],
            title=offer.title,
            description=offer.description,
            requirements=offer.requirements,
            openings=offer.openings,
            opened_on=offer.opened_on,
            closes_on=offer.closes_on,
            state=offer.state_on(today),
            ended_on=offer.ended_on,
            applications=counts[offer.id],
        )
        for offer in offers
    ]


def _check_dates(opened_on: date, closes_on: date | None, today: date) -> None:
    if opened_on > today:
        raise validation_error("opened_on is in the future.")
    if closes_on is not None and closes_on < opened_on:
        raise validation_error("closes_on is before opened_on.")


@router.get("/employers")
def search_employers(ctx: Editor, q: SearchText = None) -> list[parties.PartyOut]:
    """Who can be the employer of an offer, by name or CUIT."""
    return parties.search(ctx, q or "", 20)


@router.get("/offers")
def list_offers(
    ctx: Viewer,
    paging: PagingParams,
    today: Today,
    q: SearchText = None,
    state: Literal["open", "expired", "filled", "closed"] | None = None,
) -> Page[OfferOut]:
    query = (
        select(Offer)
        .where(*every_word(q, Offer.title, Offer.requirements), *_in_state(state, today))
        .order_by(Offer.opened_on.desc(), Offer.created_at.desc(), Offer.id)
    )
    page = page_of(ctx, query, paging)
    return {"items": present(ctx, page["items"], today), "total": page["total"]}


@router.get("/offers/{offer_id}")
def get_offer(offer_id: uuid.UUID, ctx: Viewer, today: Today) -> OfferOut:
    return present(ctx, [get_or_404(ctx, Offer, offer_id)], today)[0]


@router.post("/offers", status_code=201)
def create_offer(payload: OfferIn, ctx: Editor, today: Today) -> OfferOut:
    values = payload.model_dump(exclude={"employer"})
    values["opened_on"] = payload.opened_on or today
    _check_dates(values["opened_on"], payload.closes_on, today)
    employer = parties.resolve(ctx, payload.employer, "employer")
    offer = Offer(**values, state=OPEN)
    offer.subject = employer
    trace = values | {"employer": payload.employer.model_dump()}
    create_entity(ctx, offer, trace)
    publishing.refresh(ctx)
    return present(ctx, [offer], today)[0]


@router.patch("/offers/{offer_id}")
def update_offer(offer_id: uuid.UUID, payload: OfferPatch, ctx: Editor, today: Today) -> OfferOut:
    offer = get_or_404(ctx, Offer, offer_id)
    changes = payload.model_dump(exclude_unset=True)
    trace = payload.model_dump(exclude_unset=True, mode="json")
    _check_dates(
        changes.get("opened_on", offer.opened_on), changes.get("closes_on", offer.closes_on), today
    )
    if payload.employer is not None:
        del changes["employer"]
        changes["subject"] = parties.resolve(ctx, payload.employer, "employer")
    if payload.state is not None and payload.state != offer.state:
        changes["ended_on"] = None if payload.state == OPEN else today
    update_entity(ctx, offer, changes, trace=trace)
    publishing.refresh(ctx)
    return present(ctx, [offer], today)[0]


@router.delete("/offers/{offer_id}", status_code=204)
def delete_offer(offer_id: uuid.UUID, ctx: Editor) -> None:
    """Only one nobody applied to: the others are closed, and still count."""
    delete_entity(ctx, get_or_404(ctx, Offer, offer_id))
    publishing.refresh(ctx)
