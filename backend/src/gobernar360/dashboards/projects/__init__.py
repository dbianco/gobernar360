"""Projects dashboard: government plan, projects, milestones and strategic indicators."""

from fastapi import APIRouter

from gobernar360.dashboards.projects import (
    achievements,
    alerts,
    digest,
    export,
    geography,
    headline,
    imports,
    parameters_router,
    plan_router,
    projects_router,
    public,
    report,
    subjects,
    summary,
)
from gobernar360.dashboards.projects.access import KEY
from gobernar360.dashboards.registry import DashboardModule

router = APIRouter()
router.include_router(parameters_router.router)
router.include_router(projects_router.router)
router.include_router(plan_router.router)
router.include_router(summary.router)
router.include_router(export.router)

module = DashboardModule(
    key=KEY,
    name="Proyectos",
    router=router,
    get_summary=headline.get_summary,
    indicators=summary.INDICATORS,
    importable=(imports.PROJECTS,),
    report_tables=report.report_tables,
    alert_kinds=(alerts.MILESTONE_OVERDUE,),
    get_alerts=alerts.get_alerts,
    get_digest=digest.get_digest,
    achievements=achievements.projects_finished,
    linkable=subjects.LINKABLE,
    located=(geography.projects,),
    public_content=public.CONTENT,
)
