"""Email alerts of the purchases dashboard: calls that are about to close."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from gobernar360.core.config import get_settings
from gobernar360.dashboards.procurement.models import ACTIVE, Settings, Tender
from gobernar360.dashboards.registry import Alert
from gobernar360.platform.texts import format_date, text

TENDER_CLOSING = "tender_closing"
DEFAULT_DAYS = 3


def get_alerts(db: Session, today: date) -> list[Alert]:
    """One alert per call that closes within the days the municipality chose, the first one
    first."""
    days = db.scalar(select(Settings.closing_alert_days))
    limit = today + timedelta(days=DEFAULT_DAYS if days is None else days)
    tenders = db.scalars(
        select(Tender)
        .where(Tender.status == ACTIVE, Tender.closes_on.between(today, limit))
        .order_by(Tender.closes_on, Tender.closes_at.asc().nulls_last(), Tender.number)
    )
    settings = get_settings()
    return [
        Alert(
            kind=TENDER_CLOSING,
            # A call that is extended closes again: that is another event.
            event_key=f"{tender.id}:{tender.closes_on.isoformat()}",
            params={
                "tender": tender.title,
                "closes": _closes(tender),
                "link": settings.app_link(f"/d/procurement/tenders/{tender.id}"),
            },
        )
        for tender in tenders
    ]


def _closes(tender: Tender) -> str:
    day = format_date(tender.closes_on)
    if tender.closes_at is None:
        return day
    return text("procurement.closesAt", date=day, time=tender.closes_at.strftime("%H:%M"))
