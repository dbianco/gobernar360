"""Residents complain from the public page and follow it with a code, without an account."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from gobernar360.core.config import get_settings
from gobernar360.dashboards.complaints import intake
from gobernar360.dashboards.complaints.models import (
    Complaint,
    ComplaintEvent,
    ComplaintPhoto,
    Intake,
)
from gobernar360.platform import photos
from gobernar360.platform.models import (
    CIDI_ONLY,
    AuditLog,
    MunicipalitySettings,
    Person,
    PublicSite,
)
from gobernar360.platform.visitor_limit import VisitorSubmission
from tests.complaints.factories import (
    BASE,
    EMAIL,
    Setup,
    at,
    complaints_member,
    make_type,
    make_zone,
    pin_clock,
)
from tests.factories import admin_session, emails_to, login, make_municipality
from tests.platform.geo import factories as geo
from tests.platform.notices import use_channel
from tests.platform.test_photos import opened, photo

PUBLIC = "/api/public/noetinger/complaints"
NOW = at(2)
CONTACT = {
    "contact_name": "Lucía Fernández",
    "contact_email": "Lucia@Example.test ",
    "contact_phone": "3472 15-123456",
}


def _add(entity):
    with admin_session() as session, session.begin():
        session.add(entity)


def _publish(municipality, slug):
    _add(
        PublicSite(
            municipality_id=municipality.id,
            slug=slug,
            name=municipality.name,
            kind="municipality",
            small_count_threshold=5,
        )
    )


def _open(municipality, slug="noetinger", is_open=True, notice=""):
    """Its public page, with the form open."""
    _publish(municipality, slug)
    _add(Intake(municipality_id=municipality.id, is_open=is_open, notice=notice))


@pytest.fixture
def town(client) -> Setup:
    """Noetinger takes complaints from its page; an employee exists and is not signed in."""
    setup = Setup(complaints_member("editor"))
    _open(setup.municipality)
    pin_clock(client, NOW)
    return setup


@pytest.fixture
def staff(client):
    """The same application, with the employee signed in."""
    with TestClient(client.app, headers={"X-Requested-With": "gobernar360"}) as other:
        login(other, EMAIL)
        yield other


def body(setup, **fields) -> dict:
    return {"type_id": str(setup.type.id), "address": "San Martín 450"} | fields


def send(client, setup, **fields):
    return client.post(PUBLIC, json=body(setup, **fields))


def follow(client, code, base=PUBLIC):
    return client.get(f"{base}/tracking", headers={"X-Tracking-Code": code})


def add_photo(client, code, content=None, base=PUBLIC):
    return client.post(
        f"{base}/tracking/photos",
        content=photo() if content is None else content,
        headers={"X-Tracking-Code": code, "Content-Type": "image/jpeg"},
    )


def error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def the_complaint() -> Complaint:
    with admin_session() as session:
        return session.scalars(select(Complaint)).unique().one()


# The form


def test_the_form_says_what_can_be_reported_and_where(client, town):
    make_type(town.municipality, town.area, name="Árbol caído")
    make_type(town.municipality, town.area, name="Interno", is_public=False)
    make_type(town.municipality, town.area, name="Ya no se usa", is_active=False)
    geo.make_zone(town.municipality, "Centro", geo.square(0, 0))
    geo.make_zone(town.municipality, "Norte", geo.square(0, 1, 2))

    form = client.get(PUBLIC)

    assert form.status_code == 200
    assert form.headers["cache-control"] == "no-store"
    shown = form.json()
    assert [item["name"] for item in shown["types"]] == ["Árbol caído", "Luminaria apagada"]
    assert (shown["is_open"], shown["slug"], shown["name"]) == (True, "noetinger", "Noetinger")
    assert shown["bounds"] == pytest.approx([*geo.at(0, 0), *geo.at(2, 3)])
    assert shown["background"]["key"] == "standard"
    assert (shown["max_photos"], shown["contact_days"]) == (3, 365)


def test_a_municipality_without_zones_has_no_bounds(client, town):
    assert client.get(PUBLIC).json()["bounds"] is None


def test_the_municipality_says_something_over_its_form(client):
    setup = Setup(complaints_member())
    _open(setup.municipality, notice="Los cortes de luz, a la cooperativa.")
    assert client.get(PUBLIC).json()["notice"] == "Los cortes de luz, a la cooperativa."


@pytest.mark.parametrize("closed", ["no row", "closed", "no types"])
def test_a_closed_form_says_so_and_takes_nothing(client, closed):
    municipality = complaints_member()
    setup = Setup(municipality)
    _publish(municipality, "noetinger")
    if closed != "no row":
        _add(
            Intake(municipality_id=municipality.id, is_open=closed == "no types", notice="Abierto")
        )
    if closed == "no types":
        with admin_session() as session, session.begin():
            session.merge(setup.type).is_public = False

    shown = client.get(PUBLIC).json()

    assert (shown["is_open"], shown["types"], shown["notice"]) == (False, [], "")
    assert send(client, setup).status_code in (404, 422)
    with admin_session() as session:
        assert session.scalars(select(Complaint)).first() is None


def test_without_a_page_or_the_dashboard_there_is_no_form(client):
    setup = Setup(complaints_member())
    _add(Intake(municipality_id=setup.municipality.id, is_open=True))
    assert error(client.get(PUBLIC)) == (404, "not_found")  # The page is off.
    assert error(send(client, setup)) == (404, "not_found")
    _open(make_municipality("Saira"), "saira")
    assert error(client.get("/api/public/saira/complaints")) == (404, "not_found")


def test_the_key_of_a_map_is_not_given_to_the_whole_world(client, town):
    _add(
        MunicipalitySettings(
            municipality_id=town.municipality.id, map_background="cycle", map_api_key="SECRETA"
        )
    )
    form = client.get(PUBLIC)
    assert form.json()["background"]["key"] == "standard"
    assert "SECRETA" not in form.text


def test_a_background_without_a_key_is_the_one_the_municipality_chose(client, town):
    _add(MunicipalitySettings(municipality_id=town.municipality.id, map_background="germany"))
    assert client.get(PUBLIC).json()["background"]["key"] == "germany"


# Sending one


def test_a_complaint_enters_as_received_in_the_queue_of_its_type(client, town, staff):
    geo.make_zone(town.municipality, "Barrio Norte", geo.square(0, 0))

    sent = send(client, town, description=" No enciende. ", location=geo.point(0.5, 0.5), **CONTACT)

    assert sent.status_code == 201
    assert sent.json()["number"] == 1
    complaint = the_complaint()
    assert geo.zone_names(complaint) == ["Barrio Norte"]  # By the trigger.
    [item] = staff.get(f"{BASE}/queues/{town.area.id}").json()
    assert (item["state"], item["origin"], item["person"]) == ("received", "web", None)
    assert item["clock"]["target_days"] == 5
    detail = staff.get(f"{BASE}/complaints/{complaint.id}").json()
    assert detail["description"] == "No enciende."
    assert detail["contact"] == {
        "name": "Lucía Fernández",
        "name_verified": False,
        "email": "lucia@example.test",
        "phone": "3472 15-123456",
    }
    [event] = detail["timeline"]
    assert (event["kind"], event["to_state"], event["user"]) == ("created", "received", None)
    # None of the zones of the dashboard is called like that of the map.
    assert detail["zone"] is None
    with admin_session() as session:
        assert session.scalars(select(Person)).first() is None


def test_the_zone_of_the_list_called_like_that_of_the_map_is_set(client, town):
    north = make_zone(town.municipality, "Barrio norte")
    geo.make_zone(town.municipality, "BARRIO NORTE", geo.square(0, 0))
    send(client, town, location=geo.point(0.5, 0.5))
    assert the_complaint().zone_id == north.id


def test_nobody_has_to_say_who_they_are(client, town, staff):
    send(client, town)
    detail = staff.get(f"{BASE}/complaints/{the_complaint().id}").json()
    assert (detail["contact"], detail["person"], detail["photos"]) == (None, None, [])


def test_the_audit_trail_says_nobody_did_it_and_keeps_no_contact(client, town):
    code = send(client, town, **CONTACT).json()["code"]
    with admin_session() as session:
        [entry] = session.scalars(
            select(AuditLog).where(AuditLog.entity_type == "complaints_complaints")
        )
        assert entry.user_id is None and entry.changes["origin"] == "web"
        written = str(entry.changes)
    assert not [value for value in ("Lucía", "example.test", "123456", code) if value in written]


@pytest.mark.parametrize(
    "wrong",
    [
        {"type_id": "00000000-0000-0000-0000-000000000000"},
        {"type_id": "bache"},
        {"address": "  "},
        {"address": "x" * 201},
        {"description": "x" * 2001},
        {"contact_email": "no es un correo"},
        {"contact_email": "una@example.test,otra@example.test"},
        {"contact_email": "una,otra@example.test"},
        {"contact_email": "una@example.test\nBcc: otra@example.test"},
        {"contact_email": "Una <una@example.test"},
        {"contact_phone": "llamar a Lucía"},
        {"location": {"type": "Point", "coordinates": [200, 0]}},
        {"location": geo.line((0, 0), (1, 1))},
        {"state": "closed"},
        {"zone_id": "00000000-0000-0000-0000-000000000000"},
    ],
    ids=lambda wrong: next(iter(wrong)),
)
def test_what_is_not_a_complaint_is_refused(client, town, wrong):
    assert send(client, town, **wrong).status_code == 422


def test_a_type_that_is_not_offered_is_refused(client, town):
    hidden = make_type(town.municipality, town.area, name="Interno", is_public=False)
    retired = make_type(town.municipality, town.area, name="Viejo", is_active=False)
    other = Setup(make_municipality("Saira"))
    for kind in (hidden, retired, other.type):
        assert error(send(client, town, type_id=str(kind.id))) == (422, "validation_error")


def test_what_fills_in_every_field_is_not_a_person(client, town):
    assert error(send(client, town, website="https://spam.test")) == (422, "submission_refused")


def test_a_form_of_another_site_cannot_send_one(client, town):
    with TestClient(client.app) as plain:
        assert error(plain.post(PUBLIC, json=body(town))) == (403, "csrf_header_missing")


def test_what_is_not_seen_is_left_out(client, town):
    sent = send(
        client,
        town,
        address="San\x00 Martín\x1b 450",
        description="Uno\r\nDos",
        contact_name="\x00",
    )
    assert sent.status_code == 201
    complaint = the_complaint()
    assert (complaint.address, complaint.description, complaint.contact_name) == (
        "San Martín 450",
        "Uno\nDos",
        "",
    )
    assert send(client, town, address="\x00").status_code == 422


# Too many


def test_an_address_sends_so_many_an_hour(client, town, monkeypatch):
    monkeypatch.setattr(get_settings(), "complaints_per_address", 2)
    assert [send(client, town).status_code for _ in range(2)] == [201, 201]
    pin_clock(client, NOW + timedelta(minutes=20))

    refused = send(client, town)

    assert error(refused) == (429, "too_many_complaints")
    assert refused.headers["retry-after"] == str(40 * 60 + 1)
    pin_clock(client, NOW + timedelta(hours=1))
    assert send(client, town).status_code == 201


def test_a_municipality_takes_so_many_a_day_from_everywhere(client, town, monkeypatch):
    monkeypatch.setattr(get_settings(), "complaints_per_municipality", 2)
    for number in range(2):
        _add(
            VisitorSubmission(
                municipality_id=town.municipality.id,
                kind="complaints",
                address_hash=f"other {number}",
                at=NOW,
            )
        )
    later = NOW + timedelta(hours=23)
    pin_clock(client, later)
    refused = send(client, town)
    assert error(refused) == (429, "too_many_complaints")
    assert refused.headers["retry-after"] == str(60 * 60 + 1)
    pin_clock(client, NOW + timedelta(days=1))
    assert send(client, town).status_code == 201
    with admin_session() as session:  # Those of a day ago are not kept.
        assert [row.at for row in session.scalars(select(VisitorSubmission))] == [
            NOW + timedelta(days=1)
        ]


def test_where_it_came_from_is_not_kept(client, town):
    send(client, town)
    with admin_session() as session:
        [row] = session.scalars(select(VisitorSubmission))
    assert len(row.address_hash) == 64 and "testclient" not in row.address_hash


def test_one_that_is_refused_does_not_count(client, town, monkeypatch):
    monkeypatch.setattr(get_settings(), "complaints_per_address", 1)
    send(client, town, type_id="00000000-0000-0000-0000-000000000000")
    assert send(client, town).status_code == 201


# Following it


def test_the_code_shows_the_states_and_only_what_was_written_for_the_resident(client, town, staff):
    code = send(client, town, **CONTACT, description="Frente a la escuela").json()["code"]
    add_photo(client, code)
    path = f"{BASE}/complaints/{the_complaint().id}"
    moves = [
        {"to_state": "assigned", "note": "INTERNA-1"},
        {"to_state": "waiting", "note": "INTERNA-2", "message_to_resident": "¿De qué lado?"},
        {"to_state": "in_progress"},
        {"to_state": "resolved", "note": "INTERNA-3", "message_to_resident": "Ya enciende."},
    ]
    for days, move in enumerate(moves, start=1):
        pin_clock(staff, NOW + timedelta(days=days))
        assert staff.post(f"{path}/transitions", json=move).status_code == 201
    staff.post(f"{path}/comments", json={"note": "INTERNA-4"})

    followed = follow(client, code)

    assert followed.status_code == 200
    shown = followed.json()
    assert set(shown) == {"number", "type", "received_at", "state", "photos", "steps"}
    assert (shown["number"], shown["type"], shown["state"], shown["photos"]) == (
        1,
        "Luminaria apagada",
        "resolved",
        1,
    )
    assert [(step["state"], step["message"]) for step in shown["steps"]] == [
        ("received", ""),
        ("assigned", ""),
        ("waiting", "¿De qué lado?"),
        ("in_progress", ""),
        ("resolved", "Ya enciende."),
    ]
    assert all(set(step) == {"state", "at", "message"} for step in shown["steps"])
    private = ("INTERNA", "Lucía", "example.test", "123456", "escuela", "Ana", "Alumbrado", "450")
    assert not [text for text in private if text in followed.text]


def test_a_code_is_taken_however_it_is_written(client, town):
    code = send(client, town).json()["code"]
    assert len(code) == 10 and set(code) <= set(intake.ALPHABET)
    for written in (code, code.lower(), f" {code[:5]}-{code[5:]} ", f"{code[:5]} {code[5:]}"):
        assert follow(client, written).status_code == 200


def test_only_the_hash_of_the_code_is_kept(client, town):
    code = send(client, town).json()["code"]
    assert the_complaint().tracking_hash not in ("", code)


def test_nothing_is_found_without_its_code(client, town):
    send(client, town)
    Setup(town.municipality).complaint("assigned", number=50)  # Of the counter: it has no code.
    complaint = the_complaint_number(1)
    for wrong in ("AAAAAAAAAA", "1", "50", str(complaint.id), complaint.tracking_hash[:40], "-"):
        assert error(follow(client, wrong)) == (404, "not_found")
    assert follow(client, "").status_code == 422
    assert client.get(f"{PUBLIC}/tracking").status_code == 422
    for path in (f"{PUBLIC}/{complaint.id}", f"{PUBLIC}/1"):
        assert client.get(path).status_code == 404


def the_complaint_number(number: int) -> Complaint:
    with admin_session() as session:
        return session.scalars(select(Complaint).where(Complaint.number == number)).unique().one()


def test_it_can_be_followed_after_the_form_is_closed(client, town):
    code = send(client, town).json()["code"]
    with admin_session() as session, session.begin():
        session.scalars(select(Intake)).one().is_open = False
    assert follow(client, code).status_code == 200
    assert error(send(client, town)) == (404, "not_found")


def test_a_code_is_of_one_municipality(client, town):
    """Isolation: the same code and the same ids, asked through another's page."""
    other = Setup(complaints_member(email="otra@saira.test", municipality_name="Saira"))
    _open(other.municipality, "saira")
    code = send(client, town).json()["code"]
    add_photo(client, code)
    saira = "/api/public/saira/complaints"

    assert error(follow(client, code, saira)) == (404, "not_found")
    assert error(add_photo(client, code, base=saira)) == (404, "not_found")
    assert [item["name"] for item in client.get(saira).json()["types"]] == ["Luminaria apagada"]
    with TestClient(client.app, headers={"X-Requested-With": "gobernar360"}) as member:
        login(member, "otra@saira.test")
        complaint = the_complaint()
        with admin_session() as session:
            photo_id = session.scalar(select(ComplaintPhoto.id))
        path = f"{BASE}/complaints/{complaint.id}/photos/{photo_id}"
        assert member.get(path).status_code == 404
        assert member.delete(path).status_code == 404
        assert member.get(f"{BASE}/intake").json()["path"] == "/p/saira/reclamos"
        mine = other.complaint()
        assert member.get(f"{BASE}/complaints/{mine.id}/photos/{photo_id}").status_code == 404
    # What was sent to one does not count for the other.
    with admin_session() as session:
        [sent] = session.scalars(select(VisitorSubmission))
    assert sent.municipality_id == town.municipality.id


# Photos


def test_photos_are_for_the_employees(client, town, staff):
    code = send(client, town).json()["code"]

    assert add_photo(client, code, photo((4000, 2000))).json() == {"photos": 1}
    assert add_photo(client, code, photo(kind="PNG")).json() == {"photos": 2}

    path = f"{BASE}/complaints/{the_complaint().id}"
    first, second = staff.get(path).json()["photos"]
    shown = staff.get(f"{path}/photos/{first}")
    assert (shown.status_code, shown.headers["content-type"]) == (200, "image/jpeg")
    assert shown.headers["x-content-type-options"] == "nosniff"
    assert opened(shown.content).size == (1600, 800)
    assert opened(staff.get(f"{path}/photos/{second}").content).size == (400, 200)
    assert client.get(f"{path}/photos/{first}").status_code == 401


def test_no_more_than_three_and_only_right_after(client, town, staff):
    code = send(client, town).json()["code"]
    assert [add_photo(client, code).status_code for _ in range(3)] == [201] * 3
    assert error(add_photo(client, code)) == (409, "photos_closed")

    path = f"{BASE}/complaints/{the_complaint().id}"
    middle = staff.get(path).json()["photos"][1]
    assert staff.delete(f"{path}/photos/{middle}").status_code == 204
    assert middle not in staff.get(path).json()["photos"]
    assert add_photo(client, code).json() == {"photos": 3}

    staff.delete(f"{path}/photos/{staff.get(path).json()['photos'][0]}")
    pin_clock(client, NOW + timedelta(hours=1))
    assert error(add_photo(client, code)) == (409, "photos_closed")


def test_a_photo_that_cannot_be_read_does_not_lose_the_complaint(client, town):
    code = send(client, town).json()["code"]
    assert error(add_photo(client, code, b"%PDF-1.7")) == (422, "photo_invalid")
    assert follow(client, code).json()["photos"] == 0


def test_a_photo_too_large_is_not_read_to_the_end(client, town, monkeypatch):
    monkeypatch.setattr(photos, "MAX_BYTES", 1000)
    code = send(client, town).json()["code"]
    assert error(add_photo(client, code, b"x" * 1001)) == (413, "photo_too_large")
    assert error(add_photo(client, "AAAAAAAAAA", b"x" * 1000)) == (404, "not_found")


def test_whoever_only_reads_does_not_delete_photos(client, town):
    code = send(client, town).json()["code"]
    add_photo(client, code)
    complaints_member("viewer", "vera@noetinger.test", town.municipality)
    with TestClient(client.app, headers={"X-Requested-With": "gobernar360"}) as viewer:
        login(viewer, "vera@noetinger.test")
        path = f"{BASE}/complaints/{the_complaint().id}"
        [photo_id] = viewer.get(path).json()["photos"]
        assert viewer.get(f"{path}/photos/{photo_id}").status_code == 200
        assert viewer.delete(f"{path}/photos/{photo_id}").status_code == 403


# What the employees do with it


def _resolve(staff, **fields):
    path = f"{BASE}/complaints/{the_complaint().id}/transitions"
    staff.post(path, json={"to_state": "assigned"})
    return staff.post(path, json={"to_state": "resolved"} | fields)


def test_whoever_left_an_email_is_written_to_when_it_ends(client, town, staff):
    send(client, town, **CONTACT)

    assert _resolve(staff, note="INTERNA", message_to_resident="Ya enciende.").status_code == 201

    [email] = emails_to("lucia@example.test")
    assert email.subject == "Tu reclamo 1 fue resuelto"
    assert "Hola, Lucía Fernández:" in email.body and "Ya enciende." in email.body
    assert "INTERNA" not in email.body


def test_an_email_without_a_name_is_still_polite(client, town, staff):
    send(client, town, contact_email="lucia@example.test")
    _resolve(staff)
    [email] = emails_to("lucia@example.test")
    assert "Hola, vecino o vecina:" in email.body


def test_a_municipality_that_only_uses_cidi_sends_no_email(client, town, staff):
    use_channel(town.municipality, CIDI_ONLY)
    send(client, town, **CONTACT)
    assert _resolve(staff, message_to_resident="Ya enciende.").status_code == 201
    assert emails_to("lucia@example.test") == []


def test_a_complaint_of_the_counter_keeps_no_message(client, town, staff):
    complaint = town.complaint("assigned")
    path = f"{BASE}/complaints/{complaint.id}/transitions"
    refused = staff.post(path, json={"to_state": "waiting", "message_to_resident": "¿Dónde?"})
    assert refused.status_code == 422
    assert staff.post(path, json={"to_state": "waiting"}).status_code == 201
    with admin_session() as session:
        assert not [event for event in session.scalars(select(ComplaintEvent)) if event.message]


def test_an_employee_says_the_zone_and_the_figures_do_without_it(client, town, staff):
    send(client, town)
    send(client, town)
    path = f"{BASE}/complaints/{the_complaint_number(1).id}"

    summary = staff.get(f"{BASE}/summary").json()
    assert summary["top_zones"] == []
    assert summary["repeated"][0]["zone"] == ""
    assert staff.patch(path, json={"zone_id": str(town.zone.id)}).json()["zone"]["name"] == "Centro"
    assert staff.get(f"{BASE}/summary").json()["top_zones"] == [{"name": "Centro", "count": 1}]


def test_the_list_and_the_file_tell_where_each_came_from(client, town, staff):
    town.complaint(number=7)
    send(client, town, **CONTACT)

    def numbers(**query):
        found = staff.get(f"{BASE}/complaints", params=query).json()["items"]
        return [item["number"] for item in found]

    assert numbers(origin="web") == [8]
    assert numbers(origin="staff") == [7]
    assert numbers(q="fernandez") == [8]
    exported = staff.get(f"{BASE}/export/complaints.csv").text
    assert [line.split(",")[7] for line in exported.splitlines()] == ["origin", "staff", "web"]
    assert "Fern" not in exported and "example.test" not in exported


def test_complaints_are_on_the_map_with_the_filters_of_their_list(client, town, staff):
    geo.make_zone(town.municipality, "Norte", geo.square(0, 0))
    town.complaint("closed")
    send(client, town, location=geo.point(0.5, 0.5))
    base = f"{BASE}/geo/complaints"
    area = {"bbox": "-62.1,-32.1,-61.9,-31.9", "zoom": 17}

    [feature] = staff.get(f"{base}/features", params=area).json()["features"]
    assert feature["title"] == "2 · San Martín 450"
    assert staff.get(f"{base}/features", params=area | {"state": "closed"}).json()["total"] == 0
    [zone] = staff.get(f"{base}/zones").json()["zones"]
    assert zone["values"] == {"open": 1, "complaints": 1}
    assert zone["groups"] == [{"name": "Luminaria apagada", "count": 1}]
    [unlocated] = staff.get(f"{base}/unzoned", params={"reason": "unlocated"}).json()["items"]
    assert unlocated["title"] == "1 · San Martín 100"


# The municipality's decision


def test_the_form_is_opened_by_who_administers_the_dashboard(client):
    municipality = complaints_member("admin")
    login(client, EMAIL)
    closed = {"is_open": False, "notice": "", "contact_days": 365, "path": None}
    assert client.get(f"{BASE}/intake").json() == closed

    opened_now = client.put(f"{BASE}/intake", json={"is_open": True, "notice": " De 7 a 13. "})
    assert opened_now.json() == {
        "is_open": True,
        "notice": "De 7 a 13.",
        "contact_days": 365,
        "path": None,
    }
    _publish(municipality, "noetinger")
    again = client.put(f"{BASE}/intake", json={"is_open": False, "contact_days": 90})
    assert again.json() == {
        "is_open": False,
        "notice": "",
        "contact_days": 90,
        "path": "/p/noetinger/reclamos",
    }
    with admin_session() as session:
        assert len(session.scalars(select(Intake)).all()) == 1
        actions = session.scalars(
            select(AuditLog.action)
            .where(AuditLog.entity_type == "complaints_intake")
            .order_by(AuditLog.created_at)
        ).all()
    assert actions == ["create", "update"]


def test_an_editor_cannot_open_the_form(client):
    complaints_member("editor")
    login(client, EMAIL)
    assert client.get(f"{BASE}/intake").status_code == 200
    assert client.put(f"{BASE}/intake", json={"is_open": True}).status_code == 403


def test_a_type_says_whether_residents_can_choose_it(client):
    setup = Setup(complaints_member("admin"))
    login(client, EMAIL)
    changed = client.patch(f"{BASE}/types/{setup.type.id}", json={"is_public": False})
    assert changed.json()["is_public"] is False
    made = client.post(
        f"{BASE}/types",
        json={"name": "Poda", "area_id": str(setup.area.id), "target_days": 3},
    )
    assert made.json()["is_public"] is True
