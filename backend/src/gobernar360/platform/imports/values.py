"""Turns a cell into a field's value, or says why it cannot (`Problem`).

Money is read into decimals without passing through a float where the file allows it, and is
never rounded to fit: an amount with more decimals than cents is rejected.
"""

import re
from decimal import Decimal, InvalidOperation

from gobernar360.platform.formatting import MONTHS
from gobernar360.platform.imports.contract import Problem
from gobernar360.platform.imports.reader import Cell, cell_text, normalized

CENT = Decimal("0.01")
# What a spreadsheet's own arithmetic leaves behind: 1234.5600000000001.
NOISE = Decimal("0.00001")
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
    if cell is None:
        return None
    if isinstance(cell, int | float):
        value = Decimal(repr(cell))
        if not value.is_finite():
            raise Problem("not_an_amount", value=cell_text(cell))
        rounded = value.quantize(CENT)
        if abs(value - rounded) > NOISE:
            raise Problem("too_many_decimals", value=cell_text(cell))
        return rounded
    written = cell_text(cell)
    text = re.sub(r"\s|\$|ARS", "", written, flags=re.IGNORECASE).replace("\u2212", "-")
    if text == "-":
        # How accounting formats write zero.
        return Decimal("0.00")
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
        raise Problem("not_an_amount", value=written)
    try:
        value = Decimal(plain)
    except InvalidOperation as error:  # pragma: no cover - the pattern only lets numbers by
        raise Problem("not_an_amount", value=written) from error
    if value != value.quantize(CENT):
        raise Problem("too_many_decimals", value=written)
    value = value.quantize(CENT)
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
