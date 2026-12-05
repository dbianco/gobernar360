"""A project charged to a budget line, through the contract of linkable subjects."""

import uuid

import pytest
from sqlalchemy import select

from gobernar360.dashboards.projects.models import Project
from tests.budget.factories import BASE, make_budget, make_line, pin_today
from tests.contract import check_trace, trail
from tests.factories import admin_session, login, make_membership, make_municipality, make_user
from tests.projects.factories import (
    make_axis,
    make_department,
    make_project,
    make_term,
)

PROJECTS = "/api/dashboards/projects/projects"


def _enter(client, municipality, email="ana@noetinger.test", **grants) -> None:
    make_membership(make_user(email), municipality, grants=grants)
    login(client, email)
    pin_today(client)


def _ref(line) -> dict:
    return {"dashboard_key": "budget", "kind": "line", "ref": str(line.id)}


@pytest.fixture
def plan():
    """A municipality with a project and a budget line."""
    municipality = make_municipality()
    term = make_term(municipality)
    project = make_project(
        municipality, term, make_axis(municipality, term), make_department(municipality)
    )
    return municipality, project, make_line(make_budget(municipality))


def _new_project(project, **fields) -> dict:
    return {
        "term_id": str(project.term_id),
        "name": "Otro",
        "axis_id": str(project.axis_id),
        "department_id": str(project.department_id),
        "priority": "A",
        "year": project.year,
    } | fields


def test_a_project_is_charged_to_a_line(client, plan):
    municipality, project, line = plan
    _enter(client, municipality, projects="editor", budget="viewer")
    assert client.get(f"{PROJECTS}/{project.id}").json()["budget_line"] is None

    changed = client.patch(f"{PROJECTS}/{project.id}", json={"budget_line": _ref(line)})

    assert changed.status_code == 200, changed.text
    assert changed.json()["budget_line"] == {
        "access": "visible",
        "kind": "line",
        "dashboard_key": "budget",
        "ref": str(line.id),
        "label": "1.01 · Pavimento (2026)",
        "path": f"/d/budget/lines/{line.id}",
        "color": None,
    }
    assert client.get(changed.json()["budget_line"]["path"].replace("/d/budget", BASE)).is_success
    listed = client.get(PROJECTS).json()
    assert listed[0]["budget_line"] == changed.json()["budget_line"]
    # Left out it stays; null takes it away.
    kept = client.patch(f"{PROJECTS}/{project.id}", json={"name": "Otro"}).json()
    assert kept["budget_line"] == changed.json()["budget_line"]
    cleared = client.patch(f"{PROJECTS}/{project.id}", json={"budget_line": None}).json()
    assert cleared["budget_line"] is None


def test_a_project_can_be_created_charged_to_a_line(client, plan):
    municipality, project, line = plan
    _enter(client, municipality, projects="editor", budget="viewer")

    created = client.post(PROJECTS, json=_new_project(project, budget_line=_ref(line)))

    assert created.status_code == 201, created.text
    assert created.json()["budget_line"]["ref"] == str(line.id)
    check_trace(client, "POST", PROJECTS, _new_project(project, budget_line=_ref(line)), "create")


def test_charging_a_project_is_audited(client, plan):
    municipality, project, line = plan
    _enter(client, municipality, projects="editor", budget="viewer")

    client.patch(f"{PROJECTS}/{project.id}", json={"budget_line": _ref(line)})

    assert trail()[-1].changes == {"subject": _ref(line)}


def test_who_cannot_see_the_budget_learns_nothing_of_the_line_and_keeps_it(client, plan):
    municipality, project, line = plan
    with admin_session() as session, session.begin():
        stored = session.scalar(select(Project).where(Project.id == project.id))
        stored.subject_dashboard, stored.subject_kind = "budget", "line"
        stored.subject_ref = str(line.id)
    _enter(client, municipality, projects="editor")

    seen = client.get(f"{PROJECTS}/{project.id}").json()["budget_line"]
    edited = client.patch(f"{PROJECTS}/{project.id}", json={"name": "Otro"})

    assert seen == {
        "access": "restricted",
        "kind": "line",
        "dashboard_key": "budget",
        "ref": None,
        "label": None,
        "path": None,
        "color": None,
    }
    assert str(line.id) not in edited.text
    login_again = "admin@noetinger.test"
    _enter(client, municipality, login_again, projects="viewer", budget="viewer")
    still = client.get(f"{PROJECTS}/{project.id}").json()["budget_line"]
    assert still["ref"] == str(line.id)


def test_a_line_that_is_gone_says_so(client, plan):
    municipality, project, line = plan
    _enter(client, municipality, projects="editor", budget="editor")
    client.patch(f"{PROJECTS}/{project.id}", json={"budget_line": _ref(line)})

    assert client.delete(f"{BASE}/lines/{line.id}").status_code == 204

    assert client.get(f"{PROJECTS}/{project.id}").json()["budget_line"]["access"] == "deleted"


def test_what_a_project_cannot_be_charged_to(client, plan):
    municipality, project, line = plan
    resource = make_line(make_budget(municipality, 2025), kind="resource")
    foreign = make_line(make_budget(make_municipality("Otra")))
    _enter(client, municipality, projects="editor", budget="viewer")

    for wrong in (
        # Not an expense, another municipality's, and nobody's.
        _ref(resource),
        _ref(foreign),
        _ref(line) | {"ref": str(uuid.uuid4())},
        # A link to something that is not money.
        {"dashboard_key": "projects", "kind": "project", "ref": str(project.id)},
        {"dashboard_key": "budget", "kind": "month", "ref": "2026-01"},
        {"dashboard_key": "nothing", "kind": "line", "ref": str(line.id)},
    ):
        response = client.patch(f"{PROJECTS}/{project.id}", json={"budget_line": wrong})
        assert response.status_code == 422, wrong
        assert response.json()["error"] == {
            "code": "invalid_reference",
            "message": "budget_line does not reference an existing record.",
        }, wrong


def test_without_the_budget_no_line_can_be_chosen(client, plan):
    municipality, project, line = plan
    _enter(client, municipality, projects="editor")

    response = client.patch(f"{PROJECTS}/{project.id}", json={"budget_line": _ref(line)})

    assert response.status_code == 422
    kinds = client.get("/api/subjects/kinds").json()
    assert [kind["kind"] for kind in kinds if kind["funds"]] == []


def test_lines_are_searched_by_code_and_name_those_of_the_latest_year_first(client, plan):
    municipality, _, line = plan
    older = make_line(make_budget(municipality, 2025), "1.01", "Pavimento")
    make_line(make_budget(municipality, 2027), "1.01", "Pavimento", kind="resource")
    _enter(client, municipality, budget="viewer")

    kinds = client.get("/api/subjects/kinds").json()
    assert [kind for kind in kinds if kind["funds"]] == [
        {"dashboard_key": "budget", "kind": "line", "funds": True, "project": False}
    ]
    for words in ("1.01", "pavim", ""):
        params = {"dashboard_key": "budget", "kind": "line", "q": words}
        found = client.get("/api/subjects/search", params=params).json()
        assert [row["ref"] for row in found] == [str(line.id), str(older.id)], words
    one = client.get("/api/subjects/search", params=params | {"limit": 1}).json()
    assert [row["label"] for row in one] == ["1.01 · Pavimento (2026)"]


def test_a_commitment_can_be_about_a_line(client, plan):
    municipality, _, line = plan
    _enter(client, municipality, budget="viewer")
    [me] = client.get("/api/members").json()

    given = client.post(
        "/api/commitments",
        json={
            "description": "Pedir la ampliación",
            "owner_id": me["id"],
            "due_date": "2026-11-30",
            "subject": _ref(line),
        },
    )

    assert given.status_code == 201, given.text
    about = client.get(f"/api/subjects/budget/line/{line.id}/commitments").json()
    assert [row["description"] for row in about] == ["Pedir la ampliación"]
