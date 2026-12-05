"""What was bought, how and from whom; the indicators, the monthly report and the alerts."""

from datetime import date

import pytest

from gobernar360.dashboards.procurement.alerts import get_alerts
from gobernar360.dashboards.procurement.report import report_tables
from gobernar360.dashboards.procurement.summary import get_summary
from gobernar360.platform import access
from gobernar360.platform.notifications import notify
from tests.factories import admin_session, configure, emails_to
from tests.procurement.factories import (
    BASE,
    BUILDER,
    PERSON_CUIT,
    SUPPLIES_CUIT,
    award,
    builder,
    called,
    contract,
    direct,
    join,
    move,
    new_tender,
    offer,
    pin,
    send,
    signed_in,
)


def _summary(client, **params) -> dict:
    response = client.get(f"{BASE}/summary", params=params)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def year(client):
    """A year of purchases: two awards of an open tender, one of a comparison of prices, two
    direct ones, one of them in dollars, and another of the year before."""
    municipality = signed_in(client)
    works, supplies = builder(municipality), builder(municipality, "Insumos SA", SUPPLIES_CUIT)
    person = builder(municipality, "Tornería Giménez", PERSON_CUIT)
    tender = called(client)
    signed = award(client, tender, works, "500000")["awards"][0]["id"]
    detail = contract(client, signed, value="480000")
    path = f"contracts/{detail['awards'][0]['contracts'][0]['id']}"
    send(client, "POST", f"{path}/payments", {"date": "2026-10-16", "amount": "120000"})
    send(client, "POST", f"{path}/milestones", {"title": "Entrega", "due_on": "2026-10-19"})
    award(client, tender, supplies, "100000", date="2026-10-06", completes=True)
    prices = called(client, title="Uniformes", method="limited", category="goods")
    award(client, prices, supplies, "300000", date="2026-10-02", completes=True)
    direct(client, person, value="100000", category="services")
    direct(client, supplies, title="Licencias", value="700", currency="USD")
    direct(client, works, title="Arena", value="9", date="2025-12-31", year=2025)
    return municipality


def test_the_summary_adds_up_the_year(client, year):
    called(client, title="Luminarias", opens_on="2026-10-01", closes_on="2026-10-30")
    new_tender(client, title="Idea")
    move(client, called(client, title="Error"), "withdrawn", "2026-10-01")

    summary = _summary(client)

    assert (summary["year"], summary["years"]) == (2026, [2026, 2025])
    assert (summary["currency"], summary["currencies"]) == ("ARS", ["ARS", "USD"])
    assert summary["statuses"] == {"active": 1, "complete": 4, "planning": 1}
    assert (summary["awarded"], summary["awards"]) == ("1000000.00", 4)
    assert (summary["contracted"], summary["paid"]) == ("480000.00", "120000.00")
    assert summary["overdue_milestones"] == 1
    assert summary["by_method"] == [
        {"key": "open", "awards": 2, "awarded": "600000.00", "share": 0.6},
        {"key": "limited", "awards": 1, "awarded": "300000.00", "share": 0.3},
        {"key": "direct", "awards": 1, "awarded": "100000.00", "share": 0.1},
    ]
    assert summary["by_category"] == [
        {"key": "goods", "awards": 1, "awarded": "300000.00", "share": 0.3},
        {"key": "works", "awards": 2, "awarded": "600000.00", "share": 0.6},
        {"key": "services", "awards": 1, "awarded": "100000.00", "share": 0.1},
    ]
    assert [
        (group["supplier"]["name"], group["awards"], group["awarded"], group["share"])
        for group in summary["by_supplier"]
    ] == [
        (BUILDER, 1, "500000.00", 0.5),
        ("Insumos SA", 2, "400000.00", 0.4),
        ("Tornería Giménez", 1, "100000.00", 0.1),
    ]


def test_another_year_and_another_currency(client, year):
    last = _summary(client, year=2025)
    assert (last["awarded"], last["awards"], last["currencies"]) == ("9.00", 1, ["ARS"])
    dollars = _summary(client, currency="USD")
    assert (dollars["currency"], dollars["awarded"], dollars["awards"]) == ("USD", "700.00", 1)
    assert dollars["by_method"] == [
        {"key": "direct", "awards": 1, "awarded": "700.00", "share": 1.0}
    ]
    empty = _summary(client, year=2020)
    assert (empty["currency"], empty["currencies"], empty["awarded"]) == ("ARS", [], "0.00")
    assert (empty["by_method"], empty["by_supplier"], empty["statuses"]) == ([], [], {})


def test_only_the_largest_suppliers_are_shown(client):
    municipality = signed_in(client)
    for number in range(12):
        actor = builder(municipality, f"Empresa {number}", f"307000000{number:02d}")
        direct(client, actor, value=str(100 + number))

    shown = _summary(client)["by_supplier"]

    assert [group["supplier"]["name"] for group in shown] == [
        f"Empresa {number}" for number in range(11, 1, -1)
    ]


def test_the_calls_about_to_close_come_first(client):
    signed_in(client)
    dates = {"opens_on": "2026-10-01"}
    called(client, title="Después", closes_on="2026-10-31", **dates)
    called(client, title="Mañana, sin hora", closes_on="2026-10-21", **dates)
    called(client, title="Mañana a la tarde", closes_on="2026-10-21", closes_at="15:00", **dates)
    called(client, title="Cerró recién", closes_on="2026-10-20", closes_at="09:00", **dates)
    called(client, title="Cierra hoy", closes_on="2026-10-20", closes_at="09:01", **dates)
    called(client, title="No abrió", opens_on="2026-10-21", closes_on="2026-10-25")
    called(client, title="Cerró")

    closing = _summary(client)["closing"]

    assert [(call["title"], call["closes_on"], call["closes_at"]) for call in closing] == [
        ("Cierra hoy", "2026-10-20", "09:01"),
        ("Mañana a la tarde", "2026-10-21", "15:00"),
        ("Mañana, sin hora", "2026-10-21", None),
        ("Después", "2026-10-31", None),
    ]


# Indicators


def _indicators(municipality, day: date) -> dict:
    with admin_session() as session:
        access.set_tenant(session, municipality.id)
        ctx = access.system_context(session, municipality.id)
        return {item.key.split(".")[1]: (item.value, item.unit) for item in get_summary(ctx, day)}
    raise AssertionError


def test_the_indicators_are_of_the_year_up_to_a_day(client):
    municipality = signed_in(client)
    actor = builder(municipality)
    tender = called(client)
    award(client, tender, actor, "300000")
    move(client, tender, "complete", "2026-10-08")
    direct(client, actor, value="100000", date="2026-10-10")
    direct(client, actor, value="5", currency="USD")
    direct(client, actor, value="7", date="2025-11-30", year=2025)

    def on(month: int, day: int, year: int = 2026) -> tuple:
        found = _indicators(municipality, date(year, month, day))
        assert [unit for _, unit in found.values()] == [None, "money", "ratio"]
        return tuple(value for value, _ in found.values())

    assert on(8, 31) == (0, 0.0, None)
    assert on(9, 1) == (1, 0.0, None)
    assert on(10, 5) == (1, 300000.0, 1.0)
    assert on(10, 8) == (0, 300000.0, 1.0)
    assert on(10, 10) == (0, 400000.0, 0.75)
    assert on(12, 31, 2025) == (0, 7.0, 0.0)
    assert on(1, 1, 2027) == (0, 0.0, None)


def test_past_days_are_as_they_were(client):
    """What changed later does not change them: that is what lets their history be rebuilt."""
    municipality = signed_in(client)
    tender = called(client)
    made = award(client, tender, builder(municipality), "300000")["awards"][0]["id"]
    pending = award(client, tender, builder(municipality), "1", status="pending")
    proposal = next(entry["id"] for entry in pending["awards"] if entry["id"] != made)
    path = f"awards/{proposal}/moves"
    send(client, "POST", path, {"status": "cancelled", "date": "2026-10-12"})
    path = f"awards/{made}/moves"
    send(client, "POST", path, {"status": "cancelled", "date": "2026-10-12"})
    move(client, tender, "cancelled", "2026-10-13")

    def on(day: int) -> tuple:
        found = _indicators(municipality, date(2026, 10, day))
        return found["open_tenders"][0], found["awarded_year"][0]

    assert [on(day) for day in (4, 5, 11, 12, 13)] == [
        (1, 0.0),
        (1, 300000.0),
        (1, 300000.0),
        (1, 0.0),
        (0, 0.0),
    ]


# The monthly report


def _report(municipality, month: int) -> list:
    with admin_session() as session:
        access.set_tenant(session, municipality.id)
        ctx = access.system_context(session, municipality.id)
        last = {9: 30, 10: 31, 12: 31}[month]
        return report_tables(ctx, date(2026, month, 1), date(2026, month, last))


def test_the_report_has_the_month_s_awards_and_no_person(client, year):
    pin(client, date(2026, 12, 20))

    [table] = _report(year, 10)

    assert table.key == "procurement.awards"
    assert [column.title for column in table.columns] == [
        "Fecha",
        "Compra",
        "Modalidad",
        "Proveedor",
        "Moneda",
        "Importe",
    ]
    assert table.rows == [
        (
            "2026-10-01",
            "Toner para impresoras",
            "Contratación directa",
            "Persona humana",
            "ARS",
            "100000.00",
        ),
        ("2026-10-01", "Licencias", "Contratación directa", "Insumos SA", "USD", "700.00"),
        (
            "2026-10-02",
            "Uniformes",
            "Concurso de precios o licitación privada",
            "Insumos SA",
            "ARS",
            "300000.00",
        ),
        (
            "2026-10-05",
            "Pavimento de la calle San Martín",
            "Licitación pública",
            BUILDER,
            "ARS",
            "500000.00",
        ),
        (
            "2026-10-06",
            "Pavimento de la calle San Martín",
            "Licitación pública",
            "Insumos SA",
            "ARS",
            "100000.00",
        ),
    ]
    assert _report(year, 9) == []


def test_the_report_is_closed_with_it(client, year):
    join(client, year, "jefa@noetinger.test", admin=True)
    pin(client, date(2026, 11, 3))

    response = client.post("/api/reports/2026/10/close", json={"comments": {}})

    assert response.status_code == 201, response.text
    detail = client.get(f"/api/reports/{response.json()['id']}").json()
    [section] = [
        entry for entry in detail["content"]["dashboards"] if entry["key"] == "procurement"
    ]
    assert [(row["key"], row["value"], row["unit"]) for row in section["indicators"]] == [
        ("procurement.open_tenders", 0, None),
        ("procurement.awarded_year", 1000000, "money"),
        ("procurement.open_share", 0.6, "ratio"),
    ]
    assert [(row["deviation"], row["on_track"]) for row in section["indicators"]][:2] == [
        (None, None),
        (None, None),
    ]
    pdf = client.get(f"/api/reports/{response.json()['id']}/pdf")
    assert pdf.status_code == 200


# Alerts


def _alerts(municipality, day: date) -> list[tuple[str, str]]:
    with admin_session() as session:
        access.set_tenant(session, municipality.id)
        return [
            (alert.params["tender"], alert.params["closes"]) for alert in get_alerts(session, day)
        ]


def test_an_alert_says_which_calls_are_about_to_close(client):
    municipality = signed_in(client)
    dates = {"opens_on": "2026-10-01"}
    called(client, title="Con hora", closes_on="2026-10-23", closes_at="10:30", **dates)
    called(client, title="Sin hora", closes_on="2026-10-23", **dates)
    called(client, title="Hoy", closes_on="2026-10-20", **dates)
    called(client, title="Ayer", closes_on="2026-10-19", **dates)
    called(client, title="Más adelante", closes_on="2026-10-24", **dates)
    new_tender(client, title="No se llamó", closes_on="2026-10-21", **dates)

    assert _alerts(municipality, date(2026, 10, 20)) == [
        ("Hoy", "20/10/2026"),
        ("Con hora", "23/10/2026 a las 10:30"),
        ("Sin hora", "23/10/2026"),
    ]
    join(client, municipality, "jefa@noetinger.test", procurement="admin")
    for days, expected in ((0, ["Hoy"]), (4, ["Hoy", "Con hora", "Sin hora", "Más adelante"])):
        response = client.put(f"{BASE}/settings", json={"closing_alert_days": days})
        assert response.status_code == 200
        found = _alerts(municipality, date(2026, 10, 20))
        assert [title for title, _ in found] == expected


def test_the_alert_is_emailed_once_and_again_if_the_call_is_extended(client):
    municipality = signed_in(client)
    configure(municipality, ["compras@noetinger.test"])
    tender = called(client, opens_on="2026-10-01", closes_on="2026-10-22", closes_at="10:30")
    day = date(2026, 10, 20)

    def sent() -> list:
        notify(day)
        return [
            email
            for email in emails_to("compras@noetinger.test")
            if email.subject == "Llamados por cerrar en Noetinger"
        ]

    assert len(sent()) == 1
    assert len(sent()) == 1
    assert "Pavimento de la calle San Martín" in sent()[0].body
    assert "recibe ofertas hasta el 22/10/2026 a las 10:30" in sent()[0].body
    assert f"/d/procurement/tenders/{tender['id']}" in sent()[0].body
    send(client, "PATCH", f"tenders/{tender['id']}", {"closes_on": "2026-10-23"})
    assert len(sent()) == 2


# Settings


def test_how_the_municipality_buys_is_its_administrators(client):
    municipality = signed_in(client, "viewer")
    default = {"buyer_name": "", "buyer_tax_id": "", "closing_alert_days": 3}
    assert send(client, "GET", "settings") == default
    chosen = {
        "buyer_name": "Municipalidad de Noetinger",
        "buyer_tax_id": "30-99999999-5",
        "closing_alert_days": 7,
    }
    join(client, municipality, "jefa@noetinger.test", procurement="admin")

    saved = send(client, "PUT", "settings", chosen)

    assert saved == chosen | {"buyer_tax_id": "30999999995"}
    assert send(client, "GET", "settings") == saved
    # The count of processes is not lost with them.
    assert new_tender(client)["number"] == 1
    assert send(client, "PUT", "settings", default) == default
    assert new_tender(client)["number"] == 2


@pytest.mark.parametrize(
    "fields",
    [
        {"buyer_tax_id": "30999999994"},
        {"buyer_tax_id": "123"},
        {"closing_alert_days": -1},
        {"closing_alert_days": 61},
        {"buyer_name": "x" * 201},
    ],
)
def test_settings_that_are_not_valid_are_refused(client, fields):
    municipality = signed_in(client)
    join(client, municipality, "jefa@noetinger.test", procurement="admin")

    response = client.put(f"{BASE}/settings", json={"closing_alert_days": 3} | fields)

    assert response.status_code == 422


def test_a_call_or_a_commitment_can_be_about_a_purchase(client):
    municipality = signed_in(client)
    tender = called(client, reference="Licitación 3/2026")
    other = called(client, title="Luminarias")
    offer(client, tender, builder(municipality))

    def found(q: str) -> list[tuple[str, str]]:
        params = {"dashboard_key": "procurement", "kind": "tender", "q": q}
        response = client.get("/api/subjects/search", params=params)
        assert response.status_code == 200
        return [(entry["label"], entry["path"]) for entry in response.json()]

    assert found("") == [
        ("Luminarias (N.º 2)", f"/d/procurement/tenders/{other['id']}"),
        (
            "Pavimento de la calle San Martín (Licitación 3/2026)",
            f"/d/procurement/tenders/{tender['id']}",
        ),
    ]
    assert [label for label, _ in found("licitacion pavimento")] == [found("")[1][0]]
    body = {
        "description": "Pedir la garantía",
        "owner_id": client.get("/api/auth/me").json()["user"]["id"],
        "due_date": "2026-11-01",
        "subject": {"dashboard_key": "procurement", "kind": "tender", "ref": tender["id"]},
    }
    given = client.post("/api/commitments", json=body)
    assert given.status_code == 201, given.text
    assert given.json()["subject"]["label"] == found("licitacion pavimento")[0][0]
