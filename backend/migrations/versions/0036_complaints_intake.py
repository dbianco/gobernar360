"""complaints intake

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-07 20:00:00

Residents report a problem from the public page (task 14): complaints that come from the web, with
a code to follow them, a way to reach whoever made them if they left one, photos and a place on
the map; and what the municipality decides of its form.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from gobernar360.core.db import enable_tenant_rls
from gobernar360.platform.geo.located import disable_location, enable_location

# revision identifiers, used by Alembic.
revision: str = "0036"
down_revision: str | Sequence[str] | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COMPLAINTS = "complaints_complaints"
CONTACT = {"contact_name": 200, "contact_email": 320, "contact_phone": 50}


def _tenant() -> list[sa.schema.SchemaItem]:
    return [
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
    ]


def _audit() -> list[sa.schema.SchemaItem]:
    return [
        *(
            sa.Column(
                name,
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            )
            for name in ("created_at", "updated_at")
        ),
        *(sa.Column(name, sa.Uuid(), nullable=True) for name in ("created_by", "updated_by")),
        *(
            sa.ForeignKeyConstraint([name], ["users.id"], ondelete="SET NULL")
            for name in ("created_by", "updated_by")
        ),
    ]


def _id() -> list[sa.schema.SchemaItem]:
    return [
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    ]


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        COMPLAINTS,
        sa.Column("origin", sa.String(length=10), server_default="staff", nullable=False),
    )
    op.add_column(COMPLAINTS, sa.Column("tracking_hash", sa.String(length=64), nullable=True))
    for name, length in CONTACT.items():
        op.add_column(
            COMPLAINTS,
            sa.Column(name, sa.String(length=length), server_default="", nullable=False),
        )
    op.create_check_constraint(op.f("origin_valid"), COMPLAINTS, "origin IN ('staff', 'web')")
    op.create_check_constraint(
        op.f("web_has_tracking"), COMPLAINTS, "(origin = 'web') = (tracking_hash IS NOT NULL)"
    )
    op.create_unique_constraint(None, COMPLAINTS, ["municipality_id", "tracking_hash"])
    # Residents do not know the list of zones: an employee chooses it when the map does not.
    op.alter_column(COMPLAINTS, "zone_id", nullable=True)
    enable_location(COMPLAINTS)

    op.add_column(
        "complaints_types",
        sa.Column("is_public", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column(
        "complaints_events",
        sa.Column("message", sa.Text(), server_default="", nullable=False),
    )

    op.create_table(
        "complaints_intake",
        *_id(),
        sa.Column("is_open", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("notice", sa.Text(), server_default="", nullable=False),
        *_tenant(),
        *_audit(),
        sa.UniqueConstraint("municipality_id"),
    )
    op.create_table(
        "complaints_photos",
        *_id(),
        sa.Column("complaint_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("body", sa.LargeBinary(), nullable=False),
        *_tenant(),
        *_audit(),
        sa.ForeignKeyConstraint(["complaint_id"], [f"{COMPLAINTS}.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("complaint_id", "position"),
    )
    op.create_table(
        "complaints_submissions",
        *_id(),
        sa.Column("address_hash", sa.String(length=64), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        *_tenant(),
    )
    op.create_index(
        op.f("ix_complaints_photos_complaint_id"), "complaints_photos", ["complaint_id"]
    )
    for table in ("complaints_intake", "complaints_photos", "complaints_submissions"):
        op.create_index(op.f(f"ix_{table}_municipality_id"), table, ["municipality_id"])
        enable_tenant_rls(table)


def downgrade() -> None:
    """Downgrade schema. Refused by the database while there is a complaint without a zone."""
    for table in ("complaints_submissions", "complaints_photos", "complaints_intake"):
        op.drop_table(table)
    op.drop_column("complaints_events", "message")
    op.drop_column("complaints_types", "is_public")
    disable_location(COMPLAINTS)
    op.alter_column(COMPLAINTS, "zone_id", nullable=False)
    # Their constraints go with them.
    for name in ("origin", "tracking_hash", *CONTACT):
        op.drop_column(COMPLAINTS, name)
