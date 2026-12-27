"""The look of the web app is chosen by each municipality, never by a member."""

import pytest
from sqlalchemy import select

from gobernar360.platform.models import AuditLog
from tests.factories import (
    admin_session,
    login,
    make_membership,
    make_municipality,
    make_user,
)


@pytest.fixture
def noetinger():
    return make_municipality("Noetinger")


@pytest.fixture
def admin_client(client, noetinger):
    make_membership(make_user("admin@noetinger.test"), noetinger, admin=True)
    login(client, "admin@noetinger.test")
    return client


def test_a_municipality_has_the_classic_look_until_it_chooses(admin_client):
    assert admin_client.get("/api/auth/me").json()["theme"] == "classic"
    assert admin_client.get("/api/admin/settings").json()["ui_theme"] == "classic"


def test_the_administrator_chooses_the_look_and_every_member_sees_it(
    client, admin_client, noetinger
):
    make_membership(make_user("lectura@noetinger.test"), noetinger, grants={"demo": "viewer"})

    response = admin_client.put("/api/admin/settings/theme", json={"ui_theme": "forest"})

    assert response.status_code == 200
    assert response.json()["ui_theme"] == "forest"
    assert admin_client.get("/api/auth/me").json()["theme"] == "forest"
    admin_client.post("/api/auth/logout")
    login(client, "lectura@noetinger.test")
    assert client.get("/api/auth/me").json()["theme"] == "forest"
    with admin_session() as session:
        entry = session.scalars(select(AuditLog)).one()
    assert (entry.entity_type, entry.changes) == ("municipality_settings", {"ui_theme": "forest"})


def test_the_choice_can_be_taken_back(admin_client):
    admin_client.put("/api/admin/settings/theme", json={"ui_theme": "forest"})

    admin_client.put("/api/admin/settings/theme", json={"ui_theme": "classic"})

    assert admin_client.get("/api/auth/me").json()["theme"] == "classic"


@pytest.mark.parametrize(
    "body", [{"ui_theme": "neon"}, {"ui_theme": ""}, {}, {"ui_theme": "forest", "extra": 1}]
)
def test_a_look_that_does_not_exist_is_refused(admin_client, body):
    response = admin_client.put("/api/admin/settings/theme", json=body)

    assert response.status_code == 422
    assert admin_client.get("/api/admin/settings").json()["ui_theme"] == "classic"


def test_saving_the_rest_of_the_configuration_keeps_the_look(admin_client):
    admin_client.put("/api/admin/settings/theme", json={"ui_theme": "forest"})

    admin_client.put("/api/admin/settings", json={"notification_emails": [], "sso_enabled": True})

    assert admin_client.get("/api/admin/settings").json()["ui_theme"] == "forest"


def test_only_administrators_choose_the_look(client, noetinger):
    make_membership(make_user("carla@noetinger.test"), noetinger, grants={"demo": "admin"})
    anonymous = client.put("/api/admin/settings/theme", json={"ui_theme": "forest"}).status_code
    login(client, "carla@noetinger.test")

    member = client.put("/api/admin/settings/theme", json={"ui_theme": "forest"}).status_code

    assert (anonymous, member) == (401, 403)


def test_one_municipality_s_look_is_not_another_s(client, admin_client):
    saira = make_municipality("Saira")
    make_membership(make_user("admin@saira.test"), saira, admin=True)
    admin_client.put("/api/admin/settings/theme", json={"ui_theme": "forest"})
    admin_client.post("/api/auth/logout")

    login(client, "admin@saira.test")

    assert client.get("/api/auth/me").json()["theme"] == "classic"


def test_the_operator_chooses_it_for_a_municipality(client, noetinger):
    make_user("operator@gobernar360.test", operator=True)
    login(client, "operator@gobernar360.test")
    url = f"/api/platform/municipalities/{noetinger.id}/settings/theme"

    response = client.put(url, json={"ui_theme": "forest"})

    assert response.status_code == 200
    assert response.json()["ui_theme"] == "forest"
