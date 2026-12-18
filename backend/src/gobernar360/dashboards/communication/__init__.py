"""Communication dashboard: what the municipality and the mayor post, and what is left to tell."""

from fastapi import APIRouter

from gobernar360.dashboards.communication import (
    accounts_router,
    achievements_router,
    export,
    imports,
    posts_router,
    summary,
)
from gobernar360.dashboards.communication.access import KEY
from gobernar360.dashboards.registry import DashboardModule

router = APIRouter()
router.include_router(summary.router)
router.include_router(accounts_router.router)
router.include_router(posts_router.router)
router.include_router(achievements_router.router)
router.include_router(export.router)

module = DashboardModule(
    key=KEY,
    name="Comunicación",
    router=router,
    get_summary=summary.get_summary,
    indicators=summary.INDICATORS,
    importable=(imports.POSTS,),
)
