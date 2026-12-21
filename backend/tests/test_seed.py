import io
import json
import random
from datetime import date, datetime

import pypdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update

from gobernar360 import seed_complaints, seed_surveys
from gobernar360.core.db import platform_session, tenant_session
from gobernar360.dashboards import registry
from gobernar360.dashboards.budget.models import Line as BudgetLine
from gobernar360.dashboards.cabinet.models import (
    AgendaItem,
    Attendee,
    Carryover,
    Meeting,
    Taken,
)
from gobernar360.dashboards.complaints import models as complaints
from gobernar360.dashboards.complaints.clock import Calendar
from gobernar360.dashboards.economic.models import (
    Actor,
    ActorPerson,
    ActorType,
    Assignment,
    EconomicPerson,
    Sector,
    Tool,
    ToolCategory,
    ToolSubcategory,
)
from gobernar360.dashboards.environment.models import Subcategory, Value, Variable
from gobernar360.dashboards.jobs import models as jobs
from gobernar360.dashboards.procedures.models import (
    Area,
    Procedure,
    ProcedureRequirement,
    Requirement,
    Source,
)
from gobernar360.dashboards.projects.models import Milestone, Project
from gobernar360.dashboards.social.models import (
    Benefit,
    BenefitCategory,
    Delivery,
    Household,
    Intervention,
    InterventionType,
    SocialPerson,
)
from gobernar360.platform.access import system_context
from gobernar360.platform.clock import LOCAL_TIMEZONE
from gobernar360.platform.commitment_models import Commitment, CommitmentEntry
from gobernar360.platform.geo.models import Zone, ZoneVersion
from gobernar360.platform.indicators import month_of, shift
from gobernar360.platform.models import (
    DashboardGrant,
    DashboardStatus,
    IndicatorSnapshot,
    IndicatorTarget,
    MonthlyReport,
    Municipality,
    MunicipalityDashboard,
    MunicipalitySettings,
    Person,
    PublicSettings,
    PublicSite,
    PublishedDashboard,
    User,
)
from gobernar360.platform.people import cuil_check_digit
from gobernar360.platform.resident_notice_models import CidiConnection, CidiConnectionValue
from gobernar360.seed import DEMO_PASSWORD, INFORMAL_COMMITMENTS, seed_demo
from tests.factories import REPOSITORY, admin_session, login, make_user
from tests.procurement.ocds_schema import assert_package


def _count(session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


def test_seed_demo_is_idempotent_and_creates_two_isolated_municipalities():
    seed_demo()
    seed_demo()

    with platform_session() as db:
        municipalities = {m.slug: m for m in db.scalars(select(Municipality))}
        user_count = _count(db, User)
    assert sorted(municipalities) == ["comuna-demo", "noetinger"]
    assert user_count == 6
    with tenant_session(municipalities["noetinger"].id) as db:
        assert _count(db, Project) >= 10
        assert _count(db, Milestone) >= 5
    with tenant_session(municipalities["comuna-demo"].id) as db:
        assert _count(db, Project) == 2


def test_seed_demo_with_reset_removes_previous_data():
    make_user("old@example.test")

    seed_demo(reset=True)

    with platform_session() as db:
        emails = set(db.scalars(select(User.email)))
    assert "old@example.test" not in emails
    assert "operador@gobernar360.test" in emails


def test_seeded_accounts_can_sign_in_with_their_roles(client):
    seed_demo()

    editor = login(client, "carga@noetinger.test", DEMO_PASSWORD).json()
    client.post("/api/auth/logout")
    no_access = login(client, "sinacceso@noetinger.test", DEMO_PASSWORD).json()
    client.post("/api/auth/logout")
    operator = login(client, "operador@gobernar360.test", DEMO_PASSWORD).json()

    assert editor["dashboards"] == [
        {"key": "budget", "level": "editor"},
        {"key": "cabinet", "level": "editor"},
        {"key": "communication", "level": "editor"},
        {"key": "economic", "level": "editor"},
        {"key": "environment", "level": "editor"},
        {"key": "jobs", "level": "editor"},
        {"key": "maps", "level": "editor"},
        {"key": "procedures", "level": "editor"},
        {"key": "procurement", "level": "editor"},
        {"key": "projects", "level": "editor"},
        {"key": "social", "level": "editor"},
        {"key": "surveys", "level": "editor"},
        {"key": "traffic", "level": "editor"},
    ]
    assert no_access["dashboards"] == []
    assert operator["user"]["is_platform_operator"] is True
    assert operator["memberships"] == []


def test_seeded_noetinger_has_maps_for_a_viewer_and_an_editor_and_not_for_everyone(client):
    """What the maps end-to-end test needs: two members who see the dashboard, one who does not."""
    seed_demo()
    levels = {}
    for name in ("admin", "carga", "lectura", "sinacceso"):
        dashboards = login(client, f"{name}@noetinger.test", DEMO_PASSWORD).json()["dashboards"]
        levels[name] = next((row["level"] for row in dashboards if row["key"] == "maps"), None)
        client.post("/api/auth/logout")

    assert levels == {"admin": "admin", "carga": "editor", "lectura": "viewer", "sinacceso": None}


def test_seeded_summary_shows_a_mix_of_statuses(client):
    seed_demo()
    login(client, "lectura@noetinger.test", DEMO_PASSWORD)
    term_id = client.get("/api/dashboards/projects/terms").json()[0]["id"]

    summary = client.get("/api/dashboards/projects/summary", params={"term_id": term_id}).json()

    assert all(count > 0 for count in summary["status_counts"].values())
    assert summary["milestones"]["in_alert"] > 0
    assert summary["budget"]["planned_ratio"] is not None


def test_seed_demo_adds_the_environment_dashboard_to_an_older_demo_database():
    seed_demo()
    # A database seeded before the environment dashboard existed.
    with admin_session() as session, session.begin():
        for model in (Value, Variable, Subcategory):
            session.execute(delete(model))
        for model in (DashboardGrant, MunicipalityDashboard):
            session.execute(delete(model).where(model.dashboard_key == "environment"))
    with platform_session() as db:
        noetinger_id = db.scalar(select(Municipality.id).where(Municipality.slug == "noetinger"))
        users_before = _count(db, User)
    with tenant_session(noetinger_id) as db:
        projects_before = _count(db, Project)

    changed = seed_demo()
    changed_again = seed_demo()

    assert (changed, changed_again) == (True, False)
    with platform_session() as db:
        assert _count(db, User) == users_before
    with tenant_session(noetinger_id) as db:
        assert _count(db, Project) == projects_before
        assert _count(db, Variable) >= 8
        variable_count = _count(db, Variable)
    seed_demo()
    with tenant_session(noetinger_id) as db:
        assert _count(db, Variable) == variable_count


def test_seeded_environment_summary_has_loads_and_met_and_missed_targets(client):
    seed_demo()
    login(client, "lectura@noetinger.test", DEMO_PASSWORD)

    summary = client.get("/api/dashboards/environment/summary").json()

    assert summary["variable_count"] >= 8
    assert 0 < summary["loaded"] < summary["expected"]
    assert summary["targets_met"] > 0
    assert summary["targets_missed"] > 0
    used = [c["category"] for c in summary["categories"] if c["variables"]]
    assert "energy" in used
    assert "air" not in used


def test_seeded_environment_data_stays_inside_noetinger(client):
    seed_demo()
    login(client, "admin@comuna-demo.test", DEMO_PASSWORD)

    assert client.get("/api/dashboards/environment/variables").json() == []


def test_seed_demo_survives_a_demo_database_without_the_second_municipality():
    seed_demo()
    with admin_session() as session, session.begin():
        for model in (Value, Variable, Subcategory):
            session.execute(delete(model))
        for model in (DashboardGrant, MunicipalityDashboard):
            session.execute(delete(model).where(model.dashboard_key == "environment"))
        commune = session.scalar(select(Municipality).where(Municipality.slug == "comuna-demo"))
        commune.slug = "renombrada"

    assert seed_demo() is True

    with platform_session() as db:
        noetinger_id = db.scalar(select(Municipality.id).where(Municipality.slug == "noetinger"))
    with tenant_session(noetinger_id) as db:
        assert _count(db, Variable) >= 8


# The complaints dashboard came last and points at the registry, so it goes first of all.
COMPLAINTS_MODELS = (
    complaints.Intake,
    complaints.ComplaintEvent,
    complaints.Complaint,
    complaints.ComplaintType,
    complaints.Holiday,
    complaints.WorkingWeek,
    complaints.Zone,
    complaints.Area,
)
# Children first, so the rows can be deleted without tripping foreign keys.
SOCIAL_MODELS = (
    *COMPLAINTS_MODELS,
    Delivery,
    Intervention,
    SocialPerson,
    Household,
    Benefit,
    BenefitCategory,
    InterventionType,
)
# The social dashboard came later and shares the registry, so it goes first.
# They are people of the registry too.
JOBS_MODELS = (jobs.Application, jobs.Applicant, jobs.Offer, jobs.JobsSettings)
ECONOMIC_MODELS = (
    *JOBS_MODELS,
    *SOCIAL_MODELS,
    Assignment,
    ActorPerson,
    EconomicPerson,
    Actor,
    Tool,
    ToolSubcategory,
    ToolCategory,
    Sector,
    ActorType,
    Person,
)


def test_seed_demo_adds_the_economic_dashboard_to_an_older_demo_database():
    seed_demo()
    # A database seeded before the economic dashboard existed.
    with admin_session() as session, session.begin():
        for model in ECONOMIC_MODELS:
            session.execute(delete(model))
        for model in (DashboardGrant, MunicipalityDashboard):
            session.execute(
                delete(model).where(
                    model.dashboard_key.in_(["economic", "social", "complaints", "jobs"])
                )
            )
        session.execute(delete(DashboardStatus).where(DashboardStatus.dashboard_key == "jobs"))
    with platform_session() as db:
        noetinger_id = db.scalar(select(Municipality.id).where(Municipality.slug == "noetinger"))
        users_before = _count(db, User)
    with tenant_session(noetinger_id) as db:
        projects_before, variables_before = _count(db, Project), _count(db, Variable)

    changed = seed_demo()
    changed_again = seed_demo()

    assert (changed, changed_again) == (True, False)
    with platform_session() as db:
        assert _count(db, User) == users_before
    with tenant_session(noetinger_id) as db:
        assert (_count(db, Project), _count(db, Variable)) == (projects_before, variables_before)
        assert _count(db, Actor) >= 10
        assert _count(db, Person) >= _count(db, EconomicPerson) >= 10
        assert _count(db, SocialPerson) >= 12


def test_seeded_economic_summary_has_actors_people_and_assignments(client):
    seed_demo()
    login(client, "lectura@noetinger.test", DEMO_PASSWORD)

    summary = client.get("/api/dashboards/economic/summary").json()
    reports = client.get("/api/dashboards/economic/reports").json()

    assert summary["actors"]["total"] >= 10
    assert summary["people"]["total"] >= 10
    assert 0 < summary["actors"]["with_assignments"] < summary["actors"]["total"]
    assert 0 < summary["people"]["with_assignments"] < summary["people"]["total"]
    assert summary["tools"] >= 5
    assert summary["actor_tools"] and summary["person_tools"]
    assert len(reports["actors_by_type"]) >= 3
    assert len(reports["people_by_employment_status"]) >= 3
    last_year = client.get(
        "/api/dashboards/economic/summary", params={"year": summary["year"] - 1}
    ).json()
    assert last_year["assignments"] > 0


def test_seeded_economic_data_stays_inside_noetinger(client):
    seed_demo()
    login(client, "admin@comuna-demo.test", DEMO_PASSWORD)

    assert client.get("/api/dashboards/economic/actors").json() == {"items": [], "total": 0}
    assert client.get("/api/dashboards/economic/people").json() == {"items": [], "total": 0}
    assert client.get("/api/dashboards/economic/tools").json() == []


def test_seed_demo_adds_the_social_dashboard_to_an_older_demo_database():
    seed_demo()
    # A database seeded before the social dashboard existed.
    with admin_session() as session, session.begin():
        for model in (*JOBS_MODELS, *SOCIAL_MODELS):
            session.execute(delete(model))
        session.execute(delete(Person).where(Person.id.not_in(select(EconomicPerson.person_id))))
        for model in (DashboardGrant, MunicipalityDashboard):
            session.execute(
                delete(model).where(model.dashboard_key.in_(["social", "complaints", "jobs"]))
            )
        session.execute(delete(DashboardStatus).where(DashboardStatus.dashboard_key == "jobs"))
    with platform_session() as db:
        noetinger_id = db.scalar(select(Municipality.id).where(Municipality.slug == "noetinger"))
        users_before = _count(db, User)
    with tenant_session(noetinger_id) as db:
        before = [_count(db, model) for model in (Project, Variable, Actor, EconomicPerson)]

    changed = seed_demo()
    changed_again = seed_demo()

    assert (changed, changed_again) == (True, False)
    with platform_session() as db:
        assert _count(db, User) == users_before
    with tenant_session(noetinger_id) as db:
        assert [_count(db, model) for model in (Project, Variable, Actor, EconomicPerson)] == before
        assert _count(db, SocialPerson) >= 12


def test_seeded_social_summary_has_people_households_and_records(client):
    seed_demo()
    login(client, "lectura@noetinger.test", DEMO_PASSWORD)

    summary = client.get("/api/dashboards/social/summary").json()
    reports = client.get("/api/dashboards/social/reports").json()

    assert summary["people"] >= 12
    assert summary["households"] >= 4
    assert 0 < summary["people_with_deliveries"] < summary["people"]
    assert summary["deliveries"] >= 8 and summary["units"] > summary["deliveries"]
    assert summary["interventions"] >= 5
    assert len(summary["benefits"]) >= 3 and len(summary["intervention_types"]) >= 3
    assert len(reports["people_by_neighborhood"]) >= 3
    last_year = client.get(
        "/api/dashboards/social/summary", params={"year": summary["year"] - 1}
    ).json()
    assert last_year["deliveries"] > 0 and last_year["interventions"] > 0
    households = client.get("/api/dashboards/social/households").json()["items"]
    assert any(h["head"] for h in households) and all(h["member_count"] for h in households)


def test_seeded_social_people_share_the_registry_with_economic():
    seed_demo()

    with platform_session() as db:
        noetinger_id = db.scalar(select(Municipality.id).where(Municipality.slug == "noetinger"))
    with tenant_session(noetinger_id) as db:
        shared = db.scalar(
            select(func.count())
            .select_from(SocialPerson)
            .where(SocialPerson.person_id.in_(select(EconomicPerson.person_id)))
        )
        documents = db.scalars(select(Person.dni).where(Person.dni.is_not(None))).all()
        assert shared >= 2
        assert _count(db, SocialPerson) > shared
        assert len(documents) == len(set(documents))


def test_seeded_social_data_stays_inside_noetinger(client):
    seed_demo()
    login(client, "admin@comuna-demo.test", DEMO_PASSWORD)

    assert client.get("/api/dashboards/social/people").json() == {"items": [], "total": 0}
    assert client.get("/api/dashboards/social/households").json() == {"items": [], "total": 0}
    assert client.get("/api/dashboards/social/benefits").json() == []
    assert client.get("/api/dashboards/social/interventions").json() == {"items": [], "total": 0}


def test_seeded_noetinger_has_lights_in_every_dashboard(client):
    seed_demo()
    login(client, "admin@noetinger.test", DEMO_PASSWORD)

    overview = client.get("/api/overview").json()

    assert {section["dashboard_key"] for section in overview} == {
        "projects",
        "environment",
        "economic",
        "social",
        "procedures",
        "cabinet",
        "budget",
        "procurement",
        "surveys",
        "traffic",
        "jobs",
        "communication",
    }
    assert all(len(section["status"]) == 6 for section in overview)
    colors = {light["color"] for section in overview for light in section["status"]}
    assert colors == {"green", "yellow", "red"}


def test_seeded_lights_stay_inside_noetinger(client):
    seed_demo()
    login(client, "admin@comuna-demo.test", DEMO_PASSWORD)

    assert all(section["status"] == [] for section in client.get("/api/overview").json())


def test_seed_demo_adds_lights_to_an_older_demo_database_once():
    seed_demo()
    # A database seeded before status lights existed.
    with admin_session() as session, session.begin():
        session.execute(delete(DashboardStatus))

    changed = seed_demo()
    changed_again = seed_demo()

    assert (changed, changed_again) == (True, False)
    with admin_session() as session:
        assert _count(session, DashboardStatus) == 24


PROCEDURES_API = "/api/dashboards/procedures"


def test_seeded_procedures_inventory_shows_opportunities(client):
    seed_demo()
    login(client, "lectura@noetinger.test", DEMO_PASSWORD)

    summary = client.get(f"{PROCEDURES_API}/summary").json()
    opportunities = client.get(f"{PROCEDURES_API}/opportunities").json()

    assert summary["procedures"] >= 10
    assert 0 < summary["online"] < summary["procedures"]
    assert len(summary["top_requirements"]) == 10
    levels = [row["source"]["level"] for row in opportunities["sources"]]
    assert levels.count("municipal") >= 3
    assert {"provincial", "national"} <= set(levels)
    assert opportunities["without_source"]["procedures"] > 0
    inactive = client.get(f"{PROCEDURES_API}/procedures", params={"active": "false"}).json()
    assert inactive["total"] >= 1
    # A mix for the digitalization figures: some sign in with CiDi, some need paper.
    assert 0 < summary["cidi"] < summary["online"]
    assert 0 < summary["digital"] < summary["online"]
    counts = {row["level"]: row["count"] for row in summary["by_cidi_level"]}
    assert counts[1] and counts[2] and counts[None]
    held = [row for row in opportunities["sources"] if row["source"]["name"].startswith("CiDi")]
    assert [row["source"]["level"] for row in held] == ["provincial"]


def test_seeded_procedures_stay_inside_noetinger(client):
    seed_demo()
    login(client, "admin@comuna-demo.test", DEMO_PASSWORD)

    assert client.get(f"{PROCEDURES_API}/summary").json()["procedures"] == 0
    assert client.get(f"{PROCEDURES_API}/areas").json() == []


def test_seed_demo_adds_the_procedures_dashboard_to_an_older_demo_database():
    seed_demo()
    # A database seeded before the procedures dashboard existed.
    with admin_session() as session, session.begin():
        for model in (ProcedureRequirement, Procedure, Requirement, Source, Area):
            session.execute(delete(model))
        for model in (DashboardGrant, MunicipalityDashboard, DashboardStatus):
            session.execute(delete(model).where(model.dashboard_key == "procedures"))
    with admin_session() as session:
        lights_before = _count(session, DashboardStatus)

    changed = seed_demo()
    changed_again = seed_demo()

    assert (changed, changed_again) == (True, False)
    with admin_session() as session:
        assert _count(session, Procedure) >= 10
        assert _count(session, DashboardStatus) == lights_before + 6
        procedures_count = _count(session, Procedure)
    seed_demo()
    with admin_session() as session:
        assert _count(session, Procedure) == procedures_count


COMPLAINTS_API = "/api/dashboards/complaints"


def _noetinger_id():
    with platform_session() as db:
        return db.scalar(select(Municipality.id).where(Municipality.slug == "noetinger"))


def test_seeded_noetinger_has_a_year_of_indicator_history_and_targets(client):
    seed_demo()
    today = date.today()
    login(client, "admin@noetinger.test", DEMO_PASSWORD)

    for section in client.get("/api/overview").json():
        for indicator in section["indicators"]:
            values = [point["value"] for point in indicator["series"]]
            if indicator["key"] == "procurement.open_share" and (today.month, today.day) < (1, 10):
                # Nothing has been bought yet this year: there is no share of it.
                values.pop()
            assert all(value is not None for value in values), indicator["key"]
            assert indicator["last_year_value"] is not None, indicator["key"]
    evolution = {
        item["key"]: item for item in client.get("/api/dashboards/projects/evolution").json()
    }
    delayed = evolution["projects.delayed"]
    # Met, so an administrator can tighten it and watch it be missed.
    assert delayed["target"] is not None and delayed["on_track"] is True
    assert any(item["on_track"] is False for item in evolution.values())
    with admin_session() as session:
        years = set(session.scalars(select(IndicatorTarget.year)))
    assert years == {today.year - 1, today.year}
    assert client.get("/api/overview/combined").json()


def test_seeded_history_stays_inside_noetinger(client):
    seed_demo()
    login(client, "admin@comuna-demo.test", DEMO_PASSWORD)

    evolution = client.get("/api/dashboards/projects/evolution").json()

    assert all(item["previous_value"] is None for item in evolution)
    assert all(item["target"] is None for item in evolution)


def test_seed_demo_adds_indicator_history_to_an_older_demo_database_once():
    seed_demo()
    with admin_session() as session:
        counts = _count(session, IndicatorSnapshot), _count(session, IndicatorTarget)
    # A database seeded before indicators had history.
    with admin_session() as session, session.begin():
        session.execute(delete(IndicatorSnapshot))
        session.execute(delete(IndicatorTarget))

    changed = seed_demo()
    changed_again = seed_demo()

    assert (changed, changed_again) == (True, False)
    with admin_session() as session:
        assert (_count(session, IndicatorSnapshot), _count(session, IndicatorTarget)) == counts


def test_seed_demo_adds_the_history_of_what_was_enabled_or_added_after_the_first_seed():
    seed_demo()
    with admin_session() as session:
        counts = _count(session, IndicatorSnapshot), _count(session, IndicatorTarget)
        projects_rows = session.scalar(
            select(func.count())
            .select_from(IndicatorSnapshot)
            .where(IndicatorSnapshot.dashboard_key == "projects")
        )
    # A dashboard whose closed months were never recorded, as when it was enabled later.
    with admin_session() as session, session.begin():
        session.execute(
            delete(IndicatorSnapshot).where(IndicatorSnapshot.dashboard_key == "budget")
        )
        session.execute(delete(IndicatorTarget).where(IndicatorTarget.dashboard_key == "budget"))
        # And an indicator that a catalogue gained later, in a dashboard that had its history.
        session.execute(
            delete(IndicatorSnapshot).where(
                IndicatorSnapshot.indicator_key == "projects.plan_progress"
            )
        )
        session.execute(
            delete(IndicatorTarget).where(IndicatorTarget.indicator_key == "projects.plan_progress")
        )

    changed = seed_demo()
    changed_again = seed_demo()

    assert (changed, changed_again) == (True, False)
    with admin_session() as session:
        assert (_count(session, IndicatorSnapshot), _count(session, IndicatorTarget)) == counts
        # What other dashboards already had is not recorded twice.
        assert (
            session.scalar(
                select(func.count())
                .select_from(IndicatorSnapshot)
                .where(IndicatorSnapshot.dashboard_key == "projects")
            )
            == projects_rows
        )


def test_seeded_dashboards_report_only_indicators_of_their_catalogue():
    seed_demo()

    with tenant_session(_noetinger_id()) as db:
        context = system_context(db, _noetinger_id())
        for module in registry.all_modules():
            if module.key == "maps":
                continue
            reported = module.get_summary(context, date.today())
            assert reported, module.key
            for indicator in reported:
                definition = module.indicator(indicator.key)
                assert definition is not None, indicator.key
                assert definition.unit == indicator.unit, indicator.key


def test_seeded_noetinger_has_closed_reports_and_a_public_page_with_nothing_else_chosen(client):
    seed_demo()
    today = date.today()
    login(client, "admin@noetinger.test", DEMO_PASSWORD)

    reports = client.get("/api/reports").json()
    last_month = shift(month_of(today), -1)

    closed = {(r["year"], r["month"]) for r in reports if r["status"] == "closed"}
    assert closed == {shift(month_of(today), -ago) for ago in (2, 3, 4)}
    assert last_month not in {(r["year"], r["month"]) for r in reports}
    assert sorted(r["status"] for r in reports if r["version"] == 2) == ["closed"]
    assert not any(r["published"] for r in reports)
    publication = client.get("/api/publication").json()
    assert (publication["enabled"], publication["slug"]) == (True, "noetinger")
    published = [d["key"] for d in publication["dashboards"] if d["published"]]
    assert published == ["projects", "social"]
    assert not any(i["published"] for d in publication["dashboards"] for i in d["indicators"])
    page = client.get("/api/public/noetinger").json()
    assert [d["key"] for d in page["dashboards"]] == ["projects", "social"]
    assert (page["indicators"], page["reports"], page["contents"]) == ([], [], {})


def test_seeded_budgets_are_balanced_and_one_project_is_charged_to_a_line(client):
    seed_demo()
    login(client, "lectura@noetinger.test", DEMO_PASSWORD)
    api = "/api/dashboards/budget"
    today = date.today()

    last_year, this_year = (
        client.get(f"{api}/summary", params={"year": year}).json()
        for year in (today.year - 1, today.year)
    )

    for summary in (last_year, this_year):
        assert summary["expenses"]["approved"] == summary["resources"]["approved"] != "0.00"
        assert len(summary["by_area"]) == 8
        assert all(area["id"] for area in summary["by_area"])
    assert last_year["last_loaded_month"] == 12
    # The month going on is not loaded yet.
    assert this_year["last_loaded_month"] == (today.month - 1 or None)
    assert 0.85 < last_year["expenses"]["executed_ratio"] < 1
    charged = [
        project["budget_line"]["label"]
        for project in client.get("/api/dashboards/projects/projects").json()
        if project["budget_line"]
    ]
    assert charged == [f"01.20.03 · Pavimentación de calles ({today.year})"]
    # The other municipality has the dashboard and nothing in it, to try loading a file.
    login(client, "admin@comuna-demo.test", DEMO_PASSWORD)
    assert client.get(f"{api}/budgets").json() == []


def test_the_sample_files_share_no_line_with_the_demo_budget():
    """Loaded by mistake in Noetinger, they must not replace its amounts with another's."""
    seed_demo()
    sample = (REPOSITORY / "backend/tests/imports/files/budget_execution.csv").read_text(
        "utf-8-sig"
    )
    codes = {row.split(";")[0] for row in sample.splitlines()[1:]}

    with tenant_session(_noetinger_id()) as db:
        demo = set(db.scalars(select(BudgetLine.code)))

    assert len(codes) == 11 and len(demo) == 29
    assert codes & demo == set()


def test_seeded_purchases_are_in_every_state_and_valid_open_data(client):
    seed_demo()
    login(client, "admin@noetinger.test", DEMO_PASSWORD)
    api = "/api/dashboards/procurement"

    rows = client.get(f"{api}/tenders", params={"limit": 200}).json()["items"]
    tenders = [client.get(f"{api}/tenders/{row['id']}").json() for row in rows]
    package = client.get(f"{api}/export/releases.json").json()
    summary = client.get(f"{api}/summary").json()

    assert {row["status"] for row in rows} == {
        "planning",
        "planned",
        "active",
        "cancelled",
        "unsuccessful",
        "complete",
    }
    assert {row["method"] for row in rows} == {"open", "selective", "limited", "direct"}
    assert_package(package)
    count = len(rows)
    assert len(package["releases"]) == count >= 15
    # Loaded by the routes, they would be the same: the next number follows.
    body = {"title": "Otra", "year": date.today().year, "method": "open", "category": "goods"}
    assert client.post(f"{api}/tenders", json=body).json()["number"] == count + 1
    # There is always something to look at: a call about to close, a proposal, a late delivery.
    assert [call["title"] for call in summary["closing"]] == [
        "Luminarias LED para el barrio Norte",
        "Recolección y disposición de residuos",
    ]
    assert summary["overdue_milestones"] == 1
    pending = [t for t in tenders if any(award["status"] == "pending" for award in t["awards"])]
    assert [tender["title"] for tender in pending] == ["Camioneta para la guardia urbana"]
    [linked] = [tender for tender in tenders if tender["project"]]
    assert linked["project"]["label"] == "Pavimentación de la calle San Martín"
    assert linked["budget_line"]["label"].startswith("01.20.03 · Pavimentación de calles")
    # One supplier is a person: only whoever opens the registry knows who.
    assert "Tornería Giménez" in {s["name"] for row in rows for s in row["suppliers"]}
    assert "Giménez" not in json.dumps(package, ensure_ascii=False)
    histories = [
        client.get(f"{api}/tenders/{row['id']}/history", params={"limit": 200}).json()["items"]
        for row in rows
    ]
    assert all(events[-1]["action"] == "created" for events in histories)


def test_seeded_comuna_demo_has_no_reports_and_no_public_page(client):
    seed_demo()
    login(client, "admin@comuna-demo.test", DEMO_PASSWORD)

    assert client.get("/api/reports").json() == []
    assert client.get("/api/publication").json()["enabled"] is False
    assert client.get("/api/public/comuna-demo").status_code == 404


def test_seed_demo_adds_reports_and_the_public_page_to_an_older_demo_database_once():
    seed_demo()
    with admin_session() as session, session.begin():
        for model in (PublicSite, MonthlyReport, PublishedDashboard, PublicSettings):
            session.execute(delete(model))

    changed = seed_demo()
    changed_again = seed_demo()

    assert (changed, changed_again) == (True, False)
    with admin_session() as session:
        assert _count(session, MonthlyReport) == 4
        assert _count(session, PublicSite) == 1


def _registry_people() -> list[tuple[str, str, str | None]]:
    with admin_session() as session:
        return list(session.execute(select(Person.first_name, Person.last_name, Person.dni)))


def _mentions(text: str, people) -> list[str]:
    """Names, in either order, and document numbers, with or without thousands dots."""
    found = []
    lowered = text.lower()
    for first, last, dni in people:
        for name in (f"{first} {last}", f"{last} {first}", f"{last}, {first}"):
            if name.lower() in lowered:
                found.append(name)
        if dni and (dni in text or f"{int(dni):,}".replace(",", ".") in text):
            found.append(dni)
    return found


def test_nothing_published_or_reported_names_anyone_of_the_people_registry(client):
    seed_demo()
    login(client, "admin@noetinger.test", DEMO_PASSWORD)
    people = _registry_people()
    assert len(people) > 20
    # Everything that can be published, and last month's report.
    for dashboard in client.get("/api/publication").json()["dashboards"]:
        client.put(f"/api/publication/dashboards/{dashboard['key']}", json={"published": True})
        for indicator in dashboard["indicators"]:
            client.put(f"/api/publication/indicators/{indicator['key']}", json={"published": True})
        for item in (item for group in dashboard["item_groups"] for item in group["items"]):
            url = f"/api/publication/dashboards/{dashboard['key']}/items/{item['key']}"
            assert client.put(url, json={"published": True}).status_code == 200, item
    year, month = shift(month_of(date.today()), -1)
    report = client.post(
        f"/api/reports/{year}/{month}/close", json={"comments": {"social": "Mes tranquilo."}}
    ).json()
    assert (
        client.put(f"/api/reports/{report['id']}/publication", json={"published": True}).status_code
        == 204
    )
    anonymous = TestClient(client.app)

    page = anonymous.get("/api/public/noetinger")
    public_pdf = anonymous.get(f"/api/public/noetinger/reports/{year}/{month}").content
    internal_pdf = client.get(f"/api/reports/{report['id']}/pdf").content

    assert len(page.json()["indicators"]) > 15
    assert len(page.json()["contents"]["budget"]["budgets"]) == 2
    assert len(page.json()["contents"]["procurement"]["tenders"]) >= 14
    dataset = client.get("/api/public/noetinger/datasets/procurement-ocds")
    assert_package(dataset.json())
    for name, document in (
        ("public page", page.text),
        ("open data", dataset.text),
        ("public report", _pdf_text(public_pdf)),
        ("internal report", _pdf_text(internal_pdf)),
    ):
        assert _mentions(document, people) == [], name


def _pdf_text(data: bytes) -> str:
    return "\n".join(page.extract_text() for page in pypdf.PdfReader(io.BytesIO(data)).pages)


def test_catalogue_names_match_the_web_apps_texts():
    seed_demo()
    locale = json.loads((REPOSITORY / "frontend/src/locales/es-AR.json").read_text())
    for module in registry.all_modules():
        assert module.name == locale[module.key]["title"], module.key
        for definition in module.indicators:
            assert definition.name == locale["overview"]["indicators"][definition.key]


def test_seeded_complaints_wait_for_the_operator_in_noetinger(client):
    seed_demo()

    with platform_session() as db:
        enabled = {
            (row.municipality_id, row.dashboard_key)
            for row in db.scalars(select(MunicipalityDashboard))
        }
        commune_id = db.scalar(select(Municipality.id).where(Municipality.slug == "comuna-demo"))
    assert (_noetinger_id(), "complaints") not in enabled
    assert (commune_id, "complaints") in enabled
    login(client, "admin@noetinger.test", DEMO_PASSWORD)
    assert client.get(f"{COMPLAINTS_API}/complaints").status_code == 403
    with tenant_session(_noetinger_id()) as db:
        count = _count(db, complaints.Complaint)
        states = set(db.scalars(select(complaints.Complaint.state)))
        identified = db.scalar(
            select(func.count()).where(complaints.Complaint.person_id.is_not(None))
        )
        retired = db.scalar(
            select(func.count()).where(complaints.ComplaintType.is_active.is_(False))
        )
    assert count >= 300
    assert states == {
        "received",
        "assigned",
        "in_progress",
        "waiting",
        "resolved",
        "closed",
        "rejected",
        "reopened",
    }
    assert 0 < identified < count
    assert retired == 1


def test_seeded_complaints_give_a_year_of_analysis_once_enabled(client):
    seed_demo()
    with admin_session() as session, session.begin():
        session.add(
            MunicipalityDashboard(municipality_id=_noetinger_id(), dashboard_key="complaints")
        )
    login(client, "admin@noetinger.test", DEMO_PASSWORD)

    summary = client.get(f"{COMPLAINTS_API}/summary").json()
    queues = client.get(f"{COMPLAINTS_API}/queues").json()
    overview = client.get("/api/overview").json()

    assert summary["totals"]["received"] >= 300
    assert 0.3 < summary["totals"]["on_time_ratio"] < 0.9
    assert len(summary["monthly"]) == 12
    assert all(month["received"] > 0 and month["resolved"] > 0 for month in summary["monthly"])
    assert len(summary["by_type"]) >= 10 and len(summary["by_area"]) >= 5
    medians = {row["median_days"] for row in summary["by_type"]}
    assert len(medians) > 3
    backlog = summary["backlog"]
    assert backlog["open"] > 0 and backlog["overdue"] > 0 and backlog["paused"] > 0
    assert summary["repeated"] and len(summary["top_zones"]) == 6
    assert sum(queue["open"] for queue in queues) == backlog["open"]
    section = next(s for s in overview if s["dashboard_key"] == "complaints")
    assert [i["key"] for i in section["indicators"]] == [
        "complaints.open",
        "complaints.overdue",
        "complaints.on_time_ratio",
        "complaints.median_resolution_days",
    ]
    assert len(section["status"]) == 6
    lucia = client.get(f"{COMPLAINTS_API}/people/lookup", params={"dni": "33123456"}).json()
    assert lucia["person"]["full_name"] == "Fernández, Lucía"


def test_the_plan_of_the_demo_is_measured_and_not_published(client):
    seed_demo()
    login(client, "admin@noetinger.test", DEMO_PASSWORD)
    base = "/api/dashboards/projects"
    [term] = client.get(f"{base}/terms").json()
    plan = client.get(f"{base}/plan", params={"term_id": term["id"]}).json()
    objectives = [row for axis in plan["axes"] for row in axis["objectives"]]
    assert 0 < plan["progress"] < 100 and plan["unmeasured"] == 0
    assert len(objectives) == 6 and all(row["description"] for row in objectives)
    digital = next(row for row in objectives if row["name"].startswith("Digitalizar"))
    measures = client.get(f"{base}/objectives/{digital['id']}").json()["measures"]
    assert [m["indicator_key"] for m in measures] == ["procedures.online_ratio"]
    assert measures[0]["progress"] is not None
    assert "projects" not in client.get("/api/public/noetinger").json()["contents"]


def test_the_surveys_of_the_demo_have_a_history_and_one_can_be_answered(client):
    seed_demo()
    shown = client.get(f"/api/public/noetinger/surveys/{seed_surveys.OPEN_CODE}").json()
    assert len(shown["questions"]) == 6 and len(shown["zones"]) == 5
    assert [one["code"] for one in client.get("/api/public/noetinger/surveys").json()] == [
        seed_surveys.OPEN_CODE
    ]

    login(client, "admin@noetinger.test", DEMO_PASSWORD)
    listed = client.get("/api/dashboards/surveys/surveys").json()["items"]
    assert {one["state"] for one in listed} == {"draft", "open", "closed"}
    closed = next(one for one in listed if one["responses"] == 140)
    results = client.get(f"/api/dashboards/surveys/surveys/{closed['id']}/results").json()
    assert results["enough"] and len(results["zones"]) == 6
    assert any(zone["responses"] is None for zone in results["zones"])
    assert any(zone["responses"] is not None for zone in results["zones"])
    evolution = client.get("/api/dashboards/surveys/evolution").json()
    cleaning = next(one for one in evolution if one["key"] == "surveys.satisfied_cleaning")
    assert cleaning["target"] == 0.6
    assert sum(point["value"] is not None for point in cleaning["series"]) >= 10


def test_the_residents_form_of_the_demo_works_once_the_dashboard_is_enabled(client):
    seed_demo()
    form = "/api/public/noetinger/complaints"
    assert client.get(form).status_code == 404
    with admin_session() as session, session.begin():
        session.add(
            MunicipalityDashboard(municipality_id=_noetinger_id(), dashboard_key="complaints")
        )

    shown = client.get(form).json()
    assert shown["is_open"] and shown["notice"] and shown["bounds"]
    assert len(shown["types"]) == len(seed_complaints.TYPES)
    followed = client.get(
        f"{form}/tracking", headers={"X-Tracking-Code": seed_complaints.TRACKING_CODE}
    ).json()
    assert followed["state"] == "waiting" and followed["steps"][-1]["message"]

    login(client, "admin@noetinger.test", DEMO_PASSWORD)
    listed = f"{COMPLAINTS_API}/complaints"
    total, web = (
        client.get(listed, params=query).json()["total"] for query in ({}, {"origin": "web"})
    )
    assert 0.05 < web / total < 0.4
    zones = client.get(f"{COMPLAINTS_API}/geo/complaints/zones").json()["zones"]
    assert {zone["zone"]["name"] for zone in zones if zone["values"]["complaints"]} == {
        "Centro",
        "Norte",
        "Sur",
        "Oeste",
    }


def test_seeded_complaints_stay_inside_noetinger(client):
    seed_demo()
    login(client, "admin@comuna-demo.test", DEMO_PASSWORD)

    listed = client.get(f"{COMPLAINTS_API}/complaints").json()
    types = client.get(f"{COMPLAINTS_API}/types").json()

    assert listed["total"] == 4
    assert {item["area"]["name"] for item in listed["items"]} == {"Servicios Públicos"}
    assert {t["name"] for t in types} == {"Luminaria apagada", "Camino rural intransitable"}
    assert client.get(f"{COMPLAINTS_API}/calendar").json()["holidays"] == []


def test_seed_demo_adds_the_complaints_to_an_older_demo_database_once():
    seed_demo()
    # A database seeded before the complaints dashboard existed.
    with admin_session() as session, session.begin():
        for model in COMPLAINTS_MODELS:
            session.execute(delete(model))
        session.execute(
            delete(DashboardStatus).where(DashboardStatus.dashboard_key == "complaints")
        )
        for model in (DashboardGrant, MunicipalityDashboard):
            session.execute(delete(model).where(model.dashboard_key == "complaints"))
    with tenant_session(_noetinger_id()) as db:
        projects_before, people_before = _count(db, Project), _count(db, Person)

    changed = seed_demo()
    changed_again = seed_demo()

    assert (changed, changed_again) == (True, False)
    with tenant_session(_noetinger_id()) as db:
        assert _count(db, Project) == projects_before
        # Complainants already in the registry are reused, not loaded twice.
        assert _count(db, Person) == people_before
        assert _count(db, complaints.Complaint) >= 300


CABINET_API = "/api/dashboards/cabinet"


def test_seeded_cabinet_has_closed_meetings_with_linked_commitments(client):
    seed_demo()
    login(client, "lectura@noetinger.test", DEMO_PASSWORD)

    meetings = client.get(f"{CABINET_API}/meetings").json()
    commitments = client.get(f"{CABINET_API}/commitments").json()["items"]
    summary = client.get(f"{CABINET_API}/summary").json()

    assert meetings["total"] == 3 and all(m["closed"] for m in meetings["items"])
    linked = [c["subject"] for c in commitments if c["subject"]]
    assert {s["kind"] for s in linked} == {"project", "month"}
    assert {s["color"] for s in linked if s["kind"] == "month"} == {"red"}
    assert all(s["access"] == "visible" for s in linked)
    assert all(count > 0 for count in summary["by_state"].values())
    assert [c["times_postponed"] for c in summary["most_postponed"]] == [2, 1]
    assert 0 < summary["on_time_share"] < 1


def test_seeded_minutes_tell_what_was_true_at_each_meeting(client):
    seed_demo()
    login(client, "admin@noetinger.test", DEMO_PASSWORD)
    latest, middle, first = client.get(f"{CABINET_API}/meetings").json()["items"]

    def minutes(meeting):
        return client.get(f"{CABINET_API}/meetings/{meeting['id']}/minutes.html").text

    assert "venían de reuniones anteriores" not in minutes(first)
    assert "vencido" not in minutes(first)
    assert "postergado una vez" in minutes(middle)
    # Delivered before the second meeting, so it never reached it.
    assert "ejecución presupuestaria del trimestre" not in minutes(middle)
    assert "postergado 2 veces" in minutes(latest)


def test_seeded_noetinger_can_prepare_its_next_meeting(client):
    seed_demo()
    login(client, "admin@noetinger.test", DEMO_PASSWORD)

    today = date.today().isoformat()
    answer = client.get(f"{CABINET_API}/agenda-proposal", params={"date": today}).json()

    sources = [(p["source"], p["carried"]) for p in answer["proposals"]]
    assert sources == [
        ("light", False),
        ("light", False),
        ("light", False),
        ("commitment", False),
        ("commitment", False),
        ("manual", True),
    ]
    assert answer["to_carry_over"] == 4


def test_seeded_cabinet_stays_inside_noetinger(client):
    seed_demo()
    login(client, "admin@comuna-demo.test", DEMO_PASSWORD)

    assert client.get(f"{CABINET_API}/meetings").json() == {"items": [], "total": 0}
    assert client.get(f"{CABINET_API}/commitments").json() == {"items": [], "total": 0}


# Children first, as the rest of the tables a reset would empty.
CABINET_MODELS = (CommitmentEntry, Carryover, Taken, Attendee, AgendaItem, Commitment, Meeting)


def _forget_cabinet() -> None:
    """Leave the database as seeded before the cabinet dashboard existed."""
    with admin_session() as session, session.begin():
        for model in CABINET_MODELS:
            session.execute(delete(model))
        for model in (DashboardGrant, MunicipalityDashboard, DashboardStatus):
            session.execute(delete(model).where(model.dashboard_key == "cabinet"))


def test_seed_demo_adds_the_cabinet_dashboard_to_an_older_demo_database():
    seed_demo()
    _forget_cabinet()

    assert (seed_demo(), seed_demo()) == (True, False)

    with admin_session() as session:
        assert (_count(session, Meeting), _count(session, Taken)) == (3, 8)


def test_seed_demo_adds_the_cabinet_to_a_demo_database_that_lost_its_projects():
    seed_demo()
    _forget_cabinet()
    with admin_session() as session, session.begin():
        for project in session.scalars(select(Project)).unique():
            project.name = f"{project.name} (renombrado)"

    assert seed_demo() is True

    with admin_session() as session:
        assert _count(session, Taken) == 8


def test_seeded_people_have_commitments_outside_meetings_and_news_about_them(client):
    seed_demo()
    seen = {}
    for name in ("admin", "carga", "lectura", "sinacceso"):
        login(client, f"{name}@noetinger.test", DEMO_PASSWORD)
        rows = client.get("/api/notifications").json()
        seen[name] = [
            (row["description"], row["state"], [news["kind"] for news in row["news"]])
            for row in rows["mine"] + rows["others"]
            if row["description"] in {row[0] for row in INFORMAL_COMMITMENTS}
        ]

    note, suppliers, photos, hall = (row[0] for row in INFORMAL_COMMITMENTS)
    assert seen == {
        "admin": [(hall, "done", ["done"]), (note, "open", []), (photos, "open", [])],
        "carga": [
            (suppliers, "overdue", []),
            (note, "open", ["assigned"]),
            (hall, "done", ["done"]),
            (photos, "open", []),
        ],
        "lectura": [(photos, "open", ["assigned"]), (note, "open", [])],
        "sinacceso": [],
    }


def test_seed_demo_adds_informal_commitments_to_an_older_demo_database_once():
    seed_demo()
    with admin_session() as session, session.begin():
        session.execute(delete(Commitment).where(Commitment.source.is_(None)))

    assert (seed_demo(), seed_demo()) == (True, False)

    with admin_session() as session:
        assert _count(session, Commitment) == 8 + len(INFORMAL_COMMITMENTS)


def test_seed_demo_survives_a_demo_database_that_lost_the_people_who_give_commitments():
    seed_demo()
    with admin_session() as session, session.begin():
        session.execute(delete(Commitment).where(Commitment.source.is_(None)))
        reader = session.scalar(select(User).where(User.email == "lectura@noetinger.test"))
        reader.email = "otra@noetinger.test"

    assert seed_demo() is False


@pytest.mark.parametrize("day", range(1, 29))
@pytest.mark.parametrize("hour", [0, 9, 20])
def test_the_demo_always_has_a_complaint_nobody_has_looked_at_yet(day, hour):
    # The simulation depends on the moment it runs: on some days every case had moved on.
    now = datetime(2026, 11, day, hour, 30, tzinfo=LOCAL_TIMEZONE)
    start = date(2025, 12, 1)

    plans = seed_complaints.plan_complaints(
        Calendar(holidays=frozenset()),
        start,
        now,
        seed_complaints.TARGET_COMPLAINTS,
        random.Random(seed_complaints.SEED),
    )

    untouched = [plan for plan in plans if not [step for step in plan.steps if step[0] <= now]]
    assert untouched
    assert all(plan.received <= now for plan in plans)


def test_seeded_noetinger_has_zones_and_located_records(client):
    seed_demo()
    login(client, "admin@noetinger.test", DEMO_PASSWORD)

    names = [zone["name"] for zone in client.get("/api/zones").json()]
    projects = client.get("/api/dashboards/projects/geo/projects/zones").json()
    actors = client.get("/api/dashboards/economic/geo/actors/zones").json()
    crossing = client.get(
        "/api/dashboards/projects/projects", params={"status": "in_progress"}
    ).json()

    assert names == ["Centro", "Norte", "Oeste", "Parque industrial", "Sur"]
    assert client.get("/api/admin/zones/overlaps").json() == []
    for breakdown in (projects, actors):
        assert sum(row["values"][breakdown["metrics"][0]["key"]] for row in breakdown["zones"]) > 0
    # Something to review of each kind.
    assert projects["outside"]["values"]["projects"] == 1
    assert actors["outside"]["values"]["actors"] == actors["unlocated"]["values"]["actors"] == 1
    assert any(len(project["zones"]) == 2 for project in crossing)


def test_seeded_zones_show_a_viewer_counts_and_hide_the_small_ones(client):
    seed_demo()
    login(client, "lectura@noetinger.test", DEMO_PASSWORD)

    body = client.get("/api/dashboards/social/geo/households/zones").json()

    assert {row["zone"]["name"]: row["values"]["households"] for row in body["zones"]} == {
        "Centro": None,
        "Norte": 6,
        "Oeste": None,
        "Parque industrial": None,
        "Sur": 7,
    }


def test_seed_demo_adds_the_zones_to_an_older_demo_database_once():
    seed_demo()
    with admin_session() as session, session.begin():
        session.execute(delete(Zone))
        session.execute(update(Actor).values(location=None))
        # Tried out by somebody: neither stops the rest.
        session.execute(delete(ActorPerson))
        session.execute(delete(Assignment))
        session.execute(delete(Actor).where(Actor.name == "Panadería La Espiga"))

    assert seed_demo() is True
    assert seed_demo() is False
    with admin_session() as session:
        located = select(func.count()).select_from(Actor).where(Actor.location.is_not(None))
        assert session.scalar(located) == 10
        assert _count(session, Zone) == 5
        # Norte had another boundary last year.
        assert _count(session, ZoneVersion) == 6


def test_seeded_zones_stay_inside_noetinger(client):
    seed_demo()
    login(client, "admin@comuna-demo.test", DEMO_PASSWORD)

    assert client.get("/api/zones").json() == []
    for path in ("projects/geo/projects", "economic/geo/actors", "social/geo/households"):
        found = client.get(
            f"/api/dashboards/{path}/features", params={"bbox": "-180,-90,180,90", "zoom": 3}
        ).json()
        assert found["total"] == 0


# Official sources and notices to residents


def test_the_demo_says_where_noetinger_is_and_only_noetinger(client):
    seed_demo()
    login(client, "admin@noetinger.test", DEMO_PASSWORD)
    noetinger = client.get("/api/admin/settings").json()
    client.post("/api/auth/logout")
    login(client, "admin@comuna-demo.test", DEMO_PASSWORD)
    commune = client.get("/api/admin/settings").json()

    assert (noetinger["idecor_key"], noetinger["conae_layer"]) == (
        "360124",
        "Localidades:Cordoba_Noetinger_2023",
    )
    assert (commune["idecor_key"], commune["conae_layer"]) == (None, None)


def test_the_demo_counts_its_records_in_past_years_too(client):
    """They were loaded with the zones, not on the day the demo is."""
    seed_demo()
    login(client, "admin@noetinger.test", DEMO_PASSWORD)
    last_year = date.today().year - 1

    for record in ("projects/geo/projects", "economic/geo/actors", "social/geo/households"):
        url = f"/api/dashboards/{record}/zones"
        past = client.get(url, params={"as_of": f"{last_year}-12-31"}).json()
        first = past["metrics"][0]["key"]
        assert past["boundaries_as_of"] == f"{last_year}-12-31"
        assert int(past["total"]["values"][first]) > 0, record


def test_the_commune_tells_its_residents_through_cidi_and_noetinger_does_not(client):
    seed_demo()
    login(client, "admin@comuna-demo.test", DEMO_PASSWORD)
    commune = client.get("/api/admin/settings/notices").json()
    client.post("/api/auth/logout")
    login(client, "admin@noetinger.test", DEMO_PASSWORD)
    noetinger = client.get("/api/admin/settings/notices").json()

    assert (commune["resident_notice_channel"], commune["missing"]) == ("cidi_then_email", [])
    assert commune["adhesion_state"] == "approved"
    # No secret: there is no key to encrypt one with.
    assert commune["secrets"] == []
    assert noetinger["resident_notice_channel"] == "email"


def test_two_residents_of_noetinger_have_a_made_up_cuil():
    seed_demo()
    with admin_session() as session:
        found = session.scalars(select(Person).where(Person.cuil.is_not(None))).all()
        municipalities = {person.municipality_id for person in found}

    assert len(found) == 2 and len(municipalities) == 1
    for person in found:
        assert cuil_check_digit(person.cuil[:10]) == int(person.cuil[10])
        assert person.cuil[2:10] == person.dni.zfill(8)


def test_what_the_demo_adds_to_older_databases_is_added_once():
    seed_demo()
    with admin_session() as session, session.begin():
        session.execute(delete(CidiConnectionValue))
        session.execute(delete(CidiConnection))
        session.execute(delete(MunicipalitySettings))
        session.execute(update(Person).values(cuil=None))

    assert (seed_demo(), seed_demo()) == (True, False)
    with admin_session() as session:
        assert len(session.scalars(select(Person).where(Person.cuil.is_not(None))).all()) == 2
        assert _count(session, CidiConnectionValue) == 3


def test_a_demo_without_its_second_municipality_has_no_notices_to_set_up():
    seed_demo()
    with admin_session() as session, session.begin():
        commune = session.scalar(select(Municipality).where(Municipality.slug == "comuna-demo"))
        commune.slug = "otra"
        session.execute(update(Person).values(cuil=None))

    assert seed_demo() is False


def test_seeded_transparency_is_loaded_and_not_published(client):
    seed_demo()
    login(client, "carga@noetinger.test", DEMO_PASSWORD)

    found = client.get("/api/transparency").json()

    states = {d["key"]: (d["rows"], d["published"]) for d in found["datasets"]}
    assert states == {
        "nomina-de-funcionarios": (7, False),
        "escala-salarial": (6, False),
        "ordenanza-presupuestaria": (2, False),
        "ordenanza-tarifaria": (1, False),
    }
    # Something to do in the demo.
    pending = [p["code"] for d in found["datasets"] for p in d["pending"]]
    assert pending == ["missing_year"]
    assert all(row["basic_salary"] for row in client.get("/api/transparency/staff").json()["rows"])
    document = client.get(f"/api/transparency/ordinances/budget/{date.today().year}/file")
    assert document.content.startswith(b"%PDF-")
    # Loading the demo again adds nothing.
    assert seed_demo() is False


def test_the_traffic_and_the_jobs_of_the_demo_have_something_to_show(client):
    seed_demo()
    login(client, "carga@noetinger.test", DEMO_PASSWORD)
    year = date.today().year

    summary = client.get("/api/dashboards/traffic/summary", params={"year": year - 1}).json()
    incidents = client.get("/api/dashboards/traffic/incidents").json()
    zones = client.get("/api/dashboards/traffic/geo/incidents/zones").json()
    jobs_now = client.get("/api/dashboards/jobs/summary").json()
    offers = client.get("/api/dashboards/jobs/offers").json()["items"]

    assert summary["totals"]["incidents"] > 20 and summary["fines"] > 500
    assert summary["by_kind"][0]["incidents"] > 5 and len(summary["by_infraction"]) == 6
    # Some are still to be placed on the map, and one was outside every zone.
    assert incidents["total"] == 75
    assert any(row["values"]["incidents"] for row in zones["zones"])
    assert jobs_now["open_offers"] == 2 and jobs_now["expired"] == 1
    assert {offer["state"] for offer in offers} == {"open", "expired", "filled", "closed"}
    assert client.get("/api/dashboards/jobs/applicants").json()["total"] == 12


def test_the_communication_of_the_demo_has_posts_and_achievements_to_tell(client):
    seed_demo()
    login(client, "carga@noetinger.test", DEMO_PASSWORD)
    base = "/api/dashboards/communication"

    accounts = client.get(f"{base}/accounts").json()
    posts = client.get(f"{base}/posts", params={"limit": 50}).json()
    year = client.get(f"{base}/achievements", params={"year": date.today().year}).json()
    summary = client.get(f"{base}/summary").json()

    assert sorted(account["kind"] for account in accounts) == [
        "mayor",
        "municipality",
        "municipality",
    ]
    assert 30 <= posts["total"] <= 60
    assert all(post["reach"] is not None for post in posts["items"])
    assert sum(summary["monthly"]) > 0 and len(summary["accounts"]) == 3
    # Some are told already; the rest wait to be told.
    assert {item["state"] for item in year} >= {"told"}
    # The other municipality sees nothing of it.
    client.post("/api/auth/logout")
    login(client, "admin@comuna-demo.test", DEMO_PASSWORD)
    assert client.get(f"{base}/posts").json()["total"] == 0
