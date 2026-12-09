"""What the surveys tell the weekly digest."""

from datetime import date

from sqlalchemy import func, select

from gobernar360.dashboards.surveys.models import SurveyResponse
from gobernar360.platform.access import RequestContext
from gobernar360.platform.texts import text


def get_digest(ctx: RequestContext, first: date, last: date) -> list[str]:
    answers = ctx.db.scalar(
        select(func.count(SurveyResponse.id)).where(SurveyResponse.answered_on.between(first, last))
    )
    return [text("digest.surveys.answers", count=answers)] if answers else []
