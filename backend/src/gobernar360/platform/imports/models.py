"""Files being loaded, what each one changed, and the columns to remember. Tenant data."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, deferred, mapped_column

from gobernar360.core.db import AuditMixin, Base, TenantMixin, uuid_pk

DRAFT, APPLIED, UNDONE = "draft", "applied", "undone"
STATUSES = (DRAFT, APPLIED, UNDONE)


class DataImport(TenantMixin, AuditMixin, Base):
    """A file: uploaded and checked (draft), applied, or applied and undone."""

    __tablename__ = "data_imports"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'applied', 'undone')", name="status_valid"),
        # A finished import keeps what it did, not the file.
        CheckConstraint("(status = 'draft') = (content IS NOT NULL)", name="content_while_draft"),
        CheckConstraint("(status = 'draft') = (applied_at IS NULL)", name="applied_has_date"),
        CheckConstraint("(status = 'undone') = (undone_at IS NOT NULL)", name="undone_has_date"),
        Index("ix_data_imports_dashboard", "municipality_id", "dashboard_key", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dashboard_key: Mapped[str] = mapped_column(String(50), nullable=False)
    kind: Mapped[str] = mapped_column(String(50), nullable=False)
    file_name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=DRAFT, server_default=DRAFT
    )
    content: Mapped[bytes | None] = deferred(mapped_column(LargeBinary, nullable=True))
    # {"sheet": 0, "header_row": 1, "columns": {field: column}, "options": {...}}
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    # The last check: {"counts", "totals", "notes", "digest", "headers"}. Null until every required
    # column is chosen.
    preview: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    # Its rows: [{"line", "action", "label", "problems"}]; a rejected one keeps its cells, to
    # be given back for correction.
    rows: Mapped[list[dict[str, Any]] | None] = deferred(
        mapped_column(JSONB(none_as_null=True), nullable=True)
    )
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DataImportChange(TenantMixin, Base):
    """A record an import created or updated, as it was before and as the import left it."""

    __tablename__ = "data_import_changes"
    __table_args__ = (
        UniqueConstraint("import_id", "position"),
        CheckConstraint("(action = 'created') = (before IS NULL)", name="updated_has_before"),
        CheckConstraint("action IN ('created', 'updated')", name="action_valid"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    import_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("data_imports.id", ondelete="CASCADE"), nullable=False
    )
    # The order they were written in: undoing goes backwards.
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    action: Mapped[str] = mapped_column(String(10), nullable=False)
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    after: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class DataImportJob(TenantMixin, Base):
    """A large file being applied or undone while people do something else: how far it got.

    Written in transactions of its own, because the work itself is a single one.
    """

    __tablename__ = "data_import_jobs"
    __table_args__ = (
        CheckConstraint("step IN ('apply', 'undo')", name="step_valid"),
        CheckConstraint("state IN ('running', 'done', 'failed')", name="state_valid"),
        CheckConstraint("(state = 'failed') = (error IS NOT NULL)", name="failed_has_error"),
    )

    import_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("data_imports.id", ondelete="CASCADE"), primary_key=True
    )
    step: Mapped[str] = mapped_column(String(10), nullable=False)
    state: Mapped[str] = mapped_column(String(10), nullable=False)
    done: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    total: Mapped[int] = mapped_column(Integer, nullable=False)
    # The code of the error, as the API gives it.
    error: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # The last sign of life: a process that stops leaves the job running.
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ImportTemplate(TenantMixin, AuditMixin, Base):
    """The columns of a file the municipality loads every month, to choose them once."""

    __tablename__ = "import_templates"
    __table_args__ = (UniqueConstraint("municipality_id", "dashboard_key", "kind", "name"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    dashboard_key: Mapped[str] = mapped_column(String(50), nullable=False)
    kind: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # The header each field is under: {field: header}.
    headers: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False)
