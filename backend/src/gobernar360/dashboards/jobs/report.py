"""What jobs adds to the monthly report and to the weekly digest: how many, never who."""

from datetime import date

from gobernar360.dashboards.jobs.models import Application, Offer
from gobernar360.dashboards.jobs.summary import HIRED_ONE, count
from gobernar360.dashboards.registry import ReportColumn, ReportTable
from gobernar360.platform.access import RequestContext
from gobernar360.platform.texts import text


def _counts(ctx: RequestContext, first: date, last: date) -> dict[str, int]:
    return {
        "offers": count(ctx, Offer.id, Offer.opened_on.between(first, last)),
        "applications": count(ctx, Application.id, Application.applied_on.between(first, last)),
        "hired": count(ctx, Application.id, HIRED_ONE, Application.state_on.between(first, last)),
    }


def report_tables(ctx: RequestContext, first: date, last: date) -> list[ReportTable]:
    counts = _counts(ctx, first, last)
    if not any(counts.values()):
        return []
    return [
        ReportTable(
            key="jobs.month",
            title="Bolsa de empleo en el mes",
            columns=(ReportColumn("Qué"), ReportColumn("Cantidad", "number")),
            rows=[(text(f"jobs.report.{key}"), value) for key, value in counts.items()],
        )
    ]


def get_digest(ctx: RequestContext, first: date, last: date) -> list[str]:
    counts = _counts(ctx, first, last)
    return [text("digest.jobs.week", **counts)] if any(counts.values()) else []
