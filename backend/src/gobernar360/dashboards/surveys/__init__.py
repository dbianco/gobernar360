"""Surveys dashboard: what residents think of the services, asked with a link or on the public page
and followed as indicators."""

from fastapi import APIRouter

from gobernar360.dashboards.registry import DashboardModule
from gobernar360.dashboards.surveys import digest, public, summary, surveys_router
from gobernar360.dashboards.surveys.access import KEY

router = APIRouter()
router.include_router(summary.router)
router.include_router(surveys_router.router)

module = DashboardModule(
    key=KEY,
    name="Encuestas",
    router=router,
    get_summary=summary.get_summary,
    indicators=summary.INDICATORS,
    get_digest=digest.get_digest,
    public_router=public.router,
)
