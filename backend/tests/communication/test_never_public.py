"""What the communication dashboard holds is for the municipality's members: nothing of it reaches
the public page, a published report or the open data."""

from datetime import date

from fastapi.testclient import TestClient

from tests.communication.factories import link, make_account, make_achievement, make_post, member
from tests.factories import login, make_membership, make_user

PUBLIC = "/api/public/noetinger"
SECRETS = ("QX3301", "qx3302", "QX3303", "QX3304")


def test_nothing_of_communication_goes_out_in_anything_anybody_can_read(client):
    municipality = member(client, "admin", "root@noetinger.test")
    account = make_account(municipality, label="Cuenta QX3301")
    post = make_post(
        municipality,
        account,
        published_on=date(2026, 5, 20),
        url="https://example.test/p/qx3302",
        summary="Marcador QX3303",
        reach=1000,
        likes=50,
        metrics_as_of=date(2026, 5, 22),
    )
    link(
        municipality,
        post,
        make_achievement(municipality, title="Logro QX3304", occurred_on=date(2026, 5, 18)),
    )
    make_membership(make_user("pub@noetinger.test"), municipality, admin=True, enable=[])

    client.cookies.clear()
    login(client, "pub@noetinger.test")
    client.put(
        "/api/publication/settings",
        json={"enabled": True, "slug": "noetinger", "small_count_threshold": 0},
    ).raise_for_status()
    client.put("/api/publication/dashboards/projects", json={"published": True}).raise_for_status()
    report = client.post("/api/reports/2026/5/close", json={"comments": {}}).json()
    client.put(
        f"/api/reports/{report['id']}/publication", json={"published": True}
    ).raise_for_status()

    with TestClient(client.app) as anonymous:
        answers = [
            anonymous.get(f"{PUBLIC}{path}")
            for path in ("", "/data.json", "/datasets", "/reports/2026/5")
        ]
        everything = "\n".join(answer.text for answer in answers).lower()
    pdf = client.get(f"/api/reports/{report['id']}/public-preview.pdf")
    for secret in SECRETS:
        assert secret.lower() not in everything
        assert secret.encode().lower() not in pdf.content.lower()
    assert "communication" not in everything


def test_none_of_its_indicators_can_be_published(client):
    municipality = member(client, "editor", "root@noetinger.test")
    make_membership(make_user("pub@noetinger.test"), municipality, admin=True, enable=[])
    client.cookies.clear()
    login(client, "pub@noetinger.test")
    client.put("/api/publication/dashboards/communication", json={"published": True})

    for key in ("posts_month", "interactions_month", "engagement_rate", "achievements_told"):
        response = client.put(
            f"/api/publication/indicators/communication.{key}", json={"published": True}
        )
        assert response.status_code in (404, 409, 422), (key, response.status_code)
