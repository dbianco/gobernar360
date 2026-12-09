"""Who complained from the web is forgotten some time after it ends."""

from datetime import timedelta

import pytest
from sqlalchemy import select
from typer.testing import CliRunner

from gobernar360.cli import app as cli
from gobernar360.dashboards.complaints.models import Complaint, Intake
from gobernar360.platform.models import AuditLog, EmailOutbox
from tests.complaints.factories import BASE, EMAIL, Setup, at, complaints_member, signed_in
from tests.factories import admin_session, login, make_municipality

CONTACT = {
    "contact_name": "Lucía",
    "contact_email": "lucia@example.test",
    "contact_phone": "3472 15-1234",
}
# The histories of the factories end on these days of March 2026.
ENDED = {"resolved": at(3), "closed": at(4), "rejected": at(2)}


@pytest.fixture
def today(monkeypatch):
    """Runs the command as if it were that moment."""

    def run(moment) -> str:
        monkeypatch.setattr("gobernar360.cli.get_now", lambda: moment)
        return CliRunner().invoke(cli, ["purge-contacts"]).output

    return run


def from_web(setup, state, **contact) -> Complaint:
    complaint = setup.complaint(state)
    with admin_session() as session, session.begin():
        row = session.get(Complaint, complaint.id)
        row.origin, row.tracking_hash = "web", str(complaint.id)
        for name, value in (contact or CONTACT).items():
            setattr(row, name, value)
    return complaint


def contact_of(complaint) -> tuple[str, str, str]:
    with admin_session() as session:
        row = session.get(Complaint, complaint.id)
        return row.contact_name, row.contact_email, row.contact_phone


def add(*rows):
    with admin_session() as session, session.begin():
        session.add_all(rows)


KEPT, GONE = tuple(CONTACT.values()), ("", "", "")


@pytest.mark.parametrize("state", ENDED)
def test_it_is_kept_a_year_after_the_complaint_ends(client, today, state):
    complaint = from_web(Setup(make_municipality()), state)

    assert today(ENDED[state] + timedelta(days=365)) == "Contacts of complaints deleted: 0.\n"
    assert contact_of(complaint) == KEPT
    after = ENDED[state] + timedelta(days=365, seconds=1)
    assert today(after) == "Contacts of complaints deleted: 1.\n"
    assert contact_of(complaint) == GONE
    assert today(after) == "Contacts of complaints deleted: 0.\n"


@pytest.mark.parametrize("state", ["received", "assigned", "in_progress", "waiting", "reopened"])
def test_it_is_kept_while_the_complaint_is_open(client, today, state):
    complaint = from_web(Setup(make_municipality()), state)
    today(at(1, year=2036))
    assert contact_of(complaint) == KEPT


def test_each_municipality_says_how_long(client, today):
    short, long = Setup(make_municipality()), Setup(make_municipality("Saira"))
    add(Intake(municipality_id=short.municipality.id, contact_days=30))
    add(Intake(municipality_id=long.municipality.id, contact_days=3650))
    there, here = from_web(long, "closed"), from_web(short, "closed")

    assert today(ENDED["closed"] + timedelta(days=31)) == "Contacts of complaints deleted: 1.\n"

    assert (contact_of(here), contact_of(there)) == (GONE, KEPT)


def test_any_of_what_they_left_is_a_contact(client, today):
    setup = Setup(make_municipality())
    left = [from_web(setup, "closed", **{name: value}) for name, value in CONTACT.items()]
    setup.complaint("closed")  # Of the counter: its resident is in the registry.
    assert today(at(1, year=2036)) == "Contacts of complaints deleted: 3.\n"
    assert {contact_of(complaint) for complaint in left} == {GONE}


def test_what_they_were_written_goes_with_it(client, today):
    from_web(Setup(make_municipality()), "closed")
    soon, later = ENDED["closed"], ENDED["closed"] + timedelta(days=1)
    mine = {"to_address": "lucia@example.test", "subject": "s"}
    add(
        EmailOutbox(**mine, body="told", status="sent", created_at=soon),
        EmailOutbox(**mine, body="refused", status="failed", created_at=soon),
        EmailOutbox(**mine, body="not sent yet", created_at=soon),
        EmailOutbox(**mine, body="about another thing", status="sent", created_at=later),
        EmailOutbox(
            to_address="otra@example.test",
            subject="s",
            body="other",
            status="sent",
            created_at=soon,
        ),
    )

    today(at(1, year=2036))

    with admin_session() as session:
        assert set(session.scalars(select(EmailOutbox.body))) == {
            "not sent yet",
            "about another thing",
            "other",
        }


def test_the_audit_trail_tells_it_without_saying_whose(client, today):
    from_web(Setup(make_municipality()), "closed")
    today(at(1, year=2036))
    with admin_session() as session:
        [entry] = session.scalars(select(AuditLog))
    assert (entry.action, entry.user_id, entry.changes) == ("update", None, {"contact": "purged"})


@pytest.mark.parametrize("days", [29, 3651, 0, None, "un año"])
def test_how_long_has_limits(client, days):
    signed_in(client, "admin")
    body = {"is_open": False, "contact_days": days}
    assert client.put(f"{BASE}/intake", json=body).status_code == 422
    for allowed in (30, 3650):
        saved = client.put(f"{BASE}/intake", json=body | {"contact_days": allowed})
        assert saved.json()["contact_days"] == allowed


def test_the_employees_see_nothing_of_it_afterwards(client, today):
    municipality = complaints_member("editor")
    complaint = from_web(Setup(municipality), "closed")
    today(at(1, year=2036))

    login(client, EMAIL)
    assert client.get(f"{BASE}/complaints/{complaint.id}").json()["contact"] is None
