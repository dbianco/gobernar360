"""Achievements of the administration and the posts that told them.

A candidate offered by the dashboards has no row until somebody links it to a post or dismisses
it; then it gets one, with its title as it was, so that renaming the source later changes
nothing. Whether it was told is never stored: it is told when a post is linked to it.
"""

import uuid
from datetime import date, timedelta

from sqlalchemy import delete, func, select, text

from gobernar360.core.errors import (
    achievement_dismissed,
    achievement_told,
    achievement_unknown,
    conflict,
)
from gobernar360.dashboards.communication.models import (
    Account,
    Achievement,
    Post,
    PostAchievement,
)
from gobernar360.dashboards.communication.schemas import AchievementOut, PostRef
from gobernar360.platform import achievements as platform_achievements
from gobernar360.platform.access import RequestContext
from gobernar360.platform.audit import record_change
from gobernar360.platform.tenant_crud import create_entity, update_entity

MANUAL = "manual"
OPEN, DISMISSED = "open", "dismissed"
# How far back a candidate is looked for when somebody acts on it.
LOOKBACK_YEARS = 10
# What the "told" indicator looks at.
TOLD_DAYS = 90


def _turn(ctx: RequestContext, source_kind: str, ref: str) -> None:
    """Two people acting on the same candidate at once take turns, or both would add it."""
    ctx.db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"communication:{ctx.municipality_id}:{source_kind}:{ref}"},
    )


def _stored(ctx: RequestContext, source_kind: str, ref: str) -> Achievement | None:
    return ctx.db.scalar(
        select(Achievement).where(Achievement.source_kind == source_kind, Achievement.ref == ref)
    )


def materialise(
    ctx: RequestContext, source_kind: str, ref: str, today: date | None = None
) -> Achievement:
    """The row of an achievement, made from its candidate if it has none yet."""
    _turn(ctx, source_kind, ref)
    row = _stored(ctx, source_kind, ref)
    if row is not None:
        return row
    if source_kind == MANUAL:
        raise achievement_unknown()
    last = today or date.today()
    first = date(last.year - LOOKBACK_YEARS, 1, 1)
    found = next(
        (
            candidate
            for candidate in platform_achievements.candidates(ctx, first, last)
            if (candidate.source_kind, candidate.ref) == (source_kind, ref)
        ),
        None,
    )
    if found is None:
        raise achievement_unknown()
    row = Achievement(
        source_kind=source_kind,
        ref=ref,
        title=found.title,
        occurred_on=found.occurred_on,
        dashboard_key=found.dashboard_key,
        state=OPEN,
    )
    with ctx.db.begin_nested():
        create_entity(ctx, row, {"source_kind": source_kind, "ref": ref, "title": found.title})
    return row


def _posts_of(ctx: RequestContext, ids: list[uuid.UUID]) -> dict[uuid.UUID, list[PostRef]]:
    posts: dict[uuid.UUID, list[PostRef]] = {key: [] for key in ids}
    if not ids:
        return posts
    rows = ctx.db.execute(
        select(PostAchievement.achievement_id, Post, Account.label)
        .join(Post, Post.id == PostAchievement.post_id)
        .join(Account, Account.id == Post.account_id)
        .where(PostAchievement.achievement_id.in_(ids))
        .order_by(Post.published_on.desc(), Post.id)
    )
    for achievement_id, post, label in rows:
        posts[achievement_id].append(
            PostRef(id=post.id, url=post.url, account_label=label, published_on=post.published_on)
        )
    return posts


def present(ctx: RequestContext, rows: list[Achievement]) -> list[AchievementOut]:
    posts = _posts_of(ctx, [row.id for row in rows])
    return [_out(row, posts[row.id]) for row in rows]


def _out(row: Achievement, posts: list[PostRef]) -> AchievementOut:
    state = "dismissed" if row.state == DISMISSED else ("told" if posts else "untold")
    return AchievementOut(
        id=row.id,
        source_kind=row.source_kind,
        ref=row.ref,
        title=row.title,
        occurred_on=row.occurred_on,
        dashboard_key=row.dashboard_key,
        state=state,
        dismissed_reason=row.dismissed_reason,
        posts=posts,
    )


def listing(ctx: RequestContext, first: date, last: date) -> list[AchievementOut]:
    """Those stored and those only offered between two days, newest first. `last` is never
    after today, so no month still open counts."""
    stored = list(
        ctx.db.scalars(select(Achievement).where(Achievement.occurred_on.between(first, last)))
    )
    shown = present(ctx, stored)
    # What somebody already acted on keeps the title it had, even if its source says it again.
    known = set(ctx.db.execute(select(Achievement.source_kind, Achievement.ref)).tuples())
    shown += [
        AchievementOut(
            id=None,
            source_kind=candidate.source_kind,
            ref=candidate.ref,
            title=candidate.title,
            occurred_on=candidate.occurred_on,
            dashboard_key=candidate.dashboard_key,
            state="untold",
            dismissed_reason=None,
            posts=[],
        )
        for candidate in platform_achievements.candidates(ctx, first, last)
        if (candidate.source_kind, candidate.ref) not in known
    ]
    return sorted(shown, key=lambda row: (row.occurred_on, row.title), reverse=True)


def told_share(ctx: RequestContext, on: date) -> float | None:
    """Of the achievements of the last days up to one day, not counting those dismissed, how
    many were told."""
    rows = [
        row for row in listing(ctx, on - timedelta(days=TOLD_DAYS), on) if row.state != "dismissed"
    ]
    return None if not rows else sum(row.state == "told" for row in rows) / len(rows)


def link(ctx: RequestContext, post: Post, refs: list[tuple[str, str]], today: date) -> None:
    """Make these the achievements the post tells, replacing the ones it told."""
    wanted: dict[uuid.UUID, Achievement] = {}
    for source_kind, ref in dict.fromkeys(refs):
        row = materialise(ctx, source_kind, ref, today)
        if row.state == DISMISSED:
            raise achievement_dismissed()
        wanted[row.id] = row
    ctx.db.execute(
        delete(PostAchievement).where(
            PostAchievement.post_id == post.id, PostAchievement.achievement_id.not_in(wanted)
        )
    )
    held = set(
        ctx.db.scalars(
            select(PostAchievement.achievement_id).where(PostAchievement.post_id == post.id)
        )
    )
    ctx.db.add_all(
        PostAchievement(
            municipality_id=ctx.municipality_id, post_id=post.id, achievement_id=achievement_id
        )
        for achievement_id in wanted
        if achievement_id not in held
    )
    ctx.db.flush()
    record_change(ctx, "update", post, {"achievement_ids": sorted(str(key) for key in wanted)})


def dismiss(
    ctx: RequestContext, source_kind: str, ref: str, reason: str | None, today: date
) -> Achievement:
    row = materialise(ctx, source_kind, ref, today)
    if ctx.db.scalar(select(func.count()).where(PostAchievement.achievement_id == row.id)):
        raise achievement_told()
    update_entity(ctx, row, {"state": DISMISSED, "dismissed_reason": reason or None})
    return row


def restore(ctx: RequestContext, row: Achievement) -> Achievement:
    return update_entity(ctx, row, {"state": OPEN, "dismissed_reason": None})


def refuse_if_derived(row: Achievement) -> None:
    if row.source_kind != MANUAL:
        raise conflict("Only a manual achievement can be deleted.")
