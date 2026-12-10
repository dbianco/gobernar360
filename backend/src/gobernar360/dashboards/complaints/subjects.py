"""Complaints as something other modules may point at: a visit is given about one.

The name of a record reaches the search of every module, so a complaint is known by its number
and its type: never by the resident, the address or the text.
"""

import uuid
from collections.abc import Collection

from sqlalchemy import Select, select

from gobernar360.dashboards.complaints.models import Complaint, ComplaintType
from gobernar360.dashboards.registry import LinkableRecord, SubjectRecord
from gobernar360.platform.access import RequestContext
from gobernar360.platform.geo.geojson import first_place
from gobernar360.platform.listing import every_word
from gobernar360.platform.texts import text

COMPLAINT = "complaint"


def _records(ctx: RequestContext, query: Select) -> list[SubjectRecord]:
    return [
        SubjectRecord(
            id=complaint_id,
            label=text("subjects.complaint", number=number, type=type_name),
            path=f"/d/complaints/complaints/{complaint_id}",
            reference=str(number),
        )
        for complaint_id, number, type_name in ctx.db.execute(query)
    ]


_COMPLAINTS = select(Complaint.id, Complaint.number, ComplaintType.name).join(
    ComplaintType, Complaint.type_id == ComplaintType.id
)


def _search(ctx: RequestContext, words: str, limit: int) -> list[SubjectRecord]:
    """By number or type, the latest first."""
    digits = words.strip().lstrip("#")
    query = _COMPLAINTS
    if digits.isdigit():
        query = query.where(Complaint.number == int(digits))
    else:
        query = query.where(*every_word(words, ComplaintType.name))
    return _records(ctx, query.order_by(Complaint.number.desc()).limit(limit))


def _describe(ctx: RequestContext, ids: Collection[uuid.UUID]) -> list[SubjectRecord]:
    return _records(ctx, _COMPLAINTS.where(Complaint.id.in_(ids)))


def _places(
    ctx: RequestContext, ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, tuple[float, float]]:
    rows = ctx.db.execute(select(Complaint.id, Complaint.location).where(Complaint.id.in_(ids)))
    return {key: place for key, location in rows if (place := first_place(location)) is not None}


LINKABLE = (
    LinkableRecord(
        kind=COMPLAINT, search=_search, describe=_describe, min_level="editor", place=_places
    ),
)
