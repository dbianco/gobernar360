"""What residents answered, added up. Nobody sees one answer: not even who made the survey.

The same rule as the map's (`geo.suppression`) hides the zones with few answers, here from
everybody, because somebody may know who answered in a small one.
"""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import date, timedelta

from sqlalchemy import case, func, select

from gobernar360.dashboards.surveys.models import (
    MAX_RATING,
    RATING,
    SATISFIED_FROM,
    TOPICS,
    Answer,
    Question,
    Survey,
    SurveyResponse,
)
from gobernar360.dashboards.surveys.schemas import (
    BarOut,
    QuestionResults,
    ResultsOut,
    TopicOut,
    ZoneRating,
    ZoneResults,
)
from gobernar360.platform import municipality_settings
from gobernar360.platform.access import RequestContext
from gobernar360.platform.geo import zones
from gobernar360.platform.geo.models import Zone, ZoneVersion
from gobernar360.platform.geo.suppression import hidden_cells

# Figures of a day are of the year before it: surveys are not made every month.
WINDOW = timedelta(days=365)

_SATISFIED = func.count(case((Answer.rating >= SATISFIED_FROM, 1)))


def threshold(ctx: RequestContext) -> int:
    return municipality_settings.small_zone_threshold(ctx.db, ctx.municipality_id)


def share(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def count_responses(ctx: RequestContext, surveys: Sequence[Survey]) -> dict[uuid.UUID, int]:
    counts = ctx.db.execute(
        select(SurveyResponse.survey_id, func.count())
        .where(SurveyResponse.survey_id.in_([survey.id for survey in surveys]))
        .group_by(SurveyResponse.survey_id)
    )
    return {survey.id: 0 for survey in surveys} | {key: count for key, count in counts}


def _question(question: Question, counts: dict[int | uuid.UUID, int]) -> QuestionResults:
    answers = sum(counts.values())
    if question.kind == RATING:
        # The best first, as they are usually read.
        keys = [(rating, rating, None) for rating in range(MAX_RATING, 0, -1)]
    else:
        keys = [(option.id, None, option.text) for option in question.options]
    is_rating = question.kind == RATING
    return QuestionResults(
        id=question.id,
        kind=question.kind,
        text=question.text,
        topic=question.topic,
        answers=answers,
        bars=[
            BarOut(
                rating=rating,
                text=text,
                count=counts.get(key, 0),
                share=share(counts.get(key, 0), answers),
            )
            for key, rating, text in keys
        ],
        average=round(sum(key * count for key, count in counts.items()) / answers, 2)
        if is_rating and answers
        else None,
        satisfied=share(
            sum(count for key, count in counts.items() if key >= SATISFIED_FROM), answers
        )
        if is_rating
        else None,
    )


def _by_zone(ctx: RequestContext, survey: Survey, least: int) -> list[ZoneResults]:
    """Every zone there is, the ones retired since that somebody chose, and who did not say."""
    responses = {
        zone_id: count
        for zone_id, count in ctx.db.execute(
            select(SurveyResponse.zone_id, func.count())
            .where(SurveyResponse.survey_id == survey.id)
            .group_by(SurveyResponse.zone_id)
        )
    }
    current = select(ZoneVersion.zone_id).where(zones.is_current())
    chosen = [zone_id for zone_id in responses if zone_id is not None]
    named = ctx.db.execute(
        select(Zone.id, Zone.name)
        .where(Zone.id.in_(current) | Zone.id.in_(chosen))
        .order_by(func.unaccent(Zone.name), Zone.id)
    ).all()
    cells = [*((zone_id, name) for zone_id, name in named), (None, None)]

    rated: dict[uuid.UUID, dict[uuid.UUID | None, tuple[int, int]]] = defaultdict(dict)
    for question_id, zone_id, answers, satisfied in ctx.db.execute(
        select(Answer.question_id, SurveyResponse.zone_id, func.count(), _SATISFIED)
        .join(SurveyResponse, SurveyResponse.id == Answer.response_id)
        .where(SurveyResponse.survey_id == survey.id, Answer.rating.is_not(None))
        .group_by(Answer.question_id, SurveyResponse.zone_id)
    ):
        rated[question_id][zone_id] = (answers, satisfied)

    counts = [responses.get(zone_id, 0) for zone_id, _ in cells]
    hidden = hidden_cells(counts, least)
    results = [
        ZoneResults(zone=name, responses=None if index in hidden else counts[index], ratings=[])
        for index, (_, name) in enumerate(cells)
    ]
    for question in survey.questions:
        if question.kind != RATING:
            continue
        figures = [rated[question.id].get(zone_id, (0, 0)) for zone_id, _ in cells]
        # Not everybody answers every question, so each has its own small counts.
        few = hidden | hidden_cells([answers for answers, _ in figures], least)
        for index, (answers, satisfied) in enumerate(figures):
            shown = index not in few
            results[index].ratings.append(
                ZoneRating(
                    question_id=question.id,
                    answers=answers if shown else None,
                    satisfied=share(satisfied, answers) if shown else None,
                )
            )
    return results


def results_of(ctx: RequestContext, survey: Survey) -> ResultsOut:
    least = threshold(ctx)
    responses = count_responses(ctx, [survey])[survey.id]
    enough = responses >= least
    counts: dict[uuid.UUID, dict[int | uuid.UUID, int]] = defaultdict(dict)
    if enough:
        for question_id, rating, option_id, count in ctx.db.execute(
            select(Answer.question_id, Answer.rating, Answer.option_id, func.count())
            .join(SurveyResponse, SurveyResponse.id == Answer.response_id)
            .where(SurveyResponse.survey_id == survey.id)
            .group_by(Answer.question_id, Answer.rating, Answer.option_id)
        ):
            counts[question_id][option_id if rating is None else rating] = count
    return ResultsOut(
        responses=responses,
        threshold=least,
        enough=enough,
        questions=[_question(question, counts[question.id]) for question in survey.questions]
        if enough
        else [],
        zones=_by_zone(ctx, survey, least) if enough and survey.asks_zone else [],
    )


def in_window(day: date):
    return SurveyResponse.answered_on.between(day - WINDOW + timedelta(days=1), day)


def responses_until(ctx: RequestContext, day: date) -> int:
    return ctx.db.scalar(select(func.count(SurveyResponse.id)).where(in_window(day)))


def topics_until(ctx: RequestContext, day: date) -> list[TopicOut]:
    """How satisfied residents were with each service in the year up to a day, in every survey
    that asked. A service with few answers has no figure."""
    least = threshold(ctx)
    found = {
        topic: (answers, satisfied, average)
        for topic, answers, satisfied, average in ctx.db.execute(
            select(Question.topic, func.count(), _SATISFIED, func.avg(Answer.rating))
            .select_from(Answer)
            .join(Question, Question.id == Answer.question_id)
            .join(SurveyResponse, SurveyResponse.id == Answer.response_id)
            .where(Question.topic.is_not(None), in_window(day))
            .group_by(Question.topic)
        )
    }
    return [
        TopicOut(
            topic=topic,
            answers=found[topic][0],
            satisfied=share(found[topic][1], found[topic][0]) if found[topic][0] >= least else None,
            average=round(float(found[topic][2]), 2) if found[topic][0] >= least else None,
        )
        for topic in TOPICS
        if topic in found
    ]
