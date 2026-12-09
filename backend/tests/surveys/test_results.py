"""What was answered, added up, without telling who answered."""

from datetime import date, timedelta

import pytest

from gobernar360.core.db import tenant_session
from gobernar360.dashboards.surveys import summary
from gobernar360.dashboards.surveys.models import TOPICS
from gobernar360.platform.access import system_context
from gobernar360.platform.geo.models import ZoneVersion
from gobernar360.platform.models import MunicipalitySettings
from tests.factories import admin_session, login
from tests.platform.geo import factories as geo
from tests.surveys.factories import BASE, EMAIL, TODAY, make_survey, member, pin, respond


@pytest.fixture
def town(client):
    municipality = member("viewer")
    login(client, EMAIL)
    pin(client, TODAY)
    return municipality


def results(client, survey) -> dict:
    response = client.get(f"{BASE}/surveys/{survey.id}/results")
    assert response.status_code == 200
    return response.json()


def test_each_question_is_added_up(client, town):
    survey = make_survey(town)
    for rating, option, times in ((5, 0, 3), (4, 1, 2), (1, None, 2), (None, 0, 1)):
        respond(survey, rating, option, times=times)

    found = results(client, survey)

    assert (found["responses"], found["threshold"], found["enough"]) == (8, 5, True)
    cleaning, missing = found["questions"]
    assert (cleaning["answers"], cleaning["average"], cleaning["satisfied"]) == (7, 3.57, 0.7143)
    assert [(bar["rating"], bar["count"], bar["share"]) for bar in cleaning["bars"]] == [
        (5, 3, 0.4286),
        (4, 2, 0.2857),
        (3, 0, 0.0),
        (2, 0, 0.0),
        (1, 2, 0.2857),
    ]
    assert (missing["answers"], missing["average"], missing["satisfied"]) == (6, None, None)
    assert [(bar["text"], bar["count"]) for bar in missing["bars"]] == [
        ("Árboles", 4),
        ("Luces", 2),
    ]
    assert found["zones"] == []


def test_nothing_is_shown_until_enough_answered(client, town):
    survey = make_survey(town, asks_zone=True)
    assert results(client, survey)["responses"] == 0
    respond(survey, 5, 0, times=4)
    found = results(client, survey)
    assert found == {"responses": 4, "threshold": 5, "enough": False, "questions": [], "zones": []}
    respond(survey, 5, 0)
    assert results(client, survey)["enough"] is True


def test_a_question_nobody_answered_has_no_figures(client, town):
    survey = make_survey(town)
    respond(survey, None, 0, times=5)
    cleaning = results(client, survey)["questions"][0]
    assert (cleaning["answers"], cleaning["average"], cleaning["satisfied"]) == (0, None, None)
    assert {bar["share"] for bar in cleaning["bars"]} == {None}


def by_zone(found) -> dict:
    return {
        zone["zone"]: (
            zone["responses"],
            *((rating["answers"], rating["satisfied"]) for rating in zone["ratings"]),
        )
        for zone in found["zones"]
    }


def test_zones_with_few_answers_are_hidden_from_everybody(client, town):
    """And the smallest of the others with them, or they would be the rest of the total."""
    survey = make_survey(town, asks_zone=True)
    centre, north, south = (
        geo.make_zone(town, name, geo.square(0, y))
        for y, name in enumerate(("Centro", "Norte", "Sur"))
    )
    respond(survey, 5, 0, zone=centre, times=8)
    respond(survey, 2, 0, zone=centre, times=2)
    respond(survey, 1, 0, zone=north, times=2)
    respond(survey, 4, 0, zone=south, times=6)
    respond(survey, 4, 0, times=7)

    found = by_zone(results(client, survey))

    # Norte has two; Sur, the smallest left, hides them.
    assert found == {
        "Centro": (10, (10, 0.8)),
        "Norte": (None, (None, None)),
        "Sur": (None, (None, None)),
        None: (7, (7, 1.0)),
    }
    member("admin", "jefa@noetinger.test", town)
    login(client, "jefa@noetinger.test")
    assert by_zone(results(client, survey)) == found


def test_a_question_few_of_a_zone_answered_is_hidden_on_its_own(client, town):
    ratings = (("rating", "¿Limpieza?", None), ("rating", "¿Luces?", None))
    survey = make_survey(town, asks_zone=True, questions=ratings)
    centre, north = (
        geo.make_zone(town, name, geo.square(0, y)) for y, name in enumerate(("Centro", "Norte"))
    )
    respond(survey, 5, 5, zone=centre, times=9)
    respond(survey, 5, 1, zone=north, times=3)
    respond(survey, 5, None, zone=north, times=4)
    respond(survey, 3, 3, times=6)
    assert by_zone(results(client, survey)) == {
        "Centro": (9, (9, 1.0), (9, 1.0)),
        "Norte": (7, (7, 1.0), (None, None)),
        None: (6, (6, 0.0), (None, None)),
    }


def test_the_municipality_says_how_few_are_few(client, town):
    with admin_session() as session, session.begin():
        session.add(MunicipalitySettings(municipality_id=town.id, small_zone_threshold=2))
    survey = make_survey(town, asks_zone=True)
    respond(survey, 5, 0, zone=geo.make_zone(town), times=2)
    found = results(client, survey)
    assert (found["threshold"], by_zone(found)["Centro"]) == (2, (2, (2, 1.0)))


def test_a_zone_retired_since_keeps_what_was_said_of_it(client, town):
    survey = make_survey(town, asks_zone=True)
    old, unused = geo.make_zone(town, "Viejo"), geo.make_zone(town, "Sin nadie", geo.square(0, 1))
    respond(survey, 5, 0, zone=old, times=6)
    respond(survey, 5, 0, times=6)
    with admin_session() as session, session.begin():
        for version in session.query(ZoneVersion).where(
            ZoneVersion.zone_id.in_((old.id, unused.id))
        ):
            version.valid_to = version.valid_from + timedelta(days=400)
    assert by_zone(results(client, survey)) == {"Viejo": (6, (6, 1.0)), None: (6, (6, 1.0))}


def test_the_file_has_how_many_gave_each_answer(client, town):
    survey = make_survey(town, options=("=1+1", "Luces"))
    respond(survey, 5, 0, times=4)
    respond(survey, 2, None, times=4)
    lines = client.get(f"{BASE}/surveys/{survey.id}/results.csv").text.lstrip("﻿").splitlines()
    assert lines == [
        "question,answer,count,percent",
        "¿Cómo está la limpieza?,5,4,50.0",
        "¿Cómo está la limpieza?,4,0,0.0",
        "¿Cómo está la limpieza?,3,0,0.0",
        "¿Cómo está la limpieza?,2,4,50.0",
        "¿Cómo está la limpieza?,1,0,0.0",
        "¿Qué falta?,'=1+1,4,100.0",
        "¿Qué falta?,Luces,0,0.0",
    ]
    empty = make_survey(town, code="empty222")
    assert client.get(f"{BASE}/surveys/{empty.id}/results.csv").text.count("\n") == 1


# Indicators


def indicators(town, day: date) -> dict:
    with tenant_session(town.id) as db:
        return {i.key: i.value for i in summary.get_summary(system_context(db, town.id), day)}


def test_satisfaction_is_followed_across_surveys(client, town):
    first = make_survey(town, "closed", code="first222")
    again = make_survey(town)
    respond(first, 1, 0, day=TODAY - timedelta(days=365), times=6)  # A year and a day ago.
    respond(first, 5, 0, day=TODAY - timedelta(days=364), times=3)
    respond(again, 2, 0, times=3)

    assert indicators(town, TODAY) == {
        "surveys.satisfied_cleaning": 0.5,
        "surveys.responses": 6,
    }
    # What a past day would have said.
    before = TODAY - timedelta(days=1)
    assert indicators(town, before) == {
        "surveys.satisfied_cleaning": 0.3333,
        "surveys.responses": 9,
    }
    assert indicators(town, TODAY - timedelta(days=366)) == {}


def test_a_service_few_were_asked_about_has_no_figure(client, town):
    questions = (("rating", "¿Luces?", "lighting"), ("rating", "¿Otra?", None))
    respond(make_survey(town, questions=questions), 5, 1, times=4)
    assert indicators(town, TODAY) == {"surveys.satisfied_lighting": None, "surveys.responses": 4}


def test_every_topic_is_an_indicator():
    assert tuple(summary.NAMES) == TOPICS
    assert all(i.aggregate and i.reconstructible for i in summary.INDICATORS)


def test_the_summary_says_how_the_year_went_and_what_is_open(client, town):
    survey = make_survey(town, title="Abierta", closes_on=TODAY)
    make_survey(town, code="over2222", title="Vencida", closes_on=TODAY - timedelta(days=1))
    make_survey(town, "draft", code="draft222")
    respond(survey, 4, 0, times=5)
    shown = client.get(f"{BASE}/summary").json()
    assert (shown["from"], shown["to"], shown["responses"]) == ("2025-11-21", "2026-11-20", 5)
    assert shown["topics"] == [
        {"topic": "cleaning", "answers": 5, "satisfied": 1.0, "average": 4.0}
    ]
    assert [(one["title"], one["responses"]) for one in shown["open"]] == [("Abierta", 5)]
