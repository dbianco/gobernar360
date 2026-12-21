"""What the dashboards and the indicators offer as something worth telling."""

from datetime import date

import pytest

from gobernar360.core.db import tenant_session
from gobernar360.main import register_dashboards
from gobernar360.platform import achievements
from gobernar360.platform.access import system_context
from gobernar360.platform.models import IndicatorSnapshot, IndicatorTarget
from tests.factories import admin_session, enable_dashboards, make_municipality

YEAR = (date(2026, 1, 1), date(2026, 12, 31))


@pytest.fixture(autouse=True)
def dashboards():
    register_dashboards()


@pytest.fixture
def town():
    municipality = make_municipality()
    enable_dashboards(municipality, ["projects", "jobs"])
    return municipality


def measure(municipality, key, dashboard, values: dict[int, float | None], target=None, year=2026):
    with admin_session() as session, session.begin():
        for month, value in values.items():
            session.add(
                IndicatorSnapshot(
                    municipality_id=municipality.id,
                    dashboard_key=dashboard,
                    indicator_key=key,
                    year=year,
                    month=month,
                    value=value,
                )
            )
        if target is not None:
            session.add(
                IndicatorTarget(
                    municipality_id=municipality.id,
                    dashboard_key=dashboard,
                    indicator_key=key,
                    year=year,
                    value=target,
                )
            )


def ask(municipality, first=YEAR[0], last=YEAR[1]):
    with tenant_session(municipality.id) as db:
        return achievements.candidates(system_context(db, municipality.id), first, last)


def test_a_target_met_in_a_closed_month_is_a_candidate_once_per_indicator_and_year(town):
    measure(town, "projects.finished", "projects", {1: 1, 2: 2, 3: 3, 4: 4, 5: 2}, target=3)

    [found] = ask(town)

    assert (found.source_kind, found.ref, found.dashboard_key) == (
        "target_met",
        "projects.finished:2026",
        "projects",
    )
    assert found.occurred_on == date(2026, 3, 31)
    assert found.title == "Proyectos finalizados: 3 frente a una meta de 3"


def test_the_window_decides_when_it_is_offered(town):
    measure(town, "projects.finished", "projects", {1: 1, 2: 2, 3: 3, 4: 4}, target=3)

    assert ask(town, date(2026, 4, 1), date(2026, 12, 31)) == []
    assert len(ask(town, date(2026, 3, 31), date(2026, 3, 31))) == 1
    assert ask(town, date(2026, 1, 1), date(2026, 3, 30)) == []


def test_a_lower_is_better_indicator_meets_its_target_from_above(town):
    measure(town, "projects.delayed", "projects", {1: 5, 2: 3, 3: 2, 4: 1}, target=2)

    [found] = ask(town)

    assert found.occurred_on == date(2026, 3, 31)
    assert found.title == "Proyectos retrasados: 2 frente a una meta de 2"


def test_an_indicator_that_met_it_before_the_window_does_not_come_back(town):
    measure(town, "projects.finished", "projects", {1: 4, 2: 4, 3: 4}, target=3)

    assert ask(town, date(2026, 2, 1), date(2026, 12, 31)) == []
    assert len(ask(town)) == 1


def test_an_indicator_without_a_target_or_a_direction_gives_nothing(town):
    measure(town, "projects.finished", "projects", {1: 9, 2: 9})
    # Applications: neither more nor fewer is better, so a target says nothing of an achievement.
    measure(town, "jobs.applications_year", "jobs", {1: 9, 2: 9}, target=5)

    assert ask(town) == []


def test_a_month_without_value_does_not_count(town):
    measure(town, "projects.finished", "projects", {1: None, 2: None, 3: 3}, target=3)

    [found] = ask(town)

    assert found.occurred_on == date(2026, 3, 31)


def test_a_dashboard_not_enabled_gives_nothing_and_no_error():
    municipality = make_municipality("Saira")
    enable_dashboards(municipality, ["jobs"])
    measure(municipality, "projects.finished", "projects", {1: 5}, target=3)

    assert ask(municipality) == []


def test_candidates_are_sorted_by_date_then_ref(town):
    measure(town, "projects.finished", "projects", {1: 1, 2: 3}, target=3)
    measure(town, "projects.delayed", "projects", {1: 1, 2: 1}, target=2)

    found = ask(town)

    assert [(row.occurred_on, row.ref) for row in found] == [
        (date(2026, 1, 31), "projects.delayed:2026"),
        (date(2026, 2, 28), "projects.finished:2026"),
    ]


def test_another_municipality_is_not_looked_at(town):
    other = make_municipality("Otra")
    enable_dashboards(other, ["projects"])
    measure(other, "projects.finished", "projects", {1: 9}, target=3)

    assert ask(town) == []
