"""The file of the fines office: how many fines of each kind were made each month of a year.

The kinds are found by name and never created: they are the administrator's to name. Nothing else
of the file is read, so one that also has names or plates leaves none here.
"""

from datetime import date
from typing import Any

from sqlalchemy import select

from gobernar360.dashboards.traffic.models import FineCount, Infraction
from gobernar360.dashboards.traffic.schemas import FineCountIn
from gobernar360.platform.access import RequestContext
from gobernar360.platform.imports.catalogue import Catalogue
from gobernar360.platform.imports.contract import (
    CREATED,
    REJECTED,
    SKIPPED,
    UPDATED,
    ImportableEntity,
    ImportField,
    ImportOption,
    ImportPlan,
    Options,
    Problem,
    RowResult,
    SourceRow,
    new_id,
)
from gobernar360.platform.imports.months import MONTH_FIELDS, read_columns, read_month_of
from gobernar360.platform.imports.reader import cell_text
from gobernar360.platform.imports.validation import validate
from gobernar360.platform.imports.values import read_cell, read_integer
from gobernar360.platform.imports.writer import Writer
from gobernar360.platform.texts import text


def _label(key: str, **params: object) -> str:
    return text(f"imports.traffic.{key}", **params)


FIELDS = (
    ImportField(
        "infraction",
        _label("fields.infraction"),
        required=True,
        aliases=("infraccion", "tipo", "falta"),
    ),
    ImportField("month", _label("fields.month"), aliases=("periodo",)),
    ImportField("count", _label("fields.count"), aliases=("cantidad", "actas", "total")),
    *MONTH_FIELDS,
)


def _options(ctx: RequestContext, today: date) -> list[ImportOption]:
    return [ImportOption("year", _label("options.year"), "integer", today.year)]


def _months(row: SourceRow, year: int) -> tuple[dict[int, int], list[Problem]]:
    """The count of each month the row has."""
    problems: list[Problem] = []
    found = read_columns(row, read_integer, problems)
    month = read_month_of(row, year, problems)
    count = read_cell(row, "count", read_integer, problems)
    if count is not None and month is not None:
        found[month] = count
    elif count is not None and not problems:
        problems.append(Problem("month_needed", "month"))
    if not found and not problems:
        problems.append(Problem("required", "count"))
    return found, problems


def _check(ctx: RequestContext, rows: list[SourceRow], options: Options, today: date) -> ImportPlan:
    year = options["year"]
    infractions = Catalogue(_label("infractions"), ctx.db.scalars(select(Infraction)), None)
    stored = {
        (row.infraction_id, row.month): row
        for row in ctx.db.scalars(select(FineCount).where(FineCount.year == year))
    }
    seen: dict[tuple[Any, int], int] = {}
    created: list[FineCount] = []
    updated: list[tuple[FineCount, dict[str, Any]]] = []
    results = []
    for row in rows:
        label = cell_text(row.cells["infraction"])
        try:
            infraction = infractions.find(row.cells["infraction"], "infraction")
            if infraction is None:
                raise Problem("required", "infraction")
        except Problem as problem:
            results.append(RowResult(row.line, REJECTED, label, [problem]))
            continue
        months, problems = _months(row, year)
        kind = {"infraction_id": infraction.id, "year": year}
        for month, count in months.items():
            problems += validate(FineCountIn, kind | {"month": month, "count": count})[1]
            if (infraction.id, month) in seen:
                line = seen[infraction.id, month]
                problems.append(Problem("repeated_in_file", "infraction", line=line))
        if problems:
            results.append(RowResult(row.line, REJECTED, label, problems))
            continue
        actions = set()
        for month, count in months.items():
            seen[infraction.id, month] = row.line
            current = stored.get((infraction.id, month))
            if current is None:
                created.append(FineCount(id=new_id(), **kind, month=month, count=count))
                actions.add(CREATED)
            elif current.count != count:
                updated.append((current, {"count": count}))
                actions.add(UPDATED)
        action = next((action for action in (CREATED, UPDATED) if action in actions), SKIPPED)
        results.append(RowResult(row.line, action, label))

    def write(writer: Writer) -> None:
        writer.create(created)
        writer.update(updated)

    return ImportPlan(
        results,
        write,
        notes=[_label("notes.fines", year=year, created=len(created), updated=len(updated))],
        records=len(created) + len(updated),
    )


def _examples(ctx: RequestContext) -> list[dict[str, Any]]:
    names = ctx.db.scalars(select(Infraction.name).order_by(Infraction.name).limit(2)).all() or [
        _label("example")
    ]
    return [
        {"infraction": name, "month_1": 12 + index, "month_2": 9 + index}
        for index, name in enumerate(names)
    ]


FINES = ImportableEntity(
    kind="fines",
    name=_label("name"),
    description=_label("description"),
    options=_options,
    fields=lambda ctx: list(FIELDS),
    check=_check,
    examples=_examples,
)
