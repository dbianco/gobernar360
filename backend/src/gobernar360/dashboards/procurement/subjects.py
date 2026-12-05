"""Purchases seen from other dashboards: what may point at them, and what they need of others."""

import uuid
from collections.abc import Collection

from sqlalchemy import Select, and_, exists, or_, select

from gobernar360.dashboards.procurement.models import Award, Offer, Tender
from gobernar360.dashboards.registry import LinkableRecord, SubjectRecord
from gobernar360.platform.access import RequestContext
from gobernar360.platform.listing import every_word

PROCESS = "tender"


def name_of(title: str, reference: str, number: int) -> str:
    """A process told apart from others with the same title."""
    return f"{title} ({reference or f'N.º {number}'})"


def _records(ctx: RequestContext, query: Select) -> list[SubjectRecord]:
    return [
        SubjectRecord(
            id=tender_id,
            label=name_of(title, reference, number),
            path=f"/d/procurement/tenders/{tender_id}",
        )
        for tender_id, title, reference, number in ctx.db.execute(query)
    ]


_TENDERS = select(Tender.id, Tender.title, Tender.reference, Tender.number)


def _search(ctx: RequestContext, words: str, limit: int) -> list[SubjectRecord]:
    """Processes by title or reference, the latest first."""
    return _records(
        ctx,
        _TENDERS.where(*every_word(words, Tender.title, Tender.reference))
        .order_by(Tender.year.desc(), Tender.number.desc())
        .limit(limit),
    )


def _describe(ctx: RequestContext, ids: Collection[uuid.UUID]) -> list[SubjectRecord]:
    return _records(ctx, _TENDERS.where(Tender.id.in_(ids)))


LINKABLE = LinkableRecord(kind=PROCESS, search=_search, describe=_describe)


def needs(ctx: RequestContext, dashboard_key: str, kind: str, record_id: uuid.UUID) -> bool:
    """Whether the record made an offer or won something: its name is part of that."""

    def is_it(model: type[Offer] | type[Award]):
        return exists().where(
            and_(
                model.subject_dashboard == dashboard_key,
                model.subject_kind == kind,
                model.subject_ref == str(record_id),
            )
        )

    return ctx.db.scalar(select(or_(is_it(Offer), is_it(Award))))
