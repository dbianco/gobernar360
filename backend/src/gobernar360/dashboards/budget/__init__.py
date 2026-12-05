"""Budget dashboard: the municipality's budget, its monthly execution and what is published."""

from fastapi import APIRouter

from gobernar360.dashboards.budget import (
    budgets_router,
    classifications_router,
    export,
    imports,
    public,
    report,
    subjects,
    summary,
)
from gobernar360.dashboards.budget.access import KEY
from gobernar360.dashboards.registry import DashboardModule

router = APIRouter()
router.include_router(classifications_router.router)
router.include_router(budgets_router.router)
router.include_router(summary.router)
router.include_router(export.router)

module = DashboardModule(
    key=KEY,
    name="Presupuesto",
    router=router,
    get_summary=summary.get_summary,
    indicators=summary.INDICATORS,
    report_tables=report.report_tables,
    linkable=(subjects.LINKABLE,),
    public_content=public.CONTENT,
    importable=imports.IMPORTABLE,
)
