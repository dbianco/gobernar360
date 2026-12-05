"""How the municipality buys: who it is in open data and when it is told a call closes."""

from fastapi import APIRouter
from sqlalchemy import select

from gobernar360.dashboards.procurement.access import KEY, Admin, Viewer
from gobernar360.dashboards.procurement.models import Settings
from gobernar360.dashboards.procurement.processes import settings_of
from gobernar360.dashboards.procurement.schemas import SettingsIn, SettingsOut
from gobernar360.platform import publication
from gobernar360.platform.tenant_crud import create_entity, update_entity

router = APIRouter()


@router.get("/settings")
def get_settings(ctx: Viewer) -> SettingsOut:
    return SettingsOut.model_validate(settings_of(ctx))


@router.put("/settings")
def set_settings(payload: SettingsIn, ctx: Admin) -> SettingsOut:
    fields = payload.model_dump()
    settings = ctx.db.scalar(select(Settings).with_for_update())
    if settings is None:
        settings = create_entity(ctx, Settings(**fields), fields)
    else:
        update_entity(ctx, settings, fields)
    publication.refresh_content(ctx, KEY)
    return SettingsOut.model_validate(settings)
