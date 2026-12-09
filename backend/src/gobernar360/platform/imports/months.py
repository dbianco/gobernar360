"""Files with a figure per month, in the two shapes people have them: a column for each month, or a
row per month with the month and the figure."""

from collections.abc import Callable
from typing import Any

from gobernar360.platform.formatting import MONTHS
from gobernar360.platform.imports.contract import ImportField, Problem, SourceRow
from gobernar360.platform.imports.values import read_cell, read_month

_NUMBERS = {f"month_{number}": number for number in range(1, 13)}
MONTH_FIELDS = tuple(
    ImportField(key, MONTHS[number - 1].capitalize(), aliases=(MONTHS[number - 1][:3],))
    for key, number in _NUMBERS.items()
)


def read_columns(
    row: SourceRow, reader: Callable[..., Any], problems: list[Problem]
) -> dict[int, Any]:
    """What the row has in the columns of the months, by the number of each."""
    return {
        number: value
        for key, number in _NUMBERS.items()
        if (value := read_cell(row, key, reader, problems)) is not None
    }


def read_month_of(row: SourceRow, year: int, problems: list[Problem]) -> int | None:
    """The month a row is of, from its column `month`."""
    return read_cell(row, "month", lambda cell: read_month(cell, year), problems)
