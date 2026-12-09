"""import jobs

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-07 12:00:00

Large files loaded after the request (task 06): how far each one got.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from gobernar360.core.db import enable_tenant_rls

# revision identifiers, used by Alembic.
revision: str = "0034"
down_revision: str | Sequence[str] | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "data_import_jobs",
        sa.Column("import_id", sa.Uuid(), nullable=False),
        sa.Column("step", sa.String(length=10), nullable=False),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("done", sa.Integer(), server_default="0", nullable=False),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.Column("error", sa.String(length=50), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("step IN ('apply', 'undo')", name=op.f("step_valid")),
        sa.CheckConstraint("state IN ('running', 'done', 'failed')", name=op.f("state_valid")),
        sa.CheckConstraint(
            "(state = 'failed') = (error IS NOT NULL)", name=op.f("failed_has_error")
        ),
        sa.ForeignKeyConstraint(["import_id"], ["data_imports.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("import_id"),
    )
    op.create_index(
        op.f("ix_data_import_jobs_municipality_id"), "data_import_jobs", ["municipality_id"]
    )
    enable_tenant_rls("data_import_jobs")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("data_import_jobs")
