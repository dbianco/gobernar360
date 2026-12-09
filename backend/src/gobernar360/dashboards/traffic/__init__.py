"""Traffic dashboard: road incidents, where they happen, and how many fines are made a month."""

from fastapi import APIRouter

from gobernar360.dashboards.registry import DashboardModule
from gobernar360.dashboards.traffic import (
    datasets,
    digest,
    export,
    fines_router,
    geography,
    imports,
    incidents_router,
    report,
    summary,
)
from gobernar360.dashboards.traffic.access import KEY

router = APIRouter()
router.include_router(summary.router)
router.include_router(incidents_router.router)
router.include_router(fines_router.router)
router.include_router(export.router)

module = DashboardModule(
    key=KEY,
    name="Tránsito",
    router=router,
    get_summary=summary.get_summary,
    indicators=summary.INDICATORS,
    report_tables=report.report_tables,
    get_digest=digest.get_digest,
    importable=(imports.FINES,),
    located=(geography.incidents,),
    datasets=datasets.DATASETS,
)
