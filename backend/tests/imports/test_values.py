"""Amounts and months as people write them in their spreadsheets."""

from datetime import date
from decimal import Decimal

import pytest

from gobernar360.platform.imports.contract import Problem
from gobernar360.platform.imports.values import read_amount, read_month


@pytest.mark.parametrize(
    ("cell", "amount"),
    [
        (None, None),
        (1234, "1234.00"),
        (1234.5, "1234.50"),
        # What a spreadsheet's own sums leave behind.
        (0.1 + 0.2, "0.30"),
        (1234.5600000000001, "1234.56"),
        ("1234", "1234.00"),
        ("1234.5", "1234.50"),
        ("1234,56", "1234.56"),
        # In Argentina a dot before three digits separates thousands.
        ("1.234", "1234.00"),
        ("12.345.678", "12345678.00"),
        ("12.345.678,90", "12345678.90"),
        ("12,345,678.90", "12345678.90"),
        ("12,345,678", "12345678.00"),
        ("$ 1.234,50", "1234.50"),
        ("ARS 1.234,50", "1234.50"),
        ("1.234.567,8", "1234567.80"),
        ("1234,560", "1234.56"),
        # Negative, in every way accounting writes it.
        ("-1.234,50", "-1234.50"),
        ("\u22121.234,50", "-1234.50"),
        ("(1.234,50)", "-1234.50"),
        ("1.234,50-", "-1234.50"),
        ("$ -", "0.00"),
        ("0", "0.00"),
        ("9999999999999999,99", "9999999999999999.99"),
    ],
)
def test_an_amount_is_read_to_the_cent(cell, amount):
    read = read_amount(cell)

    assert read == (None if amount is None else Decimal(amount))
    if read is not None:
        assert str(read) == amount


@pytest.mark.parametrize(
    "cell",
    ["ochenta", "1.23.456", "1234.567.890", "1,2,3", "1.234,56.78", "12-34", "$", "1 peso", "(5"],
)
def test_what_is_not_an_amount_is_not_guessed(cell):
    with pytest.raises(Problem) as problem:
        read_amount(cell)

    assert problem.value.code == "not_an_amount"
    assert problem.value.message == f"«{cell}» no es un importe."


@pytest.mark.parametrize("cell", ["1234,567", "1.234,567", "0,001", 1.234, 10.005])
def test_an_amount_with_more_than_cents_is_not_rounded(cell):
    with pytest.raises(Problem) as problem:
        read_amount(cell)

    assert problem.value.code == "too_many_decimals"


@pytest.mark.parametrize("cell", [float("inf"), float("nan")])
def test_a_formula_that_went_wrong_is_not_an_amount(cell):
    with pytest.raises(Problem) as problem:
        read_amount(cell)

    assert problem.value.code == "not_an_amount"


@pytest.mark.parametrize(
    ("cell", "month"),
    [
        (None, None),
        (10, 10),
        ("10", 10),
        ("03", 3),
        ("Octubre", 10),
        ("oct.", 10),
        ("SETIEMBRE", 9),
        ("sep", 9),
        ("Octubre 2026", 10),
        ("oct-26", 10),
        ("2026-10", 10),
        ("10/2026", 10),
        ("31/10/2026", 10),
        (date(2026, 10, 31), 10),
    ],
)
def test_a_month_is_read_as_it_is_written(cell, month):
    assert read_month(cell, 2026) == month


@pytest.mark.parametrize("cell", ["0", "13", "x", "ma", "Total", "2026", "2026-13", 0])
def test_what_is_not_a_month(cell):
    with pytest.raises(Problem) as problem:
        read_month(cell, 2026)

    assert problem.value.code == "not_a_month"


@pytest.mark.parametrize(
    "cell", ["2025-10", "10/2025", "31/10/2025", "Octubre 2025", "oct-25", date(2025, 10, 1)]
)
def test_a_month_of_another_year_is_not_this_one_s(cell):
    with pytest.raises(Problem) as problem:
        read_month(cell, 2026)

    assert problem.value.code == "other_year"
    assert problem.value.message.endswith(" no es de 2026.")
