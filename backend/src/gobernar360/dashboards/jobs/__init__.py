"""Jobs dashboard: what local employers offer, who applies, and how it goes."""

from fastapi import APIRouter

from gobernar360.dashboards.jobs import (
    applicants_router,
    export,
    offers_router,
    public,
    report,
    settings_router,
    summary,
)
from gobernar360.dashboards.jobs.access import KEY
from gobernar360.dashboards.registry import DashboardModule

router = APIRouter()
router.include_router(summary.router)
router.include_router(offers_router.router)
router.include_router(applicants_router.router)
router.include_router(settings_router.router)
router.include_router(export.router)

module = DashboardModule(
    key=KEY,
    name="Empleo",
    router=router,
    get_summary=summary.get_summary,
    indicators=summary.INDICATORS,
    report_tables=report.report_tables,
    get_digest=report.get_digest,
    public_content=public.CONTENT,
    needs=public.needs,
)
