"""Residents who sign in with CiDi at a public page: nobody's members, and on no staff route."""

import re
from datetime import UTC, datetime, timedelta
from typing import Annotated

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from typer.testing import CliRunner

from gobernar360.cli import app as cli
from gobernar360.core.config import get_settings
from gobernar360.core.db import Base, tenant_session
from gobernar360.dashboards import registry
from gobernar360.main import create_app
from gobernar360.platform import residents, residents_router
from gobernar360.platform.models import Municipality, MunicipalitySettings, PublicSite, User
from gobernar360.platform.models import Session as SessionRow
from gobernar360.platform.residents import (
    Resident,
    ResidentContext,
    ResidentSession,
    VerifiedResident,
)
from tests.factories import admin_session, login, make_membership, make_municipality, make_user
from tests.platform.cidi_sign_in import (
    ANA,
    CALLBACK,
    LEO,
    allow,
    cidi_on,
    come_back,
    go,
    public_page,
    query,
)

__all__ = ["cidi_on"]

Signer = Annotated[ResidentContext, Depends(residents.resident(3), scope="function")]
DOOR = "/api/cidi/residents/noetinger"
SESSION = "/api/resident/noetinger/session"


@pytest.fixture
def noetinger(client, cidi_on):
    municipality = make_municipality()
    allow(municipality, residents=True)
    public_page(municipality)
    return municipality


def enter(client, cuil=ANA, level=2, slug="noetinger", name="Ana Peralta") -> str:
    return come_back(client, go(client, f"/api/cidi/residents/{slug}/start"), cuil, level, name)


def rows() -> list[ResidentSession]:
    with admin_session() as session:
        return list(session.scalars(select(ResidentSession).order_by(ResidentSession.created_at)))


def error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def test_a_resident_signs_in_at_the_page_and_out(client, noetinger):
    assert client.get(DOOR).json() == {"slug": "noetinger", "name": "Noetinger"}
    assert error(client.get(SESSION)) == (401, "not_authenticated")

    assert enter(client, level=1) == "/p/noetinger/cidi"

    [row] = rows()
    shown = client.get(SESSION).json()
    assert (shown["name"], shown["level"]) == ("Noetinger", 1)
    assert datetime.fromisoformat(shown["expires_at"]) == row.expires_at
    assert row.expires_at - datetime.now(UTC) < timedelta(hours=2, seconds=1)
    assert client.delete(SESSION).status_code == 204
    assert client.get(SESSION).status_code == 401
    assert rows() == []


def test_the_name_is_known_when_it_is_verified_and_goes_with_the_session(client, noetinger):
    enter(client, level=1)
    assert client.get(SESSION).json()["full_name"] == ""
    assert rows()[-1].full_name == ""
    enter(client, level=2)
    assert client.get(SESSION).json()["full_name"] == "Ana Peralta"
    purge = lambda: CliRunner().invoke(cli, ["purge-resident-sessions"]).output  # noqa: E731
    assert purge() == "Sessions of residents deleted: 0.\n"
    with admin_session() as session, session.begin():
        session.execute(
            update(ResidentSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    assert purge() == "Sessions of residents deleted: 2.\n"
    assert rows() == []


def test_they_go_back_to_the_form_they_left_and_nowhere_else(client, noetinger):
    address = go(client, f"{DOOR}/start?back_to=complaints")
    assert come_back(client, address, ANA) == "/p/noetinger/reclamos"
    assert client.get(f"{DOOR}/start?back_to=https://otro.test").status_code == 422


def test_nobody_becomes_a_user_nor_a_member(client, noetinger):
    enter(client)
    with admin_session() as session:
        assert session.scalars(select(User)).all() == []
        assert session.scalars(select(SessionRow)).all() == []


def test_the_same_person_is_the_same_in_a_municipality_and_another_in_the_next(client, noetinger):
    saira = make_municipality("Saira")
    allow(saira, residents=True)
    public_page(saira)
    enter(client)
    enter(client)
    enter(client, LEO)
    enter(client, slug="saira")
    first, again, leo, there = [row.person for row in rows()]
    assert first == again
    assert len({first, leo, there}) == 3


def test_a_resident_of_one_is_nobody_in_the_other(client, noetinger):
    saira = make_municipality("Saira")
    allow(saira, residents=True)
    public_page(saira)
    enter(client)
    token = next(cookie.value for cookie in client.cookies.jar if cookie.name == residents.COOKIE)
    client.cookies.clear()
    client.cookies.set(residents.COOKIE, token)
    assert client.get(SESSION).status_code == 200
    assert client.get("/api/resident/saira/session").status_code == 401
    with tenant_session(saira.id) as db:
        assert db.scalars(select(ResidentSession)).all() == []


def test_the_cuil_is_not_kept(client, noetinger):
    enter(client)
    with admin_session() as session:
        for name in Base.metadata.tables:
            kept = session.execute(text(f"SELECT string_agg(t::text, '') FROM \"{name}\" t"))
            assert ANA[2:10] not in str(kept.scalar()), name


# What they reach


def test_a_resident_reaches_no_staff_route(client, noetinger):
    """Every route of the application that somebody signed in uses, called with the cookie of a
    resident as if it were sent everywhere, and as if it were that of a member."""
    enter(client, level=3)
    token = next(cookie.value for cookie in client.cookies.jar if cookie.name == residents.COOKIE)
    client.cookies.clear()
    client.cookies.set(residents.COOKIE, token)
    client.cookies.set("g360_session", token)
    some_id = "00000000-0000-0000-0000-000000000000"
    # What anybody may call, signed in or not.
    open_to_all = ("/api/health", "/api/public/", "/api/cidi", "/api/resident/", "/api/auth/")
    tried = 0
    for path, methods in client.app.openapi()["paths"].items():
        if path.startswith(open_to_all):
            continue
        address = re.sub(r"{\w+}", some_id, path)
        for method in methods:
            response = client.request(method.upper(), address, json={})
            assert response.status_code == 401, (method, path, response.status_code)
            tried += 1
    assert tried > 300
    assert client.get("/api/auth/me").status_code == 401


def _asks_for(dependant, calls) -> bool:
    return any(
        dependency.call in calls or _asks_for(dependency, calls)
        for dependency in dependant.dependencies
    )


def test_every_route_for_residents_asks_for_one():
    # It installs the dashboards too.
    paths = create_app().openapi()["paths"]
    own = {f"/api{route.path}": route for route in residents_router.router.routes}
    for module in registry.all_modules():
        for route in module.resident_router.routes if module.resident_router else ():
            own[f"/api/resident/{{slug}}/{module.key}{route.path}"] = route
    assert own.keys() == {path for path in paths if path.startswith("/api/resident")}
    calls = {annotated.__metadata__[0].dependency for annotated in (Resident, VerifiedResident)}
    assert "/api/resident/{slug}/complaints" in own
    for path, route in own.items():
        assert _asks_for(route.dependant, calls), path


def test_a_member_is_not_a_resident(client, noetinger):
    make_membership(make_user("ana@noetinger.test"), noetinger, admin=True)
    login(client, "ana@noetinger.test")
    assert error(client.get(SESSION)) == (401, "not_authenticated")
    client.cookies.set(residents.COOKIE, client.cookies.get("g360_session"))
    assert client.get(SESSION).status_code == 401


def test_the_level_a_route_asks_for_is_the_one_cidi_said(noetinger):
    app = create_app()

    @app.get("/api/resident/{slug}/verified")
    def verified(resident: VerifiedResident) -> dict:
        return {"person": resident.person, "level": resident.level}

    @app.get("/api/resident/{slug}/signer")
    def signer(resident: Signer) -> dict:
        return {}

    with TestClient(app, headers={"X-Requested-With": "gobernar360"}) as client:
        url = "/api/resident/noetinger/verified"
        enter(client, level=1)
        refused = client.get(url, params={"level": 2}, headers={"X-Level": "2"})
        assert error(refused) == (403, "resident_level_needed")
        enter(client, level=2)
        assert client.get(url).json() == {"person": rows()[-1].person, "level": 2}
        assert client.get("/api/resident/noetinger/signer").status_code == 403


# Where and until when


def test_it_is_there_only_with_a_public_page_that_lets_residents_in(client, monkeypatch, noetinger):
    def all_shut():
        assert client.get(DOOR).status_code == 404
        assert client.get(f"{DOOR}/start").status_code == 404
        assert client.get(SESSION).status_code == 404

    assert client.get("/api/cidi/residents/otro").status_code == 404
    enter(client)
    assert client.get(SESSION).status_code == 200
    with admin_session() as session, session.begin():
        session.execute(update(MunicipalitySettings).values(cidi_residents_enabled=False))
    all_shut()
    with admin_session() as session, session.begin():
        session.execute(update(MunicipalitySettings).values(cidi_residents_enabled=True))
    with admin_session() as session, session.begin():
        session.execute(update(MunicipalitySettings).values(cidi_enabled=False))
    all_shut()
    with admin_session() as session, session.begin():
        session.execute(update(MunicipalitySettings).values(cidi_enabled=True))
    monkeypatch.setattr(get_settings(), "cidi_mode", "off")
    all_shut()
    monkeypatch.setattr(get_settings(), "cidi_mode", "fake")
    assert client.get(SESSION).status_code == 200
    # A suspended municipality has no public page.
    with admin_session() as session, session.begin():
        session.delete(session.scalars(select(PublicSite)).one())
        session.execute(update(Municipality).values(suspended_at=datetime.now(UTC)))
    all_shut()


def test_a_municipality_without_its_own_configuration_lets_nobody_in(client, cidi_on):
    public_page(make_municipality())
    assert client.get(DOOR).status_code == 404


def test_a_session_ends_by_itself(client, noetinger):
    enter(client)
    with admin_session() as session, session.begin():
        session.execute(
            update(ResidentSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    assert client.get(SESSION).status_code == 401
    enter(client)
    assert len(rows()) == 1


def test_what_goes_wrong_is_told_at_the_page_they_left_from(client, noetinger):
    state = query(go(client, f"{DOOR}/start"))["state"]
    back = client.get(CALLBACK, params={"state": state, "error": "x"}, follow_redirects=False)
    assert back.headers["location"] == "http://localhost:5173/p/noetinger/cidi?error=cancelled"
    address = go(client, f"{DOOR}/start")
    with admin_session() as session, session.begin():
        session.execute(update(MunicipalitySettings).values(cidi_residents_enabled=False))
    assert come_back(client, address, ANA) == "/login?cidi_error=disabled"
    assert rows() == []


def test_the_municipality_is_the_one_they_left_from(client, noetinger):
    """What comes back cannot change it."""
    saira = make_municipality("Saira")
    allow(saira, residents=True)
    public_page(saira)
    asked = query(go(client, f"{DOOR}/start"))
    from gobernar360.platform.cidi.fake_identity import issue

    back = client.get(
        CALLBACK,
        params={"state": asked["state"], "ticket": issue(ANA, 2), "slug": "saira"},
        follow_redirects=False,
    )
    assert back.headers["location"].endswith("/p/noetinger/cidi")
    assert [row.municipality_id for row in rows()] == [noetinger.id]
