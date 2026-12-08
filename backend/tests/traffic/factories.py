"""Builders for the traffic dashboard, written through the owner connection."""

from datetime import date, datetime

from gobernar360.dashboards.traffic.models import FineCount, Incident, Infraction
from gobernar360.platform.clock import LOCAL_TIMEZONE, get_now, get_today
from tests.factories import admin_session, login, make_membership, make_municipality, make_user

BASE = "/api/dashboards/traffic"
MAP = f"{BASE}/geo/incidents"
TODAY = date(2026, 6, 15)
EDITOR = "carla@noetinger.test"
# What must never leave the editors' screens.
RESERVED = "Conducía Juana Pérez, patente AB123CD"


def pin(client, day: date = TODAY) -> None:
    client.app.dependency_overrides[get_today] = lambda: day
    moment = datetime(day.year, day.month, day.day, 10, tzinfo=LOCAL_TIMEZONE)
    client.app.dependency_overrides[get_now] = lambda: moment


def member(client, level="editor", email=EDITOR, municipality=None, name="Noetinger"):
    """Sign in somebody with that level; return their municipality."""
    pin(client)
    municipality = municipality or make_municipality(name)
    make_membership(make_user(email), municipality, grants={"traffic": level}, enable=["traffic"])
    client.post("/api/auth/logout")
    login(client, email)
    return municipality


def _add(entity):
    with admin_session() as session, session.begin():
        session.add(entity)
    return entity


def make_incident(municipality, day: date = date(2026, 6, 1), **fields) -> Incident:
    values = {
        "time": "08:30",
        "kind": "collision",
        "injured": 0,
        "killed": 0,
        "vehicles": ["car"],
        "address": "San Martín y Belgrano",
        "circumstances": RESERVED,
    } | fields
    return _add(Incident(municipality_id=municipality.id, date=day, **values))


def make_infraction(municipality, name="Falta de casco") -> Infraction:
    return _add(Infraction(municipality_id=municipality.id, name=name))


def make_fines(municipality, infraction, month: int, count: int, year=2026) -> FineCount:
    return _add(
        FineCount(
            municipality_id=municipality.id,
            infraction_id=infraction.id,
            year=year,
            month=month,
            count=count,
        )
    )
