"""What the model is given: the aggregates of the dashboards a member sees.

It is made of what the overview already computes (the indicators with their evolution and
targets, the status lights, the indicators that combine dashboards) and the tables of the
current month's report, which hold no personal data because reports are handed out and
published. Never a dashboard's whole summary, which may name projects, actors or zones.
"""

from dataclasses import dataclass
from datetime import date

from gobernar360.dashboards import registry
from gobernar360.platform import indicators
from gobernar360.platform.access import AccessLevel, RequestContext, effective_levels
from gobernar360.platform.indicators import IndicatorEvolution
from gobernar360.platform.overview_router import combined_data, overview_data

NO_DATA = "sin dato"
NO_RECORDS = "(todavía no hay datos cargados en este tablero)"


@dataclass(frozen=True)
class BuiltContext:
    # The dashboards in it, sorted and joined with commas: members with the same share a report.
    scope: str
    dashboards: list[str]
    text: str


def _number(value: float | int | None) -> str:
    return NO_DATA if value is None else f"{value:g}"


def _signed(value: float | int | None) -> str:
    return NO_DATA if value is None else f"{value:+g}"


def _direction(better: bool | None) -> str:
    if better is None:
        return "ni subir ni bajar es mejor"
    return "mejor si sube" if better else "mejor si baja"


def _indicator(name: str, item: IndicatorEvolution, year: int) -> str:
    unit = f", unidad: {item.unit}" if item.unit else ""
    parts = [
        f"- {name}: {_number(item.value)} ({_direction(item.higher_is_better)}{unit})",
        f"mes anterior: {_number(item.previous_value)} "
        f"(cambio {_signed(item.change_previous_month)})",
        f"hace un año: {_number(item.last_year_value)} (cambio {_signed(item.change_last_year)})",
    ]
    if item.target is not None:
        parts.append(
            f"meta {year}: {_number(item.target)} (desvío {_signed(item.deviation)}, "
            f"en camino: {'sí' if item.on_track else 'no'})"
        )
    recent = [
        f"{point.year}-{point.month:02d}={_number(point.value)}"
        for point in item.series
        if point.value is not None
    ]
    if recent:
        parts.append("meses: " + ", ".join(recent))
    return "; ".join(parts)


def _table(table: registry.ReportTable) -> list[str]:
    lines = [f"Tabla: {table.title}", " | ".join(column.title for column in table.columns)]
    lines += [" | ".join("" if cell is None else str(cell) for cell in row) for row in table.rows]
    return lines


def _combined_name(key: str) -> str:
    combined = next(entry for entry in indicators.COMBINED_INDICATORS if entry.key == key)
    names = []
    for part in (combined.numerator, combined.denominator):
        found = registry.find_indicator(part)
        names.append(found[1].name if found else part)
    return f"{names[0]} por cada {names[1]}"


def scope_of(ctx: RequestContext) -> str:
    """The dashboards the member can open now, as a report's scope: cheap, no figures."""
    levels = effective_levels(ctx.db, ctx.membership)
    return ",".join(sorted(key for key, level in levels.items() if level >= AccessLevel.VIEWER))


def build(ctx: RequestContext, today: date) -> BuiltContext:
    overview = {entry.dashboard_key: entry for entry in overview_data(ctx, today)}
    first_day = today.replace(day=1)
    sections: dict[str, list[str]] = {}
    for key, level in effective_levels(ctx.db, ctx.membership).items():
        if level < AccessLevel.VIEWER:
            continue
        module = registry.get_module(key)
        lines: list[str] = []
        entry = overview.get(key)
        if entry is not None:
            lines += [
                _indicator(
                    (module.indicator(item.key) or registry.IndicatorDefinition(item.key)).name
                    or item.key,
                    item,
                    today.year,
                )
                for item in entry.indicators
            ]
            if entry.status:
                lights = ", ".join(f"{s.year}-{s.month:02d} {s.color}" for s in entry.status)
                lines.append(f"Semáforos (el más reciente primero): {lights}")
        if module.report_tables:
            for table in module.report_tables(ctx, first_day, today):
                lines += _table(table)
        # The scope depends on what the member may see, never on whether there is data today.
        sections[key] = [f"## {module.name}", *(lines or [NO_RECORDS])]
    combined = combined_data(ctx, today)
    text_parts = ["\n".join(lines) for _, lines in sorted(sections.items())]
    if combined and sections:
        text_parts.append(
            "\n".join(
                [
                    "## Indicadores que combinan tableros",
                    *(_indicator(_combined_name(item.key), item, today.year) for item in combined),
                ]
            )
        )
    dashboards = sorted(sections)
    if not dashboards:
        return BuiltContext("", [], "")
    text = f"Fecha: {today.isoformat()} (hora de Argentina)\n\n" + "\n\n".join(text_parts)
    return BuiltContext(",".join(dashboards), dashboards, text)
