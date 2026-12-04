"""The four datasets of transparencia activa, as the open-data catalogue offers them.

The columns of the salary scale and of the staff list are those of the template the Province
gives. What is different, and said in their descriptions: the basic salary is a number.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, timedelta
from functools import partial

from sqlalchemy import select

from gobernar360.platform.access import RequestContext
from gobernar360.platform.indicators import last_day, month_of
from gobernar360.platform.names import NameFinder
from gobernar360.platform.open_data.contract import (
    CSV,
    DATE,
    INTEGER,
    JSON,
    NUMBER,
    STRING,
    XLSX,
    Cell,
    DatasetColumn,
    DatasetContent,
    DatasetDefinition,
    Resource,
    StoredFile,
)
from gobernar360.platform.open_data.vocabulary import EVENTUAL
from gobernar360.platform.transparency.models import (
    BUDGET,
    TARIFF,
    Official,
    Ordinance,
    OrdinanceFile,
    SalaryScale,
    SalaryScaleItem,
    StaffNamesDecision,
)

SALARY_SCALE = "escala-salarial"
STAFF = "nomina-de-funcionarios"
ORDINANCES = {BUDGET: "ordenanza-presupuestaria", TARIFF: "ordenanza-tarifaria"}
KEYS = (STAFF, SALARY_SCALE, *ORDINANCES.values())

# How the Province writes the month of a scale: jul-25, sept-26.
_MONTHS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sept", "oct", "nov", "dic")
_TABLES = (CSV, XLSX, JSON)
_AS_A_NUMBER = (
    "El sueldo básico es un número con punto decimal (1250300.50); la plantilla de la Provincia "
    "lo trae como texto, con coma."
)


def month_label(month: date) -> str:
    return f"{_MONTHS[month.month - 1]}-{month.year % 100:02d}"


def _text(name: str, description: str) -> DatasetColumn:
    return DatasetColumn(name, STRING, description, kept=True)


def _salary(name: str, description: str) -> DatasetColumn:
    return DatasetColumn(name, NUMBER, description, units="Pesos por mes", count=False)


# The salary scale


@dataclass(frozen=True)
class Scale:
    scale: SalaryScale
    items: list[SalaryScaleItem]


def scales_of(ctx: RequestContext) -> list[Scale]:
    """Every scale of the municipality, the last one first."""
    items: dict[object, list[SalaryScaleItem]] = {}
    for item in ctx.db.scalars(select(SalaryScaleItem).order_by(SalaryScaleItem.position)):
        items.setdefault(item.scale_id, []).append(item)
    return [
        Scale(scale, items.get(scale.id, []))
        for scale in ctx.db.scalars(select(SalaryScale).order_by(SalaryScale.month.desc()))
    ]


def in_force(scales: Collection[Scale], today: date) -> list[Scale]:
    """The one in force and those before it, the last one first. One of a month to come waits
    for it."""
    return [entry for entry in scales if entry.scale.month <= today]


def _scale_content(entry: Scale) -> DatasetContent:
    month = entry.scale.month
    return DatasetContent(
        rows=[(item.post, item.category, float(item.basic_salary)) for item in entry.items],
        modified=entry.scale.updated_at,
        temporal=(month, last_day(month_of(month))),
        label=month_label(month),
    )


def _salary_scale(ctx: RequestContext, today: date) -> DatasetContent:
    found = in_force(scales_of(ctx), today)
    if not found:
        return DatasetContent(rows=[])
    current, *before = found
    content = _scale_content(current)
    return DatasetContent(
        rows=content.rows,
        modified=max(entry.scale.updated_at for entry in found),
        temporal=content.temporal,
        label=content.label,
        resources=tuple(
            Resource(
                key=f"{entry.scale.month:%Y-%m}",
                label=month_label(entry.scale.month),
                title=f"Escala salarial ({month_label(entry.scale.month)})",
                # What it is of is told by the resource.
                content=DatasetContent(rows=_scale_content(entry).rows),
            )
            for entry in before
        ),
    )


SALARY_SCALE_DATASET = DatasetDefinition(
    key=SALARY_SCALE,
    title="Escala salarial",
    description="Sueldo básico de cada cargo y categoría de las autoridades superiores y los "
    f"funcionarios del poder ejecutivo municipal, vigente desde el mes indicado. {_AS_A_NUMBER}",
    themes=("GOVE",),
    periodicity=EVENTUAL,
    keywords=("transparencia activa", "sueldos", "escala salarial"),
    columns=(
        _text("denominacion_cargo", "Denominación del cargo."),
        _text("categoria", "Categoría del cargo en el escalafón."),
        _salary("salario_basico", "Sueldo básico, con punto decimal."),
    ),
    query=_salary_scale,
    formats=_TABLES,
    # It has nobody's data.
    keeps_versions=True,
    kept_in="transparency",
)


# The staff list


def decisions_of(ctx: RequestContext) -> list[StaffNamesDecision]:
    """What was decided about the names of the officials, the last decision first."""
    query = select(StaffNamesDecision).order_by(StaffNamesDecision.number.desc())
    return list(ctx.db.scalars(query))


def publishes_names(decisions: list[StaffNamesDecision]) -> bool:
    return bool(decisions) and decisions[0].publish


def officials_of(ctx: RequestContext) -> list[Official]:
    return list(ctx.db.scalars(select(Official).order_by(Official.position)))


def in_office(officials: Collection[Official], today: date) -> list[Official]:
    return [
        official
        for official in officials
        if (official.start_date is None or official.start_date <= today)
        and (official.end_date is None or official.end_date >= today)
    ]


def salary_key(post: str, category: str) -> tuple[str, str]:
    """What tells a post of the scale, however it was typed."""
    return " ".join(post.casefold().split()), " ".join(category.casefold().split())


def salaries(scales: Collection[Scale], today: date) -> dict[tuple[str, str], float]:
    """The basic salaries in force, by post and category."""
    found = in_force(scales, today)
    if not found:
        return {}
    return {
        salary_key(item.post, item.category): float(item.basic_salary) for item in found[0].items
    }


# What goes out by default: the posts there are and what they are paid, and nobody's name.
STAFF_COLUMNS = (
    _text("cargo", "Cargo que está ocupado."),
    _text("categoria", "Categoría del cargo en el escalafón."),
    _salary("salario_basico", "Sueldo básico de la escala vigente, con punto decimal."),
)
# The template of the Province, which needs a decision of the municipality.
STAFF_COLUMNS_WITH_NAMES = (
    DatasetColumn("apellido", STRING, "Apellido.", official_name=True),
    DatasetColumn("nombre", STRING, "Nombre.", official_name=True),
    _text("nivel_jerarquico", "Nivel en la estructura del municipio."),
    _text("cargo", "Cargo que ocupa."),
    _text("funciones", "Funciones del cargo."),
    _text("dependencia_jerarquica", "Cargo o área de la que depende."),
    DatasetColumn("fecha_inicio", DATE, "Desde cuándo ocupa el cargo."),
    DatasetColumn("fecha_fin", DATE, "Hasta cuándo, si se sabe."),
)


def names_of(officials: Collection[Official]) -> NameFinder:
    return NameFinder((o.first_name, o.last_name, None, None) for o in officials)


def _staff(ctx: RequestContext, today: date) -> DatasetContent:
    officials = officials_of(ctx)
    current = in_office(officials, today)
    decisions = decisions_of(ctx)
    rows: list[tuple[Cell, ...]]
    if publishes_names(decisions):
        columns = STAFF_COLUMNS_WITH_NAMES
        rows = [
            (
                official.last_name,
                official.first_name,
                official.level or None,
                official.post,
                official.duties or None,
                official.reports_to or None,
                official.start_date,
                official.end_date,
            )
            for official in current
        ]
    else:
        columns = STAFF_COLUMNS
        paid = salaries(scales_of(ctx), today)
        names_somebody = names_of(officials)

        def unnamed(text: str) -> str | None:
            # Refused when it is saved; this is for what was there before an official came.
            return None if not text or names_somebody(text) else text

        # In the order of the scale, not of the list, which may be by last name.
        order = {key: index for index, key in enumerate(paid)}

        def place(official: Official) -> tuple[int, tuple[str, str]]:
            key = salary_key(official.post, official.category)
            return order.get(key, len(order)), key

        rows = [
            (
                unnamed(official.post),
                unnamed(official.category),
                paid.get(salary_key(official.post, official.category)),
            )
            for official in sorted(current, key=place)
        ]
    moments = [official.saved_at for official in officials]
    moments += [decision.decided_at for decision in decisions[:1]]
    return DatasetContent(columns=columns, rows=rows, modified=max(moments, default=None))


STAFF_DATASET = DatasetDefinition(
    key=STAFF,
    title="Nómina de funcionarios",
    description="Cargos de las autoridades superiores y los funcionarios del poder ejecutivo "
    "municipal que están en funciones. Si trae el sueldo básico, es un número con punto decimal "
    "(1250300.50).",
    themes=("GOVE",),
    periodicity=EVENTUAL,
    keywords=("transparencia activa", "funcionarios", "autoridades"),
    columns=(),
    query=_staff,
    formats=_TABLES,
    # Its old files go with each version: names that stop being published are gone at once.
    keeps_versions=False,
    kept_in="transparency",
)


# The ordinances

_TITLES = {BUDGET: "Ordenanza presupuestaria", TARIFF: "Ordenanza tarifaria"}
_ABOUT = {
    BUDGET: "Presupuesto aprobado del municipio para cada año, con el texto de la ordenanza.",
    TARIFF: "Tasas y contribuciones aprobadas del municipio para cada año, con el texto de la "
    "ordenanza.",
}
_KEYWORDS = {BUDGET: ("presupuesto",), TARIFF: ("tasas", "contribuciones")}
_ORDINANCE_COLUMNS = (
    DatasetColumn("anio", INTEGER, "Año para el que rige.", count=False),
    _text("ordenanza", "Número de la ordenanza."),
    DatasetColumn("fecha_aprobacion", DATE, "Cuándo se aprobó."),
    _text("archivo", "Nombre del archivo que se descarga con este conjunto de datos."),
    _text("enlace", "Dónde está publicada, si no se descarga de acá."),
)


def ordinances_of(ctx: RequestContext, kind: str) -> list[Ordinance]:
    """The ordinances of a kind, the last year first."""
    query = select(Ordinance).where(Ordinance.kind == kind).order_by(Ordinance.year.desc())
    return list(ctx.db.scalars(query))


def _ordinance_resource(ordinance: Ordinance) -> Resource:
    return Resource(
        key=str(ordinance.year),
        label=str(ordinance.year),
        title=f"{_TITLES[ordinance.kind]} {ordinance.year}",
        link=ordinance.link,
        file=StoredFile(
            select(OrdinanceFile.body)
            .where(OrdinanceFile.ordinance_id == ordinance.id)
            .scalar_subquery(),
            ordinance.file_sha512,
            ordinance.file_bytes,
            "pdf",
        )
        if ordinance.file_sha512
        else None,
    )


def _ordinances(kind: str, ctx: RequestContext, today: date) -> DatasetContent:
    found = ordinances_of(ctx, kind)
    if not found:
        return DatasetContent(rows=[])
    return DatasetContent(
        rows=[
            (
                ordinance.year,
                ordinance.number or None,
                ordinance.approved_on,
                f"{ORDINANCES[kind]}-{ordinance.year}.pdf" if ordinance.file_sha512 else None,
                ordinance.link or None,
            )
            for ordinance in found
        ],
        modified=max(ordinance.updated_at for ordinance in found),
        temporal=(date(found[-1].year, 1, 1), date(found[0].year + 1, 1, 1) - timedelta(days=1)),
        resources=tuple(map(_ordinance_resource, found)),
    )


ORDINANCE_DATASETS = tuple(
    DatasetDefinition(
        key=key,
        title=_TITLES[kind],
        description=_ABOUT[kind],
        themes=("GOVE",),
        periodicity=EVENTUAL,
        keywords=("transparencia activa", "ordenanzas", *_KEYWORDS[kind]),
        columns=_ORDINANCE_COLUMNS,
        query=partial(_ordinances, kind),
        formats=_TABLES,
        kept_in="transparency",
    )
    for kind, key in ORDINANCES.items()
)

DATASETS = (STAFF_DATASET, SALARY_SCALE_DATASET, *ORDINANCE_DATASETS)
