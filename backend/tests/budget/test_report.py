"""What the budget adds to the monthly report: the execution by area to the month."""

import io
from datetime import date

import pypdf

from tests.budget.factories import (
    TODAY,
    areas_of,
    execute,
    make_budget,
    make_line,
    make_modification,
    pin_today,
)
from tests.factories import enable_dashboards, login, make_membership, make_municipality, make_user


def _admin(client):
    municipality = make_municipality()
    enable_dashboards(municipality, ["budget"])
    make_membership(make_user("admin@noetinger.test"), municipality, admin=True, enable=[])
    login(client, "admin@noetinger.test")
    pin_today(client, TODAY)
    return municipality


def _close(client, month=9) -> dict:
    response = client.post(f"/api/reports/2026/{month}/close", json={"comments": {}})
    assert response.status_code == 201, response.text
    return response.json()


def _tables(report) -> list[dict]:
    [dashboard] = report["content"]["dashboards"]
    return dashboard["tables"]


def _pdf(client, report) -> str:
    data = client.get(f"/api/reports/{report['id']}/pdf").content
    return "\n".join(page.extract_text() for page in pypdf.PdfReader(io.BytesIO(data)).pages)


def _september(municipality):
    works, health = areas_of(municipality, "Obras Públicas", "Salud")
    budget = make_budget(municipality)
    pavement = make_line(budget, "1", approved="1500000.55", categories=[works])
    doctors = make_line(budget, "2", approved="800000.00", categories=[health])
    make_line(budget, "3", approved="100.00")
    make_line(budget, "11", approved="2300100.55", kind="resource")
    execute(pavement, 2, committed="750000.27", paid="375000.00")
    execute(doctors, 9, committed="200000.00")
    # Of October: not in September's report.
    execute(doctors, 10, committed="100000.00", paid="50000.00")
    make_modification(doctors, date(2026, 10, 1), "5000.00")
    return pavement


def test_the_report_has_the_execution_by_area_to_the_month(client):
    _september(_admin(client))

    report = _close(client)

    [table] = _tables(report)
    assert table["key"] == "budget.execution_by_area"
    assert table["title"] == "Ejecución por área hasta septiembre (ARS)"
    assert [(column["title"], column["kind"]) for column in table["columns"]] == [
        ("Área", "text"),
        ("Presupuesto vigente", "money"),
        ("Comprometido", "money"),
        ("% comp.", "ratio"),
        ("Pagado", "money"),
        ("% pag.", "ratio"),
    ]
    # Frozen to the cent.
    assert table["rows"] == [
        ["Obras Públicas", "1500000.55", "750000.27", 0.5, "375000.00", 0.25],
        ["Salud", "800000.00", "200000.00", 0.25, "0.00", 0.0],
        ["Sin área", "100.00", "0.00", 0.0, "0.00", 0.0],
        ["Total", "2300100.55", "950000.27", 0.413, "375000.00", 0.163],
    ]


def test_the_pdf_writes_amounts_the_argentine_way_and_in_whole_pesos(client):
    _september(_admin(client))

    text = _pdf(client, _close(client))

    assert "Ejecución por área hasta septiembre (ARS)" in text
    for written in ("1.500.001", "750.000", "50 %", "41,3 %", "Sin área"):
        assert written in text, written


def test_a_closed_report_does_not_follow_the_budget(client):
    pavement = _september(_admin(client))
    report = _close(client)
    before = _pdf(client, report)

    execute(pavement, 3, committed="1.00")

    assert _tables(client.get(f"/api/reports/{report['id']}").json()) == _tables(report)
    assert _pdf(client, report) == before


def test_a_year_without_a_budget_adds_no_table(client):
    make_budget(_admin(client), 2025)

    assert _tables(_close(client)) == []


def test_a_municipality_without_areas_gets_the_total(client):
    budget = make_budget(_admin(client))
    make_line(budget, approved="10.00")
    make_line(budget, "2", approved="0.00")

    [table] = _tables(_close(client))

    assert table["rows"] == [["Total", "10.00", "0.00", 0.0, "0.00", 0.0]]
