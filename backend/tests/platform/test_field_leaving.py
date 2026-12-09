"""Whoever leaves the municipality leaves their list; what they saw stays."""

import uuid

from sqlalchemy import select

from gobernar360.platform.field_models import FieldInspection, FieldVisit
from tests.factories import admin_session, login, make_membership, make_user
from tests.factories_field import a_project, field_team, project_subject


def test_removing_a_member_drops_their_open_visits_and_keeps_what_they_saw(client):
    team = field_team()
    project = a_project(team["municipality"])
    make_membership(make_user("root@noetinger.test"), team["municipality"], admin=True, enable=[])
    login(client, "ana@noetinger.test")
    subject = project_subject(project)
    open_one = client.post(
        "/api/field/visits", json={"subject": subject, "assignee_id": str(team["leo"].id)}
    ).json()["id"]
    done = client.post(
        "/api/field/visits", json={"subject": subject, "assignee_id": str(team["leo"].id)}
    ).json()["id"]
    client.cookies.clear()
    login(client, "leo@noetinger.test")
    inspection_id = uuid.uuid4()
    saved = client.put(
        f"/api/field/inspections/{inspection_id}",
        json={
            "subject": subject,
            "visit_id": done,
            "note": "Seen",
            "recorded_at": "2026-03-10T14:00:00Z",
        },
    )
    assert saved.status_code == 201, saved.text

    client.cookies.clear()
    login(client, "root@noetinger.test")
    [member] = client.get("/api/admin/users", params={"q": "leo@noetinger.test"}).json()["items"]
    assert client.delete(f"/api/admin/users/{member['membership_id']}").status_code == 200

    with admin_session() as session:
        states = {str(v.id): v.state for v in session.scalars(select(FieldVisit))}
        assert states == {open_one: "dropped", done: "done"}
        assert session.get(FieldInspection, inspection_id).note == "Seen"
