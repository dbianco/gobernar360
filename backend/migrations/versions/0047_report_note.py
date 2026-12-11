"""a note for the whole monthly report

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-11 18:00:00

Free text, no format, written by whoever closes the month. It is frozen with the version.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0047"
down_revision: str | Sequence[str] | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "monthly_reports",
        sa.Column("note", sa.Text(), server_default="", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("monthly_reports", "note")
