"""open_data_versions

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-04 17:35:06

Managing the open data (task 12): the municipality's own datasets and the texts and files it
gives to the others, the versions the public has seen of each one with who made them, and
the members who may do it.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from gobernar360.core.db import enable_public_copy_rls, enable_tenant_rls

# revision identifiers, used by Alembic.
revision: str = "0031"
down_revision: str | Sequence[str] | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "open_datasets",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("dataset_key", sa.String(length=100), nullable=False),
        sa.Column("dashboard_key", sa.String(length=50), nullable=True),
        sa.Column("own", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("visible", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("title", sa.String(length=100), nullable=True),
        sa.Column("description", sa.String(length=1500), nullable=True),
        sa.Column("source", sa.String(length=300), nullable=True),
        sa.Column("themes", postgresql.ARRAY(sa.String(length=4)), nullable=True),
        sa.Column("keywords", postgresql.ARRAY(sa.String(length=60)), nullable=True),
        sa.Column("periodicity", sa.String(length=20), nullable=True),
        sa.Column(
            "content", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True
        ),
        sa.Column("data_modified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pending_author", sa.String(length=200), nullable=True),
        sa.Column("pending_note", sa.String(length=500), server_default="", nullable=False),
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
            "NOT own OR (title IS NOT NULL AND description IS NOT NULL "
            "AND themes IS NOT NULL AND periodicity IS NOT NULL)",
            name="own_says_what_it_is",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("municipality_id", "dataset_key"),
    )
    op.create_index(
        op.f("ix_open_datasets_municipality_id"), "open_datasets", ["municipality_id"], unique=False
    )
    op.create_table(
        "dataset_versions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("author_name", sa.String(length=200), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("changes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("data_modified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("rows", sa.Integer(), nullable=False),
        sa.Column(
            "content", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True
        ),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["dataset_id"], ["open_datasets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dataset_id", "number"),
    )
    op.create_index(
        op.f("ix_dataset_versions_dataset_id"), "dataset_versions", ["dataset_id"], unique=False
    )
    op.create_index(
        op.f("ix_dataset_versions_municipality_id"),
        "dataset_versions",
        ["municipality_id"],
        unique=False,
    )
    op.create_table(
        "public_dataset_versions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.Column("dataset_key", sa.String(length=100), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("author_name", sa.String(length=200), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=False),
        sa.Column("changes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("data_modified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rows", sa.Integer(), nullable=False),
        sa.Column("withdrawn", sa.Boolean(), nullable=False),
        sa.Column("csv", sa.LargeBinary(), nullable=True),
        sa.Column("json", sa.LargeBinary(), nullable=True),
        sa.Column("made_from", sa.String(length=64), nullable=True),
        sa.ForeignKeyConstraint(
            ["municipality_id"], ["public_sites.municipality_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("municipality_id", "dataset_key", "number"),
    )
    op.create_index(
        op.f("ix_public_dataset_versions_municipality_id"),
        "public_dataset_versions",
        ["municipality_id"],
        unique=False,
    )
    for table in ("open_datasets", "dataset_versions"):
        enable_tenant_rls(table)
    enable_public_copy_rls("public_dataset_versions")

    # What was published goes on being so. Its first version is made the next time it is
    # copied, and is of whoever published it.
    op.execute(
        """
        INSERT INTO open_datasets (
            id, municipality_id, dataset_key, dashboard_key, data_modified_at, pending_author,
            created_at, updated_at, created_by, updated_by
        )
        SELECT published.id, published.municipality_id, dataset_key, dashboard_key,
            data_modified_at, author.full_name,
            published.created_at, published.updated_at, created_by, updated_by
        FROM published_datasets AS published LEFT JOIN users AS author ON author.id = created_by
        """
    )
    op.drop_index(op.f("ix_published_datasets_municipality_id"), table_name="published_datasets")
    op.drop_table("published_datasets")
    op.add_column(
        "memberships",
        sa.Column(
            "manages_open_data", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.add_column(
        "public_catalog_datasets",
        sa.Column("data_modified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        """
        UPDATE public_catalog_datasets AS public SET
            data_modified_at = modified_at,
            data = data || jsonb_build_object('version', jsonb_build_object(
                'number', 1, 'published_at', to_json(issued_at), 'author', pending_author
            ))
        FROM open_datasets AS kept
        WHERE kept.municipality_id = public.municipality_id
            AND kept.dataset_key = public.dataset_key
        """
    )
    op.alter_column("public_catalog_datasets", "data_modified_at", nullable=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("public_catalog_datasets", "data_modified_at")
    op.drop_column("memberships", "manages_open_data")
    op.create_table(
        "published_datasets",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("dataset_key", sa.String(length=100), nullable=False),
        sa.Column("dashboard_key", sa.String(length=50), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("data_modified_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("municipality_id", "dataset_key"),
    )
    op.create_index(
        op.f("ix_published_datasets_municipality_id"),
        "published_datasets",
        ["municipality_id"],
        unique=False,
    )
    enable_tenant_rls("published_datasets")
    # The municipality's own datasets, its texts, files and versions did not exist before.
    op.execute(
        """
        INSERT INTO published_datasets (
            id, municipality_id, dataset_key, dashboard_key, data_modified_at,
            created_at, updated_at, created_by, updated_by
        )
        SELECT id, municipality_id, dataset_key, dashboard_key, data_modified_at,
            created_at, updated_at, created_by, updated_by
        FROM open_datasets WHERE visible AND NOT own
        """
    )
    op.drop_index(
        op.f("ix_public_dataset_versions_municipality_id"), table_name="public_dataset_versions"
    )
    op.drop_table("public_dataset_versions")
    op.drop_index(op.f("ix_dataset_versions_municipality_id"), table_name="dataset_versions")
    op.drop_index(op.f("ix_dataset_versions_dataset_id"), table_name="dataset_versions")
    op.drop_table("dataset_versions")
    op.drop_index(op.f("ix_open_datasets_municipality_id"), table_name="open_datasets")
    op.drop_table("open_datasets")
