"""Surveys: writing them, opening them to the residents, closing them, and what they answered.

Reading needs viewer access and writing one, editor; only dashboard administrators open it to
everybody, close it or delete one that was answered. What an open survey asks does not change:
the answers of before and after would not be of the same thing.
"""

import secrets
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Response
from sqlalchemy import and_, delete, func, or_, select

from gobernar360.core.errors import (
    forbidden,
    not_found,
    survey_incomplete,
    survey_not_draft,
    survey_not_open,
    validation_error,
)
from gobernar360.dashboards.surveys import results
from gobernar360.dashboards.surveys.access import KEY, Admin, Editor, Viewer
from gobernar360.dashboards.surveys.models import (
    CLOSED,
    DRAFT,
    OPEN,
    Option,
    Question,
    Survey,
    SurveyDevice,
)
from gobernar360.dashboards.surveys.schemas import (
    ResultsOut,
    SurveyIn,
    SurveyOut,
    SurveyPatch,
    SurveyRow,
)
from gobernar360.platform.access import AccessLevel, RequestContext, effective_level
from gobernar360.platform.audit import apply_audit_fields
from gobernar360.platform.clock import Now, Today
from gobernar360.platform.csv_export import csv_response, safe_text
from gobernar360.platform.listing import Page, PagingParams, SearchText, every_word, page_of
from gobernar360.platform.models import PublicSite
from gobernar360.platform.tenant_crud import (
    create_entity,
    delete_entity,
    get_or_404,
    update_entity,
)

router = APIRouter()

# Without those that look alike: it may be copied from a poster.
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
CODE_LENGTH = 8


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def row(survey: Survey, today, responses: int) -> dict[str, Any]:
    return {
        "id": survey.id,
        "title": survey.title,
        "state": survey.state_on(today),
        "opened_at": survey.opened_at,
        "closed_at": survey.closed_at,
        "closes_on": survey.closes_on,
        "is_listed": survey.is_listed,
        "responses": responses,
    }


def _detail(ctx: RequestContext, survey: Survey, today) -> dict[str, Any]:
    ctx.db.refresh(survey)
    slug = ctx.db.scalar(
        select(PublicSite.slug).where(PublicSite.municipality_id == ctx.municipality_id)
    )
    return row(survey, today, results.count_responses(ctx, [survey])[survey.id]) | {
        "intro": survey.intro,
        "asks_zone": survey.asks_zone,
        "questions": survey.questions,
        "path": f"/p/{slug}/encuestas/{survey.code}" if slug else None,
    }


def _locked(ctx: RequestContext, survey_id: uuid.UUID) -> Survey:
    """One about to change: those who answer it at that moment wait, and so do other changes."""
    survey = ctx.db.scalar(
        select(Survey)
        .where(Survey.id == survey_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if survey is None:
        raise not_found()
    return survey


def _set_questions(ctx: RequestContext, survey: Survey, payload: SurveyIn) -> None:
    """Write them again. Nothing points at those of a draft."""

    def of_the_municipality(entity):
        entity.municipality_id = ctx.municipality_id
        apply_audit_fields(ctx, entity, creating=True)
        return entity

    survey.questions = [
        of_the_municipality(
            Question(
                position=position,
                kind=question.kind,
                text=question.text,
                topic=question.topic,
                options=[
                    of_the_municipality(Option(position=index, text=text))
                    for index, text in enumerate(question.options)
                ],
            )
        )
        for position, question in enumerate(payload.questions)
    ]
    ctx.db.flush()


@router.get("/surveys")
def list_surveys(
    ctx: Viewer,
    today: Today,
    paging: PagingParams,
    q: SearchText = None,
    state: Literal["draft", "open", "closed"] | None = None,
) -> Page[SurveyRow]:
    """The newest first."""
    query = select(Survey).where(*every_word(q, Survey.title))
    over = Survey.closes_on < today
    if state == DRAFT:
        query = query.where(Survey.state == DRAFT)
    elif state == OPEN:
        query = query.where(Survey.state == OPEN, func.coalesce(~over, True))
    elif state == CLOSED:
        query = query.where(or_(Survey.state == CLOSED, and_(Survey.state == OPEN, over)))
    page = page_of(ctx, query.order_by(Survey.created_at.desc(), Survey.id), paging)
    counts = results.count_responses(ctx, page["items"])
    return page | {"items": [row(survey, today, counts[survey.id]) for survey in page["items"]]}


@router.post("/surveys", status_code=201)
def create_survey(payload: SurveyIn, ctx: Editor, today: Today) -> SurveyOut:
    """A draft, which nobody outside sees."""
    survey = Survey(code=new_code(), **payload.model_dump(exclude={"questions"}))
    create_entity(ctx, survey, payload.model_dump(mode="json"))
    _set_questions(ctx, survey, payload)
    return _detail(ctx, survey, today)


@router.get("/surveys/{survey_id}")
def get_survey(survey_id: uuid.UUID, ctx: Viewer, today: Today) -> SurveyOut:
    return _detail(ctx, get_or_404(ctx, Survey, survey_id), today)


@router.put("/surveys/{survey_id}")
def write_survey(survey_id: uuid.UUID, payload: SurveyIn, ctx: Editor, today: Today) -> SurveyOut:
    """The whole draft again."""
    survey = _locked(ctx, survey_id)
    if survey.state != DRAFT:
        raise survey_not_draft()
    update_entity(
        ctx,
        survey,
        payload.model_dump(exclude={"questions"}),
        trace=payload.model_dump(mode="json"),
    )
    _set_questions(ctx, survey, payload)
    return _detail(ctx, survey, today)


def _check_last_day(survey: Survey, today) -> None:
    if survey.closes_on is not None and survey.closes_on < today:
        raise validation_error("Its last day has already passed.")


@router.patch("/surveys/{survey_id}")
def update_survey(
    survey_id: uuid.UUID, payload: SurveyPatch, ctx: Admin, today: Today
) -> SurveyOut:
    """Change until when it can be answered, or whether the public page shows it, while open."""
    survey = _locked(ctx, survey_id)
    if survey.state_on(today) != OPEN:
        raise survey_not_open()
    update_entity(ctx, survey, payload.model_dump(exclude_unset=True))
    _check_last_day(survey, today)
    return _detail(ctx, survey, today)


@router.post("/surveys/{survey_id}/opening")
def open_survey(survey_id: uuid.UUID, ctx: Admin, now: Now, today: Today) -> SurveyOut:
    """From now on anybody with its address can answer it, and what it asks is fixed."""
    survey = _locked(ctx, survey_id)
    if survey.state != DRAFT:
        raise survey_not_draft()
    if not survey.questions:
        raise survey_incomplete()
    _check_last_day(survey, today)
    update_entity(ctx, survey, {"state": OPEN, "opened_at": now})
    return _detail(ctx, survey, today)


@router.post("/surveys/{survey_id}/closing")
def close_survey(survey_id: uuid.UUID, ctx: Admin, now: Now, today: Today) -> SurveyOut:
    """For good: asking the same again is another survey (`copy_survey`)."""
    survey = _locked(ctx, survey_id)
    if survey.state_on(today) != OPEN:
        raise survey_not_open()
    update_entity(ctx, survey, {"state": CLOSED, "closed_at": now})
    # It only stopped somebody from answering twice.
    ctx.db.execute(delete(SurveyDevice).where(SurveyDevice.survey_id == survey.id))
    return _detail(ctx, survey, today)


@router.post("/surveys/{survey_id}/copies", status_code=201)
def copy_survey(survey_id: uuid.UUID, ctx: Editor, today: Today) -> SurveyOut:
    """A draft that asks the same, to repeat it."""
    original = get_or_404(ctx, Survey, survey_id)
    payload = SurveyIn(
        title=original.title,
        intro=original.intro,
        is_listed=original.is_listed,
        asks_zone=original.asks_zone,
        questions=[
            {
                "kind": question.kind,
                "text": question.text,
                "topic": question.topic,
                "options": [option.text for option in question.options],
            }
            for question in original.questions
        ],
    )
    return create_survey(payload, ctx, today)


@router.delete("/surveys/{survey_id}", status_code=204)
def delete_survey(survey_id: uuid.UUID, ctx: Editor) -> None:
    """With its answers, if it has them, which only a dashboard administrator can do."""
    survey = _locked(ctx, survey_id)
    if survey.state != DRAFT and effective_level(ctx.db, ctx.membership, KEY) < AccessLevel.ADMIN:
        raise forbidden()
    delete_entity(ctx, survey)


@router.get("/surveys/{survey_id}/results")
def get_results(survey_id: uuid.UUID, ctx: Viewer) -> ResultsOut:
    return results.results_of(ctx, get_or_404(ctx, Survey, survey_id))


@router.get("/surveys/{survey_id}/results.csv")
def export_results(survey_id: uuid.UUID, ctx: Viewer) -> Response:
    """How many gave each answer."""
    found = results.results_of(ctx, get_or_404(ctx, Survey, survey_id))
    rows = [
        (
            safe_text(question.text),
            bar.rating if bar.text is None else safe_text(bar.text),
            bar.count,
            "" if bar.share is None else f"{bar.share * 100:.1f}",
        )
        for question in found.questions
        for bar in question.bars
    ]
    return csv_response("survey-results.csv", ("question", "answer", "count", "percent"), rows)
