"""The dashboard's indicators for the general overview: those of the projects and the plan's."""

from datetime import date

from gobernar360.dashboards.projects.plan import plan_of
from gobernar360.dashboards.projects.summary import PLAN_PROGRESS, latest_term, of_projects
from gobernar360.dashboards.registry import SummaryIndicator
from gobernar360.platform.access import RequestContext


def get_summary(ctx: RequestContext, today: date) -> list[SummaryIndicator]:
    """Of the most recent term. A plan nothing measures yet has no progress to show."""
    term = latest_term(ctx)
    if term is None:
        return []
    progress = plan_of(ctx, term, today).progress
    plan = [] if progress is None else [SummaryIndicator(PLAN_PROGRESS, progress, "percent")]
    return [*of_projects(ctx, today), *plan]
