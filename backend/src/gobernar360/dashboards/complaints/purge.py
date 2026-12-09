"""Forgetting who complained from the web, once it is over.

They left it to be told about that complaint. Each municipality says how long it keeps it
(`Intake.contact_days`), counted from the last time the complaint ended; while it is open somebody
may have to ask them something. The complaint itself stays, with nobody's name.
"""

from datetime import datetime, timedelta

from sqlalchemy import delete, func, or_, select

from gobernar360.dashboards.complaints.lifecycle import OPEN_STATES, TRANSITION
from gobernar360.dashboards.complaints.models import (
    DEFAULT_CONTACT_DAYS,
    Complaint,
    ComplaintEvent,
    Intake,
)
from gobernar360.platform.access import RequestContext
from gobernar360.platform.models import EmailOutbox
from gobernar360.platform.tenant_crud import update_entity

CONTACT = ("contact_name", "contact_email", "contact_phone")
NOTHING = dict.fromkeys(CONTACT, "") | {"name_verified": False}


def contact_days(ctx: RequestContext) -> int:
    return ctx.db.scalar(select(Intake.contact_days)) or DEFAULT_CONTACT_DAYS


def purge_contacts(ctx: RequestContext, now: datetime) -> int:
    """Delete the contacts of the municipality whose time is over; how many they were."""
    ended_at = (
        select(func.max(ComplaintEvent.at))
        .where(
            ComplaintEvent.complaint_id == Complaint.id,
            ComplaintEvent.kind == TRANSITION,
        )
        .scalar_subquery()
    )
    over = ctx.db.execute(
        select(Complaint, ended_at)
        .where(
            or_(*(getattr(Complaint, name) != "" for name in CONTACT)),
            Complaint.state.not_in(OPEN_STATES),
            ended_at < now - timedelta(days=contact_days(ctx)),
        )
        .order_by(Complaint.number)
    ).all()
    for complaint, ended in over:
        if complaint.contact_email:
            # The copy of what they were written, which has their address and their name.
            ctx.db.execute(
                delete(EmailOutbox).where(
                    EmailOutbox.to_address == complaint.contact_email,
                    EmailOutbox.status != "pending",
                    EmailOutbox.created_at < ended + timedelta(days=1),
                )
            )
        update_entity(ctx, complaint, NOTHING, trace={"contact": "purged"})
    return len(over)
