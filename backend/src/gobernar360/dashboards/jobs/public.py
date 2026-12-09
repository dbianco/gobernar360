"""What residents can be shown of the jobs: the open offers an administrator chooses.

Never anything of whoever applied, not even how many they are. An employer is named when it is an
organisation; a person who employs is not.
"""

from typing import Any

from sqlalchemy import select

from gobernar360.dashboards.jobs.models import Offer
from gobernar360.dashboards.jobs.offers_router import still_open
from gobernar360.dashboards.jobs.settings_router import how_to_apply
from gobernar360.dashboards.registry import PublicChoice, PublicChoiceGroup, PublicContent
from gobernar360.platform import clock, parties
from gobernar360.platform.access import RequestContext
from gobernar360.platform.texts import text


def _key(offer: Offer) -> str:
    return f"offer:{offer.id}"


def _open(ctx: RequestContext) -> list[Offer]:
    """Those that can be applied to, the ones that close first going first."""
    return list(
        ctx.db.scalars(
            select(Offer)
            .where(still_open(clock.get_today()))
            .order_by(Offer.closes_on.nulls_last(), Offer.opened_on.desc(), Offer.id)
        )
    )


def _chosen(ctx: RequestContext, chosen: frozenset[str]) -> list[Offer]:
    return [offer for offer in _open(ctx) if _key(offer) in chosen]


def choices(ctx: RequestContext) -> list[PublicChoiceGroup]:
    offers = _open(ctx)
    if not offers:
        return []
    return [
        PublicChoiceGroup(
            title=text("jobs.public.title"),
            hint=text("jobs.public.hint"),
            choices=tuple(PublicChoice(_key(offer), offer.title) for offer in offers),
        )
    ]


def build(ctx: RequestContext, chosen: frozenset[str]) -> dict[str, Any] | None:
    offers = _chosen(ctx, chosen)
    if not offers:
        return None
    named = parties.organisations(ctx, {offer.subject for offer in offers})
    return {
        "how_to_apply": how_to_apply(ctx),
        "offers": [
            {
                "title": offer.title,
                # None: a person, who is not named.
                "employer": named[offer.subject].label if offer.subject in named else None,
                "description": offer.description,
                "requirements": offer.requirements,
                "openings": offer.openings,
                "closes_on": offer.closes_on and offer.closes_on.isoformat(),
            }
            for offer in offers
        ],
    }


def organisations(ctx: RequestContext, chosen: frozenset[str]) -> set[str]:
    """The names that are published whole: companies', even when they are also somebody's."""
    wanted = {offer.subject for offer in _chosen(ctx, chosen)}
    return {party.label for party in parties.organisations(ctx, wanted).values()}


CONTENT = PublicContent(choices=choices, build=build, organisations=organisations)


def needs(ctx: RequestContext, dashboard_key: str, kind: str, record_id) -> bool:
    """Whether the record is the employer of an offer, open or not: its name is part of it."""
    return ctx.db.scalar(
        select(
            select(Offer.id)
            .where(
                Offer.subject_dashboard == dashboard_key,
                Offer.subject_kind == kind,
                Offer.subject_ref == str(record_id),
            )
            .exists()
        )
    )
