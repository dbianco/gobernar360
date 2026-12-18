"""The summary and the indicators of the communication dashboard (filled in by the next task)."""

from datetime import date

from gobernar360.dashboards.registry import IndicatorDefinition, SummaryIndicator
from gobernar360.platform.access import RequestContext

INDICATORS: tuple[IndicatorDefinition, ...] = ()


def get_summary(ctx: RequestContext, on: date) -> list[SummaryIndicator]:
    return []
