"""Tables of the AI assistant.

Two are of the platform (the installation's provider and what each municipality chose); the
reports, conversations and messages are tenant data protected by row-level security.
"""

import datetime as dt
import uuid

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from gobernar360.core.db import AuditMixin, Base, TenantMixin, not_exported, uuid_pk

REPORT_STATES = ("generating", "ready", "failed")
MESSAGE_STATES = ("pending", "ready", "failed")
ROLES = ("user", "assistant")
PROMPT_MAX = 5000
TITLE_MAX = 80
DEFAULT_MODEL = "claude-sonnet-5-5"


# The column helpers run once, while the models are imported, where mutation testing cannot
# reach them; tests/test_models_match_migrations.py checks the schema they build.
def _fk(target: str, ondelete: str = "RESTRICT") -> Mapped[uuid.UUID]:  # pragma: no mutate block
    return mapped_column(Uuid, ForeignKey(target, ondelete=ondelete), nullable=False, index=True)


def _in(column: str, values: tuple[str, ...]) -> str:  # pragma: no mutate block
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


def _count(default: int) -> Mapped[int]:  # pragma: no mutate block
    return mapped_column(Integer, nullable=False, default=default, server_default=str(default))


class AiInstallationSettings(Base):
    """The provider of the whole installation, loaded by the operator: one row, made when first
    read. The token is encrypted with the installation's key and is never given back."""

    __tablename__ = "ai_installation_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        not_exported("the token and the limits belong to this installation"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    encrypted_token: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    model: Mapped[str] = mapped_column(
        String(100), nullable=False, default=DEFAULT_MODEL, server_default=DEFAULT_MODEL
    )
    regenerations_per_day: Mapped[int] = _count(3)
    messages_per_user_day: Mapped[int] = _count(30)
    messages_per_municipality_day: Mapped[int] = _count(300)


class AiMunicipalitySettings(Base):
    """What each municipality chose, like `municipality_settings`: a platform table, read by
    routes that filter it by the active municipality."""

    __tablename__ = "ai_municipality_settings"

    id: Mapped[uuid.UUID] = uuid_pk()
    municipality_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("municipalities.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    # The operator can close it for one municipality; its administrators turn it on.
    allowed: Mapped[bool] = mapped_column(nullable=False, default=True, server_default=true())
    enabled: Mapped[bool] = mapped_column(nullable=False, default=False, server_default=false())
    prompt: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    prompt_version: Mapped[int] = _count(1)
    # Over the installation's, when the operator sets them.
    regenerations_per_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    messages_per_user_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    messages_per_municipality_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class AiReport(TenantMixin, AuditMixin, Base):
    """The diagnosis of a day for whoever sees a set of dashboards. The context is what was
    sent to the provider, as it was sent."""

    __tablename__ = "ai_reports"
    __table_args__ = (
        CheckConstraint(_in("state", REPORT_STATES), name="state_valid"),
        UniqueConstraint("municipality_id", "scope", "day", name="uq_ai_reports_scope_day"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # The dashboards visible, sorted and joined with commas.
    scope: Mapped[str] = mapped_column(String(500), nullable=False)
    day: Mapped[dt.date] = mapped_column(Date, nullable=False)
    state: Mapped[str] = mapped_column(String(20), nullable=False)
    context: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_version: Mapped[int] = mapped_column(Integer, nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    diagnosis: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    # Why it failed: a short code, never what the provider said.
    error: Mapped[str] = mapped_column(String(20), nullable=False, default="", server_default="")
    regenerations: Mapped[int] = _count(0)
    input_tokens: Mapped[int] = _count(0)
    output_tokens: Mapped[int] = _count(0)
    requested_by: Mapped[uuid.UUID] = _fk("users.id")
    requested_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AiConversation(TenantMixin, AuditMixin, Base):
    """Somebody's questions about a report. Nobody else reads it."""

    __tablename__ = "ai_conversations"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = _fk("users.id", "CASCADE")
    report_id: Mapped[uuid.UUID] = _fk("ai_reports.id", "CASCADE")
    # The report's `regenerations` when it began: another means the data was replaced.
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(TITLE_MAX), nullable=False)


class AiMessage(TenantMixin, AuditMixin, Base):
    __tablename__ = "ai_messages"
    __table_args__ = (
        CheckConstraint(_in("role", ROLES), name="role_valid"),
        CheckConstraint(_in("state", MESSAGE_STATES), name="state_valid"),
        Index("ix_ai_messages_day", "municipality_id", "user_id", "day"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    conversation_id: Mapped[uuid.UUID] = _fk("ai_conversations.id", "CASCADE")
    user_id: Mapped[uuid.UUID] = _fk("users.id", "CASCADE")
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    state: Mapped[str] = mapped_column(String(20), nullable=False)
    day: Mapped[dt.date] = mapped_column(Date, nullable=False)
    input_tokens: Mapped[int] = _count(0)
    output_tokens: Mapped[int] = _count(0)
