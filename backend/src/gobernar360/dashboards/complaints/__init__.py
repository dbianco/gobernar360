"""Complaints dashboard: every complaint a resident makes, followed from reception until it
is solved, with a service clock in business days."""

from fastapi import APIRouter

from gobernar360.dashboards.complaints import (
    complaints_router,
    digest,
    export,
    geography,
    intake,
    parameters_router,
    subjects,
    summary,
)
from gobernar360.dashboards.complaints.access import KEY
from gobernar360.dashboards.complaints.lifecycle import NOTICE_KINDS
from gobernar360.dashboards.registry import DashboardModule

router = APIRouter()
router.include_router(parameters_router.router)
router.include_router(complaints_router.router)
router.include_router(summary.router)
router.include_router(export.router)

module = DashboardModule(
    key=KEY,
    name="Reclamos",
    router=router,
    get_summary=summary.get_summary,
    indicators=summary.INDICATORS,
    notice_kinds=tuple(NOTICE_KINDS.values()),
    get_digest=digest.get_digest,
    linkable=subjects.LINKABLE,
    located=(geography.complaints,),
    public_router=intake.router,
    resident_router=intake.resident_router,
)
