"""Job offers: their employers, their states and what is published of them."""

import csv
import io
import uuid
from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from gobernar360.core.db import Base
from gobernar360.platform import clock
from tests.contract import check_reference, check_trace
from tests.economic.factories import make_actor, make_person
from tests.factories import admin_session, login, make_membership, make_municipality, make_user
from tests.jobs.factories import (
    BASE,
    COMPANY_TAX_ID,
    TODAY,
    employer_of,
    make_applicant,
    make_application,
    make_company,
    make_offer,
    member,
    pin,
)
from tests.platform.open_data import PUBLICATION, turn_on

NOBODY = {"total": 0, "called": 0, "hired": 0, "discarded": 0}


def offers(client, **params) -> list[str]:
    response = client.get(f"{BASE}/offers", params=params)
    assert response.status_code == 200, response.text
    return [offer["title"] for offer in response.json()["items"]]


def test_an_offer_is_made_corrected_filled_and_opened_again(client):
    municipality = member(client)
    company = make_company(municipality)
    new = {"employer": employer_of(company), "title": " Panadero ", "closes_on": "2026-07-01"}

    made = client.post(f"{BASE}/offers", json=new)

    assert made.status_code == 201, made.text
    offer = made.json()
    assert offer == {
        "id": offer["id"],
        "employer": {
            "access": "visible",
            "dashboard_key": "economic",
            "kind": "actor",
            "ref": str(company.id),
            "name": "Panadería La Espiga",
            "tax_id": COMPANY_TAX_ID,
            "is_organisation": True,
            # They cannot open the economic dashboard.
            "path": None,
        },
        "title": "Panadero",
        "description": "",
        "requirements": "",
        "openings": 1,
        "opened_on": "2026-06-15",
        "closes_on": "2026-07-01",
        "state": "open",
        "ended_on": None,
        "applications": NOBODY,
    }
    url = f"{BASE}/offers/{offer['id']}"
    filled = client.patch(url, json={"state": "filled", "openings": 2}).json()
    assert (filled["state"], filled["ended_on"], filled["openings"]) == ("filled", "2026-06-15", 2)
    pin(client, date(2026, 6, 20))
    # What was already so does not change its day.
    assert client.patch(url, json={"state": "filled"}).json()["ended_on"] == "2026-06-15"
    again = client.patch(url, json={"state": "open", "closes_on": None}).json()
    assert (again["state"], again["ended_on"], again["closes_on"]) == ("open", None, None)
    other = make_actor(municipality, "Corralón", cuit="30777777776")
    assert (
        client.patch(url, json={"employer": employer_of(other)}).json()["employer"]["name"]
        == "Corralón"
    )
    assert client.get(url).json()["title"] == "Panadero"
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


def test_writing_leaves_a_trace_and_needs_an_employer_that_exists(client):
    municipality = member(client)
    company = make_company(municipality)
    new = {"employer": employer_of(company), "title": "Panadero", "opened_on": "2026-06-01"}
    check_trace(client, "POST", f"{BASE}/offers", new, "create")
    [offer] = client.get(f"{BASE}/offers").json()["items"]
    url = f"{BASE}/offers/{offer['id']}"
    check_trace(client, "PATCH", url, {"title": "Panadera", "closes_on": "2026-07-01"}, "update")
    check_trace(client, "PATCH", url, {"employer": employer_of(company)}, "update")
    theirs = make_company(make_municipality("Saira"))
    for wrong in (
        employer_of(theirs),
        employer_of(company) | {"ref": str(uuid.uuid4())},
        employer_of(company) | {"ref": "nada"},
        employer_of(company) | {"kind": "person"},
        employer_of(company) | {"dashboard_key": "social"},
    ):
        for method, where in (("POST", f"{BASE}/offers"), ("PATCH", url)):
            refused = client.request(method, where, json=new | {"employer": wrong})
            assert refused.status_code == 422, wrong
            assert refused.json()["error"]["code"] == "invalid_reference"
    assert client.post(f"{BASE}/offers", json={"title": "Sin nadie"}).status_code == 422
    applicant = make_applicant(municipality)
    check_reference(
        client,
        "POST",
        f"{url}/applications",
        {"applicant_id": str(applicant.id)},
        "applicant_id",
    )


@pytest.mark.parametrize(
    "wrong",
    [
        {"title": " "},
        {"openings": 0},
        {"openings": 1000},
        {"opened_on": "2026-06-16"},
        {"closes_on": "2026-05-31"},
        {"state": "expired"},
        {"salary": 100},
    ],
)
def test_what_is_not_an_offer_is_refused(client, wrong):
    municipality = member(client)
    company = make_company(municipality)
    new = {"employer": employer_of(company), "title": "Panadero", "opened_on": "2026-06-01"}
    offer = make_offer(municipality, company)
    assert client.post(f"{BASE}/offers", json=new | wrong).status_code == 422
    assert client.patch(f"{BASE}/offers/{offer.id}", json=wrong).status_code == 422


def test_the_database_refuses_it_too(client):
    municipality = make_municipality()
    company = make_company(municipality)
    for wrong in (
        {"state": "paused"},
        {"openings": 0},
        {"ended_on": date(2026, 6, 2)},
        {"state": "closed", "ended_on": None},
    ):
        with pytest.raises(IntegrityError):
            make_offer(municipality, company, **wrong)


def test_the_list_is_searched_by_state_and_what_is_past_its_day_is_not_open(client):
    municipality = member(client, "viewer")
    company = make_company(municipality)
    make_offer(municipality, company, "Sin fecha", closes_on=None, opened_on=date(2026, 6, 1))
    make_offer(municipality, company, "Hoy", closes_on=TODAY, opened_on=date(2026, 6, 2))
    make_offer(
        municipality, company, "Ayer", closes_on=date(2026, 6, 14), opened_on=date(2026, 6, 3)
    )
    make_offer(municipality, company, "Cubierta", state="filled", opened_on=date(2026, 6, 4))
    make_offer(municipality, company, "Cerrada", state="closed", requirements="Carné de conducir")

    assert offers(client, state="open") == ["Hoy", "Sin fecha"]
    assert offers(client, state="expired") == ["Ayer"]
    assert offers(client, state="filled") == ["Cubierta"]
    assert offers(client, state="closed") == ["Cerrada"]
    assert offers(client)[:3] == ["Cubierta", "Ayer", "Hoy"]
    assert offers(client, q="carne") == ["Cerrada"]
    states = {
        offer["title"]: offer["state"] for offer in client.get(f"{BASE}/offers").json()["items"]
    }
    assert (states["Ayer"], states["Hoy"]) == ("expired", "open")


def test_a_person_who_employs_is_known_to_whoever_sees_their_registry(client):
    municipality = make_municipality()
    weaver = make_actor(municipality, "Tejidos Doña Rosa", cuit="27244444442")
    offer = make_offer(municipality, weaver, "Costurera")
    member(client, "viewer", municipality=municipality)
    shown = client.get(f"{BASE}/offers/{offer.id}")
    assert shown.json()["employer"]["access"] == "restricted"
    assert "Rosa" not in shown.text + client.get(f"{BASE}/export/offers.csv").text
    assert "Rosa" not in client.get(f"{BASE}/summary").text
    member(client, "viewer", "eco@noetinger.test", municipality, grants={"economic": "viewer"})
    shown = client.get(f"{BASE}/offers/{offer.id}").json()["employer"]
    assert (shown["name"], shown["path"]) == (
        "Tejidos Doña Rosa",
        f"/d/economic/actors/{weaver.id}",
    )


def test_employers_are_searched_by_name_or_cuit(client):
    municipality = member(client)
    make_company(municipality)
    make_actor(municipality, "Tejidos Doña Rosa", cuit="27244444442")
    make_company(make_municipality("Saira"), "Panadería de Saira")

    def found(q):
        return [party["name"] for party in client.get(f"{BASE}/employers", params={"q": q}).json()]

    assert found("panaderia") == found("30-71111111-8") == ["Panadería La Espiga"]
    assert found("rosa") == []
    member(client, "viewer", "leo@noetinger.test", municipality)
    assert client.get(f"{BASE}/employers").status_code == 403


def test_the_employer_of_an_offer_cannot_be_deleted(client):
    municipality = make_municipality()
    company, free = make_company(municipality), make_actor(municipality, "Otro")
    make_offer(municipality, company, state="closed")
    member(client, municipality=municipality, grants={"economic": "admin"})
    refused = client.delete(f"/api/dashboards/economic/actors/{company.id}")
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "in_use")
    assert client.delete(f"/api/dashboards/economic/actors/{free.id}").status_code == 204


def test_one_somebody_applied_to_is_closed_and_not_deleted(client):
    municipality = member(client)
    offer = make_offer(municipality)
    make_application(municipality, offer, make_applicant(municipality))
    refused = client.delete(f"{BASE}/offers/{offer.id}")
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "in_use")


def test_viewers_read_and_another_municipality_s_do_not_exist(client):
    theirs = make_offer(make_municipality("Saira"))
    municipality = member(client, "viewer")
    offer = make_offer(municipality)
    assert offers(client) == ["Ayudante de panadería"]
    new = {"employer": {"dashboard_key": "economic", "kind": "actor", "ref": "x"}, "title": "x"}
    assert client.post(f"{BASE}/offers", json=new).status_code == 403
    assert client.patch(f"{BASE}/offers/{offer.id}", json={"title": "x"}).status_code == 403
    assert client.delete(f"{BASE}/offers/{offer.id}").status_code == 403
    assert client.get(f"{BASE}/offers/{theirs.id}").status_code == 404
    member(client, "editor", "edi@noetinger.test", municipality)
    assert client.patch(f"{BASE}/offers/{theirs.id}", json={"title": "x"}).status_code == 404
    assert client.delete(f"{BASE}/offers/{theirs.id}").status_code == 404
    assert client.get(f"{BASE}/offers/{theirs.id}/applications").status_code == 404


def test_the_file_of_a_year(client):
    municipality = member(client, "viewer")
    offer = make_offer(municipality)
    make_offer(municipality, title="Del otro", opened_on=date(2025, 3, 1), closes_on=None)
    make_application(municipality, offer, make_applicant(municipality), "hired")
    response = client.get(f"{BASE}/export/offers.csv")
    assert list(csv.DictReader(io.StringIO(response.text.removeprefix("﻿")))) == [
        {
            "opened_on": "2026-06-01",
            "closes_on": "2026-06-30",
            "state": "open",
            "title": "Ayudante de panadería",
            "employer": "Panadería La Espiga",
            "openings": "1",
            "applications": "1",
            "called": "0",
            "hired": "1",
        }
    ]
    assert "Del otro" in client.get(f"{BASE}/export/offers.csv", params={"year": 2025}).text


# The public page


@pytest.fixture
def page(client, monkeypatch):
    """Noetinger's public page, with jobs published and an administrator signed in."""
    monkeypatch.setattr(clock, "get_today", lambda: TODAY)
    pin(client)
    municipality = make_municipality()
    make_membership(
        make_user("ana@noetinger.test"), municipality, admin=True, enable=["jobs", "economic"]
    )
    login(client, "ana@noetinger.test")
    turn_on(client)
    client.put(f"{PUBLICATION}/dashboards/jobs", json={"published": True})
    return municipality


def choose(client, offer, published=True):
    key = f"offer:{offer.id}"
    return client.put(f"{PUBLICATION}/dashboards/jobs/items/{key}", json={"published": published})


def shown(client) -> dict | None:
    return client.get("/api/public/noetinger").json()["contents"].get("jobs")


def test_residents_see_the_open_offers_that_were_chosen_and_nobody_who_applied(client, page):
    weaver = make_actor(page, "Tejidos Doña Rosa", cuit="27244444442")
    company = make_company(page)
    chosen = make_offer(page, company, requirements="Madrugar", openings=2)
    of_a_person = make_offer(page, weaver, "Costurera", closes_on=None)
    make_offer(page, company, "No elegida")
    expired = make_offer(page, company, "Vencida", closes_on=date(2026, 6, 14))
    for number in range(9):
        person = make_person(page, "Juana", f"Pérez{number}", dni=f"3022211{number}")
        make_application(page, chosen, make_applicant(page, person, "Hornos"), "hired")
    client.put(f"{BASE}/settings", json={"how_to_apply": "En la Municipalidad, de 8 a 12."})
    assert shown(client) is None

    for offer in (chosen, of_a_person, expired):
        assert choose(client, offer).status_code in (200, 204, 404), offer.title

    assert shown(client) == {
        "how_to_apply": "En la Municipalidad, de 8 a 12.",
        "offers": [
            {
                "title": "Ayudante de panadería",
                "employer": "Panadería La Espiga",
                "description": "",
                "requirements": "Madrugar",
                "openings": 2,
                "closes_on": "2026-06-30",
            },
            {
                "title": "Costurera",
                "employer": None,
                "description": "",
                "requirements": "",
                "openings": 1,
                "closes_on": None,
            },
        ],
    }
    with admin_session() as session:
        copies = "".join(
            str(session.execute(text(f"SELECT string_agg(t::text, '') FROM {name} t")).scalar())
            for name in Base.metadata.tables
            if name.startswith("public_")
        )
    assert "Costurera" in copies
    for secret in ("Juana", "Pérez", "3022211", "Rosa", "Hornos", "No elegida", "Vencida"):
        assert secret not in copies, secret


def test_what_changes_is_shown_at_once_and_what_is_filled_goes(client, page):
    offer = make_offer(page)
    choose(client, offer)
    url = f"{BASE}/offers/{offer.id}"
    client.patch(url, json={"title": "Maestro panadero"})
    assert [one["title"] for one in shown(client)["offers"]] == ["Maestro panadero"]
    client.patch(url, json={"state": "filled"})
    assert shown(client) is None
    client.patch(url, json={"state": "open"})
    assert len(shown(client)["offers"]) == 1
    choose(client, offer, published=False)
    assert shown(client) is None


def test_a_published_offer_cannot_name_somebody_of_the_registry(client, page):
    make_person(page, "Juana", "Pérez")
    offer = make_offer(page)
    choose(client, offer)
    refused = client.patch(
        f"{BASE}/offers/{offer.id}", json={"description": "Preguntar por Juana Pérez"}
    )
    assert refused.status_code == 422
    assert "Juana" not in str(shown(client))


def test_the_choices_are_the_open_offers(client, page):
    make_offer(page)
    make_offer(page, title="Cerrada", state="closed")
    [jobs] = [
        entry for entry in client.get(PUBLICATION).json()["dashboards"] if entry["key"] == "jobs"
    ]
    [group] = jobs["item_groups"]
    assert [item["label"] for item in group["items"]] == ["Ayudante de panadería"]


def test_only_administrators_write_how_to_apply(client):
    municipality = member(client)
    assert client.get(f"{BASE}/settings").json() == {"how_to_apply": ""}
    assert client.put(f"{BASE}/settings", json={"how_to_apply": "x"}).status_code == 403
    member(client, "admin", "jefa@noetinger.test", municipality)
    check_trace(client, "PUT", f"{BASE}/settings", {"how_to_apply": "En persona"}, "create")
    check_trace(client, "PUT", f"{BASE}/settings", {"how_to_apply": "Por teléfono"}, "update")
    assert client.get(f"{BASE}/settings").json() == {"how_to_apply": "Por teléfono"}
