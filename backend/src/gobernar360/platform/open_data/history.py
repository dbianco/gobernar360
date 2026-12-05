"""The monthly history of the published indicators, as a time series.

It follows what the public page publishes, as the monthly reports do: one choice, not two
that can disagree. Only closed months: the current one still changes every day.
"""

import re
import unicodedata
from datetime import date

from sqlalchemy import func, select, tuple_

from gobernar360.dashboards import registry
from gobernar360.dashboards.registry import DashboardModule, IndicatorDefinition
from gobernar360.platform.access import RequestContext, enabled_dashboard_keys
from gobernar360.platform.indicators import history, last_day, month_of, months_between, shift
from gobernar360.platform.models import IndicatorSnapshot, PublishedIndicator
from gobernar360.platform.open_data.contract import (
    DATE,
    NUMBER,
    DatasetColumn,
    DatasetContent,
    DatasetDefinition,
)
from gobernar360.platform.open_data.vocabulary import MONTHLY

UNITS = {
    None: "Cantidad",
    "percent": "Porcentaje",
    "ratio": "Proporción de 0 a 1",
    "money": "Pesos",
}
TIME_INDEX = DatasetColumn("indice_tiempo", DATE, "Primer día del mes.")


def column_name(text: str) -> str:
    """ "Prestaciones del año" -> "prestaciones_del_anio": without its tilde, "año" is another
    word."""
    plain = unicodedata.normalize("NFKD", text.lower().replace("ñ", "ni"))
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "_", plain).strip("_")


def indicator_column(module: DashboardModule, definition: IndicatorDefinition) -> DatasetColumn:
    return DatasetColumn(
        column_name(definition.display_name),
        NUMBER,
        f"{definition.display_name}. Tablero {module.name or module.key}, al cierre del mes.",
        units=UNITS[definition.unit],
        # The same rule as the public page: what has no unit is counted.
        count=definition.unit is None,
        series=definition.key,
    )


def _published(ctx: RequestContext) -> dict[str, DatasetColumn]:
    chosen = set(ctx.db.scalars(select(PublishedIndicator.indicator_key)))
    enabled = enabled_dashboard_keys(ctx.db, ctx.municipality_id)
    return {
        definition.key: indicator_column(module, definition)
        for module in registry.all_modules()
        if module.key in enabled
        for definition in module.indicators
        if definition.aggregate and definition.key in chosen
    }


def _query(ctx: RequestContext, today: date) -> DatasetContent:
    columns = _published(ctx)
    month = tuple_(IndicatorSnapshot.year, IndicatorSnapshot.month)
    recorded = (
        IndicatorSnapshot.indicator_key.in_(columns),
        IndicatorSnapshot.value.is_not(None),
        month <= shift(month_of(today), -1),
    )
    months = [
        tuple(row)
        for row in ctx.db.execute(
            select(IndicatorSnapshot.year, IndicatorSnapshot.month).where(*recorded).distinct()
        )
    ]
    if not months:
        return DatasetContent(rows=[])
    first, last = min(months), max(months)
    values = history(ctx.db, columns, first, last)
    return DatasetContent(
        columns=(TIME_INDEX, *columns.values()),
        # Every month in between has its row, even one nobody recorded.
        rows=[
            (date(*month, 1), *(values[key].get(month) for key in columns))
            for month in months_between(first, last)
        ],
        modified=ctx.db.scalar(select(func.max(IndicatorSnapshot.taken_at)).where(*recorded)),
        temporal=(date(*first, 1), last_day(last)),
    )


DATASET = DatasetDefinition(
    key="indicadores-mensuales",
    title="Indicadores de gestión por mes",
    description="Valor de cada indicador publicado por el municipio al cierre de cada mes, como "
    "serie de tiempo. Son cifras agregadas: no hay datos de personas.",
    themes=("GOVE",),
    periodicity=MONTHLY,
    keywords=("gestión municipal", "indicadores", "series de tiempo"),
    query=_query,
    time_series=True,
    api=True,
)
