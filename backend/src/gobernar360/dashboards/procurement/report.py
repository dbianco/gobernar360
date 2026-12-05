"""What the purchases dashboard adds to a month's report: what was awarded in it."""

from datetime import date

from gobernar360.dashboards.procurement.figures import awards_between
from gobernar360.dashboards.registry import ReportColumn, ReportTable
from gobernar360.platform import parties
from gobernar360.platform.access import RequestContext
from gobernar360.platform.texts import text


def report_tables(ctx: RequestContext, first: date, last: date) -> list[ReportTable]:
    """The month's awards. The report is handed out, so a person who sold something to the
    municipality is not named in it."""
    awards = awards_between(ctx, first, last)
    if not awards:
        return []
    named = parties.organisations(ctx, {award.subject for award in awards})
    return [
        ReportTable(
            key="procurement.awards",
            title="Compras adjudicadas en el mes",
            columns=(
                ReportColumn("Fecha", "date"),
                ReportColumn("Compra"),
                ReportColumn("Modalidad"),
                ReportColumn("Proveedor"),
                ReportColumn("Moneda"),
                ReportColumn("Importe", "money"),
            ),
            rows=[
                (
                    award.date.isoformat(),
                    award.tender.title,
                    text(f"procurement.methods.{award.tender.method}"),
                    named[award.subject].label
                    if award.subject in named
                    else text("procurement.person"),
                    award.tender.currency,
                    f"{award.value:.2f}",
                )
                for award in awards
            ],
        )
    ]
