"""Request and response shapes of the surveys dashboard."""

import uuid
from datetime import date, datetime
from typing import Annotated, ClassVar, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from gobernar360.platform.api_types import Name, OrmModel, PatchModel

State = Literal["draft", "open", "closed"]
Kind = Literal["rating", "choice"]
Topic = Literal[
    "general", "cleaning", "lighting", "streets", "parks", "safety", "health", "attention"
]
Intro = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
MAX_QUESTIONS = 10
MIN_OPTIONS, MAX_OPTIONS = 2, 10


class QuestionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Kind
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    # What a rating is about, when it is to be followed from one survey to the next.
    topic: Topic | None = None
    # The answers of a choice, in order.
    options: Annotated[list[Name], Field(max_length=MAX_OPTIONS)] = []

    @model_validator(mode="after")
    def fits_its_kind(self) -> Self:
        if self.kind == "rating" and self.options:
            raise ValueError("a rating has no options")
        if self.kind == "choice":
            if self.topic is not None:
                raise ValueError("only a rating has a topic")
            if len(self.options) < MIN_OPTIONS:
                raise ValueError(f"a choice has at least {MIN_OPTIONS} options")
            if len({option.casefold() for option in self.options}) < len(self.options):
                raise ValueError("its options have to be different")
        return self


class SurveyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Name
    intro: Intro = ""
    closes_on: date | None = None
    is_listed: bool = True
    asks_zone: bool = False
    questions: Annotated[list[QuestionIn], Field(max_length=MAX_QUESTIONS)] = []


class SurveyPatch(PatchModel):
    """What can still be changed of one being answered: never what it asks."""

    model_config = ConfigDict(extra="forbid")
    nullable: ClassVar[frozenset[str]] = frozenset({"closes_on"})

    closes_on: date | None = None
    is_listed: bool | None = None


class SurveyRow(BaseModel):
    id: uuid.UUID
    title: str
    state: State
    opened_at: datetime | None
    closed_at: datetime | None
    closes_on: date | None
    is_listed: bool
    responses: int


class OptionOut(OrmModel):
    id: uuid.UUID
    text: str


class QuestionOut(OrmModel):
    id: uuid.UUID
    kind: Kind
    text: str
    topic: Topic | None
    options: list[OptionOut]


class SurveyOut(SurveyRow):
    intro: str
    asks_zone: bool
    questions: list[QuestionOut]
    # Path in the web app where it is answered. Null while the municipality has no public page.
    path: str | None


class BarOut(BaseModel):
    """How many gave one answer: a rating from 1 to 5, or an option."""

    rating: int | None
    text: str | None
    count: int
    share: float | None


class QuestionResults(BaseModel):
    id: uuid.UUID
    kind: Kind
    text: str
    topic: Topic | None
    # Who answered this one: none is compulsory.
    answers: int
    bars: list[BarOut]
    # Of a rating: the average, and the share that gave it a 4 or a 5.
    average: float | None
    satisfied: float | None


class ZoneRating(BaseModel):
    question_id: uuid.UUID
    # Both null when they are few enough to tell who answered.
    answers: int | None
    satisfied: float | None


class ZoneResults(BaseModel):
    # Null: those who did not say it.
    zone: str | None
    responses: int | None
    ratings: list[ZoneRating]


class ResultsOut(BaseModel):
    responses: int
    # With fewer than these nothing is shown, nor of a zone.
    threshold: int
    enough: bool
    questions: list[QuestionResults]
    zones: list[ZoneResults]


class TopicOut(BaseModel):
    topic: Topic
    answers: int
    satisfied: float | None
    average: float | None


class SummaryOut(BaseModel):
    date_from: date = Field(serialization_alias="from")
    date_to: date = Field(serialization_alias="to")
    responses: int
    threshold: int
    topics: list[TopicOut]
    open: list[SurveyRow]
