"""What somebody saw in the field is for the municipality's members: nothing of it reaches the
public page, a published report or the open data."""

import uuid
from datetime import date

from fastapi.testclient import TestClient

from gobernar360.platform.clock import get_today
from tests.factories import login, make_membership, make_user
from tests.factories_field import a_project, field_team, project_subject
from tests.platform.test_photos import photo

NOTE = "Banquina hundida QX4417"
PUBLIC = "/api/public/noetinger"


def test_nothing_of_an_inspection_goes_out_in_anything_anybody_can_read(client):
    client.app.dependency_overrides[get_today] = lambda: date(2026, 11, 20)
    team = field_team()
    project = a_project(team["municipality"], name="Pavimentación QX0001")
    make_membership(make_user("root@noetinger.test"), team["municipality"], admin=True, enable=[])
    login(client, "leo@noetinger.test")
    inspection_id = uuid.uuid4()
    client.put(
        f"/api/field/inspections/{inspection_id}",
        json={
            "subject": project_subject(project),
            "note": NOTE,
            "recorded_at": "2026-11-10T14:00:00Z",
            "location": {"type": "Point", "coordinates": [-62.3125, -31.5125]},
        },
    ).raise_for_status()
    client.put(
        f"/api/field/inspections/{inspection_id}/photos/{uuid.uuid4()}",
        content=photo(),
        headers={"Content-Type": "image/jpeg"},
    ).raise_for_status()

    client.cookies.clear()
    login(client, "root@noetinger.test")
    client.put(
        "/api/publication/settings",
        json={"enabled": True, "slug": "noetinger", "small_count_threshold": 0},
    ).raise_for_status()
    client.put("/api/publication/dashboards/projects", json={"published": True}).raise_for_status()
    report = client.post("/api/reports/2026/10/close", json={"comments": {}}).json()
    client.put(
        f"/api/reports/{report['id']}/publication", json={"published": True}
    ).raise_for_status()

    with TestClient(client.app) as anonymous:
        answers = [
            anonymous.get(f"{PUBLIC}{path}")
            for path in ("", "/data.json", "/datasets", "/reports/2026/10")
        ]
        # The catalogue of open data is off here: it has nothing of this either way.
        assert [answer.status_code for answer in answers] == [200, 404, 404, 200]
        everything = "\n".join(answer.text for answer in answers).lower()
    for secret in (NOTE.lower(), "qx4417", "-62.3125", "-31.5125", str(inspection_id)):
        assert secret not in everything
