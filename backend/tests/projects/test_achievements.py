"""What Projects offers as something worth telling: its finished projects."""

import dataclasses
from datetime import date

from gobernar360.core.db import tenant_session
from gobernar360.dashboards.projects import achievements
from gobernar360.dashboards.registry import AchievementCandidate
from gobernar360.platform.access import system_context
from gobernar360.platform.clock import get_today
from tests.factories import make_municipality
from tests.projects.factories import make_axis, make_department, make_project, make_term

WINDOW = (date(2026, 1, 1), date(2026, 12, 31))


def ask(municipality, first=WINDOW[0], last=WINDOW[1]):
    with tenant_session(municipality.id) as db:
        return achievements.projects_finished(system_context(db, municipality.id), first, last)


def build(municipality, name="Cordón cuneta", **fields):
    term = make_term(municipality)
    return make_project(
        municipality,
        term,
        make_axis(municipality, term),
        make_department(municipality),
        name,
        **fields,
    )


def test_a_candidate_carries_only_a_title_and_a_date():
    assert [f.name for f in dataclasses.fields(AchievementCandidate)] == [
        "source_kind",
        "ref",
        "title",
        "occurred_on",
        "dashboard_key",
    ]
    municipality = make_municipality()
    project = build(
        municipality,
        status="finished",
        description="secreto interno",
        milestones=[(date(2026, 3, 1), date(2026, 3, 5))],
    )

    [found] = ask(municipality)

    assert found == AchievementCandidate(
        "project_finished", str(project.id), "Cordón cuneta", date(2026, 3, 5), "projects"
    )
    assert "secreto" not in repr(found)


def test_a_finished_project_in_the_window_is_a_candidate_and_one_outside_is_not():
    municipality = make_municipality()
    build(
        municipality,
        "Adentro",
        status="finished",
        milestones=[(date(2026, 3, 1), date(2026, 3, 5))],
    )
    build(
        municipality, "Antes", status="finished", milestones=[(date(2025, 3, 1), date(2025, 3, 5))]
    )
    build(
        municipality,
        "En curso",
        status="in_progress",
        milestones=[(date(2026, 3, 1), date(2026, 3, 5))],
    )

    assert [row.title for row in ask(municipality)] == ["Adentro"]
    assert ask(municipality, date(2026, 3, 6), date(2026, 12, 31)) == []


def test_the_date_is_the_last_milestone_then_the_end_date():
    municipality = make_municipality()
    build(
        municipality,
        "Con hitos",
        status="finished",
        end_date=date(2026, 9, 1),
        milestones=[(date(2026, 2, 1), date(2026, 2, 3)), (date(2026, 4, 1), date(2026, 4, 10))],
    )
    build(municipality, "Sin hitos", status="finished", end_date=date(2026, 5, 20))

    found = {row.title: row.occurred_on for row in ask(municipality)}

    assert found == {"Con hitos": date(2026, 4, 10), "Sin hitos": date(2026, 5, 20)}


def test_a_finished_project_with_nothing_to_date_it_by_uses_the_day_it_was_last_changed():
    municipality = make_municipality()
    build(municipality, "Sin fechas", status="finished")

    [found] = ask(municipality, date(2000, 1, 1), date(2100, 1, 1))

    assert found.occurred_on == get_today()


def test_another_municipality_is_not_looked_at():
    other = make_municipality("Otra")
    build(other, status="finished", milestones=[(date(2026, 3, 1), date(2026, 3, 5))])

    assert ask(make_municipality("Saira")) == []
