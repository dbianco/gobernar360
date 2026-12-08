"""Builders for the jobs dashboard, written through the owner connection."""

from datetime import date, datetime

from gobernar360.dashboards.jobs.models import Applicant, Application, Offer
from gobernar360.platform.clock import LOCAL_TIMEZONE, get_now, get_today
from gobernar360.platform.subjects import Subject
from tests.economic.factories import make_actor, make_person
from tests.factories import (
    admin_session,
    enable_dashboards,
    login,
    make_membership,
    make_municipality,
    make_user,
)

BASE = "/api/dashboards/jobs"
TODAY = date(2026, 6, 15)
EDITOR = "carla@noetinger.test"
COMPANY_TAX_ID = "30711111118"


def pin(client, day: date = TODAY) -> None:
    client.app.dependency_overrides[get_today] = lambda: day
    moment = datetime(day.year, day.month, day.day, 10, tzinfo=LOCAL_TIMEZONE)
    client.app.dependency_overrides[get_now] = lambda: moment


def member(client, level="editor", email=EDITOR, municipality=None, grants=None, name="Noetinger"):
    """Sign in somebody with that level; return their municipality."""
    pin(client)
    municipality = municipality or make_municipality(name)
    enable_dashboards(municipality, ["jobs", "economic"])
    make_membership(make_user(email), municipality, grants={"jobs": level} | (grants or {}))
    client.post("/api/auth/logout")
    login(client, email)
    return municipality


def _add(entity):
    with admin_session() as session, session.begin():
        session.add(entity)
    return entity


def employer_of(actor) -> dict:
    return {"dashboard_key": "economic", "kind": "actor", "ref": str(actor.id)}


def make_company(municipality, name="Panadería La Espiga"):
    return make_actor(municipality, name, cuit=COMPANY_TAX_ID)


def make_offer(municipality, employer=None, title="Ayudante de panadería", **fields) -> Offer:
    employer = employer or make_company(municipality)
    values = {
        "openings": 1,
        "opened_on": date(2026, 6, 1),
        "closes_on": date(2026, 6, 30),
        "state": "open",
    } | fields
    if values["state"] != "open":
        values.setdefault("ended_on", date(2026, 6, 10))
    offer = Offer(municipality_id=municipality.id, title=title, **values)
    offer.subject = Subject("economic", "actor", str(employer.id))
    return _add(offer)


def make_applicant(municipality, person=None, profile="Panadera.", **fields) -> Applicant:
    person = person or make_person(municipality, **fields)
    return _add(Applicant(municipality_id=municipality.id, person_id=person.id, profile=profile))


def make_application(
    municipality, offer, applicant, state="applied", on=date(2026, 6, 5), **fields
):
    return _add(
        Application(
            municipality_id=municipality.id,
            offer_id=offer.id,
            applicant_id=applicant.id,
            applied_on=on,
            state=state,
            state_on=fields.get("state_on", on),
        )
    )
