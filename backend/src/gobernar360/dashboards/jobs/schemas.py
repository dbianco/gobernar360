"""Request and response shapes of the jobs dashboard."""

import uuid
from datetime import date
from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from gobernar360.platform.api_types import Name, OrmModel, PatchModel
from gobernar360.platform.parties import PartyOut
from gobernar360.platform.people import PersonIn, PersonOut, PersonPatch
from gobernar360.platform.subjects import SubjectIn

OfferState = Literal["open", "filled", "closed"]
# `expired`: nobody closed it, and its last day has passed.
ShownState = Literal["open", "expired", "filled", "closed"]
ApplicationState = Literal["applied", "called", "hired", "discarded"]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
Openings = Annotated[int, Field(ge=1, le=999)]


class OfferIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    employer: SubjectIn
    title: Name
    description: LongText = ""
    requirements: LongText = ""
    openings: Openings = 1
    # Default: today.
    opened_on: date | None = None
    closes_on: date | None = None


class OfferPatch(PatchModel):
    model_config = ConfigDict(extra="forbid")
    nullable: ClassVar[frozenset[str]] = frozenset({"closes_on"})

    employer: SubjectIn | None = None
    title: Name | None = None
    description: LongText | None = None
    requirements: LongText | None = None
    openings: Openings | None = None
    opened_on: date | None = None
    closes_on: date | None = None
    state: OfferState | None = None


class ApplicationCounts(BaseModel):
    # Everybody who applied, whatever came of it.
    total: int = 0
    called: int = 0
    hired: int = 0
    discarded: int = 0


class OfferOut(BaseModel):
    id: uuid.UUID
    employer: PartyOut
    title: str
    description: str
    requirements: str
    openings: int
    opened_on: date
    closes_on: date | None
    state: ShownState
    ended_on: date | None
    applications: ApplicationCounts


class ApplicantIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    person: PersonIn
    profile: LongText = ""


class ApplicantPatch(PatchModel):
    model_config = ConfigDict(extra="forbid")

    person: PersonPatch | None = None
    profile: LongText | None = None


class ApplicantOut(OrmModel):
    id: uuid.UUID
    person: PersonOut
    profile: str


class ApplicantRow(ApplicantOut):
    # Of their applications, how many there are and whether they were hired.
    applications: ApplicationCounts


class LookupOut(BaseModel):
    """What is known of a document: the person, if the registry has them, and the applicant."""

    person: PersonOut | None
    registered_id: uuid.UUID | None


class OfferRef(OrmModel):
    id: uuid.UUID
    title: str


class ApplicationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    applicant_id: uuid.UUID
    # Default: today.
    applied_on: date | None = None


class ApplicationPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: ApplicationState


class ApplicationOut(OrmModel):
    id: uuid.UUID
    offer: OfferRef
    applicant: ApplicantOut
    applied_on: date
    state: str
    state_on: date


class SettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    how_to_apply: LongText


class SettingsOut(OrmModel):
    how_to_apply: str


class MonthRow(BaseModel):
    month: int
    offers: int
    applications: int
    hired: int


class EmployerRow(BaseModel):
    employer: PartyOut
    offers: int
    openings: int
    hired: int


class SummaryOut(BaseModel):
    year: int
    # Today, whatever the year.
    open_offers: int
    openings: int
    expired: int
    offers: int
    applications: int
    # People, each once however many jobs they applied to.
    applicants: int
    hired: int
    monthly: list[MonthRow]
    employers: list[EmployerRow]
