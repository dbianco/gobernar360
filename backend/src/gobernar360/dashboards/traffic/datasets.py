"""What of traffic can be published as open data: counts of many, never a row per incident."""

from datetime import date

from sqlalchemy import extract, func, select

from gobernar360.dashboards.traffic.models import KINDS, FineCount, Incident, Infraction
from gobernar360.dashboards.traffic.report import kind_name
from gobernar360.platform.access import RequestContext
from gobernar360.platform.indicators import last_day
from gobernar360.platform.open_data.contract import (
    DATE,
    INTEGER,
    STRING,
    DatasetColumn,
    DatasetContent,
    DatasetDefinition,
)
from gobernar360.platform.open_data.vocabulary import MONTHLY


def _count(name: str, description: str) -> DatasetColumn:
    return DatasetColumn(name, INTEGER, description, count=True)


def _incidents(ctx: RequestContext, today: date) -> DatasetContent:
    """By year and kind, and not by month: there would be next to none in each."""
    year = extract("year", Incident.date)
    rows = ctx.db.execute(
        select(
            year,
            Incident.kind,
            func.count(Incident.id),
            func.sum(Incident.injured),
            func.sum(Incident.killed),
        )
        .group_by(year, Incident.kind)
        .order_by(year)
    ).all()
    if not rows:
        return DatasetContent(rows=[])
    first, last = int(rows[0][0]), int(rows[-1][0])
    return DatasetContent(
        rows=[
            (date(int(of), 1, 1), kind_name(kind), *counts)
            for of, kind, *counts in sorted(rows, key=lambda row: (row[0], KINDS.index(row[1])))
        ],
        modified=ctx.db.scalar(select(func.max(Incident.updated_at))),
        temporal=(date(first, 1, 1), min(date(last, 12, 31), today)),
    )


def _fines(ctx: RequestContext, today: date) -> DatasetContent:
    rows = ctx.db.execute(
        select(FineCount.year, FineCount.month, Infraction.name, FineCount.count)
        .join(Infraction, FineCount.infraction_id == Infraction.id)
        .order_by(FineCount.year, FineCount.month, func.unaccent(Infraction.name), Infraction.id)
    ).all()
    if not rows:
        return DatasetContent(rows=[])
    first, last = rows[0], rows[-1]
    return DatasetContent(
        rows=[(date(year, month, 1), name, count) for year, month, name, count in rows],
        modified=ctx.db.scalar(select(func.max(FineCount.updated_at))),
        temporal=(date(first.year, first.month, 1), last_day((last.year, last.month))),
    )


DATASETS = (
    DatasetDefinition(
        key="siniestros-viales",
        title="Siniestros viales por año y tipo",
        description="Cantidad de siniestros viales registrados por el municipio en cada año, por "
        "tipo, con las personas heridas y fallecidas. No dice dónde fue ninguno ni quiénes "
        "participaron; las cantidades chicas quedan vacías.",
        themes=("TRAN",),
        periodicity=MONTHLY,
        keywords=("seguridad vial", "siniestros viales", "tránsito"),
        columns=(
            DatasetColumn("anio", DATE, "Primer día del año."),
            DatasetColumn(
                "tipo",
                STRING,
                "Qué pasó: choque, atropello, caída u otro.",
                values=lambda ctx: [kind_name(kind) for kind in KINDS],
            ),
            _count("siniestros", "Cantidad de siniestros."),
            _count("heridos", "Personas heridas."),
            _count("fallecidos", "Personas fallecidas."),
        ),
        query=_incidents,
    ),
    DatasetDefinition(
        key="multas-de-transito",
        title="Multas de tránsito por mes y tipo de infracción",
        description="Cantidad de multas de tránsito labradas por el municipio en cada mes, por "
        "tipo de infracción. No tiene datos de los infractores; las cantidades chicas quedan "
        "vacías.",
        themes=("TRAN",),
        periodicity=MONTHLY,
        keywords=("multas", "infracciones", "tránsito"),
        columns=(
            DatasetColumn("mes", DATE, "Primer día del mes."),
            DatasetColumn(
                "infraccion",
                STRING,
                "Tipo de infracción, como lo nombra el municipio.",
                values=lambda ctx: ctx.db.scalars(select(Infraction.name)).all(),
            ),
            _count("multas", "Cantidad de multas."),
        ),
        query=_fines,
    ),
)
