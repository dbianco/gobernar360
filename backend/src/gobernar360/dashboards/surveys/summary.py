"""How satisfied residents are, from every survey, and the surveys being answered."""

from datetime import date, timedelta

from fastapi import APIRouter
from sqlalchemy import func, select

from gobernar360.dashboards.registry import IndicatorDefinition, SummaryIndicator
from gobernar360.dashboards.surveys import results
from gobernar360.dashboards.surveys.access import Viewer
from gobernar360.dashboards.surveys.models import OPEN, Survey, SurveyResponse
from gobernar360.dashboards.surveys.schemas import SummaryOut
from gobernar360.dashboards.surveys.surveys_router import row
from gobernar360.platform.access import RequestContext
from gobernar360.platform.clock import Today

router = APIRouter()

# By the topics of `models.TOPICS`.
NAMES = {
    "general": "Conformes con la gestión en general",
    "cleaning": "Conformes con la limpieza y la recolección",
    "lighting": "Conformes con el alumbrado",
    "streets": "Conformes con las calles",
    "parks": "Conformes con plazas y espacios verdes",
    "safety": "Conformes con la seguridad",
    "health": "Conformes con la salud municipal",
    "attention": "Conformes con la atención al vecino",
}
# An answer keeps its day, so what a past month would have shown can be worked out.
INDICATORS = (
    *(
        IndicatorDefinition(
            f"surveys.satisfied_{topic}",
            "ratio",
            reconstructible=True,
            name=name,
            aggregate=True,
        )
        for topic, name in NAMES.items()
    ),
    IndicatorDefinition(
        "surveys.responses", reconstructible=True, name="Encuestas contestadas", aggregate=True
    ),
)


@router.get("/summary")
def get_dashboard_summary(ctx: Viewer, today: Today) -> SummaryOut:
    """Of the year up to today."""
    open_now = ctx.db.scalars(
        select(Survey)
        .where(Survey.state == OPEN, func.coalesce(Survey.closes_on >= today, True))
        .order_by(Survey.opened_at.desc(), Survey.id)
    ).all()
    counts = results.count_responses(ctx, open_now)
    return SummaryOut(
        date_from=today - results.WINDOW + timedelta(days=1),
        date_to=today,
        responses=results.responses_until(ctx, today),
        threshold=results.threshold(ctx),
        topics=results.topics_until(ctx, today),
        open=[row(survey, today, counts[survey.id]) for survey in open_now],
    )


def get_summary(ctx: RequestContext, today: date) -> list[SummaryIndicator]:
    """Indicators of the year up to a day: of the services somebody was asked about."""
    answered = select(SurveyResponse.id).where(SurveyResponse.answered_on <= today)
    if ctx.db.scalar(answered.limit(1)) is None:
        return []
    return [
        *(
            SummaryIndicator(f"surveys.satisfied_{topic.topic}", topic.satisfied, "ratio")
            for topic in results.topics_until(ctx, today)
        ),
        SummaryIndicator("surveys.responses", results.responses_until(ctx, today)),
    ]
