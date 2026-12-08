"""How much can be sent from the public page, where nobody signs in.

Counted in the database, so it holds whatever processes there are. What is kept is a hash of the
network address, for a day, and tied to nothing: it does not tell what was sent from where.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import DateTime, String, delete, func, select, text
from sqlalchemy.orm import Mapped, mapped_column

from gobernar360.core.db import Base, TenantMixin, not_exported, uuid_pk
from gobernar360.core.errors import ApiError
from gobernar360.platform.public_door import Visit

KEPT_FOR = timedelta(days=1)


class VisitorSubmission(TenantMixin, Base):
    """That something was sent from an address."""

    __tablename__ = "visitor_submissions"
    __table_args__ = (not_exported("only counts what was sent in the last day"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    # What was sent, e.g. "complaints": each has its own limits.
    kind: Mapped[str] = mapped_column(String(50), nullable=False)
    address_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


@dataclass(frozen=True)
class Limit:
    """So many in a period, which is at most a day; from one address or from all of them."""

    most: int
    period: timedelta
    by_address: bool


def count(
    visit: Visit,
    kind: str,
    now: datetime,
    limits: tuple[Limit, ...],
    refusal: Callable[[int], ApiError],
) -> None:
    """Count one more, or refuse it with `refusal(seconds to wait)`.

    Those of a municipality take turns until the request ends, so that many sent at once are
    counted one by one. One that is then refused for something else does not count.
    """
    db = visit.ctx.db
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
        {"key": f"visitors:{kind}:{visit.ctx.municipality_id}"},
    )
    db.execute(delete(VisitorSubmission).where(VisitorSubmission.at <= now - KEPT_FOR))
    for limit in limits:
        conditions = [VisitorSubmission.kind == kind, VisitorSubmission.at > now - limit.period]
        if limit.by_address:
            conditions.append(VisitorSubmission.address_hash == visit.address_hash)
        sent, first = db.execute(
            select(func.count(), func.min(VisitorSubmission.at))
            .select_from(VisitorSubmission)
            .where(*conditions)
        ).one()
        if sent >= limit.most:
            raise refusal(int((first + limit.period - now).total_seconds()) + 1)
    db.add(
        VisitorSubmission(
            municipality_id=visit.ctx.municipality_id,
            kind=kind,
            address_hash=visit.address_hash,
            at=now,
        )
    )
