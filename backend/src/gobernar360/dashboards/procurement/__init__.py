"""Purchases dashboard: tenders, price comparisons and direct purchases, from the need to the
last payment, with the model and the codes of the Open Contracting Data Standard."""

from fastapi import APIRouter

from gobernar360.dashboards.procurement import (
    alerts,
    awards_router,
    contracts_router,
    export,
    public,
    report,
    settings_router,
    subjects,
    summary,
    tenders_router,
)
from gobernar360.dashboards.procurement.access import KEY
from gobernar360.dashboards.registry import DashboardModule

router = APIRouter()
router.include_router(tenders_router.router)
router.include_router(awards_router.router)
router.include_router(contracts_router.router)
router.include_router(settings_router.router)
router.include_router(summary.router)
router.include_router(export.router)

module = DashboardModule(
    key=KEY,
    name="Compras",
    router=router,
    get_summary=summary.get_summary,
    indicators=summary.INDICATORS,
    report_tables=report.report_tables,
    alert_kinds=(alerts.TENDER_CLOSING,),
    get_alerts=alerts.get_alerts,
    linkable=(subjects.LINKABLE,),
    needs=subjects.needs,
    public_content=public.CONTENT,
)
