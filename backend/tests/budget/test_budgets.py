"""Budgets, their lines, modifications and monthly execution."""

from datetime import date

import pytest
from sqlalchemy import func, select

from gobernar360.dashboards.budget.models import Amount, Line, LineCategory, Modification
from tests.budget.factories import (
    BASE,
    areas_of,
    budget_member,
    execute,
    make_amount,
    make_budget,
    make_category,
    make_classification,
    make_line,
    make_modification,
    pin_today,
    signed_in,
)
from tests.factories import admin_session, login


def _count(model) -> int:
    with admin_session() as session:
        return session.scalar(select(func.count()).select_from(model))


def test_a_budget_is_for_a_fiscal_year(client):
    signed_in(client)

    created = client.post(
        f"{BASE}/budgets", json={"year": 2026, "ordinance": " Ordenanza 45/2025 "}
    )
    client.post(f"{BASE}/budgets", json={"year": 2027, "currency": "USD"})

    assert created.status_code == 201, created.text
    assert created.json() == {
        "id": created.json()["id"],
        "year": 2026,
        "currency": "ARS",
        "ordinance": "Ordenanza 45/2025",
    }
    budgets = client.get(f"{BASE}/budgets").json()
    assert [(row["year"], row["currency"]) for row in budgets] == [(2027, "USD"), (2026, "ARS")]
    again = client.post(f"{BASE}/budgets", json={"year": 2026})
    assert again.status_code == 409
    assert again.json()["error"] == {
        "code": "conflict",
        "message": "There is already a budget for that year.",
    }


def test_a_budget_s_details_change_but_not_its_year(client):
    budget = make_budget(signed_in(client))

    changed = client.patch(f"{BASE}/budgets/{budget.id}", json={"ordinance": "Ordenanza 1"})

    assert changed.json()["ordinance"] == "Ordenanza 1"
    assert client.patch(f"{BASE}/budgets/{budget.id}", json={"year": 2027}).json()["year"] == 2026
    for currency in ("ars", "AR", "PESO", None):
        body = {"currency": currency}
        assert client.patch(f"{BASE}/budgets/{budget.id}", json=body).status_code == 422


def test_deleting_a_budget_takes_its_lines_and_leaves_the_other_years(client):
    municipality = signed_in(client, "admin")
    [area] = areas_of(municipality, "Obras")
    for year in (2025, 2026):
        line = make_line(make_budget(municipality, year), categories=[area])
        execute(line, 1, committed="10.00")
        make_modification(line, date(year, 2, 1), "5.00")
    [newest, oldest] = client.get(f"{BASE}/budgets").json()

    assert client.delete(f"{BASE}/budgets/{newest['id']}").status_code == 204

    assert client.get(f"{BASE}/budgets").json() == [oldest]
    assert [_count(model) for model in (Line, LineCategory, Modification, Amount)] == [1] * 4


def test_only_an_administrator_deletes_a_budget(client):
    budget = make_budget(signed_in(client, "editor"))

    assert client.delete(f"{BASE}/budgets/{budget.id}").status_code == 403


def test_a_line_is_classified_the_municipality_s_way(client):
    municipality = signed_in(client)
    areas = make_classification(municipality, position=1)
    sources = make_classification(municipality, "Fuente", "funding", applies_to="both")
    area, source = make_category(areas), make_category(sources, "Recursos propios", "1")
    budget = make_budget(municipality, currency="USD")

    created = client.post(
        f"{BASE}/lines",
        json={
            "budget_id": str(budget.id),
            "kind": "expense",
            "code": " 1.01 ",
            "name": "Pavimento",
            "approved": "1234567890123456.78",
            "category_ids": [str(area.id), str(source.id)],
        },
    )

    assert created.status_code == 201, created.text
    line = created.json()
    assert (line["code"], line["year"], line["currency"]) == ("1.01", 2026, "USD")
    # In the order of the classifications, whatever the order they were sent in.
    assert [(entry["code"], entry["name"]) for entry in line["categories"]] == [
        ("1", "Recursos propios"),
        ("01", "Obras Públicas"),
    ]
    # To the cent: a float would have rounded it.
    assert line["figures"] == {
        "approved": "1234567890123456.78",
        "modifications": "0.00",
        "current": "1234567890123456.78",
        "executed": "0.00",
        "paid": "0.00",
        "available": "1234567890123456.78",
        "executed_ratio": 0.0,
        "paid_ratio": 0.0,
    }


def test_what_a_line_cannot_be(client):
    municipality = signed_in(client)
    areas = make_classification(municipality)
    revenue = make_classification(municipality, "Rubro", "revenue", applies_to="resource")
    works, health = make_category(areas), make_category(areas, "Salud", "02")
    taxes = make_category(revenue, "Tasas", "11")
    budget = make_budget(municipality)
    make_line(budget, "1.01")
    body = {
        "budget_id": str(budget.id),
        "kind": "expense",
        "code": "1.02",
        "name": "x",
        "approved": "1",
    }

    def create(**changes):
        return client.post(f"{BASE}/lines", json=body | changes)

    repeated = create(code="1.01")
    assert repeated.status_code == 409
    assert repeated.json()["error"]["message"] == "The budget already has a line with that code."
    two_areas = create(category_ids=[str(works.id), str(health.id)])
    assert two_areas.status_code == 422
    assert two_areas.json()["error"]["message"] == (
        "A line has at most one entry of each classification."
    )
    of_resources = create(category_ids=[str(taxes.id)])
    assert of_resources.status_code == 422
    assert of_resources.json()["error"]["code"] == "invalid_reference"
    for changes in (
        {"approved": "-0.01"},
        {"approved": "1.001"},
        {"kind": "saving"},
        {"code": " "},
        {"name": ""},
    ):
        assert create(**changes).status_code == 422, changes
    # An expense and a resource may share a code: they are different lists.
    assert create(code="1.01", kind="resource", category_ids=[str(taxes.id)]).status_code == 201


def test_a_line_changes_its_amount_and_its_entries(client):
    municipality = signed_in(client)
    areas = make_classification(municipality)
    sources = make_classification(municipality, "Fuente", "funding", position=1)
    works, health = make_category(areas), make_category(areas, "Salud", "02")
    own = make_category(sources, "Propios", "1")
    budget = make_budget(municipality)
    line = make_line(budget, categories=[works, own])
    make_line(budget, "2.01")
    url = f"{BASE}/lines/{line.id}"

    def entries(response) -> list[str]:
        assert response.status_code == 200, response.text
        return [entry["name"] for entry in response.json()["categories"]]

    changed = client.patch(url, json={"approved": "50.5", "category_ids": [str(health.id)]})

    assert entries(changed) == ["Salud"]
    assert changed.json()["figures"]["approved"] == "50.50"
    # Left out, they stay.
    assert entries(client.patch(url, json={"name": "Otra"})) == ["Salud"]
    assert entries(client.patch(url, json={"category_ids": [str(own.id), str(works.id)]})) == [
        "Obras Públicas",
        "Propios",
    ]
    assert entries(client.patch(url, json={"category_ids": []})) == []
    assert _count(LineCategory) == 0
    taken = client.patch(url, json={"code": "2.01"})
    assert (taken.status_code, taken.json()["error"]["code"]) == (409, "conflict")


def test_the_lines_of_a_budget_are_searched_and_filtered(client):
    municipality = signed_in(client, "viewer")
    works, health = areas_of(municipality, "Obras", "Salud")
    budget = make_budget(municipality)
    make_line(budget, "2.01", "Médicos", categories=[health])
    make_line(budget, "1.02", "Alumbrado", categories=[works])
    make_line(budget, "1.01", "Pavimento", categories=[works])
    make_line(budget, "9.01", "Tasas", kind="resource")
    make_line(make_budget(municipality, 2025), "7.77", "De otro año")
    url = f"{BASE}/budgets/{budget.id}/lines"

    def codes(**params) -> list[str]:
        response = client.get(url, params=params)
        assert response.status_code == 200, response.text
        return [line["code"] for line in response.json()["items"]]

    # Expenses first, by code.
    assert codes() == ["1.01", "1.02", "2.01", "9.01"]
    assert codes(kind="resource") == ["9.01"]
    assert codes(category_id=str(works.id)) == ["1.01", "1.02"]
    assert codes(q="medicos") == ["2.01"]
    assert codes(q="1.0") == ["1.01", "1.02"]
    assert codes(limit=1, offset=1) == ["1.02"]
    assert client.get(url, params={"limit": 1}).json()["total"] == 4


def test_the_list_gives_each_line_s_figures_up_to_a_month(client):
    budget = make_budget(signed_in(client, "viewer"))
    line = make_line(budget, approved="1000.00")
    execute(line, 1, committed="100.00", paid="50.00")
    execute(line, 2, committed="150.00", paid="75.50")
    make_modification(line, date(2026, 2, 28), "200.00")

    def figures(through: int) -> dict:
        url = f"{BASE}/budgets/{budget.id}/lines"
        return client.get(url, params={"through": through}).json()["items"][0]["figures"]

    assert figures(1) == {
        "approved": "1000.00",
        "modifications": "0.00",
        "current": "1000.00",
        "executed": "100.00",
        "paid": "50.00",
        "available": "900.00",
        "executed_ratio": 0.1,
        "paid_ratio": 0.05,
    }
    assert figures(2) == {
        "approved": "1000.00",
        "modifications": "200.00",
        "current": "1200.00",
        "executed": "250.00",
        "paid": "125.50",
        "available": "950.00",
        "executed_ratio": 0.2083,
        "paid_ratio": 0.1046,
    }


def test_a_line_s_page_has_its_whole_year(client):
    budget = make_budget(signed_in(client, "viewer"))
    line = make_line(budget, approved="500.00", kind="resource")
    execute(line, 3, estimated="40.00", collected="30.00")
    execute(line, 4, estimated="40.00")
    make_modification(line, date(2026, 5, 2), "-20.00", "Ordenanza 3")
    make_modification(line, date(2026, 1, 2), "10.00")

    detail = client.get(f"{BASE}/lines/{line.id}").json()

    assert [(row["date"], row["amount"], row["reference"]) for row in detail["modifications"]] == [
        ("2026-01-02", "10.00", ""),
        ("2026-05-02", "-20.00", "Ordenanza 3"),
    ]
    assert [month["month"] for month in detail["months"]] == list(range(1, 13))
    nothing = dict.fromkeys(("committed", "paid", "estimated", "collected"))
    assert detail["months"][1] == nothing | {"month": 2}
    assert detail["months"][2] == nothing | {
        "month": 3,
        "estimated": "40.00",
        "collected": "30.00",
    }
    assert detail["months"][3] == nothing | {"month": 4, "estimated": "40.00"}
    # A resource is not paid, and what it expects is not what it has.
    assert detail["figures"] == {
        "approved": "500.00",
        "modifications": "-10.00",
        "current": "490.00",
        "executed": "30.00",
        "paid": None,
        "available": "460.00",
        "executed_ratio": 0.0612,
        "paid_ratio": None,
    }


def test_modifications_over_the_year(client):
    line = make_line(make_budget(signed_in(client)), approved="100.00")
    url = f"{BASE}/lines/{line.id}/modifications"

    added = client.post(
        url, json={"date": "2026-12-31", "amount": "25.5", "reference": "Decreto 12/2026"}
    )

    assert added.status_code == 201, added.text
    assert added.json()["figures"]["current"] == "125.50"
    [modification] = added.json()["modifications"]
    own = f"{BASE}/modifications/{modification['id']}"
    corrected = client.put(own, json={"date": "2026-06-01", "amount": "-30"})
    assert corrected.json()["figures"]["current"] == "70.00"
    assert corrected.json()["modifications"][0]["reference"] == ""
    assert client.delete(own).status_code == 204
    assert client.get(f"{BASE}/lines/{line.id}").json()["modifications"] == []


@pytest.mark.parametrize(
    "body",
    [
        {"date": "2026-01-01", "amount": "0"},
        {"date": "2026-01-01", "amount": "1.005"},
        {"date": "2025-12-31", "amount": "1"},
        {"date": "2027-01-01", "amount": "1"},
    ],
)
def test_what_a_modification_cannot_be(client, body):
    line = make_line(make_budget(signed_in(client)))
    own = make_modification(line, date(2026, 1, 1), "1.00")

    url = f"{BASE}/lines/{line.id}/modifications"
    assert client.post(url, json=body).status_code == 422
    assert client.put(f"{BASE}/modifications/{own.id}", json=body).status_code == 422


def _correct(client, line, month=None, approved=None, **movements):
    """Correct a line's amounts: what is not given is not sent."""
    body = {} if approved is None else {"approved": approved}
    if month is not None:
        body["months"] = {str(month): movements}
    return client.put(f"{BASE}/lines/{line.id}/amounts", json=body)


def test_the_execution_of_a_month_is_written_and_corrected(client):
    line = make_line(make_budget(signed_in(client)), approved="100.00")

    first = _correct(client, line, 3, committed="40", paid="10.25")

    assert first.status_code == 200, first.text
    assert (first.json()["figures"]["executed"], first.json()["figures"]["paid"]) == (
        "40.00",
        "10.25",
    )
    # A commitment that was released; what is not sent stays.
    released = _correct(client, line, 3, committed="-5").json()["months"][2]
    assert (released["committed"], released["paid"]) == ("-5.00", "10.25")
    cleared = _correct(client, line, 3, committed=None).json()["months"][2]
    assert (cleared["committed"], cleared["paid"]) == (None, "10.25")
    assert _count(Amount) == 1
    # Clearing what has nothing, and writing what is there, change nothing.
    same = _correct(client, line, 3, committed=None, paid="10.25")
    assert same.json()["months"][2] == cleared


def test_the_amounts_of_a_line_are_corrected_together_and_its_percentages_follow(client):
    line = make_line(make_budget(signed_in(client)), approved="123456.00")
    execute(line, 1, committed="50000.00", paid="20.00")
    url = f"{BASE}/lines/{line.id}/amounts"

    # A comma that was lost when the file was loaded.
    fixed = client.put(
        url,
        json={
            "approved": "1234.56",
            "months": {"1": {"committed": "500"}, "2": {"committed": "117.28", "paid": "0"}},
        },
    )

    assert fixed.status_code == 200, fixed.text
    figures = fixed.json()["figures"]
    assert (figures["approved"], figures["executed"], figures["paid"]) == (
        "1234.56",
        "617.28",
        "20.00",
    )
    assert (figures["executed_ratio"], figures["available"]) == (0.5, "617.28")
    # One wrong amount and nothing is written.
    wrong = client.put(
        url, json={"approved": "1", "months": {"1": {"committed": "1"}, "12": {"committed": "1"}}}
    )
    assert wrong.status_code == 422
    assert client.get(f"{BASE}/lines/{line.id}").json()["figures"] == figures


def test_a_percentage_is_never_written(client):
    line = make_line(make_budget(signed_in(client)))

    for body in ({"executed_ratio": 0.5}, {"approved": "-1"}, {"approved": "1.005"}):
        assert client.put(f"{BASE}/lines/{line.id}/amounts", json=body).status_code == 422, body


def test_each_kind_of_line_has_its_phases(client):
    budget = make_budget(signed_in(client))
    expense = make_line(budget)
    resource = make_line(budget, kind="resource")

    wrong = _correct(client, expense, 1, collected="1")
    right = _correct(client, resource, 1, estimated="2", collected="1")

    assert wrong.status_code == 422
    assert wrong.json()["error"] == {
        "code": "validation_error",
        "message": "collected is not a phase of this kind of line.",
    }
    assert right.status_code == 200
    for month in (0, 13):
        assert _correct(client, resource, month, collected="1").status_code == 422


def test_nothing_is_executed_in_a_month_that_has_not_started(client):
    budget = make_budget(signed_in(client))
    expense, resource = make_line(budget), make_line(budget, kind="resource")

    def put(line, month, **movements) -> int:
        return _correct(client, line, month, **movements).status_code

    # It is October 20th.
    assert put(expense, 10, committed="1") == 200
    assert put(expense, 11, committed="1") == 422
    assert put(resource, 11, collected="1") == 422
    # What is expected of it can be said, and nothing can always be cleared.
    assert put(resource, 12, estimated="1") == 200
    assert put(expense, 11, committed=None) == 200
    pin_today(client, date(2027, 1, 1))
    assert put(expense, 12, committed="1") == 200


def test_a_line_with_execution_or_modifications_is_not_deleted(client):
    budget = make_budget(signed_in(client))
    executed, modified, untouched = (make_line(budget, code) for code in ("1", "2", "3"))
    make_amount(executed, 1, "paid", "1.00")
    make_modification(modified, date(2026, 1, 1), "1.00")

    assert client.delete(f"{BASE}/lines/{executed.id}").json()["error"]["code"] == "in_use"
    assert client.delete(f"{BASE}/lines/{modified.id}").json()["error"]["code"] == "in_use"
    assert client.delete(f"{BASE}/lines/{untouched.id}").status_code == 204


def test_a_viewer_reads_and_changes_nothing(client):
    budget = make_budget(signed_in(client, "viewer"))
    line = make_line(budget)
    modification = make_modification(line, date(2026, 1, 1), "1.00")

    assert client.get(f"{BASE}/lines/{line.id}").status_code == 200
    for method, path, body in (
        ("POST", "budgets", {"year": 2030}),
        ("PATCH", f"budgets/{budget.id}", {}),
        ("DELETE", f"budgets/{budget.id}", None),
        ("POST", "lines", {}),
        ("PATCH", f"lines/{line.id}", {}),
        ("DELETE", f"lines/{line.id}", None),
        ("POST", f"lines/{line.id}/modifications", {}),
        ("PUT", f"modifications/{modification.id}", {}),
        ("DELETE", f"modifications/{modification.id}", None),
        ("PUT", f"lines/{line.id}/amounts", {}),
    ):
        response = client.request(method, f"{BASE}/{path}", json=body)
        assert response.status_code == 403, (method, path)


def test_another_municipality_s_budget_does_not_exist(client):
    other = budget_member("admin", "otro@otra.test", municipality_name="Otra")
    foreign = make_budget(other)
    line = make_line(foreign)
    modification = make_modification(line, date(2026, 1, 1), "1.00")
    budget_member("admin")
    login(client, "ana@noetinger.test")

    assert client.get(f"{BASE}/budgets").json() == []
    for method, path, body in (
        ("PATCH", f"budgets/{foreign.id}", {"ordinance": "x"}),
        ("DELETE", f"budgets/{foreign.id}", None),
        ("GET", f"budgets/{foreign.id}/lines", None),
        ("GET", f"lines/{line.id}", None),
        ("PATCH", f"lines/{line.id}", {"name": "x"}),
        ("DELETE", f"lines/{line.id}", None),
        ("POST", f"lines/{line.id}/modifications", {"date": "2026-01-01", "amount": "1"}),
        ("PUT", f"modifications/{modification.id}", {"date": "2026-01-01", "amount": "1"}),
        ("DELETE", f"modifications/{modification.id}", None),
        ("PUT", f"lines/{line.id}/amounts", {"approved": "1"}),
        ("GET", f"lines/{line.id}/history", None),
        ("GET", f"export/lines.csv?budget_id={foreign.id}", None),
        ("GET", f"export/package.zip?budget_id={foreign.id}", None),
    ):
        response = client.request(method, f"{BASE}/{path}", json=body)
        assert response.status_code == 404, (method, path, response.text)
    # The same year is free for this one.
    assert client.post(f"{BASE}/budgets", json={"year": 2026}).status_code == 201
