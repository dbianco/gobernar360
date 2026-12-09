"""production

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-07 15:00:00

What running in production needs (task 09): the failed sign-ins, to limit how many can be tried,
and the API role reading which migration the database is at, to say whether it is ready.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from gobernar360.core.db import APP_ROLE, grant_app_access

# revision identifiers, used by Alembic.
revision: str = "0035"
down_revision: str | Sequence[str] | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "login_failures",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("email_hash", sa.String(length=64), nullable=False),
        sa.Column("address_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_login_failures_email", "login_failures", ["email_hash", "created_at"])
    op.create_index("ix_login_failures_address", "login_failures", ["address_hash", "created_at"])
    grant_app_access("login_failures")
    op.execute(f"GRANT SELECT ON alembic_version TO {APP_ROLE}")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(f"REVOKE SELECT ON alembic_version FROM {APP_ROLE}")
    op.drop_table("login_failures")
