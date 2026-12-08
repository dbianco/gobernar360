"""CSV downloads: the offers for every member, the applicants for editors and above."""

from fastapi import APIRouter, Response
from sqlalchemy import func, select

from gobernar360.dashboards.jobs.access import Editor, Viewer
from gobernar360.dashboards.jobs.models import Applicant, Application, Offer
from gobernar360.dashboards.jobs.offers_router import present
from gobernar360.platform.api_types import Year
from gobernar360.platform.clock import Today
from gobernar360.platform.csv_export import csv_response, safe_text
from gobernar360.platform.models import Person

router = APIRouter()

OFFER_COLUMNS = (
    "opened_on",
    "closes_on",
    "state",
    "title",
    "employer",
    "openings",
    "applications",
    "called",
    "hired",
)
APPLICATION_COLUMNS = (
    "applied_on",
    "offer",
    "last_name",
    "first_name",
    "dni",
    "phone",
    "email",
    "profile",
    "state",
    "state_on",
)


@router.get("/export/offers.csv")
def export_offers(ctx: Viewer, today: Today, year: Year | None = None) -> Response:
    """Those opened in a year. An employer the member may not know is left empty."""
    year = year or today.year
    offers = ctx.db.scalars(
        select(Offer)
        .where(func.extract("year", Offer.opened_on) == year)
        .order_by(Offer.opened_on, Offer.id)
    )
    rows = (
        (
            offer.opened_on,
            offer.closes_on or "",
            offer.state,
            safe_text(offer.title),
            safe_text(offer.employer.name or ""),
            offer.openings,
            offer.applications.total,
            offer.applications.called,
            offer.applications.hired,
        )
        for offer in present(ctx, offers, today)
    )
    return csv_response(f"jobs-offers-{year}.csv", OFFER_COLUMNS, rows)


@router.get("/export/applications.csv")
def export_applications(ctx: Editor, today: Today, year: Year | None = None) -> Response:
    year = year or today.year
    applications = ctx.db.scalars(
        select(Application)
        .join(Applicant, Application.applicant_id == Applicant.id)
        .join(Person, Applicant.person_id == Person.id)
        .where(func.extract("year", Application.applied_on) == year)
        .order_by(Application.applied_on, Application.id)
    )
    rows = (
        (
            row.applied_on,
            safe_text(row.offer.title),
            safe_text(row.applicant.person.last_name),
            safe_text(row.applicant.person.first_name),
            row.applicant.person.dni or "",
            safe_text(row.applicant.person.phone),
            safe_text(row.applicant.person.email),
            safe_text(row.applicant.profile),
            row.state,
            row.state_on,
        )
        for row in applications
    )
    return csv_response(f"jobs-applications-{year}.csv", APPLICATION_COLUMNS, rows)
