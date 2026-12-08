"""weekly digest

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-08 20:00:00

Who receives the weekly digest (task 17).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0040"
down_revision: str | Sequence[str] | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "municipality_settings",
        sa.Column(
            "digest_emails",
            sa.ARRAY(sa.String(length=320)),
            server_default="{}",
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("municipality_settings", "digest_emails")
