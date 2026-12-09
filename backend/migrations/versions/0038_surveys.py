"""surveys

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-08 10:00:00

Surveys residents answer without an account (task 13).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from gobernar360.core.db import enable_tenant_rls

# revision identifiers, used by Alembic.
revision: str = "0038"
down_revision: str | Sequence[str] | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "surveys_surveys",
    "surveys_questions",
    "surveys_options",
    "surveys_responses",
    "surveys_answers",
    "surveys_devices",
)
TOPICS = "'general', 'cleaning', 'lighting', 'streets', 'parks', 'safety', 'health', 'attention'"


def _base() -> list[sa.schema.SchemaItem]:
    return [
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
    ]


def _audit() -> list[sa.schema.SchemaItem]:
    moments = [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)
        for name in ("created_at", "updated_at")
    ]
    authors = [sa.Column(name, sa.Uuid(), nullable=True) for name in ("created_by", "updated_by")]
    keys = [
        sa.ForeignKeyConstraint([name], ["users.id"], ondelete="SET NULL")
        for name in ("created_by", "updated_by")
    ]
    return [*moments, *authors, *keys]


def _parent(name: str, table: str, ondelete: str = "CASCADE", nullable: bool = False):
    return (
        sa.Column(name, sa.Uuid(), nullable=nullable),
        sa.ForeignKeyConstraint([name], [f"{table}.id"], ondelete=ondelete),
    )


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "surveys_surveys",
        *_base(),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("intro", sa.Text(), server_default="", nullable=False),
        sa.Column("state", sa.String(length=10), server_default="draft", nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closes_on", sa.Date(), nullable=True),
        sa.Column("is_listed", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("asks_zone", sa.Boolean(), server_default=sa.false(), nullable=False),
        *_audit(),
        sa.UniqueConstraint("municipality_id", "code"),
        sa.CheckConstraint("state IN ('draft', 'open', 'closed')", name=op.f("state_valid")),
        sa.CheckConstraint("(state = 'draft') = (opened_at IS NULL)", name=op.f("opened_has_date")),
        sa.CheckConstraint(
            "(state = 'closed') = (closed_at IS NOT NULL)", name=op.f("closed_has_date")
        ),
    )
    op.create_table(
        "surveys_questions",
        *_base(),
        *_parent("survey_id", "surveys_surveys"),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("text", sa.String(length=300), nullable=False),
        sa.Column("topic", sa.String(length=20), nullable=True),
        *_audit(),
        sa.UniqueConstraint("survey_id", "position", deferrable=True, initially="DEFERRED"),
        sa.CheckConstraint("kind IN ('rating', 'choice')", name=op.f("kind_valid")),
        sa.CheckConstraint(f"topic IS NULL OR topic IN ({TOPICS})", name=op.f("topic_valid")),
        sa.CheckConstraint(
            "topic IS NULL OR kind = 'rating'", name=op.f("only_ratings_have_topic")
        ),
    )
    op.create_table(
        "surveys_options",
        *_base(),
        *_parent("question_id", "surveys_questions"),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.String(length=200), nullable=False),
        *_audit(),
        sa.UniqueConstraint("question_id", "position", deferrable=True, initially="DEFERRED"),
    )
    op.create_table(
        "surveys_responses",
        *_base(),
        *_parent("survey_id", "surveys_surveys"),
        sa.Column("answered_on", sa.Date(), nullable=False),
        *_parent("zone_id", "zones", ondelete="SET NULL", nullable=True),
    )
    op.create_index(
        "ix_surveys_responses_day", "surveys_responses", ["municipality_id", "answered_on"]
    )
    op.create_table(
        "surveys_answers",
        *_base(),
        *_parent("response_id", "surveys_responses"),
        *_parent("question_id", "surveys_questions"),
        sa.Column("rating", sa.SmallInteger(), nullable=True),
        *_parent("option_id", "surveys_options", nullable=True),
        sa.UniqueConstraint("response_id", "question_id"),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name=op.f("rating_valid")),
        sa.CheckConstraint(
            "(rating IS NULL) <> (option_id IS NULL)", name=op.f("rating_or_option")
        ),
    )
    op.create_table(
        "surveys_devices",
        *_base(),
        *_parent("survey_id", "surveys_surveys"),
        sa.Column("device_hash", sa.String(length=64), nullable=False),
        sa.UniqueConstraint("survey_id", "device_hash"),
    )
    for table, column in (
        ("surveys_questions", "survey_id"),
        ("surveys_options", "question_id"),
        ("surveys_responses", "survey_id"),
        ("surveys_responses", "zone_id"),
        ("surveys_answers", "response_id"),
        ("surveys_answers", "question_id"),
        ("surveys_answers", "option_id"),
        ("surveys_devices", "survey_id"),
        *((table, "municipality_id") for table in TABLES),
    ):
        op.create_index(op.f(f"ix_{table}_{column}"), table, [column])
    for table in TABLES:
        enable_tenant_rls(table)


def downgrade() -> None:
    """Downgrade schema."""
    for table in reversed(TABLES):
        op.drop_table(table)
