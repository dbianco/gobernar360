"""What the platform operator did with whole municipalities. It outlives them."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gobernar360.core.db import Base, created_at_column, uuid_pk

EXPORTED, RESTORED, DELETED = "exported", "restored", "deleted"
ACTIONS = (EXPORTED, RESTORED, DELETED)


class PlatformEvent(Base):
    __tablename__ = "platform_events"
    __table_args__ = (
        CheckConstraint(f"action IN {ACTIONS}", name="action_valid"),
        Index("ix_platform_events_municipality", "municipality", "action", "at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    at: Mapped[datetime] = created_at_column()
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    # Not a foreign key: the municipality may be gone.
    municipality: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    # Null for a command. The name stays if the account does not.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    user_name: Mapped[str] = mapped_column(
        String(200), nullable=False, default="", server_default=""
    )
    # Counts and versions, never data of the municipality.
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
