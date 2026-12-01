"""A dashboard with no monthly status light (maps) is left out of everything built on one:
the missing-light emails, the monthly report and the public page."""

import io
from datetime import date

import pypdf
import pytest

from gobernar360.dashboards import registry
from gobernar360.platform import notifications
from gobernar360.platform.clock import get_today
from tests.factories import emails_to, login, make_membership, make_municipality, make_user

TODAY = date(2026, 11, 20)


@pytest.fixture(autouse=True)
def pinned_today(client):
    client.app.dependency_overrides[get_today] = lambda: TODAY


def admin(client, enable=("projects", "maps")):
    municipality = make_municipality("Noetinger")
    make_membership(make_user("ana@noetinger.test"), municipality, admin=True, enable=list(enable))
    login(client, "ana@noetinger.test")
    return municipality


def test_maps_has_no_monthly_light_and_the_other_dashboards_do(client):
    assert registry.get_module("maps").monthly is False
    assert all(module.monthly for module in registry.all_modules() if module.key != "maps")
    assert registry.monthly_keys({"projects", "maps", "nothing"}) == {"projects"}


def test_notify_sends_no_missing_light_email_about_maps(client):
    admin(client, enable=("maps",))

    assert notifications.notify(TODAY).emails == 0
    assert emails_to("ana@noetinger.test") == []


def test_notify_still_reports_the_other_dashboards_beside_maps(client):
    admin(client)

    assert notifications.notify(TODAY).emails == 1

    [email] = emails_to("ana@noetinger.test")
    assert "• Proyectos (http://localhost:5173/d/projects)" in email.body
    assert "Mapas" not in email.body
    assert "/d/maps" not in email.body


def test_the_monthly_report_has_no_row_section_or_comment_for_maps(client):
    admin(client)

    preview = client.get("/api/reports/preview/2026/10").json()
    assert [d["key"] for d in preview["content"]["dashboards"]] == ["projects"]

    refused = client.post("/api/reports/2026/10/close", json={"comments": {"maps": "Nada."}})
    assert refused.status_code == 422
    assert refused.json() == {
        "error": {"code": "validation_error", "message": "No dashboard to comment on: maps."}
    }

    report = client.post("/api/reports/2026/10/close", json={"comments": {}}).json()
    assert [d["key"] for d in report["content"]["dashboards"]] == ["projects"]
    pdf = client.get(f"/api/reports/{report['id']}/pdf").content
    text = "\n".join(page.extract_text() for page in pypdf.PdfReader(io.BytesIO(pdf)).pages)
    assert "Proyectos" in text
    assert "Mapas" not in text


def test_maps_is_not_offered_on_the_public_page_and_cannot_be_published(client):
    admin(client)
    client.put(
        "/api/publication/settings",
        json={"enabled": True, "slug": "noetinger", "small_count_threshold": 5},
    )

    offered = [d["key"] for d in client.get("/api/publication").json()["dashboards"]]
    assert offered == ["projects"]

    response = client.put("/api/publication/dashboards/maps", json={"published": True})
    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "not_found", "message": "The municipality has no such dashboard."}
    }
    assert client.put("/api/publication/dashboards/projects", json={"published": True}).is_success


def test_maps_takes_no_status_light(client):
    admin(client)

    response = client.put("/api/dashboards/maps/status/2026/10", json={"color": "green"})

    assert response.status_code == 403
    assert client.get("/api/dashboards/maps/status", params={"year": 2026}).status_code == 403
    assert client.put("/api/dashboards/projects/status/2026/10", json={"color": "green"}).is_success
