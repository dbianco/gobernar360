"""Processes gathered whole to be exported, many at a time."""

from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from typing import Any

from sqlalchemy import select

from gobernar360.dashboards.procurement import ocds
from gobernar360.dashboards.procurement.models import (
    CREATED,
    LINK_ROLES,
    MOVED,
    TENDER,
    UPDATED,
    Event,
    Tender,
)
from gobernar360.dashboards.procurement.processes import (
    awards_of,
    contracts_of,
    deliveries_of,
    offers_of,
    settings_of,
)
from gobernar360.dashboards.procurement.rules import NOT_CALLED
from gobernar360.dashboards.registry import SubjectRecord
from gobernar360.platform import parties, subjects
from gobernar360.platform.access import RequestContext
from gobernar360.platform.models import Municipality

# What a correction made after the call is told of: the fields a release has.
AMENDED = (
    "title",
    "description",
    "method",
    "method_details",
    "method_rationale",
    "category",
    "value",
    "opens_on",
    "closes_on",
    "closes_at",
)


def buyer_of(ctx: RequestContext) -> ocds.Buyer:
    municipality = ctx.db.get(Municipality, ctx.municipality_id)
    settings = settings_of(ctx)
    return ocds.Buyer(
        name=settings.buyer_name or municipality.name,
        tax_id=settings.buyer_tax_id,
        slug=municipality.slug,
    )


def _amendments(ctx: RequestContext, ids: Sequence[Any]) -> dict[Any, list[Event]]:
    """The corrections made to each process once its call was out."""
    called: set[Any] = set()
    found = defaultdict(list)
    for event in ctx.db.scalars(
        select(Event)
        .where(
            Event.tender_id.in_(ids),
            Event.target == TENDER,
            Event.action.in_((CREATED, MOVED, UPDATED)),
        )
        .order_by(Event.happened_at, Event.id)
    ):
        if event.status is not None:
            if event.status in NOT_CALLED:
                called.discard(event.tender_id)
            else:
                called.add(event.tender_id)
        elif event.tender_id in called and (
            told := [change for change in event.changes if change["field"] in AMENDED]
        ):
            # A copy, apart from the session: only what is told of it.
            found[event.tender_id].append(
                Event(id=event.id, happened_at=event.happened_at, changes=told)
            )
    return found


def _links(
    ctx: RequestContext, tenders: Sequence[Tender], told: Collection[str], restricted: bool
) -> dict[Any, Mapping[str, SubjectRecord]]:
    """What each process is linked to: of the roles told and, when `restricted`, only what the
    member may see in the dashboard it belongs to."""
    wanted = {link.subject for tender in tenders for link in tender.links if link.role in told}
    if restricted:
        seen = subjects.present(ctx, wanted)
        wanted = {subject for subject in wanted if seen[subject].access == "visible"}
    found = subjects.records(ctx, wanted)
    return {
        tender.id: {
            link.role: found[link.subject] for link in tender.links if link.subject in found
        }
        for tender in tenders
    }


def releases(
    ctx: RequestContext,
    tenders: Sequence[Tender],
    links: Collection[str] = LINK_ROLES,
    restricted: bool = True,
) -> list[dict[str, Any]]:
    """The release of each process, in the same order."""
    ids = [tender.id for tender in tenders]
    awards, offers = awards_of(ctx, ids), offers_of(ctx, ids)
    contracts = contracts_of(ctx, [award for group in awards.values() for award in group])
    payments, milestones = deliveries_of(
        ctx, [contract for group in contracts.values() for contract in group]
    )
    organisations = parties.organisations(
        ctx,
        (
            entry.subject
            for groups in (awards, offers)
            for group in groups.values()
            for entry in group
        ),
    )
    amendments = _amendments(ctx, ids)
    linked = _links(ctx, tenders, links, restricted)
    buyer = buyer_of(ctx)
    return [
        ocds.release(
            ocds.Process(
                tender=tender,
                awards=awards[tender.id],
                offers=offers[tender.id],
                contracts=contracts,
                payments=payments,
                milestones=milestones,
                amendments=amendments[tender.id],
                organisations=organisations,
                links=linked[tender.id],
            ),
            buyer,
        )
        for tender in tenders
    ]
