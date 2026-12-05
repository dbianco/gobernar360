"""procurement

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-05 12:00:00

Purchases: contracting processes with their offers, awards, contracts, payments and deliveries,
and the files of open data the public page offers.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gobernar360.core.db import enable_public_copy_rls, enable_tenant_rls

# revision identifiers, used by Alembic.
revision: str = "0029"
down_revision: str | Sequence[str] | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_TABLES = (
    "procurement_settings",
    "procurement_tenders",
    "procurement_links",
    "procurement_offers",
    "procurement_awards",
    "procurement_contracts",
    "procurement_payments",
    "procurement_milestones",
    "procurement_events",
)


def upgrade() -> None:
    op.create_table(
        "procurement_settings",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("last_number", sa.Integer(), server_default="0", nullable=False),
        sa.Column("buyer_name", sa.String(length=200), server_default="", nullable=False),
        sa.Column("buyer_tax_id", sa.String(length=11), server_default="", nullable=False),
        sa.Column("closing_alert_days", sa.Integer(), server_default="3", nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint("closing_alert_days BETWEEN 0 AND 60", name="closing_alert_days_range"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("municipality_id"),
    )
    op.create_index(
        op.f("ix_procurement_settings_municipality_id"),
        "procurement_settings",
        ["municipality_id"],
        unique=False,
    )
    op.create_table(
        "procurement_tenders",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("reference", sa.String(length=100), server_default="", nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("method", sa.String(length=20), nullable=False),
        sa.Column("method_details", sa.String(length=100), server_default="", nullable=False),
        sa.Column("method_rationale", sa.Text(), server_default="", nullable=False),
        sa.Column("category", sa.String(length=20), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("value", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("rationale", sa.Text(), server_default="", nullable=False),
        sa.Column("opens_on", sa.Date(), nullable=True),
        sa.Column("closes_on", sa.Date(), nullable=True),
        sa.Column("closes_at", sa.Time(), nullable=True),
        sa.Column("internal_notes", sa.Text(), server_default="", nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint("category IN ('goods', 'works', 'services')", name="category_valid"),
        sa.CheckConstraint(
            "method IN ('open', 'selective', 'limited', 'direct')", name="method_valid"
        ),
        sa.CheckConstraint(
            "status IN ('planning', 'planned', 'active', 'cancelled', 'unsuccessful', "
            "'complete', 'withdrawn')",
            name="status_valid",
        ),
        sa.CheckConstraint("closes_at IS NULL OR closes_on IS NOT NULL", name="time_has_day"),
        sa.CheckConstraint("closes_on >= opens_on", name="dates_ordered"),
        sa.CheckConstraint("value >= 0", name="value_not_negative"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("municipality_id", "number"),
    )
    op.create_index(
        op.f("ix_procurement_tenders_municipality_id"),
        "procurement_tenders",
        ["municipality_id"],
        unique=False,
    )
    op.create_table(
        "procurement_awards",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column("description", sa.String(length=500), server_default="", nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("value", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("took_effect", sa.Boolean(), nullable=False),
        sa.Column("ended_on", sa.Date(), nullable=True),
        sa.Column("subject_dashboard", sa.String(length=50), nullable=True),
        sa.Column("subject_kind", sa.String(length=50), nullable=True),
        sa.Column("subject_ref", sa.String(length=50), nullable=True),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "(ended_on IS NOT NULL) = (status IN ('cancelled', 'unsuccessful'))",
            name="end_matches_status",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'active', 'cancelled', 'unsuccessful')", name="status_valid"
        ),
        sa.CheckConstraint(
            "num_nulls(subject_dashboard, subject_kind, subject_ref) IN (0, 3)",
            name="subject_complete",
        ),
        sa.CheckConstraint("subject_ref IS NOT NULL", name="subject_present"),
        sa.CheckConstraint("value >= 0", name="value_not_negative"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tender_id"], ["procurement_tenders.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_procurement_awards_municipality_id"),
        "procurement_awards",
        ["municipality_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_procurement_awards_tender_id"), "procurement_awards", ["tender_id"], unique=False
    )
    op.create_table(
        "procurement_events",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column(
            "happened_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("author", sa.String(length=200), server_default="", nullable=False),
        sa.Column("target", sa.String(length=20), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("label", sa.String(length=200), server_default="", nullable=False),
        sa.Column("status", sa.String(length=20), nullable=True),
        sa.Column("date", sa.Date(), nullable=True),
        sa.Column("reason", sa.String(length=500), server_default="", nullable=False),
        sa.Column("changes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("subject_dashboard", sa.String(length=50), nullable=True),
        sa.Column("subject_kind", sa.String(length=50), nullable=True),
        sa.Column("subject_ref", sa.String(length=50), nullable=True),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "action <> 'moved' OR (status IS NOT NULL AND date IS NOT NULL)", name="move_complete"
        ),
        sa.CheckConstraint(
            "action IN ('created', 'updated', 'deleted', 'moved')", name="action_valid"
        ),
        sa.CheckConstraint(
            "target IN ('tender', 'offer', 'award', 'contract', 'payment', 'milestone')",
            name="target_valid",
        ),
        sa.CheckConstraint(
            "num_nulls(subject_dashboard, subject_kind, subject_ref) IN (0, 3)",
            name="subject_complete",
        ),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tender_id"], ["procurement_tenders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_procurement_events_municipality_id"),
        "procurement_events",
        ["municipality_id"],
        unique=False,
    )
    op.create_index(
        "ix_procurement_events_tender",
        "procurement_events",
        ["tender_id", "happened_at"],
        unique=False,
    )
    op.create_table(
        "procurement_links",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("subject_dashboard", sa.String(length=50), nullable=True),
        sa.Column("subject_kind", sa.String(length=50), nullable=True),
        sa.Column("subject_ref", sa.String(length=50), nullable=True),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("role IN ('budget_line', 'project')", name="role_valid"),
        sa.CheckConstraint(
            "num_nulls(subject_dashboard, subject_kind, subject_ref) IN (0, 3)",
            name="subject_complete",
        ),
        sa.CheckConstraint("subject_ref IS NOT NULL", name="subject_present"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tender_id"], ["procurement_tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tender_id", "role"),
    )
    op.create_index(
        op.f("ix_procurement_links_municipality_id"),
        "procurement_links",
        ["municipality_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_procurement_links_tender_id"), "procurement_links", ["tender_id"], unique=False
    )
    op.create_table(
        "procurement_offers",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column("received_on", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("notes", sa.String(length=500), server_default="", nullable=False),
        sa.Column("subject_dashboard", sa.String(length=50), nullable=True),
        sa.Column("subject_kind", sa.String(length=50), nullable=True),
        sa.Column("subject_ref", sa.String(length=50), nullable=True),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint("status IN ('valid', 'disqualified', 'withdrawn')", name="status_valid"),
        sa.CheckConstraint("amount >= 0", name="amount_not_negative"),
        sa.CheckConstraint(
            "num_nulls(subject_dashboard, subject_kind, subject_ref) IN (0, 3)",
            name="subject_complete",
        ),
        sa.CheckConstraint("subject_ref IS NOT NULL", name="subject_present"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tender_id"], ["procurement_tenders.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tender_id", "subject_dashboard", "subject_kind", "subject_ref"),
    )
    op.create_index(
        op.f("ix_procurement_offers_municipality_id"),
        "procurement_offers",
        ["municipality_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_procurement_offers_tender_id"), "procurement_offers", ["tender_id"], unique=False
    )
    op.create_table(
        "public_datasets",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.Column("dashboard_key", sa.String(length=50), nullable=False),
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["municipality_id"], ["public_sites.municipality_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("municipality_id", "key"),
    )
    op.create_index(
        op.f("ix_public_datasets_municipality_id"),
        "public_datasets",
        ["municipality_id"],
        unique=False,
    )
    op.create_table(
        "procurement_contracts",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("award_id", sa.Uuid(), nullable=False),
        sa.Column("reference", sa.String(length=100), server_default="", nullable=False),
        sa.Column("description", sa.String(length=500), server_default="", nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("signed_on", sa.Date(), nullable=True),
        sa.Column("starts_on", sa.Date(), nullable=True),
        sa.Column("ends_on", sa.Date(), nullable=True),
        sa.Column("value", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("ended_on", sa.Date(), nullable=True),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "(ended_on IS NOT NULL) = (status IN ('cancelled', 'terminated'))",
            name="end_matches_status",
        ),
        sa.CheckConstraint(
            "signed_on IS NOT NULL OR status IN ('pending', 'cancelled')",
            name="signed_when_in_force",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'active', 'cancelled', 'terminated')", name="status_valid"
        ),
        sa.CheckConstraint("ends_on >= starts_on", name="dates_ordered"),
        sa.CheckConstraint("value >= 0", name="value_not_negative"),
        sa.ForeignKeyConstraint(["award_id"], ["procurement_awards.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_procurement_contracts_award_id"),
        "procurement_contracts",
        ["award_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_procurement_contracts_municipality_id"),
        "procurement_contracts",
        ["municipality_id"],
        unique=False,
    )
    op.create_table(
        "procurement_milestones",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("contract_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("met_on", sa.Date(), nullable=True),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["contract_id"], ["procurement_contracts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_procurement_milestones_contract_id"),
        "procurement_milestones",
        ["contract_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_procurement_milestones_municipality_id"),
        "procurement_milestones",
        ["municipality_id"],
        unique=False,
    )
    op.create_table(
        "procurement_payments",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("contract_id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("reference", sa.String(length=100), server_default="", nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint("amount > 0", name="amount_positive"),
        sa.ForeignKeyConstraint(["contract_id"], ["procurement_contracts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_procurement_payments_contract_id"),
        "procurement_payments",
        ["contract_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_procurement_payments_municipality_id"),
        "procurement_payments",
        ["municipality_id"],
        unique=False,
    )
    for table in TENANT_TABLES:
        enable_tenant_rls(table)
    enable_public_copy_rls("public_datasets")


def downgrade() -> None:
    op.drop_index(
        op.f("ix_procurement_payments_municipality_id"), table_name="procurement_payments"
    )
    op.drop_index(op.f("ix_procurement_payments_contract_id"), table_name="procurement_payments")
    op.drop_table("procurement_payments")
    op.drop_index(
        op.f("ix_procurement_milestones_municipality_id"), table_name="procurement_milestones"
    )
    op.drop_index(
        op.f("ix_procurement_milestones_contract_id"), table_name="procurement_milestones"
    )
    op.drop_table("procurement_milestones")
    op.drop_index(
        op.f("ix_procurement_contracts_municipality_id"), table_name="procurement_contracts"
    )
    op.drop_index(op.f("ix_procurement_contracts_award_id"), table_name="procurement_contracts")
    op.drop_table("procurement_contracts")
    op.drop_index(op.f("ix_public_datasets_municipality_id"), table_name="public_datasets")
    op.drop_table("public_datasets")
    op.drop_index(op.f("ix_procurement_offers_tender_id"), table_name="procurement_offers")
    op.drop_index(op.f("ix_procurement_offers_municipality_id"), table_name="procurement_offers")
    op.drop_table("procurement_offers")
    op.drop_index(op.f("ix_procurement_links_tender_id"), table_name="procurement_links")
    op.drop_index(op.f("ix_procurement_links_municipality_id"), table_name="procurement_links")
    op.drop_table("procurement_links")
    op.drop_index("ix_procurement_events_tender", table_name="procurement_events")
    op.drop_index(op.f("ix_procurement_events_municipality_id"), table_name="procurement_events")
    op.drop_table("procurement_events")
    op.drop_index(op.f("ix_procurement_awards_tender_id"), table_name="procurement_awards")
    op.drop_index(op.f("ix_procurement_awards_municipality_id"), table_name="procurement_awards")
    op.drop_table("procurement_awards")
    op.drop_index(op.f("ix_procurement_tenders_municipality_id"), table_name="procurement_tenders")
    op.drop_table("procurement_tenders")
    op.drop_index(
        op.f("ix_procurement_settings_municipality_id"), table_name="procurement_settings"
    )
    op.drop_table("procurement_settings")
