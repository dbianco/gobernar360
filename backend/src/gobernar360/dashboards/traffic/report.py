"""Tables of the monthly report: counts by kind, which can be handed out and published."""

from datetime import date

from sqlalchemy import func, select

from gobernar360.dashboards.registry import ReportColumn, ReportTable
from gobernar360.dashboards.traffic.geography import between
from gobernar360.dashboards.traffic.models import FineCount, Infraction
from gobernar360.dashboards.traffic.summary import by_kind
from gobernar360.platform.access import RequestContext
from gobernar360.platform.texts import text


def kind_name(kind: str) -> str:
    return text(f"traffic.kinds.{kind}")


def report_tables(ctx: RequestContext, first: date, last: date) -> list[ReportTable]:
    incidents = [row for row in by_kind(ctx, between(first, last)) if row.incidents]
    fines = ctx.db.execute(
        select(Infraction.name, FineCount.count)
        .join(FineCount, FineCount.infraction_id == Infraction.id)
        .where(FineCount.year == first.year, FineCount.month == first.month)
        .order_by(FineCount.count.desc(), func.unaccent(Infraction.name), Infraction.id)
    ).all()
    tables = [
        ReportTable(
            key="traffic.incidents",
            title="Siniestros viales del mes",
            columns=(
                ReportColumn("Tipo"),
                ReportColumn("Siniestros", "number"),
                ReportColumn("Heridos", "number"),
                ReportColumn("Fallecidos", "number"),
            ),
            rows=[
                (kind_name(row.kind), row.incidents, row.injured, row.killed) for row in incidents
            ],
        ),
        ReportTable(
            key="traffic.fines",
            title="Multas de tránsito del mes",
            columns=(ReportColumn("Infracción"), ReportColumn("Multas", "number")),
            rows=[(name, count) for name, count in fines],
        ),
    ]
    return [table for table in tables if table.rows]
