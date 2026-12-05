"""Downloads of a budget: its lines as a CSV, and the whole of it as a data package.

The package is the structured budget for others to use: one long table (an amount per line,
phase and month) and a `datapackage.json` that says which fiscal concept each column is, in
the manner of the Fiscal Data Package. The columns of the classifications are the
municipality's; their concept is what makes two municipalities comparable.
"""

import csv
import io
import json
import uuid
import zipfile
from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, Response
from sqlalchemy import select

from gobernar360.dashboards.budget.access import Viewer
from gobernar360.dashboards.budget.budgets_router import query_lines
from gobernar360.dashboards.budget.classifications_router import all_classifications
from gobernar360.dashboards.budget.figures import figures_out, line_totals
from gobernar360.dashboards.budget.models import (
    EXPENSE,
    Amount,
    Budget,
    Classification,
    Line,
    Modification,
)
from gobernar360.dashboards.budget.schemas import Kind
from gobernar360.platform.access import RequestContext
from gobernar360.platform.csv_export import csv_response, safe_text
from gobernar360.platform.models import Municipality
from gobernar360.platform.tenant_crud import get_or_404

router = APIRouter()

LINE_COLUMNS = (
    "kind",
    "code",
    "name",
    "approved",
    "modifications",
    "current",
    "executed",
    "paid",
    "available",
)
# The types the Fiscal Data Package gives each concept (docs/standards/README.md, 4). The
# concepts it has no name for go without one.
FISCAL_TYPES = {
    "administrative": "administrative-classification",
    "functional": "functional-classification",
    "economic": "economic-classification",
    "object": "economic-classification",
}
APPROVED, MODIFIED = "approved", "modified"


def _entries(line: Line) -> dict[uuid.UUID, tuple[str, str]]:
    return {
        link.classification_id: (link.category.code, link.category.name) for link in line.categories
    }


@router.get("/export/lines.csv")
def export_lines(ctx: Viewer, budget_id: uuid.UUID, kind: Kind | None = None) -> Response:
    """The lines with their classifications and their figures of the whole year."""
    budget = get_or_404(ctx, Budget, budget_id)
    classifications = all_classifications(ctx)
    totals = line_totals(ctx, budget)

    def rows() -> Iterator[list[Any]]:
        for line in ctx.db.scalars(query_lines(budget.id, kind)).unique():
            figures = figures_out(totals[line.id], line.kind).model_dump(mode="json")
            entries = _entries(line)
            yield [
                line.kind,
                safe_text(line.code),
                safe_text(line.name),
                *(figures[name] for name in LINE_COLUMNS[3:]),
                *(
                    safe_text(value)
                    for classification in classifications
                    for value in entries.get(classification.id, ("", ""))
                ),
            ]

    header = [
        *LINE_COLUMNS,
        *(
            safe_text(f"{classification.name} ({part})")
            for classification in classifications
            for part in ("code", "name")
        ),
    ]
    return csv_response(f"budget-{budget.year}-lines.csv", header, rows())


def _column(classification: Classification, part: str) -> str:
    """ "functional_2_code": stable whatever the municipality calls it. Those that stand for no
    concept are told apart by their position."""
    number = (
        classification.position + 1 if classification.concept == "other" else classification.level
    )
    return f"{classification.concept}_{number}_{part}"


def _package_rows(
    ctx: RequestContext, budget: Budget, classifications: list[Classification]
) -> Iterator[list[Any]]:
    """An amount per row: what was approved, each modification and each month's movement."""
    movements: dict[uuid.UUID, list[tuple[str, str, str]]] = {}
    for change in ctx.db.scalars(
        select(Modification)
        .join(Line, Modification.line_id == Line.id)
        .where(Line.budget_id == budget.id)
        .order_by(Modification.date, Modification.created_at, Modification.id)
    ):
        movements.setdefault(change.line_id, []).append(
            (MODIFIED, change.date.strftime("%Y-%m"), f"{change.amount:.2f}")
        )
    for amount in ctx.db.scalars(
        select(Amount)
        .join(Line, Amount.line_id == Line.id)
        .where(Line.budget_id == budget.id)
        .order_by(Amount.month, Amount.phase)
    ):
        movements.setdefault(amount.line_id, []).append(
            (amount.phase, f"{budget.year}-{amount.month:02d}", f"{amount.amount:.2f}")
        )
    for line in ctx.db.scalars(query_lines(budget.id)).unique():
        entries = _entries(line)
        shared = [
            value
            for classification in classifications
            for value in entries.get(classification.id, ("", ""))
        ]
        approved = (APPROVED, "", f"{line.approved:.2f}")
        for phase, month, amount in [approved, *movements.get(line.id, [])]:
            yield [
                budget.year,
                "expenditure" if line.kind == EXPENSE else "revenue",
                line.code,
                line.name,
                *shared,
                phase,
                month,
                amount,
                budget.currency,
            ]


def _fields(classifications: list[Classification]) -> list[dict[str, Any]]:
    fields: list[dict[str, Any]] = [
        {
            "name": "fiscal_year",
            "type": "integer",
            "title": "Año",
            "columnType": "date:fiscal-year",
        },
        {
            "name": "direction",
            "type": "string",
            "title": "Gasto o recurso",
            "constraints": {"enum": ["expenditure", "revenue"]},
        },
        {"name": "line_code", "type": "string", "title": "Código de partida"},
        {"name": "line_name", "type": "string", "title": "Partida"},
    ]
    for classification in classifications:
        for part, title in (("code", "código"), ("name", "nombre")):
            entry = {
                "name": _column(classification, part),
                "type": "string",
                "title": f"{classification.name} ({title})",
            }
            if classification.concept in FISCAL_TYPES:
                entry["columnType"] = FISCAL_TYPES[classification.concept]
            fields.append(entry)
    return [
        *fields,
        {
            "name": "phase",
            "type": "string",
            "title": "Etapa",
            "description": "approved: aprobado; modified: modificación; committed: comprometido "
            "en el mes; paid: pagado en el mes; estimated: estimado para el mes; collected: "
            "recaudado en el mes.",
            "columnType": "phase:id",
        },
        {
            "name": "month",
            "type": "yearmonth",
            "title": "Mes",
            "description": "Vacío en lo aprobado, que es del año.",
        },
        {"name": "amount", "type": "number", "title": "Importe", "columnType": "value"},
        {
            "name": "currency",
            "type": "string",
            "title": "Moneda",
            "columnType": "value-currency:code",
        },
    ]


@router.get("/export/package.zip")
def export_package(ctx: Viewer, budget_id: uuid.UUID) -> Response:
    """The whole budget as a tabular data package: `datapackage.json` and its table."""
    budget = get_or_404(ctx, Budget, budget_id)
    municipality = ctx.db.get(Municipality, ctx.municipality_id)
    classifications = all_classifications(ctx)
    fields = _fields(classifications)
    table = io.StringIO()
    writer = csv.writer(table)
    writer.writerow([entry["name"] for entry in fields])
    writer.writerows(_package_rows(ctx, budget, classifications))
    name = f"{municipality.slug}-budget-{budget.year}"
    descriptor = {
        "profile": "tabular-data-package",
        "name": name,
        "title": f"Presupuesto {budget.year} de {municipality.name}",
        "description": budget.ordinance,
        "resources": [
            {
                "profile": "tabular-data-resource",
                "name": "budget",
                "path": "budget.csv",
                "format": "csv",
                "mediatype": "text/csv",
                "encoding": "utf-8",
                "schema": {"fields": fields, "missingValues": [""]},
            }
        ],
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "datapackage.json", json.dumps(descriptor, ensure_ascii=False, indent=2) + "\n"
        )
        # For programs, not for a spreadsheet: no byte-order mark and texts as they are.
        archive.writestr("budget.csv", table.getvalue())
    return Response(
        buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}.zip"'},
    )
