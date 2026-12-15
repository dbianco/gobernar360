"""the AI assistant: its settings, reports, conversations and messages

Revision ID: 0048
Revises: 0047
Create Date: 2026-12-15 12:00:00

The installation's provider and each municipality's choices are platform tables; the reports,
conversations and messages are tenant data.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from gobernar360.core.db import enable_tenant_rls, grant_app_access

# revision identifiers, used by Alembic.
revision: str = "0048"
down_revision: str | Sequence[str] | None = "0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamp(column: str) -> sa.Column:
    return sa.Column(
        column, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _create_tenant_table(name: str, *columns: sa.Column | sa.Constraint) -> None:
    op.create_table(
        name,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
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


def _count(name: str, default: int) -> sa.Column:
    return sa.Column(name, sa.Integer(), server_default=str(default), nullable=False)


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "ai_installation_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("encrypted_token", sa.LargeBinary(), nullable=True),
        sa.Column(
            "model", sa.String(length=100), server_default="claude-sonnet-5-5", nullable=False
        ),
        _count("regenerations_per_day", 3),
        _count("messages_per_user_day", 30),
        _count("messages_per_municipality_day", 300),
        sa.CheckConstraint("id = 1", name="ck_single_row"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "ai_municipality_settings",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.Column("allowed", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("prompt", sa.Text(), server_default="", nullable=False),
        _count("prompt_version", 1),
        sa.Column("regenerations_per_day", sa.Integer(), nullable=True),
        sa.Column("messages_per_user_day", sa.Integer(), nullable=True),
        sa.Column("messages_per_municipality_day", sa.Integer(), nullable=True),
        _timestamp("updated_at"),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("municipality_id"),
    )
    _create_tenant_table(
        "ai_reports",
        sa.Column("scope", sa.String(length=500), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("state", sa.String(length=20), nullable=False),
        sa.Column("context", sa.Text(), nullable=False),
        sa.Column("prompt_version", sa.Integer(), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("diagnosis", sa.Text(), server_default="", nullable=False),
        sa.Column("error", sa.String(length=20), server_default="", nullable=False),
        _count("regenerations", 0),
        _count("input_tokens", 0),
        _count("output_tokens", 0),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("state IN ('generating', 'ready', 'failed')", name="ck_state_valid"),
        sa.UniqueConstraint("municipality_id", "scope", "day", name="uq_ai_reports_scope_day"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_ai_reports_requested_by", "ai_reports", ["requested_by"])
    _create_tenant_table(
        "ai_conversations",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("report_id", sa.Uuid(), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=80), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["report_id"], ["ai_reports.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_ai_conversations_user_id", "ai_conversations", ["user_id"])
    op.create_index("ix_ai_conversations_report_id", "ai_conversations", ["report_id"])
    _create_tenant_table(
        "ai_messages",
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("text", sa.Text(), server_default="", nullable=False),
        sa.Column("state", sa.String(length=20), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        _count("input_tokens", 0),
        _count("output_tokens", 0),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_role_valid"),
        sa.CheckConstraint("state IN ('pending', 'ready', 'failed')", name="ck_state_valid"),
        sa.ForeignKeyConstraint(["conversation_id"], ["ai_conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_ai_messages_conversation_id", "ai_messages", ["conversation_id"])
    op.create_index("ix_ai_messages_user_id", "ai_messages", ["user_id"])
    op.create_index("ix_ai_messages_day", "ai_messages", ["municipality_id", "user_id", "day"])
    for table in ("ai_reports", "ai_conversations", "ai_messages"):
        enable_tenant_rls(table)
    grant_app_access("ai_installation_settings")
    grant_app_access("ai_municipality_settings")


def downgrade() -> None:
    """Downgrade schema."""
    for table in (
        "ai_messages",
        "ai_conversations",
        "ai_reports",
        "ai_municipality_settings",
        "ai_installation_settings",
    ):
        op.drop_table(table)
