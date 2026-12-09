"""What the field work routes receive and answer."""

import datetime as dt
import uuid
from typing import Annotated, Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from gobernar360.platform.field_models import NOTE_MAX, VISIT_NOTE_MAX
from gobernar360.platform.subjects import SubjectIn, SubjectOut


class VisitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: SubjectIn
    assignee_id: uuid.UUID
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=VISIT_NOTE_MAX)] = ""


class OrderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: Annotated[list[uuid.UUID], Field(max_length=500)]


class VisitOut(BaseModel):
    id: uuid.UUID
    subject: SubjectOut
    note: str
    state: str
    position: int
    assignee_id: uuid.UUID
    given_by: str
    # (latitude, longitude), when the member may know the record and it has a place.
    place: tuple[float, float] | None
    done_on: dt.date | None


class InspectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: SubjectIn
    visit_id: uuid.UUID | None = None
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=NOTE_MAX)] = ""
    # The phone's clock; without its zone it says nothing.
    recorded_at: AwareDatetime
    # A GeoJSON point; checked as every typed location is.
    location: Any = None
    accuracy_m: Annotated[float, Field(ge=0, le=100_000)] | None = None
    corrects_id: uuid.UUID | None = None


class InspectionOut(BaseModel):
    id: uuid.UUID
    subject: SubjectOut
    visit_id: uuid.UUID | None
    inspector: str
    note: str
    recorded_at: dt.datetime
    received_at: dt.datetime
    # The phone's clock and the server's disagree: the time is not to be trusted.
    clock_off: bool
    location: dict[str, Any] | None
    accuracy_m: float | None
    corrects_id: uuid.UUID | None
    photo_ids: list[uuid.UUID]
