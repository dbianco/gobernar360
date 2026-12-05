"""The history of a process: who did what, when and why.

Every write of this dashboard leaves an entry here. It has two readers: whoever audits a
purchase, and the figures of past days, which need the state of each process on that day.
"""

import uuid
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import date, time
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import distinct_on

from gobernar360.dashboards.procurement.models import CREATED, MOVED, TENDER, Event, Tender
from gobernar360.platform.access import RequestContext
from gobernar360.platform.subjects import Subject


@dataclass(frozen=True)
class Change:
    """One value before and after, as text. Null: there was none, or there is none any more."""

    field: str
    before: str | None
    after: str | None


def plain(value: Any) -> str | None:
    """A value as the history keeps it."""
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    if isinstance(value, time):
        return value.strftime("%H:%M")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def compared(entity: Any, fields: dict[str, Any]) -> list[Change]:
    """What writing these fields would change. Call it before writing them."""
    return [
        Change(name, before, after)
        for name, value in fields.items()
        if (before := plain(getattr(entity, name))) != (after := plain(value))
    ]


def record(
    ctx: RequestContext,
    tender_id: uuid.UUID,
    target: str,
    action: str,
    target_id: uuid.UUID,
    *,
    label: str = "",
    party: Subject | None = None,
    status: str | None = None,
    day: date | None = None,
    reason: str = "",
    changes: Iterable[Change] = (),
) -> None:
    event = Event(
        municipality_id=ctx.municipality_id,
        tender_id=tender_id,
        user_id=ctx.user.id if ctx.user else None,
        author=ctx.user.full_name if ctx.user else "",
        target=target,
        action=action,
        target_id=target_id,
        label=label,
        status=status,
        date=day,
        reason=reason,
        changes=[asdict(change) for change in changes],
    )
    event.subject = party
    ctx.db.add(event)
    ctx.db.flush()


def _states() -> Select[Any]:
    """The states of each process, the one in force first. The day it was typed in says nothing
    once it has moved: an old purchase may be loaded today."""
    return (
        select(Event)
        .where(Event.target == TENDER, Event.action.in_((CREATED, MOVED)))
        .order_by(
            Event.tender_id,
            (Event.action == MOVED).desc(),
            Event.date.desc(),
            Event.happened_at.desc(),
        )
        .ext(distinct_on(Event.tender_id))
    )


def states_on(ctx: RequestContext, day: date) -> dict[uuid.UUID, str]:
    """The state each process was in at the end of a day; those of later are left out."""
    return {
        event.tender_id: event.status
        for event in ctx.db.scalars(_states().where(Event.date <= day))
    }


def last_state(ctx: RequestContext, tender: Tender) -> Event:
    return ctx.db.scalars(_states().where(Event.tender_id == tender.id)).one()
