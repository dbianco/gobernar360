"""A resident whose identity CiDi verified complains with the name it gives."""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from typer.testing import CliRunner

from gobernar360.cli import app as cli
from gobernar360.core.config import get_settings
from gobernar360.dashboards.complaints.models import Complaint, ComplaintEvent, Intake
from gobernar360.platform.models import AuditLog, MunicipalityDashboard, Person
from tests.complaints.factories import BASE, EMAIL, Setup, at, complaints_member, pin_clock
from tests.factories import admin_session, login
from tests.platform.cidi_sign_in import ANA, allow, cidi_on, come_back, go, public_page

__all__ = ["cidi_on"]

ANONYMOUS = "/api/public/noetinger/complaints"
VERIFIED = "/api/resident/noetinger/complaints"


@pytest.fixture
def town(client, cidi_on) -> Setup:
    setup = Setup(complaints_member("editor"))
    allow(setup.municipality, residents=True)
    public_page(setup.municipality)
    with admin_session() as session, session.begin():
        session.add(Intake(municipality_id=setup.municipality.id, is_open=True, notice=""))
    pin_clock(client, at(2))
    return setup


def enter(client, level=2, name="Ana Peralta"):
    address = go(client, "/api/cidi/residents/noetinger/start?back_to=complaints")
    return come_back(client, address, ANA, level, name)


def send(client, setup, url=VERIFIED, **fields):
    body = {"type_id": str(setup.type.id), "address": "Mitre 100"} | fields
    return client.post(url, json=body)


def contact(client, number) -> dict:
    """As whoever attends it sees it."""
    login(client, EMAIL)
    [row] = [
        row for row in client.get(f"{BASE}/complaints").json()["items"] if row["number"] == number
    ]
    return client.get(f"{BASE}/complaints/{row['id']}").json()["contact"]


def error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def test_it_takes_the_name_cidi_gives_and_says_it_is_verified(client, town):
    assert enter(client) == "/p/noetinger/reclamos"
    sent = send(client, town, contact_email="ana@example.test", contact_phone="123")
    assert sent.status_code == 201, sent.text
    assert contact(client, sent.json()["number"]) == {
        "name": "Ana Peralta",
        "name_verified": True,
        "email": "ana@example.test",
        "phone": "123",
    }
    # It is followed with its code, as any other, and that says nothing of who sent it.
    followed = client.get(f"{ANONYMOUS}/tracking", headers={"X-Tracking-Code": sent.json()["code"]})
    assert followed.status_code == 200 and "Ana" not in followed.text
    with admin_session() as session:
        assert session.scalars(select(Person)).all() == []
        trail = session.scalars(select(AuditLog.changes)).all()
    assert "Peralta" not in str(trail)


def test_the_name_is_never_one_that_comes_in_the_request(client, town):
    enter(client)
    assert send(client, town, contact_name="Otra Persona").status_code == 422
    assert send(client, town, name_verified=True).status_code == 422
    # Nor can anybody say that theirs is verified.
    assert send(client, town, ANONYMOUS, name_verified=True).status_code == 422


def test_signed_in_or_not_anybody_can_still_complain_without_saying_who_they_are(client, town):
    enter(client)
    sent = send(client, town, ANONYMOUS)
    assert sent.status_code == 201
    named = send(client, town, ANONYMOUS, contact_name="Lucía")
    assert contact(client, sent.json()["number"]) is None
    assert contact(client, named.json()["number"])["name_verified"] is False


def test_it_needs_somebody_whose_identity_is_verified_and_has_a_name(client, town):
    assert error(send(client, town)) == (401, "not_authenticated")
    enter(client, level=1)
    assert error(send(client, town)) == (403, "resident_level_needed")
    enter(client, name="")
    assert error(send(client, town)) == (409, "resident_without_name")


def test_the_form_must_be_open_and_the_dashboard_there(client, town):
    enter(client)
    with admin_session() as session, session.begin():
        session.scalars(select(Intake)).one().is_open = False
    assert send(client, town).status_code == 404
    with admin_session() as session, session.begin():
        session.scalars(select(Intake)).one().is_open = True
        session.delete(session.scalars(select(MunicipalityDashboard)).one())
    assert send(client, town).status_code == 404


def test_they_count_together_with_those_of_everybody(client, town, monkeypatch):
    monkeypatch.setattr(get_settings(), "complaints_per_address", 2)
    enter(client)
    assert send(client, town).status_code == 201
    assert send(client, town, ANONYMOUS).status_code == 201
    assert error(send(client, town)) == (429, "too_many_complaints")
    for url in (VERIFIED, ANONYMOUS):
        assert send(client, town, url, website="x").status_code == 422


def test_the_name_is_forgotten_when_its_time_is_over(client, town, monkeypatch):
    enter(client)
    send(client, town)
    with admin_session() as session, session.begin():
        complaint = session.scalars(select(Complaint)).one()
        complaint.state = "resolved"
        session.add(
            ComplaintEvent(
                municipality_id=complaint.municipality_id,
                complaint_id=complaint.id,
                position=9,
                kind="transition",
                from_state="received",
                to_state="resolved",
                at=at(3),
            )
        )
    monkeypatch.setattr("gobernar360.cli.get_now", lambda: at(3, year=2036))
    assert "deleted: 1" in CliRunner().invoke(cli, ["purge-contacts"]).output
    with admin_session() as session:
        complaint = session.scalars(select(Complaint)).one()
        assert (complaint.contact_name, complaint.name_verified) == ("", False)


def test_a_verified_name_is_never_empty(client, town):
    enter(client)
    send(client, town)
    with pytest.raises(IntegrityError), admin_session() as session, session.begin():
        session.scalars(select(Complaint)).one().contact_name = ""
