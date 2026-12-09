"""cidi by municipality, and names it verified

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-08 22:00:00

Each municipality says whether it uses CiDi at all, and a resident whose identity it verified
complains with the name it gives (tasks 14, 19 and 22).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0044"
down_revision: str | Sequence[str] | None = "0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "municipality_settings",
        sa.Column("cidi_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    # Those that were using it go on.
    op.execute(
        "UPDATE municipality_settings SET cidi_enabled = true WHERE cidi_staff_enabled "
        "OR cidi_residents_enabled OR resident_notice_channel <> 'email'"
    )
    op.add_column(
        "resident_sessions",
        sa.Column("full_name", sa.String(length=200), server_default="", nullable=False),
    )
    op.add_column(
        "cidi_attempts",
        sa.Column("back_to", sa.String(length=20), server_default="", nullable=False),
    )
    op.add_column(
        "complaints_complaints",
        sa.Column("name_verified", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_check_constraint(
        "verified_has_name", "complaints_complaints", "NOT name_verified OR contact_name <> ''"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("verified_has_name", "complaints_complaints", type_="check")
    op.drop_column("complaints_complaints", "name_verified")
    op.drop_column("cidi_attempts", "back_to")
    op.drop_column("resident_sessions", "full_name")
    op.drop_column("municipality_settings", "cidi_enabled")
