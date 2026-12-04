"""What a municipality chose for its open-data catalogue, and the copies anyone can read."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gobernar360.core.db import AuditMixin, Base, TenantMixin, uuid_pk
from gobernar360.platform.open_data.vocabulary import LICENSES


class CatalogSettings(TenantMixin, AuditMixin, Base):
    """How the municipality presents its catalogue. Nothing is published without it: the
    profile asks for a publisher with an address to write to."""

    __tablename__ = "catalog_settings"
    __table_args__ = (
        UniqueConstraint("municipality_id"),
        CheckConstraint(f"license IN {tuple(LICENSES)}", name="license_valid"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(String(1500), nullable=False)
    publisher_name: Mapped[str] = mapped_column(String(200), nullable=False)
    publisher_email: Mapped[str] = mapped_column(String(320), nullable=False)
    license: Mapped[str] = mapped_column(String(20), nullable=False)


class PublishedDataset(TenantMixin, AuditMixin, Base):
    """A dataset the municipality chose to publish.

    It remembers what was last copied, so that the date a dataset says it changed moves only
    when its data does, however many times it is copied again.
    """

    __tablename__ = "published_datasets"
    __table_args__ = (UniqueConstraint("municipality_id", "dataset_key"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    dataset_key: Mapped[str] = mapped_column(String(100), nullable=False)
    # The dashboard that offers it; None for the platform's own.
    dashboard_key: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # SHA-256 of the columns and rows last copied; both None until the first copy.
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    data_modified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


# Published copies, like those of `platform.models`: the public routes read nothing else, and
# removing the site row removes them.


def _site_fk() -> Mapped[uuid.UUID]:
    return mapped_column(
        Uuid,
        ForeignKey("public_sites.municipality_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


class PublicCatalog(Base):
    __tablename__ = "public_catalogs"
    __table_args__ = (UniqueConstraint("municipality_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    municipality_id: Mapped[uuid.UUID] = _site_fk()
    # The municipality's own, which stays when the address of the page changes.
    identifier: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    publisher_name: Mapped[str] = mapped_column(String(200), nullable=False)
    publisher_email: Mapped[str] = mapped_column(String(320), nullable=False)
    license: Mapped[str] = mapped_column(String(20), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    modified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PublicDataset(Base):
    __tablename__ = "public_catalog_datasets"
    __table_args__ = (UniqueConstraint("municipality_id", "dataset_key"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    municipality_id: Mapped[uuid.UUID] = _site_fk()
    dataset_key: Mapped[str] = mapped_column(String(100), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    # Title, description, columns and the rest of what the catalogue says about it, as
    # `catalogue.describe` writes it.
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    modified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # The files, small counts and names of people already out. Read one at a time.
    csv: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
    json: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
