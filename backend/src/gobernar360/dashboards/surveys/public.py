"""Answering a survey, which anybody can do (`platform.public_door`).

An open survey is shown to whoever has its address, and to everybody if it is listed. Nothing that
was answered is ever shown here. One answer per browser is a courtesy: who wants to answer twice
can, and the limits only stop many from the same place.
"""

import uuid
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from gobernar360.core.config import get_settings
from gobernar360.core.errors import (
    already_answered,
    not_found,
    submission_refused,
    too_many_answers,
    validation_error,
)
from gobernar360.core.security import hash_token
from gobernar360.dashboards.surveys.access import KEY
from gobernar360.dashboards.surveys.models import (
    MAX_RATING,
    OPEN,
    RATING,
    Answer,
    Survey,
    SurveyDevice,
    SurveyResponse,
)
from gobernar360.dashboards.surveys.schemas import MAX_QUESTIONS, Kind, OptionOut
from gobernar360.platform.api_types import OrmModel
from gobernar360.platform.clock import Now, Today
from gobernar360.platform.geo import zones
from gobernar360.platform.geo.models import Zone, ZoneVersion
from gobernar360.platform.public_door import Visit, visitor_of
from gobernar360.platform.public_router import limit_rate
from gobernar360.platform.visitor_limit import Limit, count

router = APIRouter(dependencies=[Depends(limit_rate)])

Visitor = Annotated[Visit, Depends(visitor_of(KEY), scope="function")]


class ListedOut(OrmModel):
    code: str
    title: str
    closes_on: date | None


class PublicQuestion(OrmModel):
    id: uuid.UUID
    kind: Kind
    text: str
    options: list[OptionOut]


class ZoneOut(OrmModel):
    id: uuid.UUID
    name: str


class PublicSurvey(BaseModel):
    slug: str
    # Of the municipality.
    name: str
    title: str
    intro: str
    closes_on: date | None
    questions: list[PublicQuestion]
    # Empty when it does not ask where they live, or the municipality has drawn none.
    zones: list[ZoneOut]


class AnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: uuid.UUID
    rating: Annotated[int, Field(ge=1, le=MAX_RATING)] | None = None
    option_id: uuid.UUID | None = None


class ResponseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # None is compulsory, but something has to be answered.
    answers: Annotated[list[AnswerIn], Field(min_length=1, max_length=MAX_QUESTIONS)]
    zone_id: uuid.UUID | None = None
    # A number the browser made up for itself.
    device: Annotated[str, StringConstraints(min_length=16, max_length=64)]
    # Not for people, who do not see it.
    website: Annotated[str, StringConstraints(max_length=500)] = ""

    @model_validator(mode="after")
    def once_each(self) -> "ResponseIn":
        if len({answer.question_id for answer in self.answers}) < len(self.answers):
            raise ValueError("a question is answered once")
        return self


def _answerable(today: date):
    return (Survey.state == OPEN, func.coalesce(Survey.closes_on >= today, True))


def _zones(visit: Visit) -> list[Zone]:
    return list(
        visit.ctx.db.scalars(
            select(Zone)
            .where(Zone.id.in_(select(ZoneVersion.zone_id).where(zones.is_current())))
            .order_by(func.unaccent(Zone.name), Zone.id)
        )
    )


@router.get("")
def list_open(visit: Visitor, today: Today) -> list[ListedOut]:
    """Those the municipality shows on its page."""
    return visit.ctx.db.scalars(
        select(Survey)
        .where(*_answerable(today), Survey.is_listed)
        .order_by(Survey.opened_at.desc(), Survey.id)
    ).all()


@router.get("/{code}")
def get_survey(visit: Visitor, today: Today, code: str) -> PublicSurvey:
    survey = visit.ctx.db.scalar(select(Survey).where(Survey.code == code, *_answerable(today)))
    if survey is None:
        raise not_found()
    return PublicSurvey(
        slug=visit.slug,
        name=visit.name,
        title=survey.title,
        intro=survey.intro,
        closes_on=survey.closes_on,
        questions=[PublicQuestion.model_validate(question) for question in survey.questions],
        zones=[ZoneOut.model_validate(zone) for zone in _zones(visit)] if survey.asks_zone else [],
    )


def _limits() -> tuple[Limit, ...]:
    settings = get_settings()
    day = timedelta(days=1)
    return (
        Limit(settings.survey_answers_per_address, day, by_address=True),
        Limit(settings.survey_answers_per_municipality, day, by_address=False),
    )


def _checked(survey: Survey, payload: ResponseIn) -> list[Answer]:
    """The answers, if each is one its question takes."""
    questions = {question.id: question for question in survey.questions}
    answers = []
    for given in payload.answers:
        question = questions.get(given.question_id)
        if question is None:
            raise validation_error("question_id is not of this survey.")
        if question.kind == RATING:
            right = given.rating is not None and given.option_id is None
        else:
            right = given.rating is None and given.option_id in {o.id for o in question.options}
        if not right:
            raise validation_error("That is not an answer its question takes.")
        answers.append(
            Answer(question_id=question.id, rating=given.rating, option_id=given.option_id)
        )
    return answers


@router.post("/{code}/responses", status_code=204)
def respond(payload: ResponseIn, visit: Visitor, now: Now, today: Today, code: str) -> None:
    if payload.website:
        raise submission_refused()
    db, municipality_id = visit.ctx.db, visit.ctx.municipality_id
    # Closing it waits for those who are answering.
    survey = db.scalar(
        select(Survey).where(Survey.code == code, *_answerable(today)).with_for_update(read=True)
    )
    if survey is None:
        raise not_found()
    answers = _checked(survey, payload)
    if payload.zone_id is not None and (
        not survey.asks_zone or payload.zone_id not in {zone.id for zone in _zones(visit)}
    ):
        raise validation_error("zone_id is not one of the zones offered.")
    new_device = db.scalar(
        insert(SurveyDevice)
        .values(
            municipality_id=municipality_id,
            survey_id=survey.id,
            device_hash=hash_token(f"{survey.id}:{payload.device}"),
        )
        .on_conflict_do_nothing(index_elements=["survey_id", "device_hash"])
        .returning(SurveyDevice.id)
    )
    if new_device is None:
        raise already_answered()
    count(visit, KEY, now, _limits(), too_many_answers)
    response = SurveyResponse(
        municipality_id=municipality_id,
        survey_id=survey.id,
        answered_on=today,
        zone_id=payload.zone_id,
    )
    db.add(response)
    db.flush()
    for answer in answers:
        answer.municipality_id, answer.response_id = municipality_id, response.id
    db.add_all(answers)
