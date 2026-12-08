"""sign in with cidi

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-08 20:00:00

Members and residents who sign in with their CiDi account (tasks 22 and 24).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from gobernar360.core.db import enable_tenant_rls, grant_app_access

# revision identifiers, used by Alembic.
revision: str = "0043"
down_revision: str | Sequence[str] | None = "0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _id() -> sa.Column:
    return sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def _moment(name: str, **options) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, **options)


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("users", sa.Column("cidi_fingerprint", sa.String(length=64), nullable=True))
    op.add_column("users", sa.Column("cidi_linked_at", sa.DateTime(timezone=True), nullable=True))
    op.create_unique_constraint("users_cidi_fingerprint_key", "users", ["cidi_fingerprint"])

    op.add_column("sessions", sa.Column("cidi_level", sa.SmallInteger(), nullable=True))
    op.drop_constraint("auth_method_valid", "sessions", type_="check")
    op.create_check_constraint(
        "auth_method_valid",
        "sessions",
        "auth_method IN ('password', 'sso', 'cidi')",
    )
    op.create_check_constraint(
        "cidi_has_level",
        "sessions",
        "(auth_method = 'cidi') = (cidi_level IS NOT NULL)",
    )

    for name in ("cidi_staff_enabled", "cidi_residents_enabled"):
        op.add_column(
            "municipality_settings",
            sa.Column(name, sa.Boolean(), server_default=sa.false(), nullable=False),
        )

    op.create_table(
        "cidi_attempts",
        _id(),
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("purpose", sa.String(length=10), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("municipality_id", sa.Uuid(), nullable=True),
        _moment("expires_at"),
        _moment("created_at", server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("state_hash"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="CASCADE"),
        sa.CheckConstraint("purpose IN ('staff', 'link', 'resident')", name=op.f("purpose_valid")),
        sa.CheckConstraint(
            "(purpose = 'link') = (user_id IS NOT NULL)", name=op.f("link_has_user")
        ),
        sa.CheckConstraint(
            "(purpose = 'resident') = (municipality_id IS NOT NULL)",
            name=op.f("resident_has_municipality"),
        ),
    )
    for name in ("user_id", "municipality_id"):
        op.create_index(op.f(f"ix_cidi_attempts_{name}"), "cidi_attempts", [name])
    grant_app_access("cidi_attempts")

    op.create_table(
        "resident_sessions",
        _id(),
        sa.Column("municipality_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("person", sa.String(length=64), nullable=False),
        sa.Column("level", sa.SmallInteger(), nullable=False),
        _moment("expires_at"),
        _moment("created_at", server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
        sa.ForeignKeyConstraint(["municipality_id"], ["municipalities.id"], ondelete="RESTRICT"),
    )
    op.create_index(
        op.f("ix_resident_sessions_municipality_id"), "resident_sessions", ["municipality_id"]
    )
    enable_tenant_rls("resident_sessions")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("resident_sessions")
    op.drop_table("cidi_attempts")
    for name in ("cidi_residents_enabled", "cidi_staff_enabled"):
        op.drop_column("municipality_settings", name)
    op.execute("DELETE FROM sessions WHERE auth_method = 'cidi'")
    op.drop_constraint("cidi_has_level", "sessions", type_="check")
    op.drop_constraint("auth_method_valid", "sessions", type_="check")
    op.create_check_constraint(
        "auth_method_valid", "sessions", "auth_method IN ('password', 'sso')"
    )
    op.drop_column("sessions", "cidi_level")
    op.drop_constraint("users_cidi_fingerprint_key", "users", type_="unique")
    op.drop_column("users", "cidi_linked_at")
    op.drop_column("users", "cidi_fingerprint")
