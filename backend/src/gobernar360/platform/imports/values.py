"""Turns a cell into a field's value, or says why it cannot (`Problem`).

Money is read into decimals without passing through a float where the file allows it, and is
never rounded to fit: an amount with more decimals than cents is rejected.
"""

import re
from collections.abc import Callable
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from gobernar360.platform.formatting import MONTHS
from gobernar360.platform.imports.contract import Problem, SourceRow
from gobernar360.platform.imports.reader import Cell, cell_text, normalized

CENT = Decimal("0.01")
TEN_THOUSANDTH = Decimal("0.0001")
# What a spreadsheet's own arithmetic leaves behind, in units of the last decimal:
# 1234.5600000000001.
NOISE = Decimal("0.001")
_DIGITS = re.compile(r"\d+(?:[.,]\d+)*")
# 10, 2026-10, 10/2026, 31/10/2026.
_MONTH_NUMBER = re.compile(r"(\d{4})[-/](\d{1,2})|(?:\d{1,2}/)?(\d{1,2})(?:[-/](\d{4}))?")
_MONTH_NAMES = {name: number for number, name in enumerate(MONTHS, start=1)} | {"setiembre": 9}


def _plain_digits(digits: str) -> str | None:
    """ "1.234.567,89" and "1,234,567.89" as "1234567.89"; None when it cannot be told.

    A single dot before exactly three digits separates thousands, as it does in Argentina. A
    single comma never does.
    """
    dots, commas = digits.count("."), digits.count(",")
    if dots and commas:
        decimal = max(digits.rfind("."), digits.rfind(","))
        thousands = "," if digits[decimal] == "." else "."
        whole, fraction = digits[:decimal], digits[decimal + 1 :]
        if digits[decimal] in whole:
            return None
    elif dots > 1 or commas > 1 or (dots == 1 and len(digits.split(".")[1]) == 3):
        thousands = "." if dots else ","
        whole, fraction = digits, ""
    else:
        return digits.replace(",", ".")
    groups = whole.split(thousands)
    if len(groups[0]) > 3 or any(len(group) != 3 for group in groups[1:]):
        return None
    return "".join(groups) + (f".{fraction}" if fraction else "")


def read_amount(cell: Cell) -> Decimal | None:
    """An amount of money, to the cent. Negative with a minus or between parentheses."""
    return _read_decimal(cell, CENT, "not_an_amount", "too_many_decimals")


def read_number(cell: Cell) -> Decimal | None:
    """A measure, with up to four decimals."""
    return _read_decimal(cell, TEN_THOUSANDTH, "not_a_number", "more_than_four_decimals")


def _read_decimal(cell: Cell, unit: Decimal, wrong: str, too_fine: str) -> Decimal | None:
    if cell is None:
        return None
    if isinstance(cell, int | float):
        value = Decimal(repr(cell))
        if not value.is_finite():
            raise Problem(wrong, value=cell_text(cell))
        rounded = value.quantize(unit)
        if abs(value - rounded) > unit * NOISE:
            raise Problem(too_fine, value=cell_text(cell))
        return rounded
    written = cell_text(cell)
    text = re.sub(r"\s|\$|ARS", "", written, flags=re.IGNORECASE).replace("\u2212", "-")
    if text == "-":
        # How accounting formats write zero.
        return Decimal(0).quantize(unit)
    negative = True
    if text.startswith("(") and text.endswith(")"):
        digits = text[1:-1]
    elif text.startswith("-"):
        digits = text[1:]
    elif text.endswith("-"):
        digits = text[:-1]
    else:
        digits, negative = text, False
    plain = _plain_digits(digits) if _DIGITS.fullmatch(digits) else None
    if plain is None:
        raise Problem(wrong, value=written)
    try:
        value = Decimal(plain)
    except InvalidOperation as error:  # pragma: no cover - the pattern only lets numbers by
        raise Problem(wrong, value=written) from error
    if value != value.quantize(unit):
        raise Problem(too_fine, value=written)
    value = value.quantize(unit)
    return -value if negative else value


def read_month(cell: Cell, year: int) -> int | None:
    """A month as a number, a name ("octubre", "Oct.") or inside a date, which must then be
    of the year the file is for."""
    if cell is None:
        return None
    written = cell_text(cell)
    match = _MONTH_NUMBER.fullmatch(written)
    if match and 1 <= int(match[2] or match[3]) <= 12:
        said = match[1] or match[4]
        if said is not None and int(said) != year:
            raise Problem("other_year", value=written, year=year)
        return int(match[2] or match[3])
    words = normalized(written).split(" ")
    if len(words[0]) >= 3:
        for name, month in _MONTH_NAMES.items():
            if name.startswith(words[0]):
                if words[-1].isdigit() and int(words[-1]) not in (year, year % 100):
                    raise Problem("other_year", value=written, year=year)
                return month
    raise Problem("not_a_month", value=written)


_DAY_FIRST = re.compile(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})")
_YEAR_FIRST = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")
_YES = {"si", "s", "x", "true", "verdadero", "1"}
_NO = {"no", "n", "false", "falso", "0"}


def read_date(cell: Cell) -> date | None:
    """31/10/2026 or 2026-10-31. A year of two digits is not guessed."""
    if cell is None or isinstance(cell, date):
        return cell
    written = cell_text(cell)
    day_first, year_first = _DAY_FIRST.fullmatch(written), _YEAR_FIRST.fullmatch(written)
    if day_first:
        day, month, year = map(int, day_first.groups())
    elif year_first:
        year, month, day = map(int, year_first.groups())
    else:
        raise Problem("not_a_date", value=written)
    try:
        return date(year, month, day)
    except ValueError:
        raise Problem("not_a_date", value=written) from None


def read_integer(cell: Cell) -> int | None:
    """A whole number: 1500 or 1.500."""
    value = _read_decimal(cell, TEN_THOUSANDTH, "not_a_whole_number", "not_a_whole_number")
    if value is None:
        return None
    if value != value.to_integral_value():
        raise Problem("not_a_whole_number", value=cell_text(cell))
    return int(value)


def read_yes_no(cell: Cell) -> bool | None:
    if cell is None:
        return None
    word = normalized(cell_text(cell))
    if word in _YES:
        return True
    if word in _NO:
        return False
    raise Problem("not_yes_or_no", value=cell_text(cell))


def read_choice(cell: Cell, words: dict[str, tuple[str, ...]]) -> str | None:
    """The value people write with one of its words, whatever the case and the accents."""
    if cell is None:
        return None
    word = normalized(cell_text(cell))
    for value, names in words.items():
        if word in names:
            return value
    raise Problem(
        "not_a_choice",
        value=cell_text(cell),
        choices=", ".join(names[0] for names in words.values()),
    )


def read_cell(row: SourceRow, key: str, reader: Callable[..., Any], problems: list[Problem]) -> Any:
    """A field of the row, read; what is wrong with it is added to the row's problems."""
    try:
        return reader(row.cells.get(key))
    except Problem as problem:
        problem.field_key = key
        problems.append(problem)
        return None
