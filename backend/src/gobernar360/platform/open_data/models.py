"""What a municipality chose for its open-data catalogue, and the copies anyone can read."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gobernar360.core.db import AuditMixin, Base, TenantMixin, not_exported, uuid_pk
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


class OpenDataset(TenantMixin, AuditMixin, Base):
    """A dataset as the municipality manages it: whether it is shown, what it says of itself
    and, when people keep it, its data.

    It is how things stand now. What the public has seen is in its versions: `catalogue.copy`
    makes one when what it is about to show is not what the last one showed.
    """

    __tablename__ = "open_datasets"
    __table_args__ = (
        UniqueConstraint("municipality_id", "dataset_key"),
        CheckConstraint(
            "NOT own OR (title IS NOT NULL AND description IS NOT NULL "
            "AND themes IS NOT NULL AND periodicity IS NOT NULL)",
            name="own_says_what_it_is",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dataset_key: Mapped[str] = mapped_column(String(100), nullable=False)
    # The dashboard that offers it; None for the platform's own and the municipality's.
    dashboard_key: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # Created by the municipality: there is no definition behind it, only what is here.
    own: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    # Whether it is in the public catalogue, once it has something to show.
    visible: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    # What the municipality says instead of the definition. None: what the definition says.
    title: Mapped[str | None] = mapped_column(String(100), nullable=True)
    description: Mapped[str | None] = mapped_column(String(1500), nullable=True)
    source: Mapped[str | None] = mapped_column(String(300), nullable=True)
    themes: Mapped[list[str] | None] = mapped_column(ARRAY(String(4)), nullable=True)
    keywords: Mapped[list[str] | None] = mapped_column(ARRAY(String(60)), nullable=True)
    periodicity: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # The file last uploaded, as `files.stored` writes it. None: the data is worked out.
    content: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    # When its data last changed: what whoever uploaded it says, or what the platform knows.
    data_modified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Who made the changes no version has yet, and what they said about them.
    pending_author: Mapped[str | None] = mapped_column(String(200), nullable=True)
    pending_note: Mapped[str] = mapped_column(
        String(500), nullable=False, default="", server_default=""
    )


class DatasetVersion(TenantMixin, Base):
    """What the public could see of a dataset from one moment until the next version.

    Never changed afterwards, except to withdraw its files.
    """

    __tablename__ = "dataset_versions"
    __table_args__ = (UniqueConstraint("dataset_id", "number"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("open_datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # The name of whoever changed it, as it was: shown to the public, whatever happens to the
    # account later. None when nobody did: the platform worked out new data.
    author_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    note: Mapped[str] = mapped_column(String(500), nullable=False)
    # What it said of itself, and what is different from the version before
    # (`versions.details`, `versions.Changes`).
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    changes: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    data_modified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # SHA-256 of its columns and rows.
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    rows: Mapped[int] = mapped_column(Integer, nullable=False)
    # Its data, to make its files with today's rules for small counts and names. Only of
    # datasets whose data comes from outside (`DatasetDefinition.external`).
    content: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB(none_as_null=True), nullable=True, deferred=True
    )
    # Set when somebody took its files out.
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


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
    __table_args__ = (
        UniqueConstraint("municipality_id"),
        not_exported("publication.refresh_site writes it again"),
    )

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
    __table_args__ = (
        UniqueConstraint("municipality_id", "dataset_key"),
        not_exported("publication.refresh_site writes it again"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    municipality_id: Mapped[uuid.UUID] = _site_fk()
    dataset_key: Mapped[str] = mapped_column(String(100), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    # Title, description, columns and the rest of what the catalogue says about it, as
    # `catalogue.describe` writes it.
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # When it last changed in any way, and when its data did.
    modified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    data_modified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # The files, small counts and names of people already out. Read one at a time.
    csv: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
    json: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    xlsx: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)


class PublicDatasetVersion(Base):
    """An entry of the public log of changes of a dataset."""

    __tablename__ = "public_dataset_versions"
    __table_args__ = (
        UniqueConstraint("municipality_id", "dataset_key", "number"),
        not_exported("publication.refresh_site writes it again"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    municipality_id: Mapped[uuid.UUID] = _site_fk()
    dataset_key: Mapped[str] = mapped_column(String(100), nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    author_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    note: Mapped[str] = mapped_column(String(500), nullable=False)
    changes: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    data_modified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    rows: Mapped[int] = mapped_column(Integer, nullable=False)
    withdrawn: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # Of versions before the last one; None when its files are not kept or were taken out.
    csv: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    json: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    xlsx: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    # What its data was of, when it is one of several: sept-26.
    label: Mapped[str] = mapped_column(String(40), nullable=False, default="", server_default="")
    # SHA-256 of the version its files were made from and the rules they follow (small counts,
    # the people registry): while neither changes, they are not made again.
    made_from: Mapped[str | None] = mapped_column(String(64), nullable=True)


class PublicDatasetFile(Base):
    """A file of a dataset besides its data: the scale of another month, an ordinance.

    Apart from the site row, unlike the other copies, because ordinances are large: `catalogue`
    adds the missing ones and takes out the rest instead of writing them all again.
    """

    __tablename__ = "public_dataset_files"
    __table_args__ = (
        UniqueConstraint("municipality_id", "dataset_key", "name"),
        not_exported("publication.refresh_site writes it again"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    municipality_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("municipalities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_key: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    sha512: Mapped[str] = mapped_column(String(128), nullable=False)
    body: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
