"""The government plan: its progress is worked out from projects and indicators, never typed."""

from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from gobernar360.core.db import tenant_session
from gobernar360.dashboards.projects import headline
from gobernar360.dashboards.projects.models import Indicator, ObjectiveMeasure
from gobernar360.dashboards.projects.rules import advance, average, target_progress
from gobernar360.dashboards.projects.summary import INDICATORS
from gobernar360.platform import clock, publication
from gobernar360.platform.access import system_context
from gobernar360.platform.clock import get_today
from gobernar360.platform.models import (
    IndicatorTarget,
    MunicipalityDashboard,
    Person,
)
from tests.factories import (
    admin_session,
    enable_dashboards,
    login,
    make_membership,
    make_municipality,
    make_user,
)
from tests.platform.test_publication import PUBLICATION, turn_on
from tests.projects.factories import (
    make_axis,
    make_department,
    make_objective,
    make_project,
    make_term,
    projects_member,
)

BASE = "/api/dashboards/projects"
TODAY, SOON = date(2026, 11, 20), date(2026, 12, 20)
EMAIL = "ana@noetinger.test"


def add(*rows):
    with admin_session() as session, session.begin():
        session.add_all(rows)
    return rows


class Plan:
    """A term with one axis, one objective and a department to give projects to."""

    def __init__(self, municipality):
        self.municipality = municipality
        self.term = make_term(municipality)
        self.axis = make_axis(municipality, self.term)
        self.objective = make_objective(municipality, self.axis)
        self.department = make_department(municipality)

    def project(self, name="Viviendas", objective=None, **fields):
        return make_project(
            self.municipality,
            self.term,
            self.axis,
            self.department,
            name=name,
            objective_id=(objective or self.objective).id,
            **fields,
        )

    def indicator(self, baseline, current, target, name="Familias", objective=None):
        [row] = add(
            Indicator(
                municipality_id=self.municipality.id,
                objective_id=(objective or self.objective).id,
                name=name,
                baseline=baseline,
                current_value=current,
                target=target,
            )
        )
        return row

    def target(self, key, value, year=TODAY.year):
        add(
            IndicatorTarget(
                municipality_id=self.municipality.id,
                dashboard_key=key.split(".")[0],
                indicator_key=key,
                year=year,
                value=value,
            )
        )


@pytest.fixture
def plan(client, demo_dashboard, monkeypatch) -> Plan:
    """Signed in as the municipality's administrator, with the demo dashboard of the tests."""
    client.app.dependency_overrides[get_today] = lambda: TODAY
    monkeypatch.setattr(clock, "get_today", lambda: TODAY)
    municipality = make_municipality()
    enable_dashboards(municipality, ["projects", "demo"])
    make_membership(make_user(EMAIL), municipality, admin=True, enable=[])
    login(client, EMAIL)
    return Plan(municipality)


def objective_of(client, plan, objective=None) -> dict:
    return client.get(f"{BASE}/objectives/{(objective or plan.objective).id}").json()


def plan_of(client, plan) -> dict:
    response = client.get(f"{BASE}/plan", params={"term_id": str(plan.term.id)})
    assert response.status_code == 200, response.text
    return response.json()


# Arithmetic


@pytest.mark.parametrize(
    ("baseline", "current", "target", "expected"),
    [
        (0, 40, 120, 33),
        (120, 152, 200, 40),
        (None, 30, 60, 50),
        (50, 40, 0, 20),  # It has to go down.
        (10, 5, 20, 0),  # It went the other way.
        (300, 1500, 1400, 100),
        (0, 125, 1000, 13),  # Half a point goes up.
        (0, None, 10, None),
        (0, 5, None, None),
        (7, 7, 7, None),
        (None, 0, 0, None),
    ],
)
def test_an_indicator_advances_from_where_it_started_to_its_target(
    baseline, current, target, expected
):
    given = [None if n is None else Decimal(n) for n in (baseline, current, target)]
    assert advance(*given) == expected


@pytest.mark.parametrize(
    ("value", "target", "higher", "expected"),
    [
        (5, 10, True, 50),
        (10, 10, True, 100),
        (12, 10, True, 100),
        (0, 10, True, 0),
        (-2, -1, True, 0),
        (0.333, 0.9, True, 37),
        (4, 4, False, 100),
        (8, 4, False, 50),
        (3, 0, False, 0),
        (0, 0, False, 100),
        (None, 4, True, None),
        (4, None, True, None),
    ],
)
def test_what_a_dashboard_works_out_is_compared_with_the_target(value, target, higher, expected):
    assert target_progress(value, target, higher) == expected


def test_the_average_is_rounded_as_people_do():
    assert average([50, 51]) == 51
    assert average([33, 33, 34]) == 33
    assert average([100, None, 0]) == 50
    assert average([None]) is None
    assert average([]) is None


# An objective


def test_an_objective_is_the_average_of_its_projects_and_indicators(client, plan):
    """By hand: 2 of 4 milestones (50), finished (100) and 40 of 120 (33) are 61."""
    plan.project("Con hitos", milestones=[(SOON, TODAY), (SOON, TODAY), (SOON, None), (SOON, None)])
    plan.project("Terminado", status="finished")
    plan.indicator(0, 40, 120)

    found = objective_of(client, plan)

    assert found["progress"] == 61
    assert [(p["name"], p["progress"], p["by_hand"]) for p in found["projects"]] == [
        ("Con hitos", 50, False),
        ("Terminado", 100, False),
    ]
    [indicator] = found["indicators"]
    assert (indicator["baseline"], indicator["current_value"], indicator["target"]) == (0, 40, 120)
    assert indicator["progress"] == 33
    assert (found["axis"]["name"], found["term_id"]) == ("Ciudad inclusiva", str(plan.term.id))


def test_changing_a_project_changes_the_objective(client, plan):
    project = plan.project(milestones=[(SOON, None)])
    plan.project("Otro", status="finished")
    assert objective_of(client, plan)["progress"] == 50
    client.patch(f"{BASE}/projects/{project.id}", json={"status": "finished"})
    assert objective_of(client, plan)["progress"] == 100
    client.patch(f"{BASE}/projects/{project.id}", json={"objective_id": None})
    assert [p["name"] for p in objective_of(client, plan)["projects"]] == ["Otro"]


def test_it_says_which_progress_somebody_typed(client, plan):
    plan.project(manual_progress=30)
    [project] = objective_of(client, plan)["projects"]
    assert (project["progress"], project["by_hand"]) == (30, True)


def test_what_has_no_figure_does_not_count(client, plan):
    plan.project(status="finished")
    plan.indicator(0, None, 120)
    found = objective_of(client, plan)
    assert (found["progress"], found["indicators"][0]["progress"]) == (100, None)


def test_nobody_types_the_progress_of_an_objective(client, plan):
    path = f"{BASE}/objectives/{plan.objective.id}"
    client.patch(
        path, json={"name": "Más viviendas", "progress": 90, "description": " 120 casas. "}
    )
    found = objective_of(client, plan)
    assert (found["name"], found["description"], found["progress"]) == (
        "Más viviendas",
        "120 casas.",
        None,
    )
    assert client.patch(path, json={"name": None}).status_code == 422
    assert client.patch(path, json={"description": "x" * 1001}).status_code == 422
    assert client.patch(path, json={"description": ""}).json()["name"] == "Más viviendas"


# Indicators of other dashboards


def measure(client, plan, key="demo.day"):
    return client.post(
        f"{BASE}/objectives/{plan.objective.id}/measures", json={"indicator_key": key}
    )


def test_an_indicator_of_another_dashboard_measures_it_against_this_years_target(client, plan):
    """The demo dashboard's indicator is the day of the month: 20, of a target of 25."""
    plan.target("demo.day", 25)
    plan.target("demo.day", 5, year=2025)
    found = measure(client, plan)
    assert found.status_code == 201
    [measured] = found.json()["measures"]
    assert (measured["indicator_key"], measured["dashboard_key"]) == ("demo.day", "demo")
    assert (measured["access"], measured["value"], measured["target"]) == ("visible", 20, 25)
    assert measured["progress"] == found.json()["progress"] == 80


def test_without_a_target_it_does_not_count_yet(client, plan):
    found = measure(client, plan).json()
    assert (found["measures"][0]["value"], found["progress"]) == (20, None)


def test_only_what_can_be_measured_is_offered_and_once(client, plan):
    options = client.get(f"{BASE}/measurable-indicators").json()
    keys = {option["indicator_key"] for option in options}
    assert "demo.day" in keys and "projects.delayed" in keys
    assert "demo.state" not in keys  # It does not summarise many records.
    assert not [key for key in keys if key.startswith("social.")]  # Not enabled.
    for key in ("demo.state", "social.households", "nothing"):
        assert measure(client, plan, key).json()["error"]["code"] == "invalid_reference"
    assert measure(client, plan).status_code == 201
    assert measure(client, plan).status_code == 409


def test_whoever_does_not_see_a_dashboard_learns_nothing_of_its_indicator(client, plan):
    plan.target("demo.day", 25)
    measure(client, plan)
    make_membership(
        make_user("leo@noetinger.test"), plan.municipality, grants={"projects": "viewer"}, enable=[]
    )
    login(client, "leo@noetinger.test")
    found = objective_of(client, plan)
    [restricted] = found["measures"]
    assert restricted["access"] == "restricted"
    assert {value for key, value in restricted.items() if key not in ("id", "access")} == {None}
    # The objective is the same for everybody.
    assert found["progress"] == 80
    options = client.get(f"{BASE}/measurable-indicators").json()
    assert {option["dashboard_key"] for option in options} == {"projects"}


def test_a_measure_is_taken_away_and_a_disabled_dashboard_does_not_count(client, plan):
    plan.target("demo.day", 25)
    [measured] = measure(client, plan).json()["measures"]
    with admin_session() as session, session.begin():
        session.delete(session.get(MunicipalityDashboard, (plan.municipality.id, "demo")))
    assert (objective_of(client, plan)["measures"], objective_of(client, plan)["progress"]) == (
        [],
        None,
    )
    enable_dashboards(plan.municipality, ["demo"])
    assert objective_of(client, plan)["progress"] == 80
    assert client.delete(f"{BASE}/measures/{measured['id']}").status_code == 204
    assert objective_of(client, plan)["measures"] == []


def test_only_administrators_of_the_dashboard_say_how_it_is_measured(client, plan):
    [measured] = measure(client, plan).json()["measures"]
    projects_member("editor", "edu@noetinger.test", plan.municipality)
    login(client, "edu@noetinger.test")
    assert measure(client, plan).status_code == 403
    assert client.delete(f"{BASE}/measures/{measured['id']}").status_code == 403
    assert objective_of(client, plan)["name"] == plan.objective.name


# The whole plan


def test_the_plan_and_its_axes_are_the_average_of_their_objectives(client, plan):
    """By hand: 100 and 0 are 50 in the first axis; with 40 of the other, 47 in the plan."""
    empty = make_objective(plan.municipality, plan.axis, "Zanjas")
    second = make_objective(plan.municipality, plan.axis, "Ampliar la red")
    other_axis = make_axis(plan.municipality, plan.term, "Ciudad segura")
    lights = make_objective(plan.municipality, other_axis, "Iluminar")
    plan.project(status="finished")
    plan.project("Atrasado", second, end_date=date(2026, 11, 1))
    plan.indicator(120, 152, 200, objective=lights)
    make_axis(plan.municipality, make_term(plan.municipality, "Otra", 2019, 2023), "De antes")

    found = plan_of(client, plan)

    assert (found["progress"], found["unmeasured"]) == (47, 1)
    assert [(axis["name"], axis["progress"]) for axis in found["axes"]] == [
        ("Ciudad inclusiva", 50),
        ("Ciudad segura", 40),
    ]
    rows = {row["name"]: row for row in found["axes"][0]["objectives"]}
    assert list(rows) == ["Ampliar la red", plan.objective.name, "Zanjas"]
    late = rows["Ampliar la red"]
    assert (late["projects"], late["finished"], late["delayed"], late["progress"]) == (1, 0, 1, 0)
    assert (rows[empty.name]["progress"], rows[empty.name]["indicators"]) == (None, 0)
    assert found["axes"][1]["objectives"][0]["indicators"] == 1


def test_a_plan_with_nothing_yet(client, plan):
    term = make_term(plan.municipality, "Vacía", 2028, 2031)
    found = client.get(f"{BASE}/plan", params={"term_id": str(term.id)}).json()
    assert (found["progress"], found["unmeasured"], found["axes"]) == (None, 0, [])


def test_the_progress_of_the_plan_is_an_indicator_with_its_history(client, plan):
    """Of the most recent term, and only once something measures it."""

    def indicators():
        [section] = [
            one for one in client.get("/api/overview").json() if one["dashboard_key"] == "projects"
        ]
        return {one["key"]: one["value"] for one in section["indicators"]}

    assert "projects.plan_progress" not in indicators()
    plan.project(status="finished")
    plan.project("Otro")
    assert indicators()["projects.plan_progress"] == 50
    with tenant_session(plan.municipality.id) as db:
        ctx = system_context(db, plan.municipality.id)
        assert [i.key for i in headline.get_summary(ctx, TODAY)] == [
            definition.key for definition in INDICATORS
        ]
    make_term(plan.municipality, "La que sigue", 2028, 2031)
    assert "projects.plan_progress" not in indicators()


def test_an_objective_can_be_measured_with_the_projects_own_indicators_but_not_the_plans(
    client, plan
):
    """Measuring the plan with itself would never end."""
    plan.target("projects.finished", 4)
    plan.project(status="finished")
    assert measure(client, plan, "projects.finished").json()["progress"] == 63  # (100 + 25) / 2
    assert measure(client, plan, "projects.plan_progress").status_code == 422
    assert plan_of(client, plan)["progress"] == 63


def test_the_plan_without_saying_which_is_the_latest(client, plan):
    make_term(plan.municipality, "Anterior", 2019, 2022)
    assert client.get(f"{BASE}/plan").json()["term"]["id"] == str(plan.term.id)
    projects_member("viewer", "otra@saira.test", municipality_name="Saira")
    login(client, "otra@saira.test")
    assert client.get(f"{BASE}/plan").json() is None


def test_a_municipality_sees_nothing_of_the_plan_of_another(client, plan):
    [measured] = measure(client, plan).json()["measures"]
    other = projects_member("admin", "otra@saira.test", municipality_name="Saira")
    login(client, "otra@saira.test")
    theirs = Plan(other)
    assert client.get(f"{BASE}/plan", params={"term_id": str(plan.term.id)}).status_code == 404
    assert client.get(f"{BASE}/objectives/{plan.objective.id}").status_code == 404
    assert measure(client, plan, "projects.delayed").status_code == 404
    assert client.delete(f"{BASE}/measures/{measured['id']}").status_code == 404
    assert objective_of(client, theirs)["measures"] == []
    with admin_session() as session:
        assert len(session.scalars(select(ObjectiveMeasure)).all()) == 1


def test_objectives_can_be_pointed_at(client, plan):
    """Commitments of the cabinet, and informal ones, can be about one."""
    older = make_term(plan.municipality, "Anterior", 2019, 2023)
    make_objective(plan.municipality, make_axis(plan.municipality, older), "Reducir el ruido")
    found = client.get(
        "/api/subjects/search",
        params={"dashboard_key": "projects", "kind": "objective", "q": "reducir"},
    ).json()
    assert [(one["label"], one["path"]) for one in found][0] == (
        plan.objective.name,
        f"/d/projects/plan/{plan.objective.id}",
    )
    assert [one["label"] for one in found][1] == "Reducir el ruido"
    me = client.get("/api/members").json()[0]["id"]
    given = client.post(
        "/api/commitments",
        json={
            "description": "Pedir los planos",
            "owner_id": me,
            "due_date": "2026-12-15",
            "subject": {
                "dashboard_key": "projects",
                "kind": "objective",
                "ref": str(plan.objective.id),
            },
        },
    )
    assert given.status_code == 201, given.text
    about = client.get(f"/api/subjects/projects/objective/{plan.objective.id}/commitments").json()
    assert [one["description"] for one in about] == ["Pedir los planos"]


# The public page


def choose(client, key, published=True):
    return client.put(
        f"{PUBLICATION}/dashboards/projects/items/{key}", json={"published": published}
    )


def published_plan(client) -> dict | None:
    """What anybody reads, without a session."""
    with TestClient(client.app) as anybody:
        contents = anybody.get("/api/public/noetinger").json()["contents"]
    return contents.get("projects")


@pytest.fixture
def page(client, plan) -> Plan:
    """The public page with the projects dashboard on it, and the plan not chosen yet."""
    turn_on(client)
    client.put(f"{PUBLICATION}/dashboards/projects", json={"published": True})
    return plan


def test_the_plan_is_published_only_if_it_is_chosen(client, page):
    page.project(status="finished")
    assert published_plan(client) is None

    assert choose(client, f"plan:{page.term.id}").status_code in (200, 204)

    [shown] = published_plan(client)["plans"]
    assert (shown["name"], shown["progress"]) == (page.term.name, 100)
    choose(client, f"plan:{page.term.id}", False)
    assert published_plan(client) is None


def test_what_is_published_says_no_more_than_the_plan(client, page):
    page.target("demo.day", 25)
    measure(client, page)
    page.project("Viviendas", milestones=[(SOON, None)], planned_budget=777)
    page.indicator(0, 40, 120)
    client.patch(
        f"{BASE}/objectives/{page.objective.id}", json={"description": "Ciento veinte casas."}
    )
    choose(client, f"plan:{page.term.id}")

    [objective] = published_plan(client)["plans"][0]["axes"][0]["objectives"]

    assert objective == {
        "name": page.objective.name,
        "description": "Ciento veinte casas.",
        "progress": 38,  # (0 + 33 + 80) / 3
        "projects_total": 1,
        "projects_finished": 0,
        "projects": [],
        "indicators": [
            {
                "name": "Familias",
                "unit": "",
                "baseline": 0,
                "current": 40,
                "target": 120,
                "progress": 33,
            }
        ],
        # Neither the figure nor its target: publishing them is another choice.
        "measures": [{"name": "demo.day", "progress": 80}],
    }
    choose(client, "plan:projects")
    [objective] = published_plan(client)["plans"][0]["axes"][0]["objectives"]
    assert objective["projects"] == [{"name": "Viviendas", "status": "not_started", "progress": 0}]


def test_it_is_up_to_date_after_every_change(client, page):
    choose(client, f"plan:{page.term.id}")
    choose(client, "plan:projects")

    def shown():
        return published_plan(client)["plans"][0]["axes"][0]["objectives"][0]

    body = {
        "term_id": str(page.term.id),
        "name": "Plaza",
        "axis_id": str(page.axis.id),
        "objective_id": str(page.objective.id),
        "department_id": str(page.department.id),
        "priority": "A",
        "year": 2026,
        "status": "in_progress",
    }
    project = client.post(f"{BASE}/projects", json=body).json()["id"]
    assert shown()["projects"] == [{"name": "Plaza", "status": "in_progress", "progress": 0}]
    milestones = f"{BASE}/projects/{project}/milestones"
    milestone = client.post(milestones, json={"name": "a", "due_date": "2026-12-01"}).json()["id"]
    client.post(milestones, json={"name": "b", "due_date": "2026-12-01"})
    client.patch(f"{BASE}/milestones/{milestone}", json={"completed_on": "2026-11-19"})
    assert shown()["progress"] == 50
    client.delete(f"{BASE}/milestones/{milestone}")
    assert shown()["progress"] == 0
    client.patch(f"{BASE}/projects/{project}", json={"status": "finished"})
    assert shown()["progress"] == 100

    indicator = client.post(
        f"{BASE}/indicators",
        json={
            "objective_id": str(page.objective.id),
            "name": "Casas",
            "target": 10,
            "current_value": 0,
        },
    ).json()["id"]
    assert shown()["progress"] == 50
    client.patch(f"{BASE}/indicators/{indicator}", json={"current_value": 10})
    assert shown()["progress"] == 100
    client.delete(f"{BASE}/indicators/{indicator}")
    assert shown()["indicators"] == []

    client.patch(f"{BASE}/objectives/{page.objective.id}", json={"name": "Plazas"})
    client.patch(f"{BASE}/axes/{page.axis.id}", json={"name": "Verde"})
    client.patch(f"{BASE}/terms/{page.term.id}", json={"name": "Gestión nueva"})
    [published] = published_plan(client)["plans"]
    assert (published["name"], published["axes"][0]["name"]) == ("Gestión nueva", "Verde")
    assert shown()["name"] == "Plazas"
    client.delete(f"{BASE}/projects/{project}")
    assert shown()["projects"] == []
    axis = client.post(f"{BASE}/axes", json={"term_id": str(page.term.id), "name": "Agua"}).json()[
        "id"
    ]
    extra = client.post(f"{BASE}/objectives", json={"axis_id": axis, "name": "Pozos"}).json()["id"]
    assert [a["name"] for a in published_plan(client)["plans"][0]["axes"]] == ["Agua", "Verde"]
    client.delete(f"{BASE}/objectives/{extra}")
    client.delete(f"{BASE}/axes/{axis}")
    client.delete(f"{BASE}/objectives/{page.objective.id}")
    client.delete(f"{BASE}/axes/{page.axis.id}")
    assert published_plan(client)["plans"][0]["axes"] == []
    assert client.delete(f"{BASE}/terms/{page.term.id}").status_code == 204
    assert published_plan(client) is None


def test_what_changes_by_itself_is_written_again_every_day(client, page, monkeypatch):
    page.target("demo.day", 25)
    measure(client, page)
    choose(client, f"plan:{page.term.id}")
    assert published_plan(client)["plans"][0]["progress"] == 80
    later = date(2026, 11, 25)
    monkeypatch.setattr(clock, "get_today", lambda: later)
    with tenant_session(page.municipality.id) as db:
        publication.refresh_indicators(system_context(db, page.municipality.id), later)
    assert published_plan(client)["plans"][0]["progress"] == 100


def test_a_text_that_names_somebody_of_the_registry_is_not_published(client, page):
    add(
        Person(
            municipality_id=page.municipality.id,
            first_name="Lucía",
            last_name="Fernández",
            dni="33123456",
        )
    )
    choose(client, f"plan:{page.term.id}")
    refused = client.patch(
        f"{BASE}/objectives/{page.objective.id}", json={"description": "Casa de Lucía Fernández"}
    )
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "published_personal_data"
    assert published_plan(client)["plans"][0]["axes"][0]["objectives"][0]["description"] == ""


def test_there_is_nothing_to_choose_without_a_term(client):
    municipality = make_municipality()
    enable_dashboards(municipality, ["projects"])
    make_membership(make_user(EMAIL), municipality, admin=True, enable=[])
    login(client, EMAIL)
    turn_on(client)
    client.put(f"{PUBLICATION}/dashboards/projects", json={"published": True})
    state = client.get(PUBLICATION).json()
    [projects] = [one for one in state["dashboards"] if one["key"] == "projects"]
    assert projects["item_groups"] == []
    make_term(municipality, "Gestión 2023-2027")
    state = client.get(PUBLICATION).json()
    [projects] = [one for one in state["dashboards"] if one["key"] == "projects"]
    [group] = projects["item_groups"]
    assert [(choice["label"], choice["published"]) for choice in group["items"]] == [
        ("Plan de gobierno: Gestión 2023-2027", False),
        ("Los proyectos de cada objetivo, con su nombre y su estado", False),
    ]
