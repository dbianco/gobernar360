"""Stored copies of public layers and the views people save. All are tenant data."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gobernar360.core.db import AuditMixin, Base, TenantMixin, uuid_pk
from gobernar360.platform.geo.types import Geometry


class MapLayer(TenantMixin, Base):
    """A public layer copied for a municipality: when, how big, and whether it is usable."""

    __tablename__ = "map_layers"
    __table_args__ = (
        UniqueConstraint("municipality_id", "layer"),
        CheckConstraint("status IN ('loading', 'ready', 'failed')", name="status_valid"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # A key of the catalogue.
    layer: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    feature_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # Why the last fetch failed; empty otherwise.
    error: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")


class MapLayerFeature(TenantMixin, Base):
    """One feature of a stored layer, with only the properties the catalogue keeps."""

    __tablename__ = "map_layer_features"
    __table_args__ = (
        Index("ix_map_layer_features_municipality_id_layer", "municipality_id", "layer"),
        Index("ix_map_layer_features_geometry", "geometry", postgresql_using="gist"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    layer: Mapped[str] = mapped_column(String(50), nullable=False)
    source_id: Mapped[str] = mapped_column(String(100), nullable=False)
    properties: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    geometry: Mapped[dict[str, Any]] = mapped_column(
        Geometry("Geometry"), nullable=False, deferred=True
    )


class MapView(TenantMixin, AuditMixin, Base):
    """A map saved by a member: which layers, where, and whether others may open it."""

    __tablename__ = "map_views"

    id: Mapped[uuid.UUID] = uuid_pk()
    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    state: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    shared: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
