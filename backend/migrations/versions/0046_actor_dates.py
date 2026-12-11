"""when an economic actor started and when it stopped

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-11 12:00:00

Both are optional: the actors loaded before have neither.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0046"
down_revision: str | Sequence[str] | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("economic_actors", sa.Column("started_on", sa.Date(), nullable=True))
    op.add_column("economic_actors", sa.Column("ended_on", sa.Date(), nullable=True))
    op.create_check_constraint(
        "ck_economic_actors_ended_not_before_started",
        "economic_actors",
        "ended_on IS NULL OR started_on IS NULL OR ended_on >= started_on",
    )


def downgrade() -> None:
    op.drop_constraint("ck_economic_actors_ended_not_before_started", "economic_actors")
    op.drop_column("economic_actors", "ended_on")
    op.drop_column("economic_actors", "started_on")
