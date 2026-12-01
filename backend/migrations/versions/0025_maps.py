"""maps

Revision ID: 0025
Revises: 0024
Create Date: 2026-11-27 10:00:00

Public layers stored per municipality, the views people save, and how much of the cache a
municipality may use.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gobernar360.core.db import enable_tenant_rls
from gobernar360.platform.geo.types import Geometry

# revision identifiers, used by Alembic.
revision: str = "0025"
down_revision: str | Sequence[str] | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("map_layers", "map_layer_features", "map_views")


def upgrade() -> None:
    op.create_table(
        "map_layers",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("layer", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("feature_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("bytes", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("error", sa.Text(), server_default="", nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("status IN ('loading', 'ready', 'failed')", name="status_valid"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("municipality_id", "layer"),
    )
    op.create_index(
        op.f("ix_map_layers_municipality_id"), "map_layers", ["municipality_id"], unique=False
    )
    op.create_table(
        "map_layer_features",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("layer", sa.String(length=50), nullable=False),
        sa.Column("source_id", sa.String(length=100), nullable=False),
        sa.Column(
            "properties",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("geometry", Geometry("Geometry"), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_map_layer_features_municipality_id"),
        "map_layer_features",
        ["municipality_id"],
        unique=False,
    )
    op.create_index(
        "ix_map_layer_features_municipality_id_layer",
        "map_layer_features",
        ["municipality_id", "layer"],
        unique=False,
    )
    op.create_index(
        "ix_map_layer_features_geometry",
        "map_layer_features",
        ["geometry"],
        unique=False,
        postgresql_using="gist",
    )
    op.create_table(
        "map_views",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("state", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("shared", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_map_views_municipality_id"), "map_views", ["municipality_id"], unique=False
    )
    op.create_index(op.f("ix_map_views_owner_id"), "map_views", ["owner_id"], unique=False)
    for table in TABLES:
        enable_tenant_rls(table)

    op.add_column(
        "municipality_settings", sa.Column("map_cache_limit_mb", sa.Integer(), nullable=True)
    )
    op.create_check_constraint(
        "map_cache_limit_not_negative", "municipality_settings", "map_cache_limit_mb >= 0"
    )


def downgrade() -> None:
    op.drop_constraint("map_cache_limit_not_negative", "municipality_settings", type_="check")
    op.drop_column("municipality_settings", "map_cache_limit_mb")
    for table in reversed(TABLES):
        op.drop_table(table)
