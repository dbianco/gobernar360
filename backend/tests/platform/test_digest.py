"""The weekly digest: one email a week with what changed, for whoever the municipality chose."""

from datetime import date, datetime, timedelta

import pytest

from gobernar360.core.db import tenant_session
from gobernar360.dashboards import registry
from gobernar360.platform import digest, notifications
from gobernar360.platform.access import system_context
from gobernar360.platform.clock import LOCAL_TIMEZONE
from gobernar360.platform.models import (
    DashboardStatus,
    Municipality,
    MunicipalitySettings,
)
from tests.complaints.factories import Setup
from tests.factories import (
    admin_session,
    emails_to,
    enable_dashboards,
    login,
    make_membership,
    make_municipality,
    make_user,
)
from tests.platform.test_watch import light, target
from tests.projects.factories import make_axis, make_department, make_project, make_term
from tests.surveys.factories import make_survey, respond

# A Tuesday: the week told is from Monday 9 to Sunday 15.
TODAY = date(2026, 11, 17)
MAYOR = "intendencia@noetinger.test"
ADMIN = "admin@noetinger.test"


def add(*rows):
    with admin_session() as session, session.begin():
        session.add_all(rows)


@pytest.fixture
def town(client) -> Municipality:
    municipality = make_municipality()
    make_membership(make_user(ADMIN), municipality, admin=True, enable=[])
    add(MunicipalitySettings(municipality_id=municipality.id, digest_emails=[MAYOR]))
    return municipality


def told(municipality, today=TODAY) -> dict[str, list[str]]:
    with tenant_session(municipality.id) as db:
        return dict(digest.sections(system_context(db, municipality.id), today))


def at(day: int, hour=10) -> datetime:
    return datetime(2026, 11, day, hour, tzinfo=LOCAL_TIMEZONE)


def test_it_is_of_the_last_week_that_ended():
    for today in (date(2026, 11, 16), TODAY, date(2026, 11, 22)):
        assert digest.week_before(today) == (date(2026, 11, 9), date(2026, 11, 15))
    assert digest.week_before(date(2026, 11, 23))[0] == date(2026, 11, 16)


def test_the_lights_set_in_the_week(client, town):
    enable_dashboards(town, ["projects", "social", "maps"])
    inside, later = at(15, 23), at(16, 0)
    for key, color, moment in (("projects", "red", inside), ("social", "green", later)):
        add(
            DashboardStatus(
                municipality_id=town.id,
                dashboard_key=key,
                year=2026,
                month=10,
                color=color,
                updated_at=moment,
            )
        )
    assert told(town) == {"Semáforos": ["Proyectos, octubre de 2026: crítico."]}


def test_the_indicators_that_miss_their_target(client, town):
    enable_dashboards(town, ["projects", "social"])
    term = make_term(town)
    axis, department = make_axis(town, term), make_department(town)
    make_project(town, term, axis, department, manual_progress=30)
    target(town, "projects.average_progress", 60)
    target(town, "projects.active", 1)
    target(town, "projects.finished", 2, year=2025)
    assert told(town)["Indicadores fuera de meta"] == [
        "Proyectos: Avance promedio, 30 % (la meta es 60 %)."
    ]


def test_many_indicators_are_counted(client, town, monkeypatch):
    monkeypatch.setattr(digest, "MOST_INDICATORS", 1)
    enable_dashboards(town, ["projects"])
    term = make_term(town)
    make_project(town, term, make_axis(town, term), make_department(town), manual_progress=30)
    for key, value in (("average_progress", 60), ("active", 5), ("finished", 3)):
        target(town, f"projects.{key}", value)
    assert told(town)["Indicadores fuera de meta"] == [
        "Proyectos: Proyectos activos, 1 (la meta es 5).",
        "Y 2 más.",
    ]


def test_what_each_dashboard_tells(client, town):
    enable_dashboards(town, ["projects", "complaints", "surveys"])
    term = make_term(town)
    axis, department = make_axis(town, term), make_department(town)
    due = [date(2026, 11, 7), date(2026, 11, 8), date(2026, 11, 14), date(2026, 11, 15)]
    make_project(town, term, axis, department, "Cloacas", milestones=[(day, None) for day in due])
    make_project(town, term, axis, department, "Plaza", milestones=[(due[0], date(2026, 11, 9))])
    setup = Setup(town, target_days=2)
    setup.complaint("received", received_at=at(2))
    setup.complaint("received", received_at=at(9, 0))
    setup.complaint("received", received_at=at(16, 0))
    respond(make_survey(town), 5, 0, day=date(2026, 11, 15), times=3)
    respond(make_survey(town, code="other222"), 5, 0, day=date(2026, 11, 8))

    found = told(town)

    assert found["Proyectos"] == [
        "Hitos cumplidos: 1. Plaza («Hito 1»).",
        # The day after its date: those of the 8th and the 14th.
        "Hitos que vencieron sin cumplirse: 2. Cloacas («Hito 2»); Cloacas («Hito 3»).",
    ]
    assert found["Reclamos"] == [
        "Reclamos recibidos: 1 (0 por la página web). Resueltos: 0.",
        "Reclamos abiertos con el plazo vencido: 2.",
    ]
    assert found["Encuestas"] == ["Respuestas a encuestas: 3."]


def test_many_milestones_are_counted(client, town):
    enable_dashboards(town, ["projects"])
    term = make_term(town)
    days = [(date(2026, 11, 1), date(2026, 11, 10))] * 7
    make_project(town, term, make_axis(town, term), make_department(town), milestones=days)
    [line] = told(town)["Proyectos"]
    assert line.startswith("Hitos cumplidos: 7. ") and line.endswith("; y 2 más.")


def test_it_is_sent_once_a_week_to_whoever_was_chosen(client, town):
    enable_dashboards(town, ["projects"])
    light(town, "projects", 10, "green")
    with admin_session() as session, session.begin():
        session.query(DashboardStatus).update({"updated_at": at(10)})

    assert notifications.notify(TODAY).emails == 1
    assert notifications.notify(TODAY + timedelta(days=5)).emails == 0

    [email] = emails_to(MAYOR)
    assert email.subject == "La semana en Noetinger: del 09/11/2026 al 15/11/2026"
    assert "Semáforos\n\n• Proyectos, octubre de 2026: en orden." in email.body
    assert "http://localhost:5173/" in email.body
    assert "<h3>Semáforos</h3><ul><li>" in email.body_html
    assert emails_to(ADMIN) == []


def test_a_week_with_nothing_to_tell_sends_nothing(client, town):
    enable_dashboards(town, ["projects"])
    light(town, "projects", 10, "green")
    with admin_session() as session, session.begin():
        session.query(DashboardStatus).update({"updated_at": at(1)})
    assert notifications.notify(TODAY).emails == 0


def test_names_people_typed_cannot_put_anything_in_the_email(client, town):
    enable_dashboards(town, ["projects"])
    term = make_term(town)
    make_project(
        town,
        term,
        make_axis(town, term),
        make_department(town),
        "<script>alert(1)</script>",
        milestones=[(date(2026, 11, 1), date(2026, 11, 10))],
    )
    notifications.notify(TODAY)
    [email] = emails_to(MAYOR)
    assert "<script>" not in email.body_html and "&lt;script&gt;" in email.body_html


def test_an_account_can_turn_it_off_and_a_suspended_municipality_sends_none(client, town):
    enable_dashboards(town, ["surveys"])
    light(town, "surveys", 10, "green")
    make_user(MAYOR)
    login(client, MAYOR)
    client.put("/api/auth/notifications/weekly_digest", json={"enabled": False})
    assert notifications.notify(TODAY).emails == 0
    client.put("/api/auth/notifications/weekly_digest", json={"enabled": True})
    with admin_session() as session, session.begin():
        session.get(Municipality, town.id).suspended_at = at(1)
    assert notifications.notify(TODAY).emails == 0


def test_it_tells_nothing_of_another_municipality(client, town):
    other = make_municipality("Saira")
    enable_dashboards(other, ["surveys"])
    enable_dashboards(town, ["surveys"])
    respond(make_survey(other), 5, 0, day=date(2026, 11, 12), times=9)
    assert told(town) == {}
    assert told(other) == {"Encuestas": ["Respuestas a encuestas: 9."]}


def test_administrators_choose_who_receives_it(client, town):
    login(client, ADMIN)
    assert client.get("/api/admin/settings").json()["digest_emails"] == [MAYOR]
    saved = client.put(
        "/api/admin/settings/digest",
        json={"digest_emails": ["Uno@Example.test", "uno@example.test", "dos@example.test"]},
    )
    assert saved.json()["digest_emails"] == ["uno@example.test", "dos@example.test"]
    # Saving the rest of the configuration leaves them.
    client.put("/api/admin/settings", json={"notification_emails": ["otro@example.test"]})
    assert len(client.get("/api/admin/settings").json()["digest_emails"]) == 2
    for wrong in (["no es un correo"], [f"{n}@example.test" for n in range(51)]):
        refused = client.put("/api/admin/settings/digest", json={"digest_emails": wrong})
        assert refused.status_code == 422
    assert client.put("/api/admin/settings/digest", json={}).status_code == 422
    assert (
        client.put("/api/admin/settings/digest", json={"digest_emails": []}).json()["digest_emails"]
        == []
    )


def test_a_test_email_of_the_digest_has_its_dates(client, town):
    login(client, ADMIN)
    templates = {one["key"]: one for one in client.get("/api/admin/email-templates").json()}
    mine = templates["weekly_digest"]
    assert mine["variables"] == ["municipality", "from", "to", "items", "link", "account_link"]
    sent = client.post(
        "/api/admin/email-templates/weekly_digest/test",
        json={"subject": mine["subject"], "html": mine["html"]},
    )
    assert sent.status_code == 204
    assert " del " in emails_to(ADMIN)[0].subject and "{{" not in emails_to(ADMIN)[0].body


def test_every_dashboard_that_tells_something_can_be_asked_with_nothing_loaded(client, town):
    enable_dashboards(town, [module.key for module in registry.all_modules()])
    assert told(town) == {}
