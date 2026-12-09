"""Members who sign in with the CiDi account they linked to theirs (task 24)."""

import json
import logging
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text, update

from gobernar360.core import secrets
from gobernar360.core.config import get_settings
from gobernar360.core.db import Base
from gobernar360.main import check_production
from gobernar360.platform import cidi
from gobernar360.platform.cidi import fake_identity, sign_in
from gobernar360.platform.models import (
    CidiAttempt,
    Membership,
    Municipality,
    MunicipalitySettings,
    User,
)
from gobernar360.platform.models import Session as SessionRow
from tests.factories import (
    DEFAULT_PASSWORD,
    admin_session,
    login,
    make_membership,
    make_municipality,
    make_user,
)
from tests.platform.cidi_sign_in import (
    ANA,
    CALLBACK,
    FAKE,
    LEO,
    adhere,
    allow,
    cidi_on,
    come_back,
    go,
    query,
)

__all__ = ["cidi_on"]

LINK = "/api/auth/cidi/link"
EMAIL = "ana@noetinger.test"


@pytest.fixture
def noetinger(client, cidi_on):
    municipality = make_municipality()
    allow(municipality, staff=True)
    return municipality


def user(email=EMAIL) -> User:
    with admin_session() as session:
        return session.scalars(select(User).where(User.email == email)).one()


def linked(email=EMAIL, cuil=ANA, **fields) -> User:
    """An account with a CiDi account linked."""
    found = make_user(email, **fields)
    with admin_session() as session, session.begin():
        session.execute(
            update(User)
            .where(User.id == found.id)
            .values(cidi_fingerprint=sign_in.of_member(cuil), cidi_linked_at=datetime.now(UTC))
        )
    return found


def enter(client, cuil=ANA, level=2) -> str:
    client.cookies.clear()
    return come_back(client, go(client, "/api/cidi/staff"), cuil, level)


def error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


# Whether it is offered


def test_it_is_off_unless_the_installation_and_a_municipality_say_otherwise(client, monkeypatch):
    offered = lambda: client.get("/api/auth/cidi").json()["enabled"]  # noqa: E731
    municipality = make_municipality()
    allow(municipality, staff=True)
    assert offered() is False
    assert go(client, "/api/cidi/staff").endswith("/login?cidi_error=disabled")
    monkeypatch.setattr(get_settings(), "cidi_mode", "fake")
    # There is no key to tell people apart.
    assert offered() is False
    monkeypatch.setattr(get_settings(), "secrets_key", "not a key")
    assert offered() is False
    monkeypatch.undo()


def test_it_is_offered_while_a_municipality_allows_it(client, noetinger):
    assert client.get("/api/auth/cidi").json() == {"enabled": True}
    with admin_session() as session, session.begin():
        session.execute(update(MunicipalitySettings).values(cidi_staff_enabled=False))
    assert client.get("/api/auth/cidi").json() == {"enabled": False}


def test_the_real_one_waits_for_its_adapter(monkeypatch):
    monkeypatch.setattr(get_settings(), "cidi_mode", "live")
    assert cidi.identity_port() is None
    monkeypatch.setattr(cidi, "live_identity", lambda: "the adapter")
    assert cidi.identity_port() == "the adapter"
    monkeypatch.setattr(get_settings(), "cidi_mode", "off")
    assert cidi.identity_port() is None


# Signing in


def test_a_member_signs_in_with_the_account_they_linked(client, noetinger):
    make_membership(linked(), noetinger)

    assert enter(client, level=1) == "/"

    me = client.get("/api/auth/me").json()
    assert me["user"]["email"] == EMAIL
    assert me["active_municipality_id"] == str(noetinger.id)
    with admin_session() as session:
        row = session.scalars(select(SessionRow)).one()
    assert (row.auth_method, row.cidi_level) == ("cidi", 1)


def test_nothing_is_created_and_an_unknown_one_is_answered_as_one_turned_off(client, noetinger):
    make_membership(linked(active=False), noetinger)
    assert enter(client, ANA) == enter(client, LEO) == "/login?cidi_error=no_account"
    assert client.get("/api/auth/me").status_code == 401
    with admin_session() as session:
        assert len(session.scalars(select(User)).all()) == 1


def test_only_into_the_municipalities_that_allow_it(client, noetinger):
    saira = make_municipality("Saira")
    allow(saira)
    ana = linked()
    make_membership(ana, saira)
    assert enter(client) == "/login?cidi_error=not_allowed"
    make_membership(ana, noetinger)
    assert enter(client) == "/"
    assert [
        m["municipality"]["name"] for m in client.get("/api/auth/me").json()["memberships"]
    ] == ["Noetinger"]
    refused = client.post("/api/auth/active-municipality", json={"municipality_id": str(saira.id)})
    assert refused.status_code == 403
    # Turned off, it shuts out who was already in.
    with admin_session() as session, session.begin():
        session.execute(update(MunicipalitySettings).values(cidi_staff_enabled=False))
    assert client.get("/api/overview").status_code == 403
    assert client.get("/api/auth/me").json()["memberships"] == []


def test_an_administrator_needs_their_identity_verified(client, noetinger):
    make_membership(linked(), noetinger, admin=True, enable=["projects"])
    assert enter(client, level=1) == "/login?cidi_error=level"
    assert client.get("/api/auth/me").status_code == 401
    assert enter(client, level=2) == "/"
    assert client.get("/api/admin/settings").status_code == 200


def test_the_level_is_looked_at_on_every_request(client, noetinger):
    make_membership(linked(), noetinger, grants={"projects": "viewer"}, enable=["projects"])
    assert enter(client, level=1) == "/"
    assert client.get("/api/overview").status_code == 200
    with admin_session() as session, session.begin():
        session.execute(update(Membership).values(is_admin=True))
    assert error(client.get("/api/overview")) == (403, "cidi_level_needed")


def test_an_administrator_somewhere_with_level_one_still_works_where_they_are_not(
    client, noetinger
):
    saira = make_municipality("Saira")
    allow(saira, staff=True)
    ana = linked()
    make_membership(ana, noetinger, admin=True)
    make_membership(ana, saira)
    assert enter(client, level=1) == "/"
    assert client.get("/api/auth/me").json()["active_municipality_id"] == str(saira.id)


def test_it_never_operates_the_platform(client, noetinger):
    make_membership(linked(operator=True), noetinger)
    enter(client, level=3)
    assert client.get("/api/auth/me").json()["user"]["is_platform_operator"] is False
    assert client.get("/api/platform/municipalities").status_code == 403


# Linking


def test_an_account_is_linked_with_its_password_and_unlinked(client, noetinger):
    make_membership(make_user(EMAIL), noetinger)
    login(client, EMAIL)
    assert client.get(LINK).json() == {"linked": False, "linked_at": None, "available": True}
    assert error(client.post(LINK, json={"current_password": "otra"})) == (
        403,
        "invalid_credentials",
    )

    url = client.post(LINK, json={"current_password": DEFAULT_PASSWORD}).json()["url"]

    assert come_back(client, url, ANA) == "/account?cidi=linked"
    assert client.get(LINK).json()["linked"] is True
    assert enter(client) == "/"
    # What CiDi opened cannot tie the account to another CUIL.
    again = client.post(LINK, json={"current_password": DEFAULT_PASSWORD})
    assert again.status_code == 403
    assert client.delete(LINK).status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    assert enter(client) == "/login?cidi_error=no_account"


def test_a_cidi_account_opens_one_account_only(client, noetinger):
    make_membership(linked(), noetinger)
    make_membership(make_user("leo@noetinger.test"), noetinger)
    login(client, "leo@noetinger.test")
    url = client.post(LINK, json={"current_password": DEFAULT_PASSWORD}).json()["url"]
    assert come_back(client, url, ANA) == "/account?cidi=taken"
    assert user("leo@noetinger.test").cidi_fingerprint is None


def test_linking_ends_with_whoever_began_it(client, noetinger):
    """Somebody else signed in meanwhile, or nobody is: nothing is linked to either."""
    for email in (EMAIL, "leo@noetinger.test"):
        make_membership(make_user(email), noetinger)
    login(client, EMAIL)
    url = client.post(LINK, json={"current_password": DEFAULT_PASSWORD}).json()["url"]
    client.post("/api/auth/logout")
    login(client, "leo@noetinger.test")
    assert come_back(client, url, ANA) == "/account?cidi=failed"
    login(client, EMAIL)
    url = client.post(LINK, json={"current_password": DEFAULT_PASSWORD}).json()["url"]
    client.cookies.delete("g360_session")
    assert come_back(client, url, ANA) == "/account?cidi=failed"
    assert user().cidi_fingerprint is None


def test_it_is_not_linked_where_it_would_be_of_no_use(client, noetinger):
    make_membership(make_user(EMAIL), make_municipality("Saira"))
    login(client, EMAIL)
    assert client.get(LINK).json()["available"] is False
    refused = client.post(LINK, json={"current_password": DEFAULT_PASSWORD})
    assert error(refused) == (409, "cidi_sign_in_unavailable")


def test_linking_needs_somebody_signed_in_and_the_csrf_header(client, noetinger):
    assert client.get(LINK).status_code == 401
    assert client.post(LINK, json={"current_password": "x"}).status_code == 401
    assert client.delete(LINK).status_code == 401


# What is kept, and what is told


def test_the_cuil_is_kept_nowhere_nor_told_to_anybody(client, noetinger, caplog):
    caplog.set_level(logging.INFO)
    make_membership(make_user(EMAIL), noetinger, admin=True)
    login(client, EMAIL)
    url = client.post(LINK, json={"current_password": DEFAULT_PASSWORD}).json()["url"]
    come_back(client, url, ANA)
    enter(client)
    enter(client, LEO)
    enter(client)

    dni = ANA[2:10]
    with admin_session() as session:
        for name in Base.metadata.tables:
            kept = session.execute(text(f"SELECT string_agg(t::text, '') FROM \"{name}\" t"))
            assert dni not in str(kept.scalar()), name
    fingerprint = user().cidi_fingerprint
    for path in ("/api/members", "/api/admin/users", "/api/auth/me", LINK):
        answer = client.get(path)
        assert answer.status_code == 200, path
        assert dni not in answer.text and fingerprint not in answer.text, path
    ours = [record for record in caplog.records if record.name.startswith("gobernar360")]
    assert dni not in json.dumps([record.getMessage() for record in ours])


def test_a_fingerprint_takes_the_key_and_the_scope(cidi_on, monkeypatch):
    one = secrets.fingerprint(ANA, "member")
    assert one == secrets.fingerprint(ANA, "member") and len(one) == 64
    assert one != secrets.fingerprint(ANA, "resident")
    assert one != secrets.fingerprint(LEO, "member")
    monkeypatch.setattr(
        get_settings(), "secrets_key", "Zm9vYmFyZm9vYmFyZm9vYmFyZm9vYmFyZm9vYmFyZm8="
    )
    assert one != secrets.fingerprint(ANA, "member")
    monkeypatch.setattr(get_settings(), "secrets_key", "")
    with pytest.raises(secrets.SecretsUnavailable):
        secrets.fingerprint(ANA, "member")


# Coming back


def test_the_state_is_of_one_browser_and_works_once(client, noetinger):
    make_membership(linked(), noetinger)
    asked = query(go(client, "/api/cidi/staff"))
    cookie = client.cookies.get("g360_cidi")
    assert cookie == asked["state"]
    answer = {"state": asked["state"], "ticket": fake_identity.issue(ANA, 2)}
    client.cookies.clear()
    failed = "http://localhost:5173/login?cidi_error=failed"

    def back(**params):
        return client.get(CALLBACK, params=params, follow_redirects=False).headers["location"]

    assert back(**answer) == failed  # In another browser.
    assert back() == failed
    client.cookies.set("g360_cidi", "otra")
    assert back(**answer) == failed
    client.cookies.set("g360_cidi", cookie)
    assert back(**answer) == "http://localhost:5173/"
    client.cookies.set("g360_cidi", cookie)
    assert back(**answer | {"ticket": fake_identity.issue(ANA, 2)}) == failed


def test_one_who_takes_too_long_starts_again(client, noetinger):
    make_membership(linked(), noetinger)
    address = go(client, "/api/cidi/staff")
    with admin_session() as session, session.begin():
        session.execute(
            update(CidiAttempt).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    assert come_back(client, address, ANA) == "/login?cidi_error=failed"
    go(client, "/api/cidi/staff")
    go(client, "/api/cidi/staff")
    with admin_session() as session:
        assert len(session.scalars(select(CidiAttempt)).all()) == 2


def test_coming_back_with_nothing_or_having_given_up(client, noetinger):
    for extra, code in (
        ({}, "failed"),
        ({"ticket": "x"}, "failed"),
        ({"error": "no"}, "cancelled"),
    ):
        state = query(go(client, "/api/cidi/staff"))["state"]
        back = client.get(CALLBACK, params={"state": state} | extra, follow_redirects=False)
        assert back.headers["location"].endswith(f"/login?cidi_error={code}"), extra


def test_turned_off_meanwhile(client, noetinger, monkeypatch):
    address = go(client, "/api/cidi/staff")
    state = query(address)["state"]
    monkeypatch.setattr(get_settings(), "cidi_mode", "off")
    back = client.get(CALLBACK, params={"state": state}, follow_redirects=False)
    assert back.headers["location"].endswith("/login?cidi_error=disabled")


# Configuración


def test_a_municipality_that_does_not_use_cidi_keeps_what_it_chose_and_lets_nobody_in(
    client, noetinger
):
    make_membership(linked(), noetinger, admin=True)
    assert enter(client) == "/"
    url = "/api/admin/settings/cidi"
    chosen = {"cidi_staff_enabled": True, "cidi_residents_enabled": False}

    off = client.put(url, json=chosen | {"cidi_enabled": False}).json()

    assert (off["cidi_enabled"], off["cidi_staff_enabled"]) == (False, True)
    # It was also how they were in.
    assert client.get("/api/admin/settings").status_code == 403
    assert client.get("/api/auth/cidi").json() == {"enabled": False}
    login(client, EMAIL)
    assert client.put(url, json=chosen | {"cidi_enabled": True}).status_code == 200
    assert enter(client) == "/"


def test_an_administrator_turns_it_on_once_the_municipality_adhered(client, monkeypatch, cidi_on):
    municipality = make_municipality()
    make_membership(make_user(EMAIL), municipality, admin=True)
    login(client, EMAIL)
    url = "/api/admin/settings/cidi"
    both = {"cidi_enabled": True, "cidi_staff_enabled": True, "cidi_residents_enabled": True}
    neither = dict.fromkeys(both, False)
    # Using it is one thing; letting somebody in, another.
    used = client.put(url, json=neither | {"cidi_enabled": True})
    assert used.json()["cidi_enabled"] is True

    refused = client.put(url, json=both)
    assert error(refused) == (422, "cidi_not_ready")
    assert refused.json()["error"]["details"][0]["field"] == "adhesion"
    adhere(municipality)
    saved = client.put(url, json=both).json()
    assert saved["cidi_sign_in_available"] is True
    assert {key: saved[key] for key in both} == both
    # Saving the rest of the configuration leaves it.
    client.put("/api/admin/settings", json={"notification_emails": []})
    assert client.get("/api/admin/settings").json()["cidi_staff_enabled"] is True
    # It can always be turned off.
    monkeypatch.setattr(get_settings(), "cidi_mode", "off")
    assert client.put(url, json=both).status_code == 200
    off = client.put(url, json=neither).json()
    assert (off["cidi_staff_enabled"], off["cidi_sign_in_available"]) == (False, False)
    assert error(client.put(url, json=both)) == (409, "cidi_sign_in_unavailable")
    assert client.put(url, json={"cidi_staff_enabled": True}).status_code == 422


# The fake one


def test_the_fake_one_says_what_it_is_and_who_one_can_be(client, cidi_on):
    params = {"return_to": "http://localhost:5173/api/cidi/callback", "state": '"><script>'}
    page = client.get(FAKE, params=params)
    assert "Esto no es CiDi" in page.text
    assert "<script>" not in page.text
    for name, cuil, level in fake_identity.PEOPLE:
        assert f"{cuil}:{level}" in page.text and name in page.text
    enter = f"{FAKE}/entrar"
    back = go(
        client, str(client.build_request("GET", enter, params=params | {"who": f"{ANA}:2"}).url)
    )
    who = fake_identity.FakeIdentity().identity(query(back))
    assert (who.level, who.full_name) == (2, "Ana Peralta")
    for wrong in (
        {"who": ANA},
        {"who": f"{ANA}:9"},
        {"cuil": "27201112220", "level": 1},
        {"cuil": "", "level": 1},
        {"cuil": ANA, "level": 4},
    ):
        assert client.get(enter, params=params | wrong).status_code == 422, wrong
    elsewhere = params | {"return_to": "https://otro.test/", "who": f"{ANA}:2"}
    assert client.get(enter, params=elsewhere).status_code == 422
    assert client.get(FAKE, params=elsewhere).status_code == 422


def test_the_fake_one_is_only_there_when_it_is_asked_for(client):
    params = {"return_to": "http://localhost:5173/", "state": "x", "who": f"{ANA}:2"}
    assert client.get(FAKE, params=params).status_code == 404
    assert client.get(f"{FAKE}/entrar", params=params).status_code == 404


def test_what_nobody_comes_back_for_is_forgotten(monkeypatch):
    monkeypatch.setattr(fake_identity, "MOST_TICKETS", 2)
    first, *_ = [fake_identity.issue(ANA, 1) for _ in range(3)]
    assert first not in fake_identity._tickets and len(fake_identity._tickets) == 2


def test_production_refuses_a_cidi_where_anybody_is_anybody(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "cidi_mode", "fake")
    with pytest.raises(RuntimeError, match="sign in as anybody"):
        check_production(settings)


def test_a_suspended_municipality_is_not_worked_in(client, noetinger):
    make_membership(linked(), noetinger)
    enter(client)
    with admin_session() as session, session.begin():
        session.execute(update(Municipality).values(suspended_at=datetime.now(UTC)))
    assert client.get("/api/overview").status_code == 403
