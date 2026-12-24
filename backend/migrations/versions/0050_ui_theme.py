"""the look of the web app, chosen by each municipality

Revision ID: 0050
Revises: 0049
Create Date: 2026-12-24 15:00:00

Platform data only: a column of `municipality_settings`. Every municipality keeps the look it
has ("classic") until its administrators choose another.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0050"
down_revision: str | Sequence[str] | None = "0049"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "municipality_settings",
        sa.Column("ui_theme", sa.String(20), server_default="classic", nullable=False),
    )
    op.create_check_constraint(
        "ui_theme_valid", "municipality_settings", "ui_theme IN ('classic', 'forest')"
    )


def downgrade() -> None:
    op.drop_constraint("ui_theme_valid", "municipality_settings", type_="check")
    op.drop_column("municipality_settings", "ui_theme")
