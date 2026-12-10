"""field visits, inspections and photos

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-09 12:00:00

Task 16: what somebody has to visit, what they saw and the photos they took.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gobernar360.core.db import enable_tenant_rls

# revision identifiers, used by Alembic.
revision: str = "0045"
down_revision: str | Sequence[str] | None = "0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SUBJECT_COLUMNS = ("subject_dashboard", "subject_kind", "subject_ref")


def _timestamp(column: str) -> sa.Column:
    return sa.Column(
        column, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _create_tenant_table(
    name: str, *columns: sa.Column | sa.Constraint, given_id: bool = False
) -> None:
    id_column = (
        sa.Column("id", sa.Uuid(), nullable=False)
        if given_id
        else sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)
    )
    op.create_table(
        name,
        id_column,
        *columns,
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(f"ix_{name}_municipality_id", name, ["municipality_id"])


def _subject() -> list[sa.Column | sa.Constraint]:
    return [
        sa.Column("subject_dashboard", sa.String(length=50), nullable=True),
        sa.Column("subject_kind", sa.String(length=50), nullable=True),
        sa.Column("subject_ref", sa.String(length=50), nullable=True),
        sa.CheckConstraint(
            "num_nulls(subject_dashboard, subject_kind, subject_ref) IN (0, 3)",
            name="ck_subject_complete",
        ),
    ]


def upgrade() -> None:
    """Upgrade schema."""
    _create_tenant_table(
        "field_visits",
        sa.Column("assignee_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=False),
        sa.Column("state", sa.String(length=20), server_default="open", nullable=False),
        sa.Column("done_on", sa.Date(), nullable=True),
        *_subject(),
        sa.CheckConstraint("state IN ('open', 'done', 'dropped')", name="ck_state_valid"),
        sa.ForeignKeyConstraint(["assignee_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_field_visits_assignee_id", "field_visits", ["assignee_id"])
    op.create_index(
        "ix_field_visits_assignee",
        "field_visits",
        ["municipality_id", "assignee_id", "state"],
    )
    _create_tenant_table(
        "field_inspections",
        sa.Column("visit_id", sa.Uuid(), nullable=True),
        sa.Column("inspector_id", sa.Uuid(), nullable=False),
        sa.Column("note", sa.String(length=1000), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("location", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("accuracy_m", sa.Float(), nullable=True),
        sa.Column("corrects_id", sa.Uuid(), nullable=True),
        *_subject(),
        sa.ForeignKeyConstraint(["visit_id"], ["field_visits.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["inspector_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["corrects_id"], ["field_inspections.id"], ondelete="RESTRICT"),
        given_id=True,
    )
    op.create_index("ix_field_inspections_visit_id", "field_inspections", ["visit_id"])
    op.create_index("ix_field_inspections_inspector_id", "field_inspections", ["inspector_id"])
    op.create_index("ix_field_inspections_corrects_id", "field_inspections", ["corrects_id"])
    op.create_index(
        "ix_field_inspections_subject", "field_inspections", ["municipality_id", *SUBJECT_COLUMNS]
    )
    _create_tenant_table(
        "field_photos",
        sa.Column("inspection_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("body", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(["inspection_id"], ["field_inspections.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("inspection_id", "position"),
        given_id=True,
    )
    op.create_index("ix_field_photos_inspection_id", "field_photos", ["inspection_id"])
    for table in ("field_visits", "field_inspections", "field_photos"):
        enable_tenant_rls(table)


def downgrade() -> None:
    """Downgrade schema."""
    for table in ("field_photos", "field_inspections", "field_visits"):
        op.drop_table(table)
