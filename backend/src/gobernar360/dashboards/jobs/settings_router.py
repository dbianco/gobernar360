"""What the public page tells whoever wants to apply."""

from fastapi import APIRouter
from sqlalchemy import select

from gobernar360.dashboards.jobs import publishing
from gobernar360.dashboards.jobs.access import Admin, Viewer
from gobernar360.dashboards.jobs.models import JobsSettings
from gobernar360.dashboards.jobs.schemas import SettingsIn, SettingsOut
from gobernar360.platform.access import RequestContext
from gobernar360.platform.tenant_crud import create_entity, update_entity

router = APIRouter()


def how_to_apply(ctx: RequestContext) -> str:
    return ctx.db.scalar(select(JobsSettings.how_to_apply)) or ""


@router.get("/settings")
def get_settings(ctx: Viewer) -> SettingsOut:
    return SettingsOut(how_to_apply=how_to_apply(ctx))


@router.put("/settings")
def save_settings(payload: SettingsIn, ctx: Admin) -> SettingsOut:
    settings = ctx.db.scalar(select(JobsSettings))
    changes = payload.model_dump()
    if settings is None:
        create_entity(ctx, JobsSettings(**changes), changes)
    else:
        update_entity(ctx, settings, changes)
    publishing.refresh(ctx)
    return SettingsOut(**changes)
