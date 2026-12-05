"""Downloads: the lines for a spreadsheet and the whole budget as a data package."""

import csv
import io
import json
import zipfile
from datetime import date

from tests.budget.factories import (
    BASE,
    execute,
    make_budget,
    make_category,
    make_classification,
    make_line,
    make_modification,
    signed_in,
)


def _budget(municipality):
    areas = make_classification(municipality)
    functions = make_classification(municipality, "Función", "functional", 2, position=1)
    zones = make_classification(municipality, "Barrio", "other", applies_to="both", position=2)
    works = make_category(areas, "Obras", "01")
    urban = make_category(functions, "Servicios urbanos", "3.9")
    north = make_category(zones, "Norte", "")
    budget = make_budget(municipality, ordinance="Ordenanza 45/2025")
    line = make_line(budget, "1.01", "=Pavimento", "1000.50", categories=[works, urban, north])
    execute(line, 1, committed="300.25", paid="100.00")
    make_modification(line, date(2026, 2, 3), "-0.50", "Decreto 1")
    execute(make_line(budget, "11", "Tasas", "1000.50", kind="resource"), 3, collected="7.00")
    return budget


def _rows(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text)))


def test_the_lines_with_the_municipality_s_own_columns(client):
    budget = _budget(signed_in(client, "viewer"))

    response = client.get(f"{BASE}/export/lines.csv", params={"budget_id": str(budget.id)})

    assert response.status_code == 200
    assert 'filename="budget-2026-lines.csv"' in response.headers["content-disposition"]
    line, taxes = _rows(response.content.decode("utf-8-sig"))
    assert line == {
        "kind": "expense",
        "code": "1.01",
        # A spreadsheet would have run it.
        "name": "'=Pavimento",
        "approved": "1000.50",
        "modifications": "-0.50",
        "current": "1000.00",
        "executed": "300.25",
        "paid": "100.00",
        "available": "699.75",
        "Área (code)": "01",
        "Área (name)": "Obras",
        "Función (code)": "3.9",
        "Función (name)": "Servicios urbanos",
        "Barrio (code)": "",
        "Barrio (name)": "Norte",
    }
    assert (taxes["executed"], taxes["paid"], taxes["Área (name)"]) == ("7.00", "", "")
    only = client.get(
        f"{BASE}/export/lines.csv", params={"budget_id": str(budget.id), "kind": "resource"}
    )
    assert [row["code"] for row in _rows(only.content.decode("utf-8-sig"))] == ["11"]


def _package(client, budget) -> tuple[dict, str]:
    response = client.get(f"{BASE}/export/package.zip", params={"budget_id": str(budget.id)})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert 'filename="noetinger-budget-2026.zip"' in response.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.namelist() == ["datapackage.json", "budget.csv"]
        return (
            json.loads(archive.read("datapackage.json")),
            archive.read("budget.csv").decode("utf-8"),
        )


def test_the_package_is_every_amount_of_the_budget(client):
    budget = _budget(signed_in(client, "viewer"))

    _, table = _package(client, budget)

    rows = _rows(table)
    assert [
        (row["direction"], row["line_code"], row["phase"], row["month"], row["amount"])
        for row in rows
    ] == [
        ("expenditure", "1.01", "approved", "", "1000.50"),
        ("expenditure", "1.01", "modified", "2026-02", "-0.50"),
        ("expenditure", "1.01", "committed", "2026-01", "300.25"),
        ("expenditure", "1.01", "paid", "2026-01", "100.00"),
        ("revenue", "11", "approved", "", "1000.50"),
        ("revenue", "11", "collected", "2026-03", "7.00"),
    ]
    first = rows[0]
    # For programs: the text as it is.
    assert (first["fiscal_year"], first["line_name"]) == ("2026", "=Pavimento")
    assert (first["administrative_1_code"], first["functional_2_name"]) == (
        "01",
        "Servicios urbanos",
    )
    assert (first["other_3_name"], first["currency"]) == ("Norte", "ARS")


def test_the_package_says_what_fiscal_concept_each_column_is(client):
    budget = _budget(signed_in(client, "viewer"))

    descriptor, table = _package(client, budget)

    assert (descriptor["name"], descriptor["title"], descriptor["description"]) == (
        "noetinger-budget-2026",
        "Presupuesto 2026 de Noetinger",
        "Ordenanza 45/2025",
    )
    [resource] = descriptor["resources"]
    assert resource["path"] == "budget.csv"
    fields = resource["schema"]["fields"]
    assert [field["name"] for field in fields] == next(csv.reader(io.StringIO(table)))
    types = {field["name"]: field.get("columnType") for field in fields}
    assert types == {
        "fiscal_year": "date:fiscal-year",
        "direction": None,
        "line_code": None,
        "line_name": None,
        "administrative_1_code": "administrative-classification",
        "administrative_1_name": "administrative-classification",
        "functional_2_code": "functional-classification",
        "functional_2_name": "functional-classification",
        "other_3_code": None,
        "other_3_name": None,
        "phase": "phase:id",
        "month": None,
        "amount": "value",
        "currency": "value-currency:code",
    }
    assert all(field["title"] for field in fields)
