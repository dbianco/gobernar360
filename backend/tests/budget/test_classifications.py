"""How each municipality classifies its budget: its own data, never fixed columns."""

import pytest

from tests.budget.factories import (
    BASE,
    budget_member,
    make_budget,
    make_category,
    make_classification,
    make_line,
    signed_in,
)
from tests.factories import login


def _names(response) -> list[str]:
    assert response.status_code in (200, 201), response.text
    return [row["name"] for row in response.json()]


def test_a_municipality_starts_with_no_classifier_and_may_take_the_usual_one(client):
    signed_in(client, "admin")
    assert client.get(f"{BASE}/classifications").json() == []

    created = client.post(f"{BASE}/classifications/model")

    assert _names(created) == [
        "Área",
        "Programa",
        "Finalidad",
        "Función",
        "Objeto del gasto",
        "Fuente de financiamiento",
        "Rubro de recursos",
    ]
    by_name = {row["name"]: row for row in created.json()}
    assert (by_name["Finalidad"]["concept"], by_name["Finalidad"]["level"]) == ("functional", 1)
    assert (by_name["Función"]["concept"], by_name["Función"]["level"]) == ("functional", 2)
    assert by_name["Rubro de recursos"]["applies_to"] == "resource"
    objects = client.get(
        f"{BASE}/categories", params={"classification_id": by_name["Objeto del gasto"]["id"]}
    ).json()
    assert [row["code"] for row in objects] == list("123456789")
    assert objects[0]["name"] == "Gastos en personal"
    purposes = client.get(
        f"{BASE}/categories", params={"classification_id": by_name["Finalidad"]["id"]}
    ).json()
    assert [row["cofog"] for row in purposes] == ["01", "03", None, None, "01"]
    # The areas are the municipality's own.
    areas = {"classification_id": by_name["Área"]["id"]}
    assert client.get(f"{BASE}/categories", params=areas).json() == []


def test_the_usual_classifier_is_not_mixed_with_one_s_own(client):
    make_classification(signed_in(client, "admin"))

    again = client.post(f"{BASE}/classifications/model")

    assert again.status_code == 409
    assert again.json()["error"] == {
        "code": "conflict",
        "message": "The municipality already has classifications.",
    }


def test_a_municipality_writes_its_own_classifier(client):
    signed_in(client, "admin")

    created = client.post(
        f"{BASE}/classifications",
        json={"name": "  Carácter económico ", "concept": "economic", "applies_to": "both"},
    )
    second = client.post(f"{BASE}/classifications", json={"name": "Barrio", "concept": "other"})

    assert created.status_code == 201
    own = created.json()
    assert {key: own[key] for key in ("name", "concept", "level", "applies_to")} == {
        "name": "Carácter económico",
        "concept": "economic",
        "level": 1,
        "applies_to": "both",
    }
    # In the order they were added, not by name.
    assert _names(client.get(f"{BASE}/classifications")) == ["Carácter económico", "Barrio"]
    changed = client.patch(f"{BASE}/classifications/{second.json()['id']}", json={"name": "Zona"})
    assert changed.json()["name"] == "Zona"
    assert client.delete(f"{BASE}/classifications/{own['id']}").status_code == 204
    assert _names(client.get(f"{BASE}/classifications")) == ["Zona"]


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"name": "Área", "concept": "other"}, 409),
        # Two classifications cannot both be the first administrative level.
        ({"name": "Secretaría", "concept": "administrative", "level": 1}, 409),
        ({"name": "Dirección", "concept": "administrative", "level": 2}, 201),
        ({"name": "x", "concept": "cofog"}, 422),
        ({"name": "x", "concept": "other", "level": 0}, 422),
        ({"name": "x", "concept": "other", "level": 10}, 422),
        ({"name": "x", "concept": "other", "applies_to": "all"}, 422),
        ({"name": " ", "concept": "other"}, 422),
    ],
)
def test_what_a_classification_can_be(client, body, status):
    make_classification(signed_in(client, "admin"))

    response = client.post(f"{BASE}/classifications", json=body)

    assert response.status_code == status, response.text


def test_a_repeated_classification_says_what_is_repeated(client):
    municipality = signed_in(client, "admin")
    make_classification(municipality)
    other = make_classification(municipality, "Programa", "programme", position=1)

    renamed = client.patch(f"{BASE}/classifications/{other.id}", json={"name": "Área"})

    assert renamed.status_code == 409
    assert renamed.json()["error"] == {
        "code": "conflict",
        "message": "Another classification has that name, or that concept and level.",
    }


def test_the_entries_of_a_classification(client):
    areas = make_classification(signed_in(client, "admin"))

    works = client.post(
        f"{BASE}/categories",
        json={
            "classification_id": str(areas.id),
            "code": "02",
            "name": "Obras",
            "description": "Calles y plazas.",
            "cofog": "06",
        },
    )
    client.post(
        f"{BASE}/categories",
        json={"classification_id": str(areas.id), "code": "01", "name": "Salud"},
    )

    assert works.status_code == 201, works.text
    assert works.json() == {
        "id": works.json()["id"],
        "classification_id": str(areas.id),
        "code": "02",
        "name": "Obras",
        "description": "Calles y plazas.",
        "cofog": "06",
    }
    assert _names(client.get(f"{BASE}/categories")) == ["Salud", "Obras"]
    changed = client.patch(
        f"{BASE}/categories/{works.json()['id']}", json={"name": "Obras Públicas", "cofog": None}
    )
    assert (changed.json()["name"], changed.json()["cofog"]) == ("Obras Públicas", None)
    assert changed.json()["description"] == "Calles y plazas."


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"code": "01", "name": "Otra"}, 409),
        # Without a code, the name tells them apart.
        ({"name": "Hacienda"}, 409),
        ({"name": "Obras Públicas"}, 201),
        ({"code": "02", "name": "Obras Públicas"}, 201),
        ({"code": "9" * 51, "name": "x"}, 422),
        ({"name": "x", "cofog": "11"}, 422),
        ({"name": "x", "description": "x" * 1001}, 422),
    ],
)
def test_what_an_entry_can_be(client, body, status):
    areas = make_classification(signed_in(client, "admin"))
    make_category(areas, "Obras Públicas", "01")
    make_category(areas, "Hacienda", "")

    response = client.post(f"{BASE}/categories", json=body | {"classification_id": str(areas.id)})

    assert response.status_code == status, response.text
    if status == 409:
        assert response.json()["error"]["message"] == (
            "The classification already has an entry with that code or name."
        )


def test_what_a_line_uses_cannot_be_deleted(client):
    municipality = signed_in(client, "admin")
    areas = make_classification(municipality)
    used, unused = make_category(areas), make_category(areas, "Salud", "02")
    make_line(make_budget(municipality), categories=[used])

    assert client.delete(f"{BASE}/categories/{used.id}").json()["error"]["code"] == "in_use"
    assert client.delete(f"{BASE}/classifications/{areas.id}").json()["error"]["code"] == "in_use"
    assert client.delete(f"{BASE}/categories/{unused.id}").status_code == 204
    assert _names(client.get(f"{BASE}/categories")) == ["Obras Públicas"]


@pytest.mark.parametrize("level", ["viewer", "editor"])
def test_only_administrators_change_the_classifier(client, level):
    areas = make_classification(signed_in(client, level))
    area = make_category(areas)

    assert client.get(f"{BASE}/classifications").status_code == 200
    assert client.get(f"{BASE}/categories").status_code == 200
    for method, path, body in (
        ("POST", "classifications", {"name": "x", "concept": "other"}),
        ("POST", "classifications/model", None),
        ("PATCH", f"classifications/{areas.id}", {"name": "x"}),
        ("DELETE", f"classifications/{areas.id}", None),
        ("POST", "categories", {"classification_id": str(areas.id), "name": "x"}),
        ("PATCH", f"categories/{area.id}", {"name": "x"}),
        ("DELETE", f"categories/{area.id}", None),
    ):
        response = client.request(method, f"{BASE}/{path}", json=body)
        assert response.status_code == 403, (method, path)


def test_another_municipality_s_classifier_does_not_exist(client):
    other = budget_member("admin", "otro@otra.test", municipality_name="Otra")
    foreign = make_classification(other)
    entry = make_category(foreign)
    budget_member("admin")
    login(client, "ana@noetinger.test")

    assert client.get(f"{BASE}/classifications").json() == []
    assert client.get(f"{BASE}/categories").json() == []
    for path in (f"classifications/{foreign.id}", f"categories/{entry.id}"):
        assert client.patch(f"{BASE}/{path}", json={"name": "x"}).status_code == 404
        assert client.delete(f"{BASE}/{path}").status_code == 404
    # Both can call their first classification the same.
    mine = client.post(
        f"{BASE}/classifications", json={"name": "Área", "concept": "administrative"}
    )
    assert mine.status_code == 201
