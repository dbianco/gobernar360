"""What the platform warns about: indicators that drift, lights that turn red, what is overdue."""

from datetime import date, timedelta

import pytest

from gobernar360.platform import notifications
from gobernar360.platform.commitment_models import Commitment
from gobernar360.platform.models import DashboardStatus, IndicatorSnapshot, IndicatorTarget
from gobernar360.platform.watch import drifting_since
from tests.factories import (
    admin_session,
    configure,
    emails_to,
    login,
    make_membership,
    make_municipality,
    make_user,
)

TODAY = date(2026, 11, 20)
ADMIN = "admin@noetinger.test"
LAST = (2026, 10)


def add(*rows):
    with admin_session() as session, session.begin():
        session.add_all(rows)


def light(municipality, key, month, color, year=2026):
    add(
        DashboardStatus(
            municipality_id=municipality.id, dashboard_key=key, year=year, month=month, color=color
        )
    )


def subjects(email) -> list[str]:
    return [one.subject for one in emails_to(email)]


@pytest.fixture
def town(client):
    """Noetinger with the projects and cabinet dashboards, both with last month's light."""
    municipality = make_municipality()
    make_membership(make_user(ADMIN), municipality, admin=True, enable=["projects", "cabinet"])
    for key in ("projects", "cabinet"):
        light(municipality, key, 10, "green")
    return municipality


# Indicators


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([60, 50, 40], (2026, 9)),  # Worse in September and in October.
        ([70, 60, 50, 40], (2026, 8)),
        ([60, 40], None),  # Only one month worse.
        ([60, 60, 40], None),  # September was no worse.
        ([30, 20, 10, 80], None),  # It is not missing it.
        ([40, 50, 60], None),  # It misses it, and gets nearer.
        ([60, None, 40], None),
        ([60, 50, None], None),
        ([100, 90, 85], None),  # Worse, and still better than the target.
    ],
)
def test_drifting_is_missing_it_and_getting_worse_two_months_in_a_row(values, expected):
    past = {(2026, 11 - len(values) + index): value for index, value in enumerate(values)}
    assert drifting_since(past, 80, True, LAST) == expected


def test_for_some_less_is_better_and_without_a_target_nothing_drifts():
    past = {(2026, 8): 4, (2026, 9): 6, (2026, 10): 9}
    assert drifting_since(past, 3, False, LAST) == (2026, 9)
    assert drifting_since(past, None, False, LAST) is None
    assert drifting_since(past, 3, None, LAST) is None


def test_a_streak_is_looked_at_for_a_year():
    past = {(2025 + month // 12, month % 12 + 1): -month for month in range(24)}
    assert drifting_since(past, 5, True, LAST) == (2025, 11)


def snapshots(municipality, key, values, year=2026):
    add(
        *(
            IndicatorSnapshot(
                municipality_id=municipality.id,
                dashboard_key=key.split(".")[0],
                indicator_key=key,
                year=year,
                month=month,
                value=value,
            )
            for month, value in values.items()
        )
    )


def target(municipality, key, value, year=2026):
    add(
        IndicatorTarget(
            municipality_id=municipality.id,
            dashboard_key=key.split(".")[0],
            indicator_key=key,
            year=year,
            value=value,
        )
    )


def test_an_indicator_that_drifts_is_told_once_while_it_lasts(client, town):
    key = "projects.average_progress"
    target(town, key, 80)
    snapshots(town, key, {8: 70, 9: 60, 10: 45.5})

    assert notifications.notify(TODAY).emails == 1
    [email] = emails_to(ADMIN)
    assert email.subject == "Indicadores que se alejan de su meta en Noetinger"
    assert (
        "• Proyectos (http://localhost:5173/d/projects): Avance promedio, 45,5 % (la meta es "
        "80 %). Empeora desde septiembre de 2026." in email.body
    )
    assert "hasta el cierre de octubre" in email.body

    snapshots(town, key, {11: 40})
    for name in ("projects", "cabinet"):
        light(town, name, 11, "green")
    assert notifications.notify(date(2026, 12, 2)).emails == 0


def test_a_new_streak_is_another_event(client, town):
    key = "projects.average_progress"
    target(town, key, 80)
    snapshots(town, key, {4: 70, 5: 60, 6: 50, 7: 65, 8: 60, 9: 50, 10: 40})
    for name in ("projects", "cabinet"):
        light(town, name, 6, "green")
    assert notifications.notify(date(2026, 7, 5)).emails == 1
    assert notifications.notify(TODAY).emails == 1
    assert subjects(ADMIN) == ["Indicadores que se alejan de su meta en Noetinger"] * 2


def test_january_looks_at_the_target_of_the_year_that_ended(client, town):
    key = "projects.average_progress"
    snapshots(town, key, {10: 60, 11: 50, 12: 40})
    target(town, key, 30, year=2027)
    for name in ("projects", "cabinet"):
        light(town, name, 12, "green")
    assert notifications.notify(date(2027, 1, 5)).emails == 0
    target(town, key, 80)
    assert notifications.notify(date(2027, 1, 5)).emails == 1


def test_an_indicator_of_a_disabled_dashboard_says_nothing(client, town):
    key = "social.deliveries_year"
    target(town, key, 80)
    snapshots(town, key, {8: 70, 9: 60, 10: 50})
    assert notifications.notify(TODAY).emails == 0


# Lights


def test_a_light_that_turns_red_is_told_once(client, town):
    light(town, "projects", 11, "red")
    assert notifications.notify(TODAY).emails == 1
    assert notifications.notify(TODAY + timedelta(days=1)).emails == 0
    [email] = emails_to(ADMIN)
    assert email.subject == "Un tablero de Noetinger pasó a crítico"
    assert "• Proyectos (http://localhost:5173/d/projects), noviembre de 2026." in email.body


def test_one_that_stays_red_or_was_red_long_ago_is_not_news(client, town):
    light(town, "projects", 11, "yellow")
    light(town, "cabinet", 8, "red")
    assert notifications.notify(TODAY).emails == 0
    light(town, "projects", 12, "red")
    light(town, "cabinet", 11, "green")
    assert notifications.notify(date(2026, 12, 3)).emails == 1
    light(town, "projects", 1, "red", 2027)
    light(town, "cabinet", 12, "green")
    assert notifications.notify(date(2027, 1, 3)).emails == 0


def test_last_months_light_counts_when_it_is_set_late(client):
    municipality = make_municipality()
    make_membership(make_user(ADMIN), municipality, admin=True, enable=["projects"])
    light(municipality, "projects", 10, "red")
    notifications.notify(TODAY)
    assert subjects(ADMIN) == ["Un tablero de Noetinger pasó a crítico"]


# Commitments


def commitment(municipality, owner, days=3, source=None, what="Pedir los planos", **fields):
    row = Commitment(
        municipality_id=municipality.id,
        owner_id=owner.id,
        description=what,
        due_date=TODAY - timedelta(days=days),
        source=source,
        **fields,
    )
    add(row)
    return row


@pytest.fixture
def owner(town):
    user = make_user("leo@noetinger.test")
    make_membership(user, town, enable=[])
    return user


def test_whoever_owes_one_is_told_the_day_after_its_date(client, town, owner):
    late = commitment(town, owner, days=1)
    commitment(town, owner, days=0, what="Vence hoy")
    commitment(town, owner, what="Hecho", state="done", completed_on=TODAY)
    commitment(town, owner, what="Descartado", state="dropped")

    assert notifications.notify(TODAY).emails == 1
    assert notifications.notify(TODAY).emails == 0

    [email] = emails_to("leo@noetinger.test")
    assert email.subject == "Compromisos vencidos en Noetinger"
    assert (
        f"• Pedir los planos (http://localhost:5173/commitments/{late.id}), a cargo de Leo. "
        "Vencía el 19/11/2026." in email.body
    )
    for other in ("Vence hoy", "Hecho", "Descartado"):
        assert other not in email.body


def test_a_new_date_that_passes_again_is_another_event(client, town, owner):
    row = commitment(town, owner)
    notifications.notify(TODAY)
    with admin_session() as session, session.begin():
        session.get(Commitment, row.id).due_date = TODAY + timedelta(days=5)
    assert notifications.notify(TODAY + timedelta(days=5)).emails == 0
    assert notifications.notify(TODAY + timedelta(days=6)).emails == 1


def test_an_informal_one_is_not_told_to_anybody_else(client, town, owner):
    commitment(town, owner)
    commitment(town, owner, source="cabinet", what="Lo del gabinete")
    notifications.notify(TODAY)
    assert emails_to(ADMIN)[0].subject == "Compromisos vencidos en Noetinger"
    [told] = emails_to(ADMIN)
    assert "Lo del gabinete" in told.body and "Pedir los planos" not in told.body
    [mine] = emails_to("leo@noetinger.test")
    assert "Lo del gabinete" in mine.body and "Pedir los planos" in mine.body


def test_the_municipalitys_list_hears_of_the_dashboards_and_not_of_the_informal_ones(
    client, town, owner
):
    configure(town, ["prensa@example.test"])
    commitment(town, owner)
    commitment(town, owner, source="cabinet", what="Lo del gabinete")
    notifications.notify(TODAY)
    [listed] = emails_to("prensa@example.test")
    assert "Lo del gabinete" in listed.body and "Pedir los planos" not in listed.body
    assert emails_to(ADMIN) == []
    assert len(emails_to("leo@noetinger.test")) == 1


def test_whoever_owes_it_and_administers_the_cabinet_hears_once(client, town):
    with admin_session() as session:
        from gobernar360.platform.models import User

        admin = session.query(User).filter_by(email=ADMIN).one()
    commitment(town, admin, source="cabinet", what="Lo del gabinete")
    assert notifications.notify(TODAY).emails == 1
    assert emails_to(ADMIN)[0].body.count("Lo del gabinete") == 1


def test_whoever_left_is_not_written_to(client, town):
    commitment(town, make_user("se.fue@noetinger.test"))
    inactive = make_user("baja@noetinger.test", active=False)
    make_membership(inactive, town, enable=[])
    commitment(town, inactive)
    assert notifications.notify(TODAY).emails == 0


def test_each_can_be_turned_off(client, town, owner):
    commitment(town, owner)
    login(client, "leo@noetinger.test")
    client.put("/api/auth/notifications/commitment_overdue", json={"enabled": False})
    assert notifications.notify(TODAY).emails == 0


def test_a_municipality_hears_nothing_of_another(client, town, owner):
    other = make_municipality("Saira")
    make_membership(make_user("admin@saira.test"), other, admin=True, enable=["projects"])
    light(other, "projects", 10, "green")
    light(town, "projects", 11, "red")
    commitment(town, owner, source="cabinet")
    target(town, "projects.average_progress", 80)
    snapshots(town, "projects.average_progress", {8: 70, 9: 60, 10: 50})
    notifications.notify(TODAY)
    assert emails_to("admin@saira.test") == []
    assert len(emails_to(ADMIN)) == 3
