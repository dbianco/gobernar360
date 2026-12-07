"""transparency

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-05 10:00:00

Transparencia activa (task 30): the salary scales, the staff list with what was decided about
its names and the ordinances, as tenant data; and in the public copies, the files a dataset
has besides its data, and spreadsheets.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gobernar360.core.db import enable_public_copy_rls, enable_tenant_rls

# revision identifiers, used by Alembic.
revision: str = "0032"
down_revision: str | Sequence[str] | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_TABLES = (
    "salary_scales",
    "salary_scale_items",
    "officials",
    "staff_names_decisions",
    "ordinances",
    "ordinance_files",
)


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "officials",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("level", sa.String(length=100), nullable=False),
        sa.Column("post", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("duties", sa.String(length=1000), nullable=False),
        sa.Column("reports_to", sa.String(length=200), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column(
            "saved_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_officials_municipality_id"), "officials", ["municipality_id"], unique=False
    )
    op.create_table(
        "ordinances",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("number", sa.String(length=100), nullable=False),
        sa.Column("approved_on", sa.Date(), nullable=True),
        sa.Column("link", sa.String(length=1000), server_default="", nullable=False),
        sa.Column("file_sha512", sa.String(length=128), nullable=True),
        sa.Column("file_bytes", sa.Integer(), nullable=True),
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
        sa.CheckConstraint("(link = '') = (file_sha512 IS NOT NULL)", name="document_or_link"),
        sa.CheckConstraint("kind IN ('budget', 'tariff')", name="kind_valid"),
        sa.CheckConstraint(
            "(file_sha512 IS NULL) = (file_bytes IS NULL)", name="file_is_wholly_known"
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("municipality_id", "kind", "year"),
    )
    op.create_index(
        op.f("ix_ordinances_municipality_id"), "ordinances", ["municipality_id"], unique=False
    )
    op.create_table(
        "public_dataset_files",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.Column("dataset_key", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("sha512", sa.String(length=128), nullable=False),
        sa.Column("body", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("municipality_id", "dataset_key", "name"),
    )
    op.create_index(
        op.f("ix_public_dataset_files_municipality_id"),
        "public_dataset_files",
        ["municipality_id"],
        unique=False,
    )
    op.create_table(
        "salary_scales",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("month", sa.Date(), nullable=False),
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
        sa.CheckConstraint("EXTRACT(day FROM month) = 1", name="month_is_its_first_day"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("municipality_id", "month"),
    )
    op.create_index(
        op.f("ix_salary_scales_municipality_id"), "salary_scales", ["municipality_id"], unique=False
    )
    op.create_table(
        "staff_names_decisions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("publish", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("decided_by_name", sa.String(length=200), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["decided_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("municipality_id", "number"),
    )
    op.create_index(
        op.f("ix_staff_names_decisions_municipality_id"),
        "staff_names_decisions",
        ["municipality_id"],
        unique=False,
    )
    op.create_table(
        "ordinance_files",
        sa.Column("ordinance_id", sa.Uuid(), nullable=False),
        sa.Column("body", sa.LargeBinary(), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ordinance_id"], ["ordinances.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("ordinance_id"),
    )
    op.create_index(
        op.f("ix_ordinance_files_municipality_id"),
        "ordinance_files",
        ["municipality_id"],
        unique=False,
    )
    op.create_table(
        "salary_scale_items",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("scale_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("post", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("basic_salary", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("basic_salary >= 0", name="basic_salary_not_negative"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["scale_id"], ["salary_scales.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("scale_id", "post", "category"),
    )
    op.create_index(
        op.f("ix_salary_scale_items_municipality_id"),
        "salary_scale_items",
        ["municipality_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_salary_scale_items_scale_id"), "salary_scale_items", ["scale_id"], unique=False
    )
    op.add_column("public_dataset_versions", sa.Column("xlsx", sa.LargeBinary(), nullable=True))
    op.add_column(
        "public_dataset_versions",
        sa.Column("label", sa.String(length=40), server_default="", nullable=False),
    )
    op.add_column("public_catalog_datasets", sa.Column("xlsx", sa.LargeBinary(), nullable=True))
    op.alter_column(
        "public_catalog_datasets", "json", existing_type=postgresql.BYTEA(), nullable=True
    )

    for table in TENANT_TABLES:
        enable_tenant_rls(table)
    enable_public_copy_rls("public_dataset_files")

    # A municipality may have created and uploaded one of these by hand: its own goes on being
    # there, at another address, next to the one the platform makes.
    for table in ("open_datasets", "public_catalog_datasets", "public_dataset_versions"):
        op.execute(
            f"""
            UPDATE {table} SET dataset_key = dataset_key || '-propia'
            WHERE dataset_key IN (
                'nomina-de-funcionarios', 'escala-salarial', 'ordenanza-presupuestaria',
                'ordenanza-tarifaria'
            )
            """
        )


def downgrade() -> None:
    """Downgrade schema."""
    # Whatever was shown of them is copied again without them.
    op.execute("DELETE FROM public_catalog_datasets WHERE json IS NULL")
    op.alter_column(
        "public_catalog_datasets", "json", existing_type=postgresql.BYTEA(), nullable=False
    )
    op.drop_column("public_catalog_datasets", "xlsx")
    op.drop_column("public_dataset_versions", "label")
    op.drop_column("public_dataset_versions", "xlsx")
    op.drop_index(op.f("ix_salary_scale_items_scale_id"), table_name="salary_scale_items")
    op.drop_index(op.f("ix_salary_scale_items_municipality_id"), table_name="salary_scale_items")
    op.drop_table("salary_scale_items")
    op.drop_index(op.f("ix_ordinance_files_municipality_id"), table_name="ordinance_files")
    op.drop_table("ordinance_files")
    op.drop_index(
        op.f("ix_staff_names_decisions_municipality_id"), table_name="staff_names_decisions"
    )
    op.drop_table("staff_names_decisions")
    op.drop_index(op.f("ix_salary_scales_municipality_id"), table_name="salary_scales")
    op.drop_table("salary_scales")
    op.drop_index(
        op.f("ix_public_dataset_files_municipality_id"), table_name="public_dataset_files"
    )
    op.drop_table("public_dataset_files")
    op.drop_index(op.f("ix_ordinances_municipality_id"), table_name="ordinances")
    op.drop_table("ordinances")
    op.drop_index(op.f("ix_officials_municipality_id"), table_name="officials")
    op.drop_table("officials")
