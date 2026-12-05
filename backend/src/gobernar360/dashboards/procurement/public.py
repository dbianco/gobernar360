"""What residents can be shown of the purchases: the processes an administrator chooses.

The page says of each its title, how it was bought, its dates, what was awarded and to which
organisation. What competes is masked until there is an award, and internal notes never leave.
The same processes can be downloaded as open contracting data, which says more of them
(`ocds.py`); so that, and naming the budget line or the project, are choices of their own.
"""

from collections import defaultdict
from datetime import datetime
from typing import Any

from sqlalchemy import select

from gobernar360.core.config import get_settings
from gobernar360.dashboards.procurement import ocds
from gobernar360.dashboards.procurement.models import (
    BUDGET_LINE,
    PLANNING,
    PROJECT,
    WITHDRAWN,
    Tender,
)
from gobernar360.dashboards.procurement.open_data import buyer_of, releases
from gobernar360.dashboards.procurement.processes import awards_of, in_force, offers_of
from gobernar360.dashboards.procurement.subjects import name_of
from gobernar360.dashboards.registry import (
    PublicChoice,
    PublicChoiceGroup,
    PublicContent,
    PublicDataset,
)
from gobernar360.platform import parties
from gobernar360.platform.access import RequestContext
from gobernar360.platform.publication import settings_of
from gobernar360.platform.texts import text

DATASET = "procurement-ocds"
# What the open data has besides the processes, in the order it is offered.
OPEN_DATA, WITH_LINE, WITH_PROJECT = "data:ocds", "data:budget_line", "data:project"
LINKS = {WITH_LINE: BUDGET_LINE, WITH_PROJECT: PROJECT}


def _key(tender: Tender) -> str:
    return f"tender:{tender.id}"


def _tenders(ctx: RequestContext) -> list[Tender]:
    """Those that can be shown, the latest first: not what is only being thought of, nor what
    was loaded by mistake."""
    return list(
        ctx.db.scalars(
            select(Tender)
            .where(Tender.status.not_in((PLANNING, WITHDRAWN)))
            .order_by(Tender.year.desc(), Tender.number.desc())
        )
    )


def choices(ctx: RequestContext) -> list[PublicChoiceGroup]:
    by_year: dict[int, list[PublicChoice]] = defaultdict(list)
    for tender in _tenders(ctx):
        by_year[tender.year].append(
            PublicChoice(_key(tender), name_of(tender.title, tender.reference, tender.number))
        )
    return [
        PublicChoiceGroup(
            title=text("procurement.public.data.title"),
            hint=text("procurement.public.data.hint"),
            choices=tuple(
                PublicChoice(key, text(f"procurement.public.data.{key.split(':')[1]}"))
                for key in (OPEN_DATA, *LINKS)
            ),
        ),
        *(
            PublicChoiceGroup(
                title=text("procurement.public.tenders.title", year=year),
                hint=text("procurement.public.tenders.hint"),
                choices=tuple(options),
            )
            for year, options in by_year.items()
        ),
    ]


def _chosen(ctx: RequestContext, chosen: frozenset[str]) -> list[Tender]:
    return [tender for tender in _tenders(ctx) if _key(tender) in chosen]


def build(ctx: RequestContext, chosen: frozenset[str]) -> dict[str, Any] | None:
    tenders = _chosen(ctx, chosen)
    if not tenders:
        return None
    awards = awards_of(ctx, [tender.id for tender in tenders])
    named = parties.organisations(
        ctx, {award.subject for group in awards.values() for award in group}
    )
    return {
        "tenders": [
            {
                "number": tender.number,
                "year": tender.year,
                "reference": tender.reference,
                "title": tender.title,
                "status": tender.status,
                "method": tender.method,
                "method_details": tender.method_details,
                "category": tender.category,
                "currency": tender.currency,
                "opens_on": tender.opens_on and tender.opens_on.isoformat(),
                "closes_on": tender.closes_on and tender.closes_on.isoformat(),
                "closes_at": tender.closes_at and tender.closes_at.strftime("%H:%M"),
                "awards": [
                    {
                        "date": award.date.isoformat(),
                        "value": f"{award.value:.2f}",
                        # None: a person, who is not named.
                        "supplier": named[award.subject].label if award.subject in named else None,
                    }
                    for award in in_force(awards[tender.id])
                ],
            }
            for tender in tenders
        ]
    }


def datasets(ctx: RequestContext, chosen: frozenset[str]) -> list[PublicDataset]:
    tenders = _chosen(ctx, chosen) if OPEN_DATA in chosen else []
    if not tenders:
        return []
    found = releases(
        ctx,
        tenders,
        links=[role for key, role in LINKS.items() if key in chosen],
        # The administrator chose to tell them, whatever the member who is writing may see.
        restricted=False,
    )
    site = settings_of(ctx)
    uri = get_settings().app_link(f"/api/public/{site.slug}/datasets/{DATASET}")
    package = ocds.package(found, buyer_of(ctx), uri)
    return [
        PublicDataset(
            key=DATASET,
            title=text("procurement.public.dataset"),
            updated_at=datetime.fromisoformat(package["publishedDate"]),
            data=package,
        )
    ]


def organisations(ctx: RequestContext, chosen: frozenset[str]) -> set[str]:
    """The names that are published whole: companies', even when they are also somebody's."""
    ids = [tender.id for tender in _chosen(ctx, chosen)]
    wanted = {
        entry.subject
        for groups in (awards_of(ctx, ids), offers_of(ctx, ids))
        for group in groups.values()
        for entry in group
    }
    return {party.label for party in parties.organisations(ctx, wanted).values()}


CONTENT = PublicContent(
    choices=choices, build=build, datasets=datasets, organisations=organisations
)
