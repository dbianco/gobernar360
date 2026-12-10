"""What somebody has to visit: giving it, the day's list and its order."""

import uuid

import pytest
from sqlalchemy import select

from gobernar360.platform.field_models import FieldVisit
from tests.contract import check_trace, trail
from tests.factories import admin_session, login, make_membership, make_municipality, make_user
from tests.factories_field import (
    a_complaint,
    a_project,
    complaint_subject,
    field_team,
    project_subject,
)

URL = "/api/field/visits"


@pytest.fixture
def team():
    found = field_team()
    found["project"] = a_project(found["municipality"])
    return found


def as_(client, team, name: str) -> None:
    client.cookies.clear()
    login(client, f"{name}@noetinger.test")


def give(client, team, to="leo", subject=None, note="", expect=201):
    body = {
        "subject": subject or project_subject(team["project"]),
        "assignee_id": str(team[to].id),
        "note": note,
    }
    response = client.post(URL, json=body)
    assert response.status_code == expect, response.text
    return response.json()


def test_an_editor_gives_a_visit_and_only_its_assignee_sees_it(client, team):
    as_(client, team, "ana")
    given = give(client, team, note="Look at the kerb")

    assert given["state"] == "open" and given["note"] == "Look at the kerb"
    assert given["given_by"] == team["ana"].full_name
    assert given["subject"]["label"] == "Pavimentación"
    # Not even whoever gave it has it in their list.
    assert client.get(URL).json() == []
    as_(client, team, "leo")
    assert [visit["id"] for visit in client.get(URL).json()] == [given["id"]]
    as_(client, team, "zoe")
    assert client.get(URL).json() == []


def test_a_viewer_cannot_give_a_visit(client, team):
    as_(client, team, "leo")
    response = client.post(
        URL,
        json={"subject": project_subject(team["project"]), "assignee_id": str(team["leo"].id)},
    )
    assert response.status_code == 403


def test_it_goes_only_to_somebody_who_may_know_the_record(client, team):
    as_(client, team, "ana")
    give(client, team, to="zoe", expect=422)
    complaint = a_complaint(team["municipality"])
    # Max edits complaints; Leo only views projects.
    give(client, team, to="max", subject=complaint_subject(complaint))
    give(client, team, to="leo", subject=complaint_subject(complaint), expect=422)


def test_a_record_that_is_not_the_municipalitys_is_refused_without_a_trace(client, team):
    other = make_municipality("Otra")
    elsewhere = a_project(other)
    as_(client, team, "ana")
    before = len(trail())
    give(client, team, subject=project_subject(elsewhere), expect=422)
    give(
        client,
        team,
        subject={**project_subject(team["project"]), "ref": str(uuid.uuid4())},
        expect=422,
    )
    # A month is not something to visit.
    give(
        client,
        team,
        subject={"dashboard_key": "projects", "kind": "month", "ref": "2026-03"},
        expect=422,
    )
    assert len(trail()) == before


def test_somebody_of_another_municipality_cannot_be_given_a_visit(client, team):
    other = make_municipality("Otra")
    stranger = make_user("ines@otra.test")
    make_membership(stranger, other, grants={"projects": "viewer"}, enable=["projects"])
    as_(client, team, "ana")
    response = client.post(
        URL,
        json={"subject": project_subject(team["project"]), "assignee_id": str(stranger.id)},
    )
    assert response.status_code == 422


def test_giving_one_leaves_its_trace(client, team):
    as_(client, team, "ana")
    check_trace(
        client,
        "POST",
        URL,
        {
            "subject": project_subject(team["project"]),
            "assignee_id": str(team["leo"].id),
            "note": "x",
        },
        "create",
    )


def test_the_list_follows_the_order_the_member_chooses(client, team):
    second = a_project(team["municipality"], name="Cordón cuneta")
    third = a_project(team["municipality"], name="Plaza")
    as_(client, team, "ana")
    ids = [
        give(client, team, subject=project_subject(project))["id"]
        for project in (team["project"], second, third)
    ]
    as_(client, team, "leo")
    assert [visit["id"] for visit in client.get(URL).json()] == ids

    response = client.put(f"{URL}/order", json={"ids": [ids[2], ids[0]]})
    assert response.status_code == 204
    # What was not named follows.
    assert [visit["id"] for visit in client.get(URL).json()] == [ids[2], ids[0], ids[1]]


def test_the_order_is_only_of_ones_own_open_visits(client, team):
    as_(client, team, "ana")
    mine = give(client, team, to="ana")["id"]
    theirs = give(client, team, to="leo")["id"]
    assert client.put(f"{URL}/order", json={"ids": [theirs]}).status_code == 422
    assert client.put(f"{URL}/order", json={"ids": [str(uuid.uuid4())]}).status_code == 422
    assert client.put(f"{URL}/order", json={"ids": [mine, mine]}).status_code == 422


def test_the_giver_or_the_assignee_may_drop_it_and_nobody_else(client, team):
    as_(client, team, "ana")
    first = give(client, team)["id"]
    second = give(client, team)["id"]
    third = give(client, team)["id"]

    as_(client, team, "zoe")
    assert client.delete(f"{URL}/{first}").status_code == 404
    as_(client, team, "ana")
    assert client.delete(f"{URL}/{first}").status_code == 204
    as_(client, team, "leo")
    assert client.delete(f"{URL}/{second}").status_code == 204
    # Dropping twice changes nothing.
    assert client.delete(f"{URL}/{second}").status_code == 204
    assert [visit["id"] for visit in client.get(URL).json()] == [third]
    with admin_session() as session:
        states = {v.id: v.state for v in session.scalars(select(FieldVisit))}
    assert states[uuid.UUID(first)] == states[uuid.UUID(second)] == "dropped"


def test_a_done_visit_cannot_be_dropped(client, team):
    as_(client, team, "ana")
    visit = give(client, team)["id"]
    with admin_session() as session, session.begin():
        session.get(FieldVisit, uuid.UUID(visit)).state = "done"
    as_(client, team, "leo")
    response = client.delete(f"{URL}/{visit}")
    assert (response.status_code, response.json()["error"]["code"]) == (409, "visit_closed")


def test_nobody_reads_the_list_of_another_municipality(client, team):
    other = make_municipality("Otra")
    visitor = make_user("ines@otra.test")
    make_membership(visitor, other, grants={"projects": "editor"}, enable=["projects"])
    as_(client, team, "ana")
    give(client, team)
    client.cookies.clear()
    login(client, "ines@otra.test")
    assert client.get(URL).json() == []


def test_the_way_there_is_the_records_place_when_it_has_one(client, team):
    from gobernar360.dashboards.projects.models import Project

    as_(client, team, "ana")
    give(client, team)
    as_(client, team, "leo")
    assert client.get(URL).json()[0]["place"] is None
    with admin_session() as session, session.begin():
        session.get(Project, team["project"].id).location = {
            "type": "Point",
            "coordinates": [-62.3, -31.5],
        }
    assert client.get(URL).json()[0]["place"] == [-31.5, -62.3]


def test_who_loses_the_record_keeps_the_visit_without_its_name_or_place(client, team):
    from gobernar360.dashboards.projects.models import Project
    from gobernar360.platform.models import Membership

    with admin_session() as session, session.begin():
        session.get(Project, team["project"].id).location = {
            "type": "Point",
            "coordinates": [-62.3, -31.5],
        }
    as_(client, team, "ana")
    visit = give(client, team)
    with admin_session() as session, session.begin():
        membership = session.scalar(select(Membership).where(Membership.user_id == team["leo"].id))
        for grant in list(membership.grants):
            session.delete(grant)
    as_(client, team, "leo")
    [shown] = client.get(URL).json()
    assert shown["id"] == visit["id"]
    assert shown["subject"]["access"] == "restricted"
    assert "Pavimentación" not in str(shown) and shown["place"] is None
