"""What the municipality keeps to publish as transparencia activa."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from gobernar360.core.db import AuditMixin, Base, TenantMixin, created_at_column, uuid_pk

BUDGET, TARIFF = "budget", "tariff"
ORDINANCE_KINDS = (BUDGET, TARIFF)
MAX_POST, MAX_CATEGORY = 200, 100


class SalaryScale(TenantMixin, AuditMixin, Base):
    """The basic salaries in force from one month until the next scale."""

    __tablename__ = "salary_scales"
    __table_args__ = (
        UniqueConstraint("municipality_id", "month"),
        CheckConstraint("EXTRACT(day FROM month) = 1", name="month_is_its_first_day"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    month: Mapped[date] = mapped_column(Date, nullable=False)


class SalaryScaleItem(TenantMixin, Base):
    __tablename__ = "salary_scale_items"
    __table_args__ = (
        UniqueConstraint("scale_id", "post", "category"),
        CheckConstraint("basic_salary >= 0", name="basic_salary_not_negative"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    scale_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("salary_scales.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    # `denominacion_cargo` and `categoria` in the template.
    post: Mapped[str] = mapped_column(String(MAX_POST), nullable=False)
    category: Mapped[str] = mapped_column(String(MAX_CATEGORY), nullable=False)
    basic_salary: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)


class Official(TenantMixin, Base):
    """Somebody of the staff list, with the columns of the template. Personal data: who they are
    goes out only with a decision (`StaffNamesDecision`)."""

    __tablename__ = "officials"

    id: Mapped[uuid.UUID] = uuid_pk()
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    # `nivel_jerarquico`.
    level: Mapped[str] = mapped_column(String(100), nullable=False)
    # `cargo`. With the category, what their basic salary is looked up by.
    post: Mapped[str] = mapped_column(String(MAX_POST), nullable=False)
    category: Mapped[str] = mapped_column(String(MAX_CATEGORY), nullable=False)
    # `funciones` and `dependencia_jerarquica`.
    duties: Mapped[str] = mapped_column(String(1000), nullable=False)
    reports_to: Mapped[str] = mapped_column(String(200), nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    saved_at: Mapped[datetime] = created_at_column()


class StaffNamesDecision(TenantMixin, Base):
    """A decision of the municipality about the names of its officials: to publish them or to
    stop. The last one rules; without any, they are not published. Never changed."""

    __tablename__ = "staff_names_decisions"
    __table_args__ = (UniqueConstraint("municipality_id", "number"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    # From 1 on: which one is the last is not left to a clock.
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    publish: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # The rule or the reason it rests on, e.g. a decree.
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # As it was, whatever happens to the account later.
    decided_by_name: Mapped[str] = mapped_column(String(200), nullable=False)


class Ordinance(TenantMixin, AuditMixin, Base):
    """The budget or the tariff ordinance of a year: a document attached here, or a link to where
    it is published."""

    __tablename__ = "ordinances"
    __table_args__ = (
        UniqueConstraint("municipality_id", "kind", "year"),
        CheckConstraint(f"kind IN {ORDINANCE_KINDS}", name="kind_valid"),
        CheckConstraint("(link = '') = (file_sha512 IS NOT NULL)", name="document_or_link"),
        CheckConstraint(
            "(file_sha512 IS NULL) = (file_bytes IS NULL)", name="file_is_wholly_known"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    # As the municipality writes it: 1234/2025.
    number: Mapped[str] = mapped_column(String(100), nullable=False)
    approved_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    link: Mapped[str] = mapped_column(String(1000), nullable=False, default="", server_default="")
    # What is known of the document without reading it.
    file_sha512: Mapped[str | None] = mapped_column(String(128), nullable=True)
    file_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)


class OrdinanceFile(TenantMixin, Base):
    """The document of an ordinance, apart because it is large and seldom read."""

    __tablename__ = "ordinance_files"

    ordinance_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("ordinances.id", ondelete="CASCADE"), primary_key=True
    )
    body: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
