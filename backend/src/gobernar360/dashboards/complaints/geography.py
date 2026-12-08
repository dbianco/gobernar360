"""Complaints on the map, and the filters their list and their map share."""

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import ColumnElement, func, or_

from gobernar360.dashboards.complaints.lifecycle import OPEN_STATES
from gobernar360.dashboards.complaints.models import Complaint, ComplaintType
from gobernar360.dashboards.complaints.schemas import Origin, State
from gobernar360.platform.access import RequestContext
from gobernar360.platform.geo.contract import LocatedRecord, ZoneGrouping, ZoneMetric
from gobernar360.platform.listing import SearchText, contains
from gobernar360.platform.models import Person

# Digits of the largest complaint number the column holds.
MAX_NUMBER_DIGITS = 9


class ComplaintFilters(BaseModel):
    """`q` matches the number, the address or the resident's name."""

    q: SearchText = None
    state: State | Literal["open"] | None = None
    type_id: uuid.UUID | None = None
    area_id: uuid.UUID | None = None
    zone_id: uuid.UUID | None = None
    origin: Origin | None = None


def _matching(word: str) -> ColumnElement[bool]:
    matches = [
        contains(Complaint.address, word),
        contains(Complaint.contact_name, word),
        Complaint.person.has(
            or_(contains(Person.first_name, word), contains(Person.last_name, word))
        ),
    ]
    # Plain digits only, and no more than a complaint number can have: "²" is a digit to
    # Python and not a number, and a longer one does not fit the column.
    if word.isascii() and word.isdigit() and len(word) <= MAX_NUMBER_DIGITS:
        matches.append(Complaint.number == int(word))
    return or_(*matches)


def complaint_conditions(filters: ComplaintFilters) -> list[ColumnElement[bool]]:
    conditions = [_matching(word) for word in (filters.q or "").split()]
    if filters.state == "open":
        conditions.append(Complaint.state.in_(OPEN_STATES))
    elif filters.state is not None:
        conditions.append(Complaint.state == filters.state)
    for column, value in (
        (Complaint.type_id, filters.type_id),
        (Complaint.area_id, filters.area_id),
        (Complaint.zone_id, filters.zone_id),
        (Complaint.origin, filters.origin),
    ):
        if value is not None:
            conditions.append(column == value)
    return conditions


def _conditions(
    ctx: RequestContext, today: date, filters: ComplaintFilters
) -> list[ColumnElement[bool]]:
    return complaint_conditions(filters)


complaints = LocatedRecord(
    key="complaints",
    model=Complaint,
    title=func.concat(Complaint.number, " · ", Complaint.address),
    filters=ComplaintFilters,
    conditions=_conditions,
    metrics=(
        ZoneMetric(
            "open",
            lambda today, filters: func.count(Complaint.id).filter(
                Complaint.state.in_(OPEN_STATES)
            ),
        ),
        ZoneMetric("complaints", lambda today, filters: func.count(Complaint.id)),
    ),
    grouping=ZoneGrouping(
        "type", ComplaintType, Complaint.type_id == ComplaintType.id, ComplaintType.name
    ),
)
