"""What the field work routes receive and answer."""

import datetime as dt
import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from gobernar360.platform.field_models import VISIT_NOTE_MAX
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
