"""Achievements. Reading needs viewer access; writing, editor access."""

import uuid
from datetime import date

from fastapi import APIRouter

from gobernar360.core.errors import validation_error
from gobernar360.dashboards.communication import achievements
from gobernar360.dashboards.communication.access import Editor, Viewer
from gobernar360.dashboards.communication.models import Achievement, Post
from gobernar360.dashboards.communication.posts_router import present as present_posts
from gobernar360.dashboards.communication.schemas import (
    AchievementOut,
    DismissIn,
    LinksIn,
    ManualIn,
    PostOut,
)
from gobernar360.platform.api_types import Year
from gobernar360.platform.clock import Today
from gobernar360.platform.tenant_crud import create_entity, delete_entity, get_or_404

router = APIRouter()


@router.get("/achievements")
def list_achievements(ctx: Viewer, today: Today, year: Year | None = None) -> list[AchievementOut]:
    year = year or today.year
    return achievements.listing(ctx, date(year, 1, 1), min(date(year, 12, 31), today))


@router.post("/achievements", status_code=201)
def register_achievement(payload: ManualIn, ctx: Editor, today: Today) -> AchievementOut:
    if payload.occurred_on > today:
        raise validation_error("occurred_on is in the future.")
    row = Achievement(
        source_kind=achievements.MANUAL,
        ref=str(uuid.uuid4()),
        title=payload.title,
        occurred_on=payload.occurred_on,
        state=achievements.OPEN,
    )
    create_entity(ctx, row, payload.model_dump())
    return achievements.present(ctx, [row])[0]


@router.post("/achievements/dismiss")
def dismiss_achievement(payload: DismissIn, ctx: Editor, today: Today) -> AchievementOut:
    row = achievements.dismiss(ctx, payload.source_kind, payload.ref, payload.reason, today)
    return achievements.present(ctx, [row])[0]


@router.post("/achievements/{achievement_id}/restore")
def restore_achievement(achievement_id: uuid.UUID, ctx: Editor) -> AchievementOut:
    row = achievements.restore(ctx, get_or_404(ctx, Achievement, achievement_id))
    return achievements.present(ctx, [row])[0]


@router.delete("/achievements/{achievement_id}", status_code=204)
def delete_achievement(achievement_id: uuid.UUID, ctx: Editor) -> None:
    row = get_or_404(ctx, Achievement, achievement_id)
    achievements.refuse_if_derived(row)
    delete_entity(ctx, row)


@router.put("/posts/{post_id}/achievements")
def link_post(post_id: uuid.UUID, payload: LinksIn, ctx: Editor, today: Today) -> PostOut:
    post = get_or_404(ctx, Post, post_id)
    achievements.link(
        ctx, post, [(item.source_kind, item.ref) for item in payload.achievements], today
    )
    return present_posts(ctx, [post])[0]
