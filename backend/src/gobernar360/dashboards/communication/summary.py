"""The month's figures, the weeks of a year and how long each account has been quiet."""

from datetime import date

from fastapi import APIRouter
from sqlalchemy import Date, Integer, cast, func, select

from gobernar360.dashboards.communication import achievements
from gobernar360.dashboards.communication.access import Viewer
from gobernar360.dashboards.communication.models import Account, Post
from gobernar360.dashboards.communication.schemas import AccountPulse, SummaryOut, WeekRow
from gobernar360.dashboards.registry import IndicatorDefinition, SummaryIndicator
from gobernar360.platform.access import RequestContext
from gobernar360.platform.api_types import Year
from gobernar360.platform.clock import Today

router = APIRouter()

# What a reader does with a post, and so what counts as an interaction.
INTERACTIONS = (
    func.coalesce(Post.likes, 0)
    + func.coalesce(Post.comments, 0)
    + (func.coalesce(Post.shares, 0) + func.coalesce(Post.saves, 0))
)
HAS_INTERACTIONS = (
    Post.likes.is_not(None)
    | Post.comments.is_not(None)
    | Post.shares.is_not(None)
    | Post.saves.is_not(None)
)

INDICATORS = (
    IndicatorDefinition(
        "communication.posts_month",
        # They carry their own date.
        reconstructible=True,
        name="Publicaciones del mes",
    ),
    # The figures are the last ones somebody copied, so a past month cannot be rebuilt.
    IndicatorDefinition("communication.interactions_month", name="Interacciones del mes"),
    IndicatorDefinition(
        "communication.engagement_rate", unit="ratio", name="Tasa de interacción del mes"
    ),
    # Depends on what the dashboards offer today, so a past month cannot be rebuilt.
    IndicatorDefinition("communication.achievements_told", unit="ratio", name="Logros contados"),
)


def _month(on: date) -> tuple[date, date]:
    return on.replace(day=1), on


def get_summary(ctx: RequestContext, on: date) -> list[SummaryIndicator]:
    """The month of a day, up to that day. Nothing before something was loaded."""
    if ctx.db.scalar(select(Post.id).limit(1)) is None:
        return []
    first, last = _month(on)
    in_month = Post.published_on.between(first, last)
    posts = ctx.db.scalar(select(func.count(Post.id)).where(in_month))
    interactions = ctx.db.scalar(select(func.coalesce(func.sum(INTERACTIONS), 0)).where(in_month))
    # Only posts that say both what they reached and what they got tell the rate.
    rated = ctx.db.execute(
        select(func.sum(INTERACTIONS), func.sum(Post.reach)).where(
            in_month, Post.reach > 0, HAS_INTERACTIONS
        )
    ).one()
    rate = None if not rated[1] else float(rated[0]) / float(rated[1])
    return [
        SummaryIndicator("communication.posts_month", posts),
        SummaryIndicator("communication.interactions_month", int(interactions)),
        SummaryIndicator("communication.engagement_rate", rate, "ratio"),
        SummaryIndicator(
            "communication.achievements_told", achievements.told_share(ctx, on), "ratio"
        ),
    ]


def _weekly(ctx: RequestContext, year: int) -> list[WeekRow]:
    week = cast(func.date_trunc("week", Post.published_on), Date)
    query = (
        select(week, Post.account_id, func.count(Post.id))
        .where(Post.published_on.between(date(year, 1, 1), date(year, 12, 31)))
        .group_by(week, Post.account_id)
        .order_by(week, Post.account_id)
    )
    return [
        WeekRow(week_start=start, account_id=account, posts=count)
        for start, account, count in ctx.db.execute(query)
    ]


def _monthly(ctx: RequestContext, year: int) -> list[int]:
    month = cast(func.extract("month", Post.published_on), Integer)
    counts = dict(
        ctx.db.execute(
            select(month, func.count(Post.id))
            .where(Post.published_on.between(date(year, 1, 1), date(year, 12, 31)))
            .group_by(month)
        ).all()
    )
    return [counts.get(number, 0) for number in range(1, 13)]


def _accounts(ctx: RequestContext, today: date) -> list[AccountPulse]:
    last = dict(
        ctx.db.execute(
            select(Post.account_id, func.max(Post.published_on))
            .where(Post.published_on <= today)
            .group_by(Post.account_id)
        ).all()
    )
    accounts = ctx.db.scalars(
        select(Account).where(Account.active).order_by(Account.kind, Account.label, Account.id)
    )
    return [
        AccountPulse(
            account_id=account.id,
            label=account.label,
            kind=account.kind,
            network=account.network,
            last_post_on=last.get(account.id),
            days_since=(today - last[account.id]).days if account.id in last else None,
        )
        for account in accounts
    ]


@router.get("/summary")
def get_year_summary(ctx: Viewer, today: Today, year: Year | None = None) -> SummaryOut:
    year = year or today.year
    return SummaryOut(
        year=year,
        weekly=_weekly(ctx, year),
        monthly=_monthly(ctx, year),
        accounts=_accounts(ctx, today),
    )
