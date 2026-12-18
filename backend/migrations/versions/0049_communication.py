"""the communication dashboard: accounts, posts and achievements

Revision ID: 0049
Revises: 0048
Create Date: 2026-12-18 12:00:00

Tenant data only. A post keeps the figures somebody copied from the network's statistics and
nothing about who reacted; an achievement gets a row only when it is linked or dismissed.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from gobernar360.core.db import enable_tenant_rls

# revision identifiers, used by Alembic.
revision: str = "0049"
down_revision: str | Sequence[str] | None = "0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NETWORKS = "'instagram', 'facebook', 'x', 'tiktok', 'youtube', 'other'"
FIGURES = ("reach", "impressions", "likes", "comments", "shares", "saves", "link_clicks")


def _timestamp(column: str) -> sa.Column:
    return sa.Column(
        column, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _create_tenant_table(name: str, *columns: sa.Column | sa.Constraint) -> None:
    op.create_table(
        name,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        *columns,
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(f"ix_{name}_municipality_id", name, ["municipality_id"])


def upgrade() -> None:
    """Upgrade schema."""
    _create_tenant_table(
        "communication_accounts",
        sa.Column("network", sa.String(length=20), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.Column("active", sa.Boolean(), server_default="true", nullable=False),
        sa.CheckConstraint(
            f"network IN ({NETWORKS})", name="ck_communication_accounts_network_valid"
        ),
        sa.CheckConstraint(
            "kind IN ('municipality', 'mayor')", name="ck_communication_accounts_kind_valid"
        ),
    )
    figure_checks = [
        sa.CheckConstraint(
            f"{figure} IS NULL OR {figure} >= 0", name=f"ck_communication_posts_{figure}_positive"
        )
        for figure in FIGURES
    ]
    _create_tenant_table(
        "communication_posts",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("published_on", sa.Date(), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.Column("format", sa.String(length=10), nullable=False),
        sa.Column("summary", sa.String(length=200), server_default="", nullable=False),
        *(sa.Column(figure, sa.Integer(), nullable=True) for figure in FIGURES),
        sa.Column("metrics_as_of", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(["account_id"], ["communication_accounts.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("municipality_id", "url"),
        sa.CheckConstraint(
            "format IN ('text', 'photo', 'video', 'reel', 'story', 'other')",
            name="ck_communication_posts_format_valid",
        ),
        *figure_checks,
        sa.CheckConstraint(
            "metrics_as_of IS NOT NULL OR (reach IS NULL AND impressions IS NULL AND likes IS NULL"
            " AND comments IS NULL AND shares IS NULL AND saves IS NULL AND link_clicks IS NULL)",
            name="ck_communication_posts_figures_have_date",
        ),
    )
    op.create_index("ix_communication_posts_account_id", "communication_posts", ["account_id"])
    _create_tenant_table(
        "communication_achievements",
        sa.Column("source_kind", sa.String(length=20), nullable=False),
        sa.Column("ref", sa.String(length=200), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("dashboard_key", sa.String(length=50), nullable=True),
        sa.Column("state", sa.String(length=10), server_default="open", nullable=False),
        sa.Column("dismissed_reason", sa.String(length=300), nullable=True),
        sa.UniqueConstraint("municipality_id", "source_kind", "ref"),
        sa.CheckConstraint(
            "source_kind IN ('project_finished', 'target_met', 'manual')",
            name="ck_communication_achievements_source_kind_valid",
        ),
        sa.CheckConstraint(
            "state IN ('open', 'dismissed')", name="ck_communication_achievements_state_valid"
        ),
        sa.CheckConstraint(
            "state = 'dismissed' OR dismissed_reason IS NULL",
            name="ck_communication_achievements_reason_only_if_dismissed",
        ),
    )
    op.create_table(
        "communication_post_achievements",
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("achievement_id", sa.Uuid(), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["post_id"], ["communication_posts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["achievement_id"], ["communication_achievements.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("post_id", "achievement_id"),
    )
    op.create_index(
        "ix_communication_post_achievements_municipality_id",
        "communication_post_achievements",
        ["municipality_id"],
    )
    for table in (
        "communication_accounts",
        "communication_posts",
        "communication_achievements",
        "communication_post_achievements",
    ):
        enable_tenant_rls(table)


def downgrade() -> None:
    """Downgrade schema."""
    for table in (
        "communication_post_achievements",
        "communication_achievements",
        "communication_posts",
        "communication_accounts",
    ):
        op.drop_table(table)
