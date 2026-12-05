"""budget_correction_reason

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-05 10:00:00

Why a line of the budget was corrected by hand. What was corrected before has none.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0028"
down_revision: str | Sequence[str] | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "budget_line_events",
        sa.Column("reason", sa.String(length=300), server_default="", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("budget_line_events", "reason")
