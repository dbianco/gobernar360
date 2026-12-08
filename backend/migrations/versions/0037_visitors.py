"""visitors

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-07 22:00:00

How long the contact of whoever complained from the web is kept, which each municipality decides,
and the count of what visitors send, which is now of the platform: other dashboards use it too.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from gobernar360.core.db import enable_tenant_rls

# revision identifiers, used by Alembic.
revision: str = "0037"
down_revision: str | Sequence[str] | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _submissions(table: str, *columns: sa.Column) -> None:
    op.create_table(
        table,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        *columns,
        sa.Column("address_hash", sa.String(length=64), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f(f"ix_{table}_municipality_id"), table, ["municipality_id"])
    enable_tenant_rls(table)


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "complaints_intake",
        sa.Column("contact_days", sa.Integer(), server_default="365", nullable=False),
    )
    op.create_check_constraint(
        op.f("contact_days_valid"), "complaints_intake", "contact_days BETWEEN 30 AND 3650"
    )
    # What it had is of the last day: starting again only lets somebody send a few more.
    op.drop_table("complaints_submissions")
    _submissions("visitor_submissions", sa.Column("kind", sa.String(length=50), nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("visitor_submissions")
    _submissions("complaints_submissions")
    op.drop_column("complaints_intake", "contact_days")
