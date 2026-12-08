"""The file of values this dashboard loads: what was measured each month of a year.

Two shapes, as people have them: a row per variable with a column per month, or a row per month
with the month and the value. Variables are found by name and never created: what each one
measures is the administrator's to say.
"""

from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select

from gobernar360.dashboards.environment.models import WHOLE_YEAR, Value, Variable
from gobernar360.dashboards.environment.rules import MONTHLY
from gobernar360.dashboards.environment.schemas import ValueIn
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
from gobernar360.platform.imports.values import read_cell, read_number
from gobernar360.platform.imports.writer import Writer
from gobernar360.platform.texts import text


def _label(key: str, **params: object) -> str:
    return text(f"imports.environment.{key}", **params)


FIELDS = (
    ImportField("variable", _label("fields.variable"), required=True, aliases=("indicador",)),
    ImportField("month", _label("fields.month"), aliases=("periodo",)),
    ImportField("value", _label("fields.value"), aliases=("dato", "medicion", "cantidad")),
    *MONTH_FIELDS,
)


def _options(ctx: RequestContext, today: date) -> list[ImportOption]:
    return [ImportOption("year", _label("options.year"), "integer", today.year)]


def _periods(
    row: SourceRow, variable: Variable, year: int
) -> tuple[dict[int, Decimal], list[Problem]]:
    """The value of each period the row has."""
    problems: list[Problem] = []
    found = read_columns(row, read_number, problems)
    month = read_month_of(row, year, problems)
    value = read_cell(row, "value", read_number, problems)
    if variable.frequency == MONTHLY:
        if value is not None and month is not None:
            found[month] = value
        elif value is not None:
            problems.append(Problem("month_needed", "month"))
    elif found or month is not None:
        problems.append(Problem("measured_once_a_year", "variable", value=variable.name))
    elif value is not None:
        found = {WHOLE_YEAR: value}
    if not found and not problems:
        problems.append(Problem("required", "value"))
    return found, problems


def _check(ctx: RequestContext, rows: list[SourceRow], options: Options, today: date) -> ImportPlan:
    year = options["year"]
    variables = Catalogue(_label("variables"), ctx.db.scalars(select(Variable)), None)
    stored = {
        (value.variable_id, value.period): value
        for value in ctx.db.scalars(select(Value).where(Value.year == year))
    }
    seen: dict[tuple[Any, int], int] = {}
    created: list[Value] = []
    updated: list[tuple[Value, dict[str, Any]]] = []
    results = []
    for row in rows:
        label = cell_text(row.cells["variable"])
        problems: list[Problem] = []
        periods: dict[int, Decimal] = {}
        variable = None
        try:
            variable = variables.find(row.cells["variable"], "variable")
        except Problem as problem:
            problems.append(problem)
        else:
            if variable is None:
                problems.append(Problem("required", "variable"))
        if variable is not None:
            periods, problems = _periods(row, variable, year)
            for period, value in periods.items():
                _, invalid = validate(
                    ValueIn,
                    {"variable_id": variable.id, "year": year, "period": period, "value": value},
                )
                problems += invalid
                if (variable.id, period) in seen:
                    line = seen[variable.id, period]
                    problems.append(Problem("repeated_in_file", "variable", line=line))
        if problems:
            results.append(RowResult(row.line, REJECTED, label, problems))
            continue
        actions = set()
        for period, value in periods.items():
            seen[variable.id, period] = row.line
            current = stored.get((variable.id, period))
            if current is None:
                created.append(
                    Value(
                        id=new_id(), variable_id=variable.id, year=year, period=period, value=value
                    )
                )
                actions.add(CREATED)
            elif current.value != value:
                updated.append((current, {"value": value}))
                actions.add(UPDATED)
        action = next((action for action in (CREATED, UPDATED) if action in actions), SKIPPED)
        results.append(RowResult(row.line, action, label))

    def write(writer: Writer) -> None:
        writer.create(created)
        writer.update(updated)

    return ImportPlan(
        results,
        write,
        notes=[
            _label("notes.values", year=year, created=len(created), updated=len(updated)),
        ],
        records=len(created) + len(updated),
    )


def _examples(ctx: RequestContext) -> list[dict[str, Any]]:
    names = ctx.db.scalars(
        select(Variable.name).where(Variable.frequency == MONTHLY).order_by(Variable.name).limit(2)
    ).all() or [_label("example")]
    return [
        {"variable": name, "month_1": 12.5 + index, "month_2": 13.1 + index}
        for index, name in enumerate(names)
    ]


VALUES = ImportableEntity(
    kind="values",
    name=_label("name"),
    description=_label("description"),
    options=_options,
    fields=lambda ctx: list(FIELDS),
    check=_check,
    examples=_examples,
)
