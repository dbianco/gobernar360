"""What residents see of the purchases: those that were chosen, and nothing that competes, that
is internal or that names a person."""

import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from gobernar360.platform.snapshots import take_snapshots
from tests.budget.factories import make_budget, make_line
from tests.factories import login, make_membership, make_municipality, make_user
from tests.procurement.factories import (
    BASE,
    BUILDER,
    BUILDER_CUIT,
    PERSON_CUIT,
    SUPPLIES_CUIT,
    TODAY,
    award,
    builder,
    called,
    direct,
    move,
    new_tender,
    offer,
    pin,
    refused,
    send,
    whole,
)
from tests.procurement.ocds_schema import assert_package
from tests.social.factories import make_person

API = "/api/publication"
PAGE = "/api/public/noetinger"
FILE = f"{PAGE}/datasets/procurement-ocds"


def admin(client, name="Noetinger", email="jefa@noetinger.test"):
    """An administrator whose page is on, with the purchases published but none of them."""
    municipality = make_municipality(name)
    enabled = ["procurement", "economic", "budget", "projects"]
    make_membership(make_user(email), municipality, admin=True, enable=enabled)
    login(client, email)
    pin(client)
    settings = {"enabled": True, "slug": municipality.slug, "small_count_threshold": 5}
    assert client.put(f"{API}/settings", json=settings).status_code == 200
    body = {"published": True}
    assert client.put(f"{API}/dashboards/procurement", json=body).status_code == 200
    return municipality


@pytest.fixture
def anonymous(app):
    return TestClient(app)


def publish(client, *keys: str, published: bool = True, status: int = 200):
    for key in keys:
        response = client.put(
            f"{API}/dashboards/procurement/items/{key}", json={"published": published}
        )
        assert response.status_code == status, (key, response.text)
    return response


def publish_tender(client, tender, **options):
    return publish(client, f"tender:{tender['id']}", **options)


def groups(client) -> list[dict]:
    [dashboard] = [
        entry for entry in client.get(API).json()["dashboards"] if entry["key"] == "procurement"
    ]
    return dashboard["item_groups"]


def shown(anonymous) -> list[dict]:
    page = anonymous.get(PAGE)
    assert page.status_code == 200, page.text
    return page.json()["contents"].get("procurement", {"tenders": []})["tenders"]


def test_an_administrator_chooses_among_what_was_called(client, anonymous):
    municipality = admin(client)
    new_tender(client, title="Idea")
    move(client, called(client, title="Error"), "withdrawn", "2026-10-01")
    planned = move(client, new_tender(client, title="Plan", year=2027), "planned", "2026-10-01")
    tender = called(client, reference="Licitación 3/2026")
    direct(client, builder(municipality))

    offered = [
        (group["title"], [item["label"] for item in group["items"]]) for group in groups(client)
    ]

    assert offered == [
        (
            "Datos abiertos",
            [
                "Archivo de datos abiertos (OCDS)",
                "Partida del presupuesto de cada compra, en ese archivo",
                "Proyecto de cada compra, en ese archivo",
            ],
        ),
        ("Compras de 2027", ["Plan (N.º 3)"]),
        (
            "Compras de 2026",
            [
                "Toner para impresoras (N.º 5)",
                "Pavimento de la calle San Martín (Licitación 3/2026)",
            ],
        ),
    ]
    assert shown(anonymous) == []
    publish_tender(client, tender)
    assert [entry["title"] for entry in shown(anonymous)] == [tender["title"]]
    publish_tender(client, tender, published=False)
    assert shown(anonymous) == []
    # Something that is only an idea again is not shown, though it was chosen.
    publish_tender(client, planned)
    assert [entry["title"] for entry in shown(anonymous)] == ["Plan"]
    move(client, planned, "planning", "2026-10-02")
    assert shown(anonymous) == []


def test_the_page_says_what_was_bought_how_and_from_whom(client, anonymous):
    tender = whole(
        client,
        admin(client),
        reference="Licitación 3/2026",
        method_details="Licitación pública provincial",
        closes_at="10:30",
        description="Descripción larga.",
        rationale="Motivo.",
        internal_notes="Ojo con la garantía.",
    )

    publish_tender(client, tender)

    assert shown(anonymous) == [
        {
            "number": 1,
            "year": 2026,
            "reference": "Licitación 3/2026",
            "title": "Pavimento de la calle San Martín",
            "status": "complete",
            "method": "open",
            "method_details": "Licitación pública provincial",
            "category": "works",
            "currency": "ARS",
            "opens_on": "2026-09-01",
            "closes_on": "2026-09-30",
            "closes_at": "10:30",
            "awards": [{"date": "2026-10-05", "value": "900000.00", "supplier": BUILDER}],
        }
    ]
    page = anonymous.get(PAGE).text
    hidden = ("garantía", "Obras del Sur", "950000", "Orden de pago", "Sin plan", "Descripción")
    assert [word for word in hidden if word in page] == []


def test_a_person_who_sold_something_is_not_named(client, anonymous):
    municipality = admin(client)
    made = direct(client, builder(municipality, "Tornería Giménez", PERSON_CUIT))
    unknown = direct(client, builder(municipality, "Almacén Don Pepe", ""), title="Yerba")

    publish(client, "data:ocds", f"tender:{made['id']}", f"tender:{unknown['id']}")

    assert [entry["awards"][0]["supplier"] for entry in shown(anonymous)] == [None, None]
    everything = anonymous.get(PAGE).text + anonymous.get(FILE).text
    names = ("Giménez", PERSON_CUIT, "Don Pepe")
    assert [word for word in names if word in everything] == []


def test_who_competes_is_not_published_until_there_is_an_award(client, anonymous):
    municipality = admin(client)
    winner, loser = builder(municipality), builder(municipality, "Obras SA", SUPPLIES_CUIT)
    tender = called(client)
    publish(client, "data:ocds", f"tender:{tender['id']}")
    offer(client, tender, winner, "900000")
    offer(client, tender, loser, "950000")
    proposal = award(client, tender, winner, status="pending")["awards"][0]["id"]

    def published() -> str:
        return anonymous.get(PAGE).text + anonymous.get(FILE).text

    secrets = (BUILDER, "Obras SA", BUILDER_CUIT, "900000", "950000", "numberOfTenderers")
    assert [word for word in secrets if word in published()] == []
    assert shown(anonymous)[0]["awards"] == []

    body = {"status": "active", "date": "2026-10-08"}
    send(client, "POST", f"awards/{proposal}/moves", body)

    assert shown(anonymous)[0]["awards"][0]["supplier"] == BUILDER
    told = anonymous.get(FILE).json()["releases"][0]["tender"]
    assert [entry["name"] for entry in told["tenderers"]] == [BUILDER, "Obras SA"]
    # What each offered is never in it.
    assert "950000" not in published()
    # An award that falls takes them back.
    body = {"status": "cancelled", "date": "2026-10-09"}
    send(client, "POST", f"awards/{proposal}/moves", body)
    assert "Obras SA" not in published()


def test_every_change_reaches_the_page_at_once(client, anonymous):
    municipality = admin(client)
    actor = builder(municipality)
    tender = called(client)
    publish_tender(client, tender)
    path = f"tenders/{tender['id']}"

    send(client, "PATCH", path, {"title": "Otro", "closes_on": "2026-10-04"})
    assert (shown(anonymous)[0]["title"], shown(anonymous)[0]["closes_on"]) == (
        "Otro",
        "2026-10-04",
    )
    award(client, tender, actor, completes=True)
    assert shown(anonymous)[0]["status"] == "complete"
    response = client.patch(
        f"/api/dashboards/economic/actors/{actor.id}", json={"name": "Nuevo nombre SRL"}
    )
    assert response.status_code == 200
    assert shown(anonymous)[0]["awards"][0]["supplier"] == "Nuevo nombre SRL"
    # No longer known to be a company: it is not named.
    client.patch(f"/api/dashboards/economic/actors/{actor.id}", json={"cuit": ""})
    assert shown(anonymous)[0]["awards"][0]["supplier"] is None


def test_the_open_data_is_a_valid_package_of_what_was_chosen(client, anonymous):
    municipality = admin(client)
    tender = whole(client, municipality, description="Diez cuadras.")
    other = direct(client, builder(municipality, "Insumos SRL", "30700000008"))
    assert anonymous.get(FILE).status_code == 404
    publish(client, "data:ocds")
    # Without processes there is no file: the standard has no empty one.
    assert anonymous.get(FILE).status_code == 404

    publish_tender(client, tender)

    response = anonymous.get(FILE)
    package = response.json()
    assert_package(package)
    assert [release["ocid"] for release in package["releases"]] == ["ocds-000000-noetinger-1"]
    assert package["uri"] == f"http://localhost:5173{FILE}"
    assert package["releases"][0]["tender"]["description"] == "Diez cuadras."
    assert response.headers["content-type"] == "application/json"
    assert response.headers["content-disposition"] == (
        'inline; filename="noetinger-procurement-ocds.json"'
    )
    assert response.headers["access-control-allow-origin"] == "*"
    assert response.headers["cache-control"] == "public, no-cache"
    again = anonymous.get(FILE, headers={"If-None-Match": response.headers["etag"]})
    assert again.status_code == 304
    [dataset] = anonymous.get(PAGE).json()["datasets"]
    assert dataset["updated_at"].endswith(("Z", "+00:00", "-03:00"))
    assert {key: dataset[key] for key in ("key", "dashboard_key", "title")} == {
        "key": "procurement-ocds",
        "dashboard_key": "procurement",
        "title": "Compras en el formato OCDS",
    }
    publish_tender(client, other)
    assert len(anonymous.get(FILE).json()["releases"]) == 2
    publish(client, "data:ocds", published=False)
    assert anonymous.get(FILE).status_code == 404
    assert anonymous.get(PAGE).json()["datasets"] == []
    assert len(shown(anonymous)) == 2
    for path in ("/api/public/noetinger/datasets/other", "/api/public/saira/datasets/x"):
        assert anonymous.get(path).status_code == 404


def test_the_file_names_the_line_and_the_project_only_if_it_was_chosen(client, anonymous):
    municipality = admin(client)
    line = make_line(make_budget(municipality), "20.03", "Pavimentación")
    ref = {"dashboard_key": "budget", "kind": "line", "ref": str(line.id)}
    tender = called(client, budget_line=ref)
    publish(client, "data:ocds", f"tender:{tender['id']}")

    assert "planning" not in anonymous.get(FILE).json()["releases"][0]

    publish(client, "data:project")
    assert "planning" not in anonymous.get(FILE).json()["releases"][0]
    publish(client, "data:budget_line")
    [release] = anonymous.get(FILE).json()["releases"]
    assert release["planning"] == {
        "budget": {"id": "2026/20.03", "description": "20.03 · Pavimentación (2026)"}
    }
    # It is told by the one who chose it: whoever corrects the purchase later may not see it.
    make_membership(
        make_user("ana@noetinger.test"), municipality, grants={"procurement": "editor"}, enable=[]
    )
    login(client, "ana@noetinger.test")
    send(client, "PATCH", f"tenders/{tender['id']}", {"title": "Otro"})
    assert "planning" in anonymous.get(FILE).json()["releases"][0]


def test_a_text_that_names_somebody_is_refused(client, anonymous):
    municipality = admin(client)
    make_person(municipality, first_name="Juana", last_name="Pérez", dni="30222111")
    named = called(client, title="Honorarios de Juana Pérez")

    response = publish_tender(client, named, status=422)

    assert response.json()["error"]["code"] == "published_personal_data"
    assert shown(anonymous) == []
    tender = called(client)
    publish(client, "data:ocds", f"tender:{tender['id']}")
    path = f"tenders/{tender['id']}"
    # The page does not show the description, but the file does.
    for body in ({"title": "A Pérez, Juana"}, {"description": "DNI 30.222.111"}):
        assert refused(client, "PATCH", path, body)[:2] == (422, "published_personal_data")
    assert shown(anonymous)[0]["title"] == tender["title"]
    publish(client, "data:ocds", published=False)
    send(client, "PATCH", path, {"description": "DNI 30.222.111"})
    assert "222" not in anonymous.get(PAGE).text


def test_a_company_is_named_even_if_its_name_is_somebody_s(client, anonymous):
    municipality = admin(client)
    make_person(municipality, first_name="Juana", last_name="Pérez")
    company = builder(municipality, "Juana Pérez e Hijos SRL")
    tender = called(client)
    offer(client, tender, company)
    award(client, tender, company)

    publish(client, "data:ocds", f"tender:{tender['id']}")

    assert shown(anonymous)[0]["awards"][0]["supplier"] == "Juana Pérez e Hijos SRL"
    assert "Juana Pérez e Hijos SRL" in anonymous.get(FILE).text


def test_what_comes_to_name_somebody_later_is_withdrawn(client, anonymous, caplog):
    municipality = admin(client)
    actor = builder(municipality)
    tender = called(client, title="Honorarios de Juana Pérez")
    award(client, tender, actor)
    publish(client, "data:ocds", f"tender:{tender['id']}")
    assert len(shown(anonymous)) == 1
    make_person(municipality, first_name="Juana", last_name="Pérez")

    # Whoever corrects the supplier's address has nothing to do with it.
    url = f"/api/dashboards/economic/actors/{actor.id}"
    assert client.patch(url, json={"address": "Sarmiento 990"}).status_code == 200

    assert shown(anonymous) == []
    assert anonymous.get(FILE).status_code == 404
    assert caplog.messages == [
        f"What procurement publishes in municipality {municipality.id} was withdrawn: a text "
        "names a person."
    ]


def test_the_nightly_run_keeps_what_is_published(client, anonymous):
    tender = whole(client, admin(client))
    publish(client, "data:ocds", f"tender:{tender['id']}")
    page, file = shown(anonymous), anonymous.get(FILE).json()

    take_snapshots(TODAY + timedelta(days=1))

    assert (shown(anonymous), anonymous.get(FILE).json()) == (page, file)


def test_a_page_that_is_off_has_no_files(client, anonymous):
    tender = whole(client, admin(client))
    publish(client, "data:ocds", f"tender:{tender['id']}")
    settings = {"enabled": False, "slug": "noetinger", "small_count_threshold": 5}

    client.put(f"{API}/settings", json=settings)
    assert anonymous.get(FILE).status_code == 404

    # Its address is part of the file.
    client.put(f"{API}/settings", json=settings | {"enabled": True, "slug": "compras"})
    url = "/api/public/compras/datasets/procurement-ocds"
    assert anonymous.get(url).json()["uri"] == f"http://localhost:5173{url}"
    client.put(f"{API}/dashboards/procurement", json={"published": False})
    assert anonymous.get(url).status_code == 404


def test_another_municipality_s_purchases_are_not_in_the_page(client, anonymous):
    tender = whole(client, admin(client))
    publish(client, "data:ocds", f"tender:{tender['id']}")
    admin(client, "Saira", "bea@saira.test")

    publish_tender(client, tender, status=404)
    assert anonymous.get("/api/public/saira/datasets/procurement-ocds").status_code == 404
    assert anonymous.get("/api/public/saira").json()["contents"] == {}
    # And the one that was published stays as it was.
    assert len(shown(anonymous)) == 1


def test_the_published_indicators_are_not_masked_money(client, anonymous):
    municipality = admin(client)
    direct(client, builder(municipality), value="3")
    pin(client, date(2026, 10, 20))

    body = {"published": True}
    for key in ("awarded_year", "open_share"):
        url = f"{API}/indicators/procurement.{key}"
        assert client.put(url, json=body).status_code == 200

    shown_now = {entry["key"]: entry for entry in anonymous.get(PAGE).json()["indicators"]}
    money = shown_now["procurement.awarded_year"]
    assert (money["value"], money["unit"], money["value_below"]) == (3, "money", None)
    assert (money["higher_is_better"], money["name"]) == (None, "Adjudicado en el año")
    assert json.dumps(shown_now["procurement.open_share"]["value"]) == "0"
    assert client.get(f"{BASE}/summary").json()["awarded"] == "3.00"
