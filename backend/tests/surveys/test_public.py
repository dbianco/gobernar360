"""Residents answer a survey without an account, once per browser, and nobody knows who they are."""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import inspect, select

from gobernar360.core.config import get_settings
from gobernar360.dashboards.surveys.models import Answer, SurveyDevice, SurveyResponse
from gobernar360.platform.models import AuditLog
from gobernar360.platform.visitor_limit import VisitorSubmission
from tests.factories import admin_session, make_municipality
from tests.platform.geo import factories as geo
from tests.surveys.factories import PUBLIC, TODAY, make_survey, member, pin, publish, respond

URL = f"{PUBLIC}/abcd2345"


@pytest.fixture
def town(client):
    municipality = member("admin")
    publish(municipality)
    pin(client, TODAY)
    return municipality


def answer(client, survey, rating=5, option=0, device=None, url=URL, **more):
    cleaning, missing = survey.questions
    return client.post(
        f"{url}/responses",
        json={
            "answers": [
                {"question_id": str(cleaning.id), "rating": rating},
                {"question_id": str(missing.id), "option_id": str(missing.options[option].id)},
            ],
            "device": device or uuid.uuid4().hex,
        }
        | more,
    )


def error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def stored(model) -> list:
    with admin_session() as session:
        return list(session.scalars(select(model)))


def test_whoever_has_the_address_sees_what_it_asks(client, town):
    survey = make_survey(town, intro="Dos minutos.", closes_on=TODAY, is_listed=False)
    shown = client.get(URL).json()
    cleaning, missing = survey.questions
    assert shown == {
        "slug": "noetinger",
        "name": "Noetinger",
        "title": "Servicios",
        "intro": "Dos minutos.",
        "closes_on": "2026-11-20",
        "questions": [
            {
                "id": str(cleaning.id),
                "kind": "rating",
                "text": "¿Cómo está la limpieza?",
                "options": [],
            },
            {
                "id": str(missing.id),
                "kind": "choice",
                "text": "¿Qué falta?",
                "options": [{"id": str(o.id), "text": o.text} for o in missing.options],
            },
        ],
        "zones": [],
    }


def test_the_page_lists_only_those_open_and_listed(client, town):
    make_survey(town, code="listed22", title="Limpieza")
    make_survey(town, code="hidden22", is_listed=False)
    make_survey(town, "draft", code="draft222")
    make_survey(town, "closed", code="closed22")
    make_survey(town, code="over2222", closes_on=TODAY - timedelta(days=1))
    assert client.get(PUBLIC).json() == [
        {"code": "listed22", "title": "Limpieza", "closes_on": None}
    ]


@pytest.mark.parametrize("fields", [{"state": "draft"}, {"state": "closed"}, {"over": True}])
def test_one_that_is_not_open_is_not_there(client, town, fields):
    over = fields.pop("over", False)
    survey = make_survey(town, closes_on=TODAY - timedelta(days=1) if over else None, **fields)
    assert error(client.get(URL)) == (404, "not_found")
    assert error(answer(client, survey)) == (404, "not_found")
    assert client.get(f"{PUBLIC}/{survey.id}").status_code == 404
    assert stored(SurveyResponse) == []


def test_without_a_page_or_the_dashboard_there_is_none(client):
    make_survey(member("admin"))
    assert client.get(URL).status_code == 404  # The page is off.
    saira = make_municipality("Saira")
    publish(saira, "saira")
    make_survey(saira)
    assert client.get("/api/public/saira/surveys").status_code == 404


def test_an_answer_is_of_nobody(client, town):
    survey = make_survey(town)

    sent = answer(client, survey, rating=2, option=1)

    assert (sent.status_code, sent.content) == (204, b"")
    [response] = stored(SurveyResponse)
    assert (response.survey_id, response.answered_on, response.zone_id) == (survey.id, TODAY, None)
    given = {row.question_id: (row.rating, row.option_id) for row in stored(Answer)}
    cleaning, missing = survey.questions
    assert given == {cleaning.id: (2, None), missing.id: (None, missing.options[1].id)}
    # There is nowhere to write who, when or from where.
    assert set(inspect(SurveyResponse).columns.keys()) == {
        "id",
        "municipality_id",
        "survey_id",
        "answered_on",
        "zone_id",
    }
    assert set(inspect(SurveyDevice).columns.keys()) == {
        "id",
        "municipality_id",
        "survey_id",
        "device_hash",
    }
    assert [e for e in stored(AuditLog) if e.entity_type.startswith("surveys_")] == []


def test_a_browser_answers_each_survey_once(client, town):
    first, second = make_survey(town), make_survey(town, code="second22")
    device = "d" * 32
    assert answer(client, first, device=device).status_code == 204
    assert error(answer(client, first, rating=1, device=device)) == (409, "already_answered")
    assert answer(client, second, device=device, url=f"{PUBLIC}/second22").status_code == 204
    assert answer(client, first).status_code == 204
    assert len(stored(SurveyResponse)) == 3
    # It cannot be told that both surveys were answered from the same browser.
    hashes = [row.device_hash for row in stored(SurveyDevice)]
    assert len(set(hashes)) == 3 and device not in hashes


def test_not_everything_has_to_be_answered_but_something_does(client, town):
    survey = make_survey(town)
    only = [{"question_id": str(survey.questions[0].id), "rating": 3}]
    assert answer(client, survey, answers=only).status_code == 204
    assert answer(client, survey, answers=[]).status_code == 422
    assert len(stored(Answer)) == 1


def test_what_is_not_an_answer_is_refused(client, town):
    survey = make_survey(town)
    other = make_survey(town, code="other222")
    cleaning, missing = survey.questions
    option = str(missing.options[0].id)
    rated = {"question_id": str(cleaning.id), "rating": 4}
    for answers in (
        [{"question_id": str(cleaning.id)}],
        [{"question_id": str(cleaning.id), "rating": 0}],
        [{"question_id": str(cleaning.id), "rating": 6}],
        [{"question_id": str(cleaning.id), "option_id": option}],
        [rated | {"option_id": option}],
        [{"question_id": str(missing.id)}],
        [{"question_id": str(missing.id), "rating": 4}],
        [{"question_id": str(missing.id), "rating": 4, "option_id": option}],
        [{"question_id": str(missing.id), "option_id": str(other.questions[1].options[0].id)}],
        [{"question_id": str(other.questions[0].id), "rating": 4}],
        [rated, rated],
        [rated | {"name": "Lucía"}],
    ):
        assert answer(client, survey, answers=answers).status_code == 422, answers
    for more in ({"device": "short"}, {"device": "x" * 65}, {"name": "Lucía"}):
        assert answer(client, survey, **more).status_code == 422, more
    assert error(answer(client, survey, website="https://spam.test")) == (
        422,
        "submission_refused",
    )
    assert stored(SurveyResponse) == stored(SurveyDevice) == stored(VisitorSubmission) == []


def test_they_say_where_they_live_only_if_asked_and_if_they_want(client, town):
    survey = make_survey(town, asks_zone=True)
    silent = make_survey(town, code="silent22")
    north = geo.make_zone(town, "Norte", geo.square(0, 1))
    centre = geo.make_zone(town, "Centro", geo.square(0, 0))
    assert [zone["name"] for zone in client.get(URL).json()["zones"]] == ["Centro", "Norte"]
    assert client.get(f"{PUBLIC}/silent22").json()["zones"] == []

    assert answer(client, survey, zone_id=str(north.id)).status_code == 204
    assert answer(client, survey).status_code == 204
    assert {row.zone_id for row in stored(SurveyResponse)} == {north.id, None}
    elsewhere = geo.make_zone(member("admin", "o@saira.test", name="Saira"))
    for wrong in (elsewhere.id, uuid.uuid4()):
        assert answer(client, survey, zone_id=str(wrong)).status_code == 422
    at_silent = {"url": f"{PUBLIC}/silent22", "zone_id": str(centre.id)}
    assert answer(client, silent, **at_silent).status_code == 422


def test_so_many_a_day_from_one_place_and_in_all(client, town, monkeypatch):
    survey = make_survey(town)
    monkeypatch.setattr(get_settings(), "survey_answers_per_address", 2)
    assert [answer(client, survey).status_code for _ in range(2)] == [204, 204]
    refused = answer(client, survey, device="r" * 32)
    assert error(refused) == (429, "too_many_answers")
    assert refused.headers["retry-after"] == str(24 * 60 * 60 + 1)
    pin(client, TODAY + timedelta(days=1))
    # The one refused did not spend its only answer.
    assert answer(client, survey, device="r" * 32).status_code == 204

    monkeypatch.setattr(get_settings(), "survey_answers_per_municipality", 1)
    assert error(answer(client, survey)) == (429, "too_many_answers")


def test_what_others_answered_is_never_shown(client, town):
    survey = make_survey(town, asks_zone=True)
    before = client.get(URL).text
    respond(survey, 1, 0, times=50)
    assert client.get(URL).text == before
    assert client.get(f"{URL}/results").status_code == 404


def test_a_survey_is_of_one_municipality(client, town):
    other = member("admin", "otra@saira.test", name="Saira")
    publish(other, "saira")
    survey = make_survey(other)
    assert client.get(PUBLIC).json() == []
    assert client.get(URL).status_code == 404
    assert answer(client, survey).status_code == 404
    assert answer(client, survey, url="/api/public/saira/surveys/abcd2345").status_code == 204
    [response] = stored(SurveyResponse)
    assert response.municipality_id == other.id
