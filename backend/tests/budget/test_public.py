"""What residents see of the budget: what was chosen, and nothing that tells the rest."""

import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from gobernar360.dashboards.budget.public import of_every_hundred
from gobernar360.platform.snapshots import take_snapshots
from tests.budget.factories import (
    BASE,
    TODAY,
    areas_of,
    execute,
    make_budget,
    make_line,
    make_modification,
    pin_today,
)
from tests.factories import (
    admin_session,
    enable_dashboards,
    login,
    make_membership,
    make_municipality,
    make_user,
)
from tests.social.factories import make_person

API = "/api/publication"


def admin(client, name="Noetinger", email="admin@noetinger.test", slug="noetinger"):
    """An administrator whose page is on, with the budget published but nothing of it."""
    municipality = make_municipality(name)
    enable_dashboards(municipality, ["budget"])
    make_membership(make_user(email), municipality, admin=True, enable=[])
    login(client, email)
    pin_today(client, TODAY)
    settings = {"enabled": True, "slug": slug, "small_count_threshold": 5}
    assert client.put(f"{API}/settings", json=settings).status_code == 200
    response = client.put(f"{API}/dashboards/budget", json={"published": True})
    assert response.status_code == 200
    return municipality


@pytest.fixture
def anonymous(app):
    return TestClient(app)


def offered(client) -> list[dict]:
    [dashboard] = client.get(API).json()["dashboards"]
    return dashboard["item_groups"]


def key_of(client, label: str) -> str:
    [key] = [
        item["key"]
        for group in offered(client)
        for item in group["items"]
        if item["label"] == label
    ]
    return key


def choose(client, *labels: str, published=True) -> None:
    for label in labels:
        key = key_of(client, label) if ":" not in label else label
        response = client.put(f"{API}/dashboards/budget/items/{key}", json={"published": published})
        assert response.status_code == 200, response.text


VIEWS = ("view:citizen", "view:approved", "view:execution")


def contents(anonymous, slug="noetinger") -> dict:
    response = anonymous.get(f"/api/public/{slug}")
    assert response.status_code == 200, response.text
    return response.json()["contents"]


def shown(anonymous) -> dict:
    [budget] = contents(anonymous)["budget"]["budgets"]
    return budget


def _year(municipality, year=2026):
    works, health, culture = areas_of(municipality, "Obras", "Salud", "Cultura")
    budget = make_budget(municipality, year, ordinance="Ordenanza 45/2025")
    pavement = make_line(budget, "1", "Pavimento", "600.00", categories=[works])
    doctors = make_line(budget, "2", "Médicos", "300.00", categories=[health])
    make_line(budget, "3", "Festival", "100.00", categories=[culture])
    make_line(budget, "9", "Tasas", "1000.00", kind="resource")
    execute(pavement, 1, committed="100.00", paid="50.00")
    execute(pavement, 3, committed="50.00", paid="60.00")
    execute(pavement, 5, committed="30.00")
    execute(doctors, 2, committed="75.00", paid="70.00")
    make_modification(doctors, date(year, 4, 1), "-50.00")
    return budget


def test_an_administrator_is_offered_years_views_and_areas(client):
    municipality = admin(client)
    _year(municipality)
    make_budget(municipality, 2025)

    years, views, areas = offered(client)

    assert [item["label"] for item in years["items"]] == ["2026", "2025"]
    assert [item["key"] for item in views["items"]] == list(VIEWS)
    assert [item["label"] for item in areas["items"]] == ["Cultura", "Obras", "Salud"]
    groups = (years, views, areas)
    assert not any(item["published"] for group in groups for item in group["items"])
    assert all(group["title"] and group["hint"] for group in groups)


def test_publishing_the_dashboard_publishes_nothing_of_the_budget(client, anonymous):
    _year(admin(client))

    assert contents(anonymous) == {}
    # Nor does half of a choice: it takes a year, a view and an area.
    choose(client, "2026", *VIEWS)
    assert contents(anonymous) == {}
    choose(client, "2026", published=False)
    choose(client, "Obras")
    assert contents(anonymous) == {}


def test_the_page_shows_the_three_views_of_what_was_chosen(client, anonymous):
    _year(admin(client))

    choose(client, "2026", "Obras", "Salud", "Cultura", *VIEWS)

    assert shown(anonymous) == {
        "year": 2026,
        "currency": "ARS",
        "ordinance": "Ordenanza 45/2025",
        "complete": True,
        "citizen": [
            {"name": "Obras", "description": "", "share": 60},
            {"name": "Salud", "description": "", "share": 30},
            {"name": "Cultura", "description": "", "share": 10},
        ],
        "approved": {
            "total": "1000.00",
            "areas": [
                {"name": "Obras", "approved": "600.00"},
                {"name": "Salud", "approved": "300.00"},
                {"name": "Cultura", "approved": "100.00"},
            ],
        },
        "execution": {
            "through": 5,
            "quarters": [
                {
                    "quarter": 1,
                    "through": 3,
                    "committed": "225.00",
                    "paid": "180.00",
                    "to_date": {
                        "current": "1000.00",
                        "committed": "225.00",
                        "paid": "180.00",
                        "committed_ratio": 0.225,
                        "paid_ratio": 0.18,
                    },
                },
                # Still being loaded: up to May.
                {
                    "quarter": 2,
                    "through": 5,
                    "committed": "30.00",
                    "paid": "0.00",
                    "to_date": {
                        "current": "950.00",
                        "committed": "255.00",
                        "paid": "180.00",
                        "committed_ratio": 0.2684,
                        "paid_ratio": 0.1895,
                    },
                },
            ],
            "areas": [
                {
                    "name": "Obras",
                    "current": "600.00",
                    "committed": "180.00",
                    "paid": "110.00",
                    "committed_ratio": 0.3,
                    "paid_ratio": 0.1833,
                },
                {
                    "name": "Salud",
                    "current": "250.00",
                    "committed": "75.00",
                    "paid": "70.00",
                    "committed_ratio": 0.3,
                    "paid_ratio": 0.28,
                },
                {
                    "name": "Cultura",
                    "current": "100.00",
                    "committed": "0.00",
                    "paid": "0.00",
                    "committed_ratio": 0.0,
                    "paid_ratio": 0.0,
                },
            ],
        },
    }


def test_one_published_area_says_nothing_of_the_others(client, anonymous):
    _year(admin(client))

    choose(client, "2026", "Salud", *VIEWS)

    budget = shown(anonymous)
    assert budget["complete"] is False
    # Of every $100 of what is published: the whole is not told.
    assert budget["citizen"] == [{"name": "Salud", "description": "", "share": 100}]
    assert budget["approved"]["total"] == "300.00"
    page = anonymous.get("/api/public/noetinger").text
    # Neither the others, nor a total they could be worked out from, nor lines or resources.
    for hidden in (
        "Obras",
        "Cultura",
        "600.00",
        "1000.00",
        "700.00",
        "Médicos",
        "Pavimento",
        "Tasas",
    ):
        assert hidden not in page, hidden
    assert [quarter["committed"] for quarter in budget["execution"]["quarters"]] == [
        "75.00",
        "0.00",
    ]


def test_a_line_without_an_area_makes_the_budget_incomplete(client, anonymous):
    municipality = admin(client)
    make_line(_year(municipality), "10", "Imprevistos", "1.00")

    choose(client, "2026", "Obras", "Salud", "Cultura", "view:approved")

    assert shown(anonymous)["complete"] is False


def test_only_the_chosen_views_are_shown(client, anonymous):
    _year(admin(client))

    choose(client, "2026", "Obras", "view:approved")

    assert set(shown(anonymous)) == {"year", "currency", "ordinance", "complete", "approved"}


def test_every_chosen_year_is_shown_the_latest_first(client, anonymous):
    municipality = admin(client)
    budget = _year(municipality)
    older = make_budget(municipality, 2025)
    with admin_session() as session:
        from sqlalchemy import select

        from gobernar360.dashboards.budget.models import Category

        works = session.scalar(select(Category).where(Category.name == "Obras"))
    make_line(older, approved="7.00", categories=[works])

    choose(client, "2025", "2026", "Obras", "view:approved")

    years = [entry["year"] for entry in contents(anonymous)["budget"]["budgets"]]
    assert years == [2026, 2025]
    # A chosen year with none of the chosen areas is not there.
    choose(client, "Obras", published=False)
    choose(client, "Salud")
    assert shown(anonymous)["year"] == budget.year


def test_a_budget_not_executed_yet_has_no_execution_to_show(client, anonymous):
    municipality = admin(client)
    [works] = areas_of(municipality, "Obras")
    make_line(make_budget(municipality), approved="0.00", categories=[works])

    choose(client, "2026", "Obras", "view:execution", "view:citizen")
    # Nothing executed, and nothing to share out.
    assert contents(anonymous) == {}


def test_the_page_follows_the_budget_as_it_is_loaded(client, anonymous):
    _year(admin(client))
    choose(client, "2026", "Cultura", "view:approved", "view:execution")
    [line] = client.get(
        f"{BASE}/budgets/{client.get(f'{BASE}/budgets').json()[0]['id']}/lines",
        params={"q": "Festival"},
    ).json()["items"]

    client.patch(f"{BASE}/lines/{line['id']}", json={"approved": "120"})
    client.put(f"{BASE}/lines/{line['id']}/amounts", json={"months": {"6": {"committed": "12"}}})

    budget = shown(anonymous)
    assert budget["approved"]["total"] == "120.00"
    assert budget["execution"]["areas"][0]["committed"] == "12.00"


def test_unpublishing_removes_it_at_once(client, anonymous):
    _year(admin(client))
    choose(client, "2026", "Obras", "Salud", *VIEWS)

    choose(client, "Obras", published=False)
    assert [area["name"] for area in shown(anonymous)["citizen"]] == ["Salud"]
    choose(client, "view:citizen", published=False)
    assert "citizen" not in shown(anonymous)
    client.put(f"{API}/dashboards/budget", json={"published": False})
    assert contents(anonymous) == {}
    # Publishing the dashboard again does not bring back what was chosen before.
    client.put(f"{API}/dashboards/budget", json={"published": True})
    assert contents(anonymous) == {}
    assert not any(item["published"] for group in offered(client) for item in group["items"])


def test_a_budget_the_operator_disables_is_not_published_again_by_itself(client, anonymous):
    municipality = admin(client)
    _year(municipality)
    choose(client, "2026", "Obras", *VIEWS)
    make_user("operador@gobernar360.test", operator=True)

    operator = TestClient(client.app, headers={"X-Requested-With": "gobernar360"})
    login(operator, "operador@gobernar360.test")
    url = f"/api/platform/municipalities/{municipality.id}/dashboards"
    assert operator.put(url, json={"keys": []}).status_code < 300
    assert contents(anonymous) == {}
    assert operator.put(url, json={"keys": ["budget"]}).status_code < 300
    client.put(f"{API}/dashboards/budget", json={"published": True})

    assert contents(anonymous) == {}


def test_a_year_deleted_and_loaded_again_must_be_chosen_again(client, anonymous):
    municipality = admin(client)
    budget = _year(municipality)
    choose(client, "2026", "Obras", *VIEWS)

    assert client.delete(f"{BASE}/budgets/{budget.id}").status_code == 204
    assert contents(anonymous) == {}
    again = client.post(f"{BASE}/budgets", json={"year": 2026}).json()
    works = [row for row in client.get(f"{BASE}/categories").json() if row["name"] == "Obras"]
    client.post(
        f"{BASE}/lines",
        json={
            "budget_id": again["id"],
            "kind": "expense",
            "code": "1",
            "name": "x",
            "approved": "5",
            "category_ids": [works[0]["id"]],
        },
    )

    assert contents(anonymous) == {}


def test_what_the_dashboard_does_not_offer_cannot_be_chosen(client):
    municipality = admin(client)
    _year(municipality)
    url = f"{API}/dashboards/budget"

    for key in ("view:lines", "area:x", "budget:2026"):
        response = client.put(f"{url}/items/{key}", json={"published": True})
        assert response.status_code == 404
        assert response.json()["error"] == {
            "code": "not_found",
            "message": "The dashboard has nothing to publish with that key.",
        }
    client.put(url, json={"published": False})
    alone = client.put(f"{url}/items/view:approved", json={"published": True})
    assert (alone.status_code, alone.json()["error"]["code"]) == (422, "dashboard_not_published")
    # What is not chosen can be left out again.
    assert client.put(f"{url}/items/view:x", json={"published": False}).status_code == 200


def test_only_administrators_of_the_municipality_choose(client):
    municipality = admin(client)
    make_membership(make_user("ana@noetinger.test"), municipality, grants={"budget": "admin"})
    login(client, "ana@noetinger.test")

    url = f"{API}/dashboards/budget/items/view:approved"
    assert client.put(url, json={"published": True}).status_code == 403


def test_choices_are_audited(client):
    from tests.contract import trail

    _year(admin(client))
    choose(client, "view:approved")

    entry = trail()[-1]
    assert (entry.entity_type, entry.action) == ("published_items", "create")
    assert entry.changes == {"dashboard_key": "budget", "item_key": "view:approved"}


# Personal data


REFUSED = {
    "code": "published_personal_data",
    "message": "Something published names a person or a document number of the registry.",
}


def test_an_area_that_names_a_person_is_not_published(client, anonymous):
    municipality = admin(client)
    make_person(municipality, "Juana", "Pérez", dni="30222111")
    [area, other] = areas_of(municipality, "Secretaría de Juana Pérez", "Salud")
    make_line(make_budget(municipality), categories=[area])
    make_line(make_budget(municipality, 2025), categories=[other])
    choose(client, "2026", "Salud", "view:approved")

    key = f"area:{area.id}"
    refused = client.put(f"{API}/dashboards/budget/items/{key}", json={"published": True})

    assert refused.status_code == 422
    assert refused.json()["error"] == REFUSED
    assert "Juana" not in anonymous.get("/api/public/noetinger").text
    assert not any(
        item["published"]
        for group in offered(client)
        for item in group["items"]
        if item["key"] == key
    )


@pytest.mark.parametrize("text", ["A cargo de Pérez, Juana.", "Consultas: 30.222.111"])
def test_a_published_area_cannot_be_given_a_text_that_names_a_person(client, anonymous, text):
    municipality = admin(client)
    make_person(municipality, "Juana", "Pérez", dni="30222111")
    [area] = areas_of(municipality, "Salud")
    make_line(make_budget(municipality), categories=[area])
    choose(client, "2026", "Salud", "view:citizen")
    url = f"{BASE}/categories/{area.id}"

    refused = client.patch(url, json={"description": text})

    assert refused.status_code == 422
    assert refused.json()["error"] == REFUSED
    assert client.patch(url, json={"description": "El centro de salud."}).status_code == 200
    assert shown(anonymous)["citizen"][0]["description"] == "El centro de salud."


def test_an_amount_with_the_digits_of_a_document_is_not_a_person(client, anonymous):
    municipality = admin(client)
    make_person(municipality, "Juana", "Pérez", dni="30222111")
    [area] = areas_of(municipality, "Salud")
    make_line(make_budget(municipality), approved="30222111.00", categories=[area])

    choose(client, "2026", "Salud", "view:approved")

    assert shown(anonymous)["approved"]["total"] == "30222111.00"


def test_somebody_registered_later_with_a_published_name_withdraws_it(client, anonymous, caplog):
    municipality = admin(client)
    [area] = areas_of(municipality, "Centro Juana Pérez")
    make_line(make_budget(municipality), categories=[area])
    choose(client, "2026", "Centro Juana Pérez", "view:approved")
    make_person(municipality, "Juana", "Pérez", dni="30222111")

    report = take_snapshots(TODAY)

    assert report.failed == []
    assert contents(anonymous) == {}
    assert caplog.messages == [
        f"What budget publishes in municipality {municipality.id} was withdrawn: "
        "a text names a person."
    ]


def test_snapshots_keep_what_is_published(client, anonymous):
    _year(admin(client))
    choose(client, "2026", "Obras", *VIEWS)
    before = contents(anonymous)

    take_snapshots(TODAY)

    assert contents(anonymous) == before


def test_two_municipalities_never_share_a_page(client, anonymous):
    first = admin(client)
    _year(first)
    choose(client, "2026", "Obras", "view:approved")
    client.post("/api/auth/logout")
    admin(client, "Saira", "luis@saira.test", "saira")

    assert contents(anonymous, "saira") == {}
    assert shown(anonymous)["approved"]["total"] == "600.00"


# Of every $100


@pytest.mark.parametrize(
    ("amounts", "shares"),
    [
        ([1, 1, 1], [34, 33, 33]),
        ([2, 1], [67, 33]),
        ([995, 5], [100, 0]),
        ([994, 6], [99, 1]),
        ([5], [100]),
        ([0, 5], [0, 100]),
        ([0, 0], [0, 0]),
        ([], []),
    ],
)
def test_every_hundred_pesos_are_shared_out_whole(amounts, shares):
    from decimal import Decimal

    assert of_every_hundred([Decimal(amount) for amount in amounts]) == shares


def test_the_page_carries_no_floats_for_money(client, anonymous):
    _year(admin(client))
    choose(client, "2026", "Obras", *VIEWS)

    def numbers(data, path=""):
        if isinstance(data, dict):
            for key, value in data.items():
                yield from numbers(value, key)
        elif isinstance(data, list):
            for value in data:
                yield from numbers(value, path)
        elif isinstance(data, float):
            yield path

    assert set(numbers(json.loads(json.dumps(contents(anonymous))))) <= {
        "committed_ratio",
        "paid_ratio",
    }
