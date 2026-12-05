"""Reading the files a municipality already has in the template of the Province, so that its
first table is not typed by hand. Nothing is saved: they go to the screen to be looked at."""

import re
from collections.abc import Callable, Sequence
from datetime import date, datetime
from typing import Any

from gobernar360.core.errors import dataset_file_invalid
from gobernar360.platform.open_data import files
from gobernar360.platform.transparency.models import MAX_CATEGORY, MAX_POST

# A column of ours, what the files call it (the template first), its longest text and whether
# it has to be there.
type Wanted = tuple[str, tuple[str, ...], int, bool]

SALARY: tuple[Wanted, ...] = (
    ("post", ("denominacion_cargo", "denominacion_del_cargo", "cargo"), MAX_POST, True),
    ("category", ("categoria",), MAX_CATEGORY, False),
    ("basic_salary", ("salario_basico", "sueldo_basico", "basico", "salario"), 40, True),
)
STAFF: tuple[Wanted, ...] = (
    ("last_name", ("apellido", "apellidos"), 100, True),
    ("first_name", ("nombre", "nombres"), 100, True),
    ("level", ("nivel_jerarquico",), 100, False),
    ("post", ("cargo", "denominacion_cargo"), MAX_POST, True),
    ("category", ("categoria",), MAX_CATEGORY, False),
    ("duties", ("funciones", "funcion"), 1000, False),
    ("reports_to", ("dependencia_jerarquica", "dependencia"), 200, False),
    ("start_date", ("fecha_inicio", "fecha_de_inicio"), 40, False),
    ("end_date", ("fecha_fin", "fecha_de_fin"), 40, False),
)

type Problem = dict[str, Any]


def _problem(line: int, code: str, column: str = "", value: str = "") -> Problem:
    return {"line": line, "code": code, "column": column, "value": value[:100]}


def _date(value: str) -> date:
    # Spreadsheets add an hour to some dates.
    day = value.split(" ")[0].split("T")[0].replace("-", "/")
    for written in ("%Y/%m/%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(day, written).date()
        except ValueError:
            continue
    raise ValueError(value)


def _amount(value: str) -> str:
    """$ 1.250.300,50 without its sign and spaces."""
    return re.sub(r"[$\s]", "", value)


def _amounts(table: files.Table, column: int) -> Callable[[str], float]:
    """How the amounts of a column are read: all of them the same way. They are salaries, so
    points that may be thousands are."""
    cells = [_amount(value) for value in table.cells(column)]
    thousands = files.has_commas(cells) or files.is_ambiguous(cells)

    def read(value: str) -> float:
        number = files.number(_amount(value), thousands)
        if number < 0:
            raise ValueError(value)
        return round(number, 2)

    return read


def _read(text: str, wanted: Sequence[Wanted]) -> tuple[files.Table, dict[str, int]]:
    """The table and where each column of ours is in it."""
    table = files.read(text)
    found = {
        name: next((table.names.index(alias) for alias in aliases if alias in table.names), None)
        for name, aliases, _, _ in wanted
    }
    missing = [
        _problem(1, "missing_column", aliases[0])
        for name, aliases, _, required in wanted
        if required and found[name] is None
    ]
    if missing:
        raise dataset_file_invalid(missing)
    return table, {name: index for name, index in found.items() if index is not None}


def _rows(
    text: str,
    wanted: Sequence[Wanted],
    readers: Callable[[files.Table, dict[str, int]], dict[str, Callable[[str], Any]]],
    empty: dict[str, Any],
) -> list[dict[str, Any]]:
    table, found = _read(text, wanted)
    read = readers(table, found)
    problems: list[Problem] = []
    rows = []
    for line, cells in table.rows:
        row = dict(empty)
        for name, aliases, longest, required in wanted:
            index = found.get(name)
            value = cells[index] if index is not None else None
            if value is None:
                if required:
                    problems.append(_problem(line, "missing_value", aliases[0]))
                continue
            if len(value) > longest:
                problems.append(_problem(line, "text_too_long", aliases[0], value))
                continue
            try:
                row[name] = read[name](value) if name in read else " ".join(value.split())
            except ValueError:
                code = "not_date" if name.endswith("_date") else "not_number"
                problems.append(_problem(line, code, aliases[0], value))
        rows.append(row)
    if problems:
        raise dataset_file_invalid(problems[: files.MAX_ERRORS])
    return rows


def read_salary_scale(text: str) -> list[dict[str, Any]]:
    return _rows(
        text,
        SALARY,
        lambda table, found: {"basic_salary": _amounts(table, found["basic_salary"])},
        {"category": ""},
    )


def read_staff(text: str) -> list[dict[str, Any]]:
    return _rows(
        text,
        STAFF,
        lambda table, found: {"start_date": _date, "end_date": _date},
        {
            "level": "",
            "category": "",
            "duties": "",
            "reports_to": "",
            "start_date": None,
            "end_date": None,
        },
    )
