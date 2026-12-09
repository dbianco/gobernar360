"""Keeping the published offers up to date (`public.py` says what is shown of them)."""

from gobernar360.dashboards.jobs.access import KEY
from gobernar360.platform import publication
from gobernar360.platform.access import RequestContext


def refresh(ctx: RequestContext) -> None:
    """After an offer or how to apply changed, in the same transaction. Who applies is in nothing
    that is published. One whose last day passes is taken out every day, with the snapshots."""
    publication.refresh_content(ctx, KEY)
