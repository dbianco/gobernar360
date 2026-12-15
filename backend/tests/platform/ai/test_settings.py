"""Who sets what of the assistant, and when it is available."""

import logging

import pytest
from sqlalchemy import select, text

from gobernar360.core.db import get_admin_engine
from gobernar360.platform.ai import settings
from gobernar360.platform.ai.models import AiInstallationSettings
from gobernar360.platform.models import AuditLog
from tests.factories import (
    admin_session,
    login,
    make_membership,
    make_municipality,
    make_user,
)
from tests.platform.ai.factories import load_token, turn_on
from tests.platform.geo.factories import ADMIN, admin_of

TOKEN = "sk-secret-123"
PROMPT = "Priorizá lo que afecta a los barrios de la costa."


def _operator(client):
    make_user("op@gobernar.test", operator=True)
    login(client, "op@gobernar.test")


def _error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def _installation(**changes):
    return {
        "model": "claude-sonnet-5-5",
        "regenerations_per_day": 3,
        "messages_per_user_day": 30,
        "messages_per_municipality_day": 300,
    } | changes


def test_the_token_is_stored_encrypted_and_never_returned(client):
    _operator(client)

    saved = client.put("/api/platform/ai", json=_installation(token=TOKEN))
    shown = client.get("/api/platform/ai")

    assert saved.status_code == shown.status_code == 200
    for response in (saved, shown):
        assert response.json() == _installation() | {"token_loaded": True}
        assert TOKEN not in response.text
    with admin_session() as session:
        stored = session.get(AiInstallationSettings, 1).encrypted_token
    assert stored is not None and TOKEN.encode() not in stored
    with admin_session() as session:
        assert settings.installation_token(session) == TOKEN
    # Saving without a token keeps it.
    client.put("/api/platform/ai", json=_installation(model="claude-opus-5-5"))
    with admin_session() as session:
        assert settings.installation_token(session) == TOKEN
    assert client.get("/api/platform/ai").json()["model"] == "claude-opus-5-5"


def test_before_anything_is_loaded_there_is_no_token(client):
    _operator(client)

    assert client.get("/api/platform/ai").json() == _installation() | {"token_loaded": False}


@pytest.mark.parametrize(
    "changes",
    [
        {"regenerations_per_day": -1},
        {"regenerations_per_day": 1001},
        {"messages_per_user_day": 1001},
        {"model": ""},
        {"model": "m" * 101},
    ],
)
def test_the_installation_settings_are_bounded(client, changes):
    _operator(client)

    assert client.put("/api/platform/ai", json=_installation(**changes)).status_code == 422


def test_only_the_operator_sets_the_installation(client):
    admin_of()
    login(client, ADMIN)

    assert _error(client.put("/api/platform/ai", json=_installation())) == (403, "forbidden")
    assert _error(client.get("/api/platform/ai")) == (403, "forbidden")


def test_the_audit_log_never_holds_the_token_or_the_prompt(client, caplog):
    municipality = admin_of()
    _operator(client)
    caplog.set_level(logging.DEBUG)
    client.put("/api/platform/ai", json=_installation(token=TOKEN))
    client.put(
        f"/api/platform/municipalities/{municipality.id}/ai",
        json={"allowed": True},
    )
    client.post("/api/auth/logout")
    login(client, ADMIN)

    client.put("/api/admin/settings/ai", json={"enabled": True, "prompt": PROMPT})

    with admin_session() as session:
        trail = [str(row.changes) for row in session.scalars(select(AuditLog))]
    assert any("prompt_version" in entry for entry in trail)
    for entry in trail:
        assert TOKEN not in entry and PROMPT not in entry
    assert TOKEN not in caplog.text and PROMPT not in caplog.text


@pytest.mark.parametrize("token", [True, False])
@pytest.mark.parametrize("allowed", [True, False])
@pytest.mark.parametrize("enabled", [True, False])
def test_available_needs_token_allowed_and_enabled(token, allowed, enabled):
    municipality = make_municipality()
    if token:
        load_token()
    turn_on(municipality, enabled=enabled, allowed=allowed)
    if not token:
        with get_admin_engine().begin() as connection:
            connection.execute(text("DELETE FROM ai_installation_settings"))

    with admin_session() as session:
        assert settings.is_available(session, municipality.id) is (token and allowed and enabled)


def test_a_municipality_that_never_chose_is_off():
    municipality = make_municipality()
    load_token()

    with admin_session() as session:
        assert settings.is_available(session, municipality.id) is False


def test_the_operator_can_switch_a_municipality_off_and_set_its_caps(client):
    municipality = admin_of()
    turn_on(municipality)
    _operator(client)
    url = f"/api/platform/municipalities/{municipality.id}/ai"

    shown = client.get(url).json()
    saved = client.put(
        url,
        json={
            "allowed": False,
            "regenerations_per_day": 1,
            "messages_per_user_day": None,
            "messages_per_municipality_day": 50,
        },
    )

    assert shown["allowed"] is True and shown["usage"] == {
        "reports": 0,
        "messages": 0,
        "input_tokens": 0,
        "output_tokens": 0,
    }
    assert saved.status_code == 200
    with admin_session() as session:
        assert settings.is_available(session, municipality.id) is False
        assert settings.caps(session, municipality.id) == settings.Caps(1, 30, 50)


def test_a_municipality_without_overrides_gets_the_installation_caps():
    municipality = make_municipality()

    with admin_session() as session:
        assert settings.caps(session, municipality.id) == settings.Caps(3, 30, 300)


def test_the_administrator_turns_it_on_and_writes_the_prompt(client):
    municipality = admin_of()
    login(client, ADMIN)
    url = "/api/admin/settings/ai"

    before = client.get(url).json()
    load_token()
    saved = client.put(url, json={"enabled": True, "prompt": PROMPT})

    assert before == {
        "available": False,
        "enabled": False,
        "allowed": True,
        "token_loaded": False,
        "prompt": "",
        "prompt_version": 1,
    }
    assert saved.json() == {
        "available": True,
        "enabled": True,
        "allowed": True,
        "token_loaded": True,
        "prompt": PROMPT,
        "prompt_version": 2,
    }
    with admin_session() as session:
        assert settings.is_available(session, municipality.id) is True


def test_saving_the_same_prompt_does_not_bump_its_version(client):
    admin_of()
    login(client, ADMIN)
    url = "/api/admin/settings/ai"
    client.put(url, json={"enabled": True, "prompt": PROMPT})

    again = client.put(url, json={"enabled": False, "prompt": PROMPT})

    assert (again.json()["prompt_version"], again.json()["enabled"]) == (2, False)


def test_only_the_administrator_of_the_municipality_sets_the_prompt(client):
    noetinger = admin_of()
    viewer = make_user("viewer@noetinger.test")
    make_membership(viewer, noetinger, grants={"projects": "viewer"})
    saira = admin_of(make_municipality("Saira"), "admin@saira.test")
    turn_on(saira, prompt="privado de Saira")
    body = {"enabled": True, "prompt": PROMPT}

    login(client, "viewer@noetinger.test")
    assert _error(client.put("/api/admin/settings/ai", json=body)) == (403, "forbidden")
    client.post("/api/auth/logout")
    _operator(client)
    assert _error(client.put("/api/admin/settings/ai", json=body))[0] in (400, 403)
    client.post("/api/auth/logout")
    login(client, ADMIN)

    assert client.get("/api/admin/settings/ai").json()["prompt"] == ""
    assert "privado de Saira" not in client.get("/api/admin/settings/ai").text


@pytest.mark.parametrize(("size", "status"), [(5000, 200), (5001, 422)])
def test_the_prompt_is_limited_to_5000_characters(client, size, status):
    admin_of()
    login(client, ADMIN)

    response = client.put("/api/admin/settings/ai", json={"enabled": True, "prompt": "x" * size})

    assert response.status_code == status
