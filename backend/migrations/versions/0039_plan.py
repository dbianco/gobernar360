"""plan

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-08 16:00:00

The government plan (task 15): what each objective commits to, and the indicators of other
dashboards that measure it.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from gobernar360.core.db import enable_tenant_rls

# revision identifiers, used by Alembic.
revision: str = "0039"
down_revision: str | Sequence[str] | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "projects_objective_measures"


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "projects_objectives",
        sa.Column("description", sa.Text(), server_default="", nullable=False),
    )
    moments = [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)
        for name in ("created_at", "updated_at")
    ]
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("objective_id", sa.Uuid(), nullable=False),
        sa.Column("indicator_key", sa.String(length=100), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        *moments,
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["objective_id"], ["projects_objectives.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("objective_id", "indicator_key"),
    )
    for column in ("objective_id", "municipality_id"):
        op.create_index(op.f(f"ix_{TABLE}_{column}"), TABLE, [column])
    enable_tenant_rls(TABLE)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table(TABLE)
    op.drop_column("projects_objectives", "description")
