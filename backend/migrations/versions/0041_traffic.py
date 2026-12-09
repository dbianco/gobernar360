"""traffic

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-08 16:00:00

Road incidents and how many fines are made a month (task 25).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gobernar360.core.db import enable_tenant_rls
from gobernar360.platform.geo.located import disable_location, enable_location

# revision identifiers, used by Alembic.
revision: str = "0041"
down_revision: str | Sequence[str] | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("traffic_infractions", "traffic_fines", "traffic_incidents")
KINDS = "'collision', 'run_over', 'fall', 'other'"
VEHICLES = "'car', 'motorcycle', 'bicycle', 'pickup', 'truck', 'bus', 'farm', 'other'"


def _base() -> list[sa.schema.SchemaItem]:
    moments = [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)
        for name in ("created_at", "updated_at")
    ]
    authors = [sa.Column(name, sa.Uuid(), nullable=True) for name in ("created_by", "updated_by")]
    return [
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        *moments,
        *authors,
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
    ]


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "traffic_infractions", *_base(), sa.Column("name", sa.String(length=200), nullable=False)
    )
    op.create_table(
        "traffic_fines",
        *_base(),
        sa.Column("infraction_id", sa.Uuid(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["infraction_id"], ["traffic_infractions.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("infraction_id", "year", "month"),
        sa.CheckConstraint("month BETWEEN 1 AND 12", name=op.f("month_range")),
        sa.CheckConstraint("count >= 0", name=op.f("count_not_negative")),
    )
    op.create_table(
        "traffic_incidents",
        *_base(),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("time", sa.String(length=5), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("injured", sa.SmallInteger(), nullable=False),
        sa.Column("killed", sa.SmallInteger(), nullable=False),
        sa.Column("vehicles", postgresql.ARRAY(sa.String(length=20)), nullable=False),
        sa.Column("address", sa.String(length=200), server_default="", nullable=False),
        sa.Column("circumstances", sa.Text(), server_default="", nullable=False),
        sa.CheckConstraint(f"kind IN ({KINDS})", name=op.f("kind_valid")),
        sa.CheckConstraint("injured >= 0 AND killed >= 0", name=op.f("people_not_negative")),
        sa.CheckConstraint(
            f"vehicles <@ ARRAY[{VEHICLES}]::varchar[]", name=op.f("vehicles_valid")
        ),
        sa.CheckConstraint("time ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'", name=op.f("time_valid")),
    )
    op.create_index(op.f("ix_traffic_fines_infraction_id"), "traffic_fines", ["infraction_id"])
    op.create_index(op.f("ix_traffic_incidents_date"), "traffic_incidents", ["date"])
    for table in TABLES:
        op.create_index(op.f(f"ix_{table}_municipality_id"), table, ["municipality_id"])
        enable_tenant_rls(table)
    enable_location("traffic_incidents")


def downgrade() -> None:
    """Downgrade schema."""
    disable_location("traffic_incidents")
    for table in reversed(TABLES):
        op.drop_table(table)
