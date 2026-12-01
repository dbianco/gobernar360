"""The maps dashboard has no figures for the overview."""

from datetime import date

from gobernar360.dashboards.registry import SummaryIndicator
from gobernar360.platform.access import RequestContext


def get_summary(ctx: RequestContext, today: date) -> list[SummaryIndicator]:
    return []
