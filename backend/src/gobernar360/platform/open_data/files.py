"""Files people upload as the data of a dataset.

A file is a table with a header, as a spreadsheet saves it: commas, semicolons or tabs;
decimals with a point or a comma; dates as 2026-11-30 or 30/11/2026. Reading it proposes what
each column is, which whoever uploads it corrects; then every cell has to be what its column
says. What comes out is kept as JSON (`stored`) and read back as any other dataset
(`content`), so that it goes through the same checks before anyone sees it.
"""

import csv
import io
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Any

from gobernar360.core.errors import dataset_file_invalid
from gobernar360.platform.csv_export import FORMULA_PREFIXES
from gobernar360.platform.open_data.contract import (
    DATE,
    INTEGER,
    NUMBER,
    STRING,
    Cell,
    DatasetColumn,
    DatasetContent,
)
from gobernar360.platform.open_data.history import column_name
from gobernar360.platform.people import cuil_check_digit

MAX_CHARACTERS = 2_000_000
MAX_ROWS = 10_000
MAX_COLUMNS = 50
MAX_TEXT = 1000
MAX_ERRORS = 50

_WHOLE = re.compile(r"-?\d{1,15}")
# 007 is a code, not the number seven.
_CODE = re.compile(r"0\d+")
_POINT = re.compile(r"-?\d{1,15}(\.\d+)?")
# 1.234.567,89 or 1234567,89.
_COMMA = re.compile(r"-?(\d{1,3}(\.\d{3})+|\d{1,15})(,\d+)?")
# Either a thousand or a little over one.
_THOUSAND_OR_DECIMAL = re.compile(r"-?[1-9]\d{0,2}\.\d{3}")
# Where three decimals are more likely than thousands.
_PLACES = frozenset("lat latitud lon lng long longitud".split())

# What says that a column may be about people. They do not forbid it: whoever uploads the
# file has to say that it may be published.
_PERSONAL_WORDS = frozenset(
    "apellido apellidos beneficiario beneficiaria celular correo cuil dni documento email mail "
    "nacimiento paciente telefono vecino vecina".split()
)
_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
# Those of people; companies have others.
_CUIL_OF_A_PERSON = re.compile(r"(20|23|24|27)-?\d{8}-?\d")


@dataclass(frozen=True)
class Reading:
    """How a column of the file is to be read."""

    name: str
    type: str
    description: str = ""
    units: str = ""
    count: bool = False
    # "1.234" is a thousand and something.
    points_are_thousands: bool = False


@dataclass(frozen=True)
class Table:
    """A file as it was written."""

    # As the file has them, and the names they are given.
    headers: list[str]
    names: list[str]
    # The line of each row in the file, and its cells: None when empty.
    rows: list[tuple[int, list[str | None]]]

    def cells(self, column: int) -> Iterator[str]:
        return (value for _, row in self.rows if (value := row[column]) is not None)


class _Errors:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []

    def add(self, line: int, code: str, column: str = "", value: str = "") -> None:
        if len(self.items) < MAX_ERRORS:
            self.items.append({"line": line, "code": code, "column": column, "value": value[:100]})

    def raise_if_any(self) -> None:
        if self.items:
            raise dataset_file_invalid(self.items)


def _delimiter(text: str) -> str:
    """The one that splits the header into more columns."""
    header = re.split(r"[\r\n]", text, maxsplit=1)[0]
    return max(",;\t", key=lambda mark: len(next(csv.reader([header], delimiter=mark), [])))


def _cell(value: str) -> str | None:
    value = value.strip()
    # Our own downloads put an apostrophe before what a spreadsheet would run.
    if value.startswith("'") and value[1:].startswith(FORMULA_PREFIXES):
        value = value[1:]
    return value or None


def read(text: str) -> Table:
    """The table in a file, or every problem it has."""
    errors = _Errors()
    text = text.lstrip("\ufeff")
    if "\0" in text:
        errors.add(1, "not_a_table")
        errors.raise_if_any()
    line = 1
    lines = []
    try:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=_delimiter(text))
        for cells in reader:
            line = reader.line_num
            if any(cell.strip() for cell in cells):
                lines.append((line, cells))
    except csv.Error:
        errors.add(line + 1 if lines else line, "not_a_table")
        errors.raise_if_any()
    if len(lines) < 2:
        errors.add(1, "no_rows")
        errors.raise_if_any()
    (_, header), *found = lines
    while not header[-1].strip():
        header.pop()  # spreadsheets often leave empty columns at the end
    headers = [" ".join(value.split()) for value in header]
    names = [column_name(value)[:60] for value in headers]
    for index, name in enumerate(names):
        if not name:
            errors.add(1, "unnamed_column", str(index + 1))
        elif name in names[:index]:
            errors.add(1, "duplicate_column", headers[index])
    if len(names) > MAX_COLUMNS:
        errors.add(1, "too_many_columns", value=str(MAX_COLUMNS))
    if len(found) > MAX_ROWS:
        errors.add(found[MAX_ROWS][0], "too_many_rows", value=str(MAX_ROWS))
    errors.raise_if_any()
    rows = []
    for line, cells in found:
        row = [_cell(value) for value in cells[: len(names)]]
        if any(value.strip() for value in cells[len(names) :]):
            errors.add(line, "extra_cells")
        for name, value in zip(names, row, strict=False):
            if value is not None and len(value) > MAX_TEXT:
                errors.add(line, "text_too_long", name, value)
        rows.append((line, row + [None] * (len(names) - len(row))))
    errors.raise_if_any()
    return Table(headers, names, rows)


def _date(value: str) -> date:
    for written in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, written).date()
        except ValueError:
            continue
    raise ValueError(value)


def _has_commas(cells: Iterable[str]) -> bool:
    """Whether some number of a column can only have been written the Argentine way: 95,5 or
    1.250.300. Then 95.400 in the same column is ninety-five thousand, whatever it would be
    alone: a column is written one way."""
    return any("," in value or value.count(".") > 1 for value in cells)


def _number(value: str, points_are_thousands: bool) -> float:
    if points_are_thousands and _COMMA.fullmatch(value):
        return float(value.replace(".", "").replace(",", "."))
    if not points_are_thousands and _POINT.fullmatch(value):
        return float(value)
    raise ValueError(value)


def _value(value: str, column: Reading) -> Cell:
    """A cell as what its column says it is; ValueError when it is not."""
    if column.type == DATE:
        return _date(value)
    if column.type == STRING:
        return value
    number = _number(value, column.points_are_thousands)
    if number.is_integer():
        return int(number)
    if column.type == INTEGER:
        raise ValueError(value)
    return number


def _is(cells: Sequence[str], column: Reading) -> bool:
    try:
        for value in cells:
            _value(value, column)
    except ValueError:
        return False
    return bool(cells)


def is_ambiguous(cells: Sequence[str]) -> bool:
    """Whether the points of a column may be thousands: 950, 1.234, 12.500."""
    if _has_commas(cells):
        return False
    with_point = [value for value in cells if "." in value]
    return bool(with_point) and all(
        _THOUSAND_OR_DECIMAL.fullmatch(value) if "." in value else _WHOLE.fullmatch(value)
        for value in cells
    )


def propose(table: Table, known: Sequence[DatasetColumn] = ()) -> list[Reading]:
    """What each column seems to be. Of those the dataset already has (`known`), what was said
    of them is kept while the file still allows it."""
    before = {column.name: column for column in known}
    readings = []
    for index, (header, name) in enumerate(zip(table.headers, table.names, strict=True)):
        cells = list(table.cells(index))
        thousands = _has_commas(cells) or (is_ambiguous(cells) and name not in _PLACES)
        column = before.get(name)
        kinds = (DATE, INTEGER, NUMBER, STRING)
        if any(map(_CODE.fullmatch, cells)):
            kinds = (DATE, STRING)
        if column is not None:
            kinds = (column.type, *kinds)
        kind = next(
            (k for k in kinds if _is(cells, Reading(name, k, points_are_thousands=thousands))),
            STRING,
        )
        readings.append(
            Reading(
                name,
                kind,
                description=column.description if column else header,
                units=column.units if column and kind in (INTEGER, NUMBER) else "",
                # Small counts point at people, so a whole number counts until somebody says
                # that it does not.
                count=(column.count if column and column.count is not None else kind == INTEGER)
                and kind in (INTEGER, NUMBER),
                points_are_thousands=thousands and kind in (INTEGER, NUMBER),
            )
        )
    return readings


def may_be_personal(table: Table, index: int) -> bool:
    """Whether a column looks like data of people, by its name or by what it has."""
    if _PERSONAL_WORDS & set(table.names[index].split("_")):
        return True
    return any(
        _EMAIL.fullmatch(value)
        or (_CUIL_OF_A_PERSON.fullmatch(value) and _is_cuil(value.replace("-", "")))
        for value in table.cells(index)
    )


def _is_cuil(digits: str) -> bool:
    return str(cuil_check_digit(digits[:10])) == digits[10]


def columns_of(readings: Sequence[Reading]) -> tuple[DatasetColumn, ...]:
    return tuple(
        DatasetColumn(
            reading.name,
            reading.type,
            reading.description,
            units=reading.units,
            count=reading.count if reading.type in (INTEGER, NUMBER) else None,
            uploaded=True,
        )
        for reading in readings
    )


def convert(table: Table, readings: Sequence[Reading]) -> DatasetContent:
    """The data of the file, each cell being what its column says, or every cell that is not."""
    errors = _Errors()
    rows = []
    readings = [
        replace(reading, points_are_thousands=True) if _has_commas(table.cells(index)) else reading
        for index, reading in enumerate(readings)
    ]
    for line, cells in table.rows:
        row: list[Cell] = []
        for value, reading in zip(cells, readings, strict=True):
            try:
                row.append(None if value is None else _value(value, reading))
            except ValueError:
                errors.add(line, f"not_{reading.type}", reading.name, value or "")
                row.append(None)
        rows.append(tuple(row))
    errors.raise_if_any()
    return DatasetContent(rows=rows, columns=columns_of(readings))


def stored(content: DatasetContent, columns: Sequence[DatasetColumn]) -> dict[str, Any]:
    """A dataset's data as it is kept."""
    return {
        "columns": [
            {
                "name": column.name,
                "type": column.type,
                "description": column.description,
                "units": column.units,
                "count": column.count,
            }
            for column in columns
        ],
        "rows": [
            [value.isoformat() if isinstance(value, date) else value for value in row]
            for row in content.rows
        ],
    }


def content(kept: dict[str, Any]) -> DatasetContent:
    """Data kept with `stored`, read back."""
    columns = tuple(DatasetColumn(**column, uploaded=True) for column in kept["columns"])
    dates = [column.type == DATE for column in columns]
    return DatasetContent(
        columns=columns,
        rows=[
            tuple(
                date.fromisoformat(value) if is_date and value is not None else value
                for value, is_date in zip(row, dates, strict=True)
            )
            for row in kept["rows"]
        ],
    )
