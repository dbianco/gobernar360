"""CSV download of the posts of a year."""

from fastapi import APIRouter, Response
from sqlalchemy import extract, select

from gobernar360.dashboards.communication.access import Viewer
from gobernar360.dashboards.communication.models import Post
from gobernar360.dashboards.communication.posts_router import present
from gobernar360.platform.api_types import Year
from gobernar360.platform.clock import Today
from gobernar360.platform.csv_export import csv_response, safe_text

router = APIRouter()

POST_COLUMNS = (
    "published_on",
    "account",
    "format",
    "url",
    "summary",
    "reach",
    "impressions",
    "likes",
    "comments",
    "shares",
    "saves",
    "link_clicks",
    "interactions",
    "metrics_as_of",
)


@router.get("/export/posts.csv")
def export_posts(ctx: Viewer, today: Today, year: Year | None = None) -> Response:
    year = year or today.year
    posts = ctx.db.scalars(
        select(Post)
        .where(extract("year", Post.published_on) == year)
        .order_by(Post.published_on, Post.id)
    )
    rows = (
        (
            post.published_on,
            safe_text(post.account_label),
            post.format,
            safe_text(post.url),
            safe_text(post.summary),
            *(
                "" if value is None else value
                for value in (
                    post.reach,
                    post.impressions,
                    post.likes,
                    post.comments,
                    post.shares,
                    post.saves,
                    post.link_clicks,
                    post.interactions,
                )
            ),
            post.metrics_as_of or "",
        )
        for post in present(ctx, posts)
    )
    return csv_response(f"communication-posts-{year}.csv", POST_COLUMNS, rows)
