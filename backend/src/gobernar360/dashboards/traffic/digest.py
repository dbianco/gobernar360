"""What traffic tells the weekly digest: how many incidents, never where nor whose."""

from datetime import date

from gobernar360.dashboards.traffic.geography import between
from gobernar360.dashboards.traffic.summary import toll
from gobernar360.platform.access import RequestContext
from gobernar360.platform.texts import text


def get_digest(ctx: RequestContext, first: date, last: date) -> list[str]:
    week = toll(ctx, between(first, last))
    return [text("digest.traffic.incidents", **week.model_dump())] if week.incidents else []
