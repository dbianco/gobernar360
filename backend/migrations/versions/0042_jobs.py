"""jobs

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-08 18:00:00

Job offers of local employers, and who applies to them (task 26).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from gobernar360.core.db import enable_tenant_rls

# revision identifiers, used by Alembic.
revision: str = "0042"
down_revision: str | Sequence[str] | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("jobs_settings", "jobs_offers", "jobs_people", "jobs_applications")


def _base() -> list[sa.schema.SchemaItem]:
    moments = [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)
        for name in ("created_at", "updated_at")
    ]
    authors = [sa.Column(name, sa.Uuid(), nullable=True) for name in ("created_by", "updated_by")]
    return [
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        *moments,
        *authors,
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
    ]


def _long_text(name: str) -> sa.Column:
    return sa.Column(name, sa.Text(), server_default="", nullable=False)


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "jobs_settings",
        *_base(),
        _long_text("how_to_apply"),
        sa.UniqueConstraint("municipality_id"),
    )
    op.create_table(
        "jobs_offers",
        *_base(),
        sa.Column("title", sa.String(length=200), nullable=False),
        _long_text("description"),
        _long_text("requirements"),
        sa.Column("openings", sa.SmallInteger(), nullable=False),
        sa.Column("opened_on", sa.Date(), nullable=False),
        sa.Column("closes_on", sa.Date(), nullable=True),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("ended_on", sa.Date(), nullable=True),
        *(
            sa.Column(f"subject_{name}", sa.String(length=50), nullable=True)
            for name in ("dashboard", "kind", "ref")
        ),
        sa.CheckConstraint("state IN ('open', 'filled', 'closed')", name=op.f("state_valid")),
        sa.CheckConstraint("(state = 'open') = (ended_on IS NULL)", name=op.f("ended_has_date")),
        sa.CheckConstraint("openings > 0", name=op.f("openings_positive")),
        sa.CheckConstraint("subject_ref IS NOT NULL", name=op.f("subject_present")),
        sa.CheckConstraint(
            "num_nulls(subject_dashboard, subject_kind, subject_ref) IN (0, 3)",
            name=op.f("subject_complete"),
        ),
    )
    op.create_table(
        "jobs_people",
        *_base(),
        sa.Column("person_id", sa.Uuid(), nullable=False),
        _long_text("profile"),
        sa.ForeignKeyConstraint(["person_id"], ["people.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("person_id"),
    )
    op.create_table(
        "jobs_applications",
        *_base(),
        sa.Column("offer_id", sa.Uuid(), nullable=False),
        sa.Column("applicant_id", sa.Uuid(), nullable=False),
        sa.Column("applied_on", sa.Date(), nullable=False),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("state_on", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(["offer_id"], ["jobs_offers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["applicant_id"], ["jobs_people.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("offer_id", "applicant_id"),
        sa.CheckConstraint(
            "state IN ('applied', 'called', 'hired', 'discarded')", name=op.f("state_valid")
        ),
    )
    for table, column in (
        ("jobs_people", "person_id"),
        ("jobs_applications", "offer_id"),
        ("jobs_applications", "applicant_id"),
        *((table, "municipality_id") for table in TABLES),
    ):
        op.create_index(op.f(f"ix_{table}_{column}"), table, [column])
    for table in TABLES:
        enable_tenant_rls(table)


def downgrade() -> None:
    """Downgrade schema."""
    for table in reversed(TABLES):
        op.drop_table(table)
