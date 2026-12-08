"""Who is looking for a job: people of the registry, known to editors and above only."""

import csv
import io
import uuid
from datetime import date

from sqlalchemy import select

from gobernar360.dashboards.economic.models import EconomicPerson
from gobernar360.dashboards.jobs.models import Applicant, Application
from gobernar360.platform.models import Person
from tests.contract import check_trace, trail
from tests.economic.factories import make_person
from tests.factories import admin_session, make_municipality
from tests.jobs.factories import (
    BASE,
    make_applicant,
    make_application,
    make_offer,
    member,
    pin,
)

JUANA = {"first_name": "Juana", "last_name": "Pérez", "dni": "30.222.111", "phone": "3537 400100"}


def rows(model) -> list:
    with admin_session() as session:
        return list(session.scalars(select(model)))


def add_economic(municipality, person) -> None:
    with admin_session() as session, session.begin():
        session.add(
            EconomicPerson(
                municipality_id=municipality.id, person_id=person.id, employment_status="unknown"
            )
        )


def error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def test_an_applicant_is_a_person_of_the_registry_with_a_profile(client):
    member(client)

    made = client.post(f"{BASE}/applicants", json={"person": JUANA, "profile": " Panadera "})

    assert made.status_code == 201, made.text
    applicant = made.json()
    assert (applicant["person"]["full_name"], applicant["person"]["dni"]) == (
        "Pérez, Juana",
        "30222111",
    )
    assert applicant["profile"] == "Panadera"
    url = f"{BASE}/applicants/{applicant['id']}"
    changed = client.patch(url, json={"person": {"phone": "123"}, "profile": "Pastelera"}).json()
    assert (changed["person"]["phone"], changed["profile"]) == ("123", "Pastelera")
    assert client.get(url).json() == changed
    assert error(client.post(f"{BASE}/applicants", json={"person": JUANA})) == (
        409,
        "already_registered",
    )


def test_somebody_already_in_the_registry_is_used_and_not_loaded_twice(client):
    municipality = member(client)
    person = make_person(municipality, "Juana", "Pérez", dni="30222111", phone="111")
    known = client.get(f"{BASE}/applicants/lookup", params={"dni": "30.222.111"}).json()
    assert (known["person"]["id"], known["registered_id"]) == (str(person.id), None)

    made = client.post(
        f"{BASE}/applicants", json={"person": JUANA | {"phone": "222"}, "profile": ""}
    ).json()

    assert made["person"]["id"] == str(person.id)
    [only] = rows(Person)
    assert only.phone == "222"
    known = client.get(f"{BASE}/applicants/lookup", params={"dni": "30222111"}).json()
    assert known["registered_id"] == made["id"]
    nobody = client.get(f"{BASE}/applicants/lookup", params={"dni": "11111111"}).json()
    assert nobody == {"person": None, "registered_id": None}


def test_whoever_leaves_the_last_dashboard_leaves_the_registry(client):
    municipality = member(client)
    offer = make_offer(municipality)
    alone = make_applicant(municipality, first_name="Juana", dni="30222111")
    hugo = make_person(municipality, "Hugo")
    add_economic(municipality, hugo)
    shared = make_applicant(municipality, hugo)
    make_application(municipality, offer, alone, "hired")

    assert client.delete(f"{BASE}/applicants/{alone.id}").status_code == 204
    assert client.delete(f"{BASE}/applicants/{shared.id}").status_code == 204

    assert rows(Applicant) == [] and rows(Application) == []
    assert [person.first_name for person in rows(Person)] == ["Hugo"]
    assert [entry.entity_type for entry in trail() if entry.action == "delete"] == [
        "jobs_people",
        "people",
        "jobs_people",
    ]


def test_they_are_searched_by_name_document_or_profile(client):
    municipality = member(client)
    offer = make_offer(municipality)
    juana = make_applicant(municipality, first_name="Juana", last_name="Pérez", dni="30222111")
    make_applicant(
        municipality, profile="Soldador con carné", first_name="Ángel", last_name="Arias"
    )
    # In the registry, and not looking for a job here.
    make_person(municipality, "Juana", "Ajena")
    make_application(municipality, offer, juana, "called")

    def found(**params):
        items = client.get(f"{BASE}/applicants", params=params).json()["items"]
        return [row["person"]["full_name"] for row in items]

    assert found() == ["Arias, Ángel", "Pérez, Juana"]
    assert found(q="juana") == ["Pérez, Juana"]
    assert found(q="30.222") == ["Pérez, Juana"]
    assert found(q="carne soldador") == ["Arias, Ángel"]
    listed = client.get(f"{BASE}/applicants", params={"q": "juana"}).json()["items"][0]
    assert listed["applications"] == {"total": 1, "called": 1, "hired": 0, "discarded": 0}


def test_somebody_applies_is_called_and_hired(client):
    municipality = member(client)
    offer, juana = make_offer(municipality), make_applicant(municipality, first_name="Juana")
    url = f"{BASE}/offers/{offer.id}/applications"

    made = client.post(url, json={"applicant_id": str(juana.id), "applied_on": "2026-06-10"})

    assert made.status_code == 201, made.text
    application = made.json()
    assert (application["state"], application["state_on"]) == ("applied", "2026-06-10")
    assert application["offer"] == {"id": str(offer.id), "title": "Ayudante de panadería"}
    assert error(client.post(url, json={"applicant_id": str(juana.id)})) == (409, "already_applied")
    one = f"{BASE}/applications/{application['id']}"
    called = client.patch(one, json={"state": "called"}).json()
    assert (called["state"], called["state_on"]) == ("called", "2026-06-15")
    pin(client, date(2026, 6, 20))
    assert client.patch(one, json={"state": "called"}).json()["state_on"] == "2026-06-15"
    assert client.patch(one, json={"state": "hired"}).json()["state_on"] == "2026-06-20"
    assert client.patch(one, json={"state": "maybe"}).status_code == 422
    assert client.get(url).json()[0]["state"] == "hired"
    [of_juana] = client.get(f"{BASE}/applicants/{juana.id}/applications").json()
    assert of_juana["offer"]["title"] == "Ayudante de panadería"
    counts = client.get(f"{BASE}/offers/{offer.id}").json()["applications"]
    assert counts == {"total": 1, "called": 0, "hired": 1, "discarded": 0}
    assert client.delete(one).status_code == 204
    assert client.get(url).json() == []


def test_nobody_applies_to_what_is_filled_nor_tomorrow(client):
    municipality = member(client)
    juana = make_applicant(municipality)
    filled = make_offer(municipality, state="filled")
    # What was left on paper is loaded late.
    expired = make_offer(municipality, closes_on=date(2026, 6, 2))
    body = {"applicant_id": str(juana.id)}
    assert error(client.post(f"{BASE}/offers/{filled.id}/applications", json=body)) == (
        409,
        "offer_not_open",
    )
    url = f"{BASE}/offers/{expired.id}/applications"
    assert client.post(url, json=body | {"applied_on": "2026-06-16"}).status_code == 422
    assert client.post(url, json=body).status_code == 201
    assert client.post(f"{BASE}/offers/{uuid.uuid4()}/applications", json=body).status_code == 404


def test_writing_leaves_a_trace(client):
    municipality = member(client)
    offer, juana = make_offer(municipality), make_applicant(municipality)
    body = {"applicant_id": str(juana.id), "applied_on": "2026-06-10"}
    check_trace(client, "POST", f"{BASE}/offers/{offer.id}/applications", body, "create")
    check_trace(client, "PATCH", f"{BASE}/applicants/{juana.id}", {"profile": "Otra"}, "update")
    [application] = rows(Application)
    url = f"{BASE}/applications/{application.id}"
    check_trace(client, "PATCH", url, {"state": "called"}, "update", state_on="2026-06-15")
    before = len(trail())
    client.patch(f"{BASE}/applicants/{juana.id}", json={})
    client.patch(url, json={"state": "called"})
    assert len(trail()) == before


def test_the_file_has_who_applied_in_the_year(client):
    municipality = member(client)
    offer = make_offer(municipality)
    juana = make_applicant(
        municipality, first_name="Juana", last_name="=Pérez", dni="30222111", profile="Hornos"
    )
    make_application(municipality, offer, juana, "called", state_on=date(2026, 6, 9))
    response = client.get(f"{BASE}/export/applications.csv")
    assert list(csv.DictReader(io.StringIO(response.text.removeprefix("﻿")))) == [
        {
            "applied_on": "2026-06-05",
            "offer": "Ayudante de panadería",
            "last_name": "'=Pérez",
            "first_name": "Juana",
            "dni": "30222111",
            "phone": "",
            "email": "",
            "profile": "Hornos",
            "state": "called",
            "state_on": "2026-06-09",
        }
    ]
    empty = client.get(f"{BASE}/export/applications.csv", params={"year": 2025}).text
    assert "Juana" not in empty


def test_a_viewer_gets_counts_and_nobody(client):
    municipality = make_municipality()
    offer = make_offer(municipality)
    juana = make_applicant(
        municipality, first_name="Juana", last_name="Pérez", dni="30222111", profile="Hornos"
    )
    application = make_application(municipality, offer, juana, "hired")
    member(client, "viewer", municipality=municipality)
    for method, path, body in (
        ("GET", "applicants", None),
        ("GET", "applicants/lookup?dni=30222111", None),
        ("GET", f"applicants/{juana.id}", None),
        ("GET", f"applicants/{juana.id}/applications", None),
        ("GET", f"offers/{offer.id}/applications", None),
        ("GET", "export/applications.csv", None),
        ("POST", "applicants", {"person": JUANA}),
        ("POST", f"offers/{offer.id}/applications", {"applicant_id": str(juana.id)}),
        ("PATCH", f"applicants/{juana.id}", {"profile": "x"}),
        ("PATCH", f"applications/{application.id}", {"state": "called"}),
        ("DELETE", f"applicants/{juana.id}", None),
        ("DELETE", f"applications/{application.id}", None),
    ):
        response = client.request(method, f"{BASE}/{path}", json=body)
        assert response.status_code == 403, path
        assert "Juana" not in response.text
    for path in ("offers", f"offers/{offer.id}", "summary", "export/offers.csv", "settings"):
        response = client.get(f"{BASE}/{path}")
        assert response.status_code == 200, path
        for secret in ("Juana", "Pérez", "30222111", "Hornos"):
            assert secret not in response.text, path
    assert client.get(f"{BASE}/offers/{offer.id}").json()["applications"]["hired"] == 1


def test_another_municipality_s_do_not_exist(client):
    other = make_municipality("Saira")
    theirs = make_applicant(other, dni="30222111")
    application = make_application(other, make_offer(other), theirs)
    municipality = member(client)
    offer = make_offer(municipality)
    assert client.get(f"{BASE}/applicants").json()["total"] == 0
    assert client.get(f"{BASE}/applicants/lookup", params={"dni": "30222111"}).json() == {
        "person": None,
        "registered_id": None,
    }
    for method, path, body in (
        ("GET", f"applicants/{theirs.id}", None),
        ("GET", f"applicants/{theirs.id}/applications", None),
        ("PATCH", f"applicants/{theirs.id}", {"profile": "x"}),
        ("DELETE", f"applicants/{theirs.id}", None),
        ("PATCH", f"applications/{application.id}", {"state": "hired"}),
        ("DELETE", f"applications/{application.id}", None),
    ):
        assert client.request(method, f"{BASE}/{path}", json=body).status_code == 404, path
    refused = client.post(
        f"{BASE}/offers/{offer.id}/applications", json={"applicant_id": str(theirs.id)}
    )
    assert error(refused) == (422, "invalid_reference")
