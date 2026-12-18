"""Posts. Reading needs viewer access; writing, editor access.

A post keeps the figures somebody copied from the network's statistics, never who reacted. Its
address, already normalised, is its identity.
"""

import uuid
from collections.abc import Iterable
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import extract, select
from sqlalchemy.exc import IntegrityError

from gobernar360.core.errors import (
    communication_personal_data,
    communication_url_taken,
    validation_error,
)
from gobernar360.dashboards.communication.access import Editor, Viewer
from gobernar360.dashboards.communication.models import Account, Post, PostAchievement
from gobernar360.dashboards.communication.schemas import PostFormat, PostIn, PostOut
from gobernar360.platform.access import RequestContext
from gobernar360.platform.api_types import Year
from gobernar360.platform.clock import Today
from gobernar360.platform.listing import Page, PagingParams, SearchText, every_word, page_of
from gobernar360.platform.names import NameFinder, PersonFinder
from gobernar360.platform.tenant_crud import (
    create_entity,
    delete_entity,
    get_or_404,
    resolve,
    update_entity,
)
from gobernar360.platform.transparency import datasets as staff

router = APIRouter()


def interactions(post: Post) -> int | None:
    figures = [post.likes, post.comments, post.shares, post.saves]
    return None if all(figure is None for figure in figures) else sum(f or 0 for f in figures)


def present(ctx: RequestContext, posts: Iterable[Post]) -> list[PostOut]:
    posts = list(posts)
    ids = [post.id for post in posts]
    links: dict[uuid.UUID, list[uuid.UUID]] = {post_id: [] for post_id in ids}
    if ids:
        rows = ctx.db.execute(
            select(PostAchievement.post_id, PostAchievement.achievement_id)
            .where(PostAchievement.post_id.in_(ids))
            .order_by(PostAchievement.achievement_id)
        )
        for post_id, achievement_id in rows:
            links[post_id].append(achievement_id)
    labels = dict(ctx.db.execute(select(Account.id, Account.label)).all())
    return [
        PostOut(
            id=post.id,
            account_id=post.account_id,
            account_label=labels[post.account_id],
            published_on=post.published_on,
            url=post.url,
            format=post.format,
            summary=post.summary,
            reach=post.reach,
            impressions=post.impressions,
            likes=post.likes,
            comments=post.comments,
            shares=post.shares,
            saves=post.saves,
            link_clicks=post.link_clicks,
            metrics_as_of=post.metrics_as_of,
            interactions=interactions(post),
            achievement_ids=links[post.id],
        )
        for post in posts
    ]


def check_names_finders(ctx: RequestContext) -> tuple[NameFinder, NameFinder]:
    """What tells whether a text names somebody of the registry or of the staff list."""
    return PersonFinder(ctx), staff.names_of(staff.officials_of(ctx))


def check_summary(ctx: RequestContext, summary: str) -> None:
    """No text of a post names somebody of the registry or of the staff list."""
    if summary and any(finder(summary) for finder in check_names_finders(ctx)):
        raise communication_personal_data()


def _check(ctx: RequestContext, payload: PostIn, today: date) -> Account:
    if payload.published_on > today:
        raise validation_error("published_on is in the future.")
    check_summary(ctx, payload.summary)
    return resolve(ctx, Account, payload.account_id, "account_id")


def _taken(ctx: RequestContext, url: str, own: uuid.UUID | None = None) -> bool:
    query = select(Post.id).where(Post.url == url)
    if own is not None:
        query = query.where(Post.id != own)
    return ctx.db.scalar(query) is not None


@router.get("/posts")
def list_posts(
    ctx: Viewer,
    paging: PagingParams,
    q: SearchText = None,
    account_id: uuid.UUID | None = None,
    format: PostFormat | None = None,  # noqa: A002
    year: Year | None = None,
    first: Annotated[date | None, Query(alias="from")] = None,
    last: Annotated[date | None, Query(alias="to")] = None,
) -> Page[PostOut]:
    conditions = every_word(q, Post.summary, Post.url)
    if account_id is not None:
        conditions.append(Post.account_id == account_id)
    if format is not None:
        conditions.append(Post.format == format)
    if year is not None:
        conditions.append(extract("year", Post.published_on) == year)
    if first is not None:
        conditions.append(Post.published_on >= first)
    if last is not None:
        conditions.append(Post.published_on <= last)
    query = (
        select(Post)
        .where(*conditions)
        .order_by(Post.published_on.desc(), Post.created_at.desc(), Post.id)
    )
    page = page_of(ctx, query, paging)
    return {"items": present(ctx, page["items"]), "total": page["total"]}


@router.get("/posts/{post_id}")
def get_post(post_id: uuid.UUID, ctx: Viewer) -> PostOut:
    return present(ctx, [get_or_404(ctx, Post, post_id)])[0]


@router.post("/posts", status_code=201)
def create_post(payload: PostIn, ctx: Editor, today: Today) -> PostOut:
    _check(ctx, payload, today)
    if _taken(ctx, payload.url):
        raise communication_url_taken()
    post = Post(**payload.model_dump())
    try:
        with ctx.db.begin_nested():
            create_entity(ctx, post, payload.model_dump())
    except IntegrityError as error:
        raise communication_url_taken() from error
    return present(ctx, [post])[0]


@router.put("/posts/{post_id}")
def update_post(post_id: uuid.UUID, payload: PostIn, ctx: Editor, today: Today) -> PostOut:
    post = get_or_404(ctx, Post, post_id)
    _check(ctx, payload, today)
    if _taken(ctx, payload.url, own=post.id):
        raise communication_url_taken()
    try:
        with ctx.db.begin_nested():
            update_entity(ctx, post, payload.model_dump())
    except IntegrityError as error:
        raise communication_url_taken() from error
    return present(ctx, [post])[0]


@router.delete("/posts/{post_id}", status_code=204)
def delete_post(post_id: uuid.UUID, ctx: Editor) -> None:
    delete_entity(ctx, get_or_404(ctx, Post, post_id))
