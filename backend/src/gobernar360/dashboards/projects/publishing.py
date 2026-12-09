"""Keeping the published plan up to date (`public.py` says what it shows)."""

from gobernar360.dashboards.projects.access import KEY
from gobernar360.platform import publication
from gobernar360.platform.access import RequestContext


def refresh(ctx: RequestContext) -> None:
    """After anything the plan is made of changed, in the same transaction. What changes by itself
    (a date that passes, an indicator of another dashboard or its target) is written again every
    day, with the snapshots."""
    publication.refresh_content(ctx, KEY)
