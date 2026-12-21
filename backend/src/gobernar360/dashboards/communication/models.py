"""Tables of the communication dashboard. All are tenant data protected by row-level security.

Only per-post aggregate figures are kept: never comments, usernames or who reacted.
"""

import uuid
from datetime import date

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from gobernar360.core.db import AuditMixin, Base, TenantMixin, uuid_pk

NETWORKS = ("instagram", "facebook", "x", "tiktok", "youtube", "other")
ACCOUNT_KINDS = ("municipality", "mayor")
FORMATS = ("text", "photo", "video", "reel", "story", "other")
SOURCE_KINDS = ("project_finished", "target_met", "manual")
ACHIEVEMENT_STATES = ("open", "dismissed")
FIGURES = ("reach", "impressions", "likes", "comments", "shares", "saves", "link_clicks")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


def _figure() -> Mapped[int | None]:
    return mapped_column(Integer, nullable=True)


class Account(TenantMixin, AuditMixin, Base):
    """A social account of the municipality or of the mayor."""

    __tablename__ = "communication_accounts"
    __table_args__ = (
        CheckConstraint(_in("network", NETWORKS), name="network_valid"),
        CheckConstraint(_in("kind", ACCOUNT_KINDS), name="kind_valid"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    network: Mapped[str] = mapped_column(String(20), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class Post(TenantMixin, AuditMixin, Base):
    """One publication and the figures somebody copied from the network's own statistics."""

    __tablename__ = "communication_posts"
    __table_args__ = (
        UniqueConstraint("municipality_id", "url"),
        CheckConstraint(_in("format", FORMATS), name="format_valid"),
        *(
            CheckConstraint(f"{figure} IS NULL OR {figure} >= 0", name=f"{figure}_positive")
            for figure in FIGURES
        ),
        CheckConstraint(
            "metrics_as_of IS NOT NULL OR (reach IS NULL AND impressions IS NULL AND likes IS NULL"
            " AND comments IS NULL AND shares IS NULL AND saves IS NULL AND link_clicks IS NULL)",
            name="figures_have_date",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # An account with posts is deactivated, not deleted.
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("communication_accounts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    published_on: Mapped[date] = mapped_column(Date, nullable=False)
    # The identity of a post: stored already normalised (see `posts_router.normalise_url`).
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    format: Mapped[str] = mapped_column(String(10), nullable=False)
    summary: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    reach: Mapped[int | None] = _figure()
    impressions: Mapped[int | None] = _figure()
    likes: Mapped[int | None] = _figure()
    comments: Mapped[int | None] = _figure()
    shares: Mapped[int | None] = _figure()
    saves: Mapped[int | None] = _figure()
    link_clicks: Mapped[int | None] = _figure()
    # The day the figures were copied; only the latest set is kept.
    metrics_as_of: Mapped[date | None] = mapped_column(Date, nullable=True)


class Achievement(TenantMixin, AuditMixin, Base):
    """An achievement somebody acted on: a candidate gets a row only when linked or dismissed.

    Whether it was told is derived from its links, never stored.
    """

    __tablename__ = "communication_achievements"
    __table_args__ = (
        UniqueConstraint("municipality_id", "source_kind", "ref"),
        CheckConstraint(_in("source_kind", SOURCE_KINDS), name="source_kind_valid"),
        CheckConstraint(_in("state", ACHIEVEMENT_STATES), name="state_valid"),
        CheckConstraint(
            "state = 'dismissed' OR dismissed_reason IS NULL", name="reason_only_if_dismissed"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    source_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    # Stable identifier of the source (a project id, `indicator:year`), a UUID for manual ones.
    ref: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False)
    dashboard_key: Mapped[str | None] = mapped_column(String(50), nullable=True)
    state: Mapped[str] = mapped_column(
        String(10), nullable=False, default="open", server_default="open"
    )
    dismissed_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)


class PostAchievement(TenantMixin, Base):
    """The post that told an achievement."""

    __tablename__ = "communication_post_achievements"

    post_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("communication_posts.id", ondelete="CASCADE"), primary_key=True
    )
    achievement_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("communication_achievements.id", ondelete="CASCADE"), primary_key=True
    )
