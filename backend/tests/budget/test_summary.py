"""How the budget is going: in total, by area, by month and by any classification."""

from datetime import date

import pytest
from sqlalchemy import select

from gobernar360.dashboards.budget.figures import Totals, figures_out
from gobernar360.platform.models import IndicatorSnapshot
from gobernar360.platform.snapshots import take_snapshots
from tests.budget.factories import (
    BASE,
    areas_of,
    budget_member,
    execute,
    make_budget,
    make_category,
    make_classification,
    make_line,
    make_modification,
    signed_in,
)
from tests.factories import admin_session, login


def _summary(client, **params) -> dict:
    response = client.get(f"{BASE}/summary", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _year(municipality, year=2026):
    """A budget of two areas and a line without one, executed in January and February."""
    works, health = areas_of(municipality, "Obras", "Salud")
    budget = make_budget(municipality, year)
    pavement = make_line(budget, "1.01", "Pavimento", "1000.00", categories=[works])
    lights = make_line(budget, "1.02", "Alumbrado", "200.00", categories=[works])
    doctors = make_line(budget, "2.01", "Médicos", "600.00", categories=[health])
    make_line(budget, "9.01", "Imprevistos", "50.00")
    taxes = make_line(budget, "11", "Tasas", "1850.00", kind="resource")
    execute(pavement, 1, committed="300.00", paid="100.00")
    execute(pavement, 2, committed="200.00", paid="250.00")
    execute(lights, 2, committed="260.00")
    execute(doctors, 1, committed="150.00", paid="150.00")
    execute(taxes, 1, estimated="150.00", collected="185.00")
    execute(taxes, 12, estimated="160.00")
    make_modification(lights, date(year, 2, 10), "50.00")
    make_modification(doctors, date(year, 7, 1), "-60.00")
    return budget


def test_the_execution_of_each_area_and_of_the_whole(client):
    _year(signed_in(client, "viewer"))

    summary = _summary(client, year=2026)

    # Up to the last month with something executed: an estimate is not an execution.
    assert (summary["month"], summary["last_loaded_month"]) == (2, 2)
    assert summary["expenses"] == {
        "approved": "1850.00",
        "modifications": "50.00",
        "current": "1900.00",
        "executed": "910.00",
        "paid": "500.00",
        "available": "990.00",
        "executed_ratio": 0.4789,
        "paid_ratio": 0.2632,
    }
    assert summary["resources"] == {
        "approved": "1850.00",
        "modifications": "0.00",
        "current": "1850.00",
        "executed": "185.00",
        "paid": None,
        "available": "1665.00",
        "executed_ratio": 0.1,
        "paid_ratio": None,
    }
    # The largest first; what has no area, at the end.
    assert [(area["name"], area["lines"]) for area in summary["by_area"]] == [
        ("Obras", 2),
        ("Salud", 1),
        ("", 1),
    ]
    works, health, without = (area["figures"] for area in summary["by_area"])
    assert (works["current"], works["executed"], works["paid"]) == ("1250.00", "760.00", "350.00")
    assert (works["executed_ratio"], works["paid_ratio"]) == (0.608, 0.28)
    assert (health["current"], health["executed_ratio"]) == ("600.00", 0.25)
    assert without["executed"] == "0.00"
    assert summary["by_area"][2]["id"] is None
    # Lighting committed 260 of the 250 it has.
    assert summary["exceeded_lines"] == 1


def test_the_figures_of_a_month_are_those_it_had_then(client):
    _year(signed_in(client, "viewer"))

    january = _summary(client, year=2026, through=1)
    july = _summary(client, year=2026, through=7)

    assert (january["month"], january["last_loaded_month"]) == (1, 2)
    assert january["expenses"]["current"] == "1850.00"
    assert january["expenses"]["executed"] == "450.00"
    assert january["exceeded_lines"] == 0
    # July's cut is in, and no month after February has anything.
    assert (july["expenses"]["current"], july["expenses"]["executed"]) == ("1840.00", "910.00")


def test_the_evolution_by_month(client):
    _year(signed_in(client, "viewer"))

    months = _summary(client, year=2026, through=1)["months"]

    assert [month["month"] for month in months] == list(range(1, 13))
    assert months[0] == {
        "month": 1,
        "committed": "450.00",
        "paid": "250.00",
        "estimated": "150.00",
        "collected": "185.00",
    }
    # The whole year is there whatever the month of the figures.
    assert (months[1]["committed"], months[1]["paid"]) == ("460.00", "250.00")
    assert (months[2]["committed"], months[11]["estimated"]) == ("0.00", "160.00")


def test_there_is_no_monthly_estimate_when_none_is_loaded(client):
    budget = make_budget(signed_in(client, "viewer"))
    execute(make_line(budget, kind="resource"), 1, collected="5.00")

    months = _summary(client)["months"]

    assert {month["estimated"] for month in months} == {None}


def test_a_budget_nobody_executed_yet(client):
    budget = make_budget(signed_in(client, "viewer"))
    make_modification(make_line(budget, approved="0.00"), date(2026, 12, 31), "10.00")

    summary = _summary(client)

    assert (summary["month"], summary["last_loaded_month"]) == (12, None)
    assert summary["expenses"]["current"] == "10.00"
    assert summary["expenses"]["executed_ratio"] == 0.0
    assert summary["by_area"] == []


def test_the_year_shown_is_the_latest_that_started(client):
    municipality = signed_in(client, "viewer")
    assert client.get(f"{BASE}/summary").json()["error"] == {
        "code": "not_found",
        "message": "There is no budget for that year.",
    }
    make_budget(municipality, 2027)
    assert _summary(client)["budget"]["year"] == 2027
    make_budget(municipality, 2024)
    make_budget(municipality, 2025)

    # Next year's is already loaded, and this one's is missing.
    assert _summary(client)["budget"]["year"] == 2025
    assert client.get(f"{BASE}/summary", params={"year": 2026}).status_code == 404


def test_the_budget_by_any_of_the_municipality_s_classifications(client):
    municipality = signed_in(client, "viewer")
    things = make_classification(municipality, "Objeto", "object")
    staff, works = make_category(things, "Personal", "1"), make_category(things, "Obras", "4")
    sources = make_classification(municipality, "Fuente", "funding", applies_to="both")
    own = make_category(sources, "Propios", "1")
    budget = make_budget(municipality)
    execute(make_line(budget, "1", approved="30.00", categories=[staff, own]), 1, committed="3.00")
    make_line(budget, "2", approved="30.00", categories=[works])
    make_line(budget, "3", approved="70.00", kind="resource", categories=[own])

    def by(classification, **params) -> list[tuple]:
        url = f"{BASE}/summary/by/{classification.id}"
        rows = client.get(url, params={"year": 2026} | params).json()
        return [(row["name"], row["figures"]["current"]) for row in rows]

    # The same amount: by name.
    assert by(things) == [("Obras", "30.00"), ("Personal", "30.00")]
    assert by(sources) == [("Propios", "30.00"), ("", "30.00")]
    assert by(sources, kind="resource") == [("Propios", "70.00")]


def test_a_share_needs_something_to_be_a_share_of():
    figures = figures_out(Totals(), "expense")

    assert (figures.executed_ratio, figures.paid_ratio) == (None, None)


def test_another_municipality_s_budget_is_not_added_up(client):
    _year(budget_member("viewer", "otro@otra.test", municipality_name="Otra"))
    foreign = make_classification(
        budget_member("viewer", "tercero@otra.test", municipality_name="Tercera")
    )
    mine = make_budget(budget_member("viewer"))
    make_line(mine, approved="7.00")
    login(client, "ana@noetinger.test")

    assert _summary(client, year=2026)["expenses"]["current"] == "7.00"
    by_area = client.get(f"{BASE}/summary/by/{foreign.id}", params={"year": 2026})
    assert by_area.status_code == 404


# Headline indicators


def _overview(client) -> dict:
    [section] = [
        section
        for section in client.get("/api/overview").json()
        if section["dashboard_key"] == "budget"
    ]
    return {item["key"]: (item["value"], item["unit"]) for item in section["indicators"]}


def test_the_headline_indicators_are_the_year_s_up_to_today(client):
    _year(signed_in(client, "viewer", date(2026, 3, 5)))

    assert _overview(client) == {
        "budget.committed_ratio": (0.4789, "ratio"),
        "budget.paid_ratio": (0.2632, "ratio"),
        "budget.collected_ratio": (0.1, "ratio"),
        "budget.exceeded_lines": (1, None),
    }


def test_without_this_year_s_budget_there_are_no_indicators(client):
    _year(signed_in(client, "viewer"), 2025)

    assert all(value is None for value, _ in _overview(client).values())


def test_past_months_are_rebuilt_as_they_were(client):
    municipality = signed_in(client, "admin")
    _year(municipality)

    take_snapshots(date(2026, 3, 5), since=(2026, 1))

    with admin_session() as session:
        rows = {
            (row.indicator_key, row.month): float(row.value)
            for row in session.scalars(
                select(IndicatorSnapshot).where(
                    IndicatorSnapshot.municipality_id == municipality.id
                )
            )
        }
    assert rows["budget.committed_ratio", 1] == pytest.approx(0.2432)
    assert rows["budget.committed_ratio", 2] == pytest.approx(0.4789)
    assert (rows["budget.exceeded_lines", 1], rows["budget.exceeded_lines", 2]) == (0, 1)


def test_an_indicator_of_the_budget_has_targets_like_any_other(client):
    _year(signed_in(client, "admin", date(2026, 3, 5)))

    saved = client.put(
        "/api/dashboards/budget/targets/2026/budget.committed_ratio", json={"value": 0.4}
    )

    assert saved.status_code == 204, saved.text
    evolution = client.get("/api/dashboards/budget/evolution").json()
    [committed] = [row for row in evolution if row["key"] == "budget.committed_ratio"]
    assert (committed["target"], committed["on_track"]) == (0.4, True)
