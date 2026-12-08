"""Writing a survey, opening it and closing it."""

from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from gobernar360.dashboards.surveys import models
from gobernar360.dashboards.surveys.models import Survey, SurveyDevice, SurveyResponse
from gobernar360.platform.models import AuditLog
from tests.factories import admin_session, login
from tests.surveys.factories import (
    BASE,
    EMAIL,
    TODAY,
    make_survey,
    member,
    pin,
    publish,
    respond,
)

SURVEYS = f"{BASE}/surveys"
RATING = {"kind": "rating", "text": "¿Cómo está la limpieza?", "topic": "cleaning"}
CHOICE = {"kind": "choice", "text": "¿Qué falta?", "options": ["Árboles", "Luces"]}
BODY = {"title": "Servicios", "intro": "Dos minutos.", "questions": [RATING, CHOICE]}


@pytest.fixture
def town(client):
    municipality = member("admin")
    login(client, EMAIL)
    pin(client, TODAY)
    return municipality


def error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def count(model) -> int:
    with admin_session() as session:
        return session.scalar(select(func.count()).select_from(model))


def test_an_editor_writes_a_draft_and_writes_it_again(client):
    municipality = member("editor")
    login(client, EMAIL)
    publish(municipality)

    created = client.post(SURVEYS, json=BODY)

    assert created.status_code == 201
    survey = created.json()
    assert (survey["state"], survey["responses"], survey["opened_at"]) == ("draft", 0, None)
    assert (survey["is_listed"], survey["asks_zone"], survey["closes_on"]) == (True, False, None)
    assert [(q["kind"], q["text"], q["topic"]) for q in survey["questions"]] == [
        ("rating", "¿Cómo está la limpieza?", "cleaning"),
        ("choice", "¿Qué falta?", None),
    ]
    assert [option["text"] for option in survey["questions"][1]["options"]] == ["Árboles", "Luces"]
    with admin_session() as session:
        code = session.scalar(select(Survey.code))
    assert len(code) == 8 and survey["path"] == f"/p/noetinger/encuestas/{code}"

    again = {"title": "Otra", "asks_zone": True, "questions": [CHOICE, RATING | {"topic": None}]}
    written = client.put(f"{SURVEYS}/{survey['id']}", json=again).json()

    assert (written["title"], written["intro"], written["asks_zone"]) == ("Otra", "", True)
    assert [q["kind"] for q in written["questions"]] == ["choice", "rating"]
    assert (count(models.Question), count(models.Option)) == (2, 2)
    with admin_session() as session:
        trail = session.scalars(
            select(AuditLog)
            .where(AuditLog.entity_type == "surveys_surveys")
            .order_by(AuditLog.created_at)
        ).all()
    assert [entry.action for entry in trail] == ["create", "update"]
    assert trail[0].changes["questions"][1]["options"] == ["Árboles", "Luces"]


@pytest.mark.parametrize(
    "questions",
    [
        [{"kind": "text", "text": "¿Qué opinás?"}],
        [RATING | {"text": "  "}],
        [RATING | {"text": "x" * 301}],
        [RATING | {"topic": "football"}],
        [RATING | {"options": ["Sí", "No"]}],
        [CHOICE | {"options": ["Sí"]}],
        [CHOICE | {"options": ["Sí", "sí "]}],
        [CHOICE | {"options": [str(n) for n in range(11)]}],
        [CHOICE | {"topic": "general"}],
        [RATING] * 11,
    ],
)
def test_questions_that_make_no_sense_are_refused(client, town, questions):
    assert client.post(SURVEYS, json=BODY | {"questions": questions}).status_code == 422
    assert count(Survey) == 0


def test_the_most_that_can_be_asked(client, town):
    most = [RATING | {"text": "x" * 300}] * 9 + [CHOICE | {"options": [str(n) for n in range(10)]}]
    assert client.post(SURVEYS, json=BODY | {"questions": most}).status_code == 201


def test_it_is_opened_and_then_what_it_asks_is_fixed(client, town):
    survey = client.post(SURVEYS, json=BODY | {"closes_on": "2026-11-20"}).json()
    path = f"{SURVEYS}/{survey['id']}"

    opened = client.post(f"{path}/opening")

    assert opened.status_code == 200
    assert (opened.json()["state"], opened.json()["opened_at"][:10]) == ("open", "2026-11-20")
    assert opened.json()["path"] is None  # There is no public page.
    assert error(client.put(path, json=BODY)) == (409, "survey_not_draft")
    assert error(client.post(f"{path}/opening")) == (409, "survey_not_draft")
    later = client.patch(path, json={"closes_on": "2026-12-24", "is_listed": False}).json()
    assert (later["closes_on"], later["is_listed"]) == ("2026-12-24", False)
    assert client.patch(path, json={"closes_on": None}).json()["closes_on"] is None
    assert client.patch(path, json={"closes_on": "2026-11-19"}).status_code == 422
    assert client.patch(path, json={"title": "Otra"}).status_code == 422
    assert client.patch(path, json={"is_listed": None}).status_code == 422


def test_one_without_questions_or_whose_last_day_passed_does_not_open(client, town):
    empty = client.post(SURVEYS, json={"title": "Vacía"}).json()
    assert error(client.post(f"{SURVEYS}/{empty['id']}/opening")) == (422, "survey_incomplete")
    late = client.post(SURVEYS, json=BODY | {"closes_on": "2026-11-19"}).json()
    assert error(client.post(f"{SURVEYS}/{late['id']}/opening")) == (422, "validation_error")
    assert client.get(f"{SURVEYS}/{late['id']}").json()["state"] == "draft"


def test_it_closes_for_good_and_forgets_who_had_answered(client, town):
    survey = make_survey(town)
    other = make_survey(town, code="other234")
    with admin_session() as session, session.begin():
        for one in (survey, other):
            session.add(
                SurveyDevice(municipality_id=town.id, survey_id=one.id, device_hash="x" * 64)
            )
    path = f"{SURVEYS}/{survey.id}"

    closed = client.post(f"{path}/closing").json()

    assert (closed["state"], closed["closed_at"][:10]) == ("closed", "2026-11-20")
    assert error(client.post(f"{path}/closing")) == (409, "survey_not_open")
    assert error(client.post(f"{path}/opening")) == (409, "survey_not_draft")
    assert error(client.patch(path, json={"is_listed": False})) == (409, "survey_not_open")
    with admin_session() as session:
        assert session.scalars(select(SurveyDevice.survey_id)).all() == [other.id]


def test_after_its_last_day_it_is_closed_by_itself(client, town):
    survey = make_survey(town, closes_on=TODAY)
    path = f"{SURVEYS}/{survey.id}"
    assert client.get(path).json()["state"] == "open"
    pin(client, TODAY + timedelta(days=1))
    assert client.get(path).json()["state"] == "closed"
    assert error(client.patch(path, json={"closes_on": None})) == (409, "survey_not_open")
    assert error(client.post(f"{path}/closing")) == (409, "survey_not_open")


def test_repeating_one_is_a_draft_that_asks_the_same(client, town):
    survey = make_survey(town, "closed", intro="Dos minutos.", asks_zone=True, is_listed=False)
    respond(survey, 5, 0)

    copied = client.post(f"{SURVEYS}/{survey.id}/copies")

    assert copied.status_code == 201
    copy, original = copied.json(), client.get(f"{SURVEYS}/{survey.id}").json()
    assert (copy["state"], copy["responses"], original["responses"]) == ("draft", 0, 1)
    for field in ("title", "intro", "asks_zone", "is_listed"):
        assert copy[field] == original[field]

    def asked(found):
        return [
            (q["kind"], q["text"], q["topic"], [o["text"] for o in q["options"]])
            for q in found["questions"]
        ]

    assert asked(copy) == asked(original)
    assert {q["id"] for q in copy["questions"]}.isdisjoint(q["id"] for q in original["questions"])
    with admin_session() as session:
        assert len(set(session.scalars(select(Survey.code)))) == 2


def test_the_list_is_searched_by_title_and_state(client, town):
    make_survey(town, "draft", code="a", title="Plazas")
    make_survey(town, "open", code="b", title="Limpieza")
    make_survey(town, "open", code="c", title="Calles", closes_on=date(2026, 11, 19))
    closed = make_survey(town, "closed", code="d", title="Árboles")
    make_survey(town, "open", code="e", title="Luces", closes_on=TODAY)
    respond(closed, 4, 1, times=2)

    def titles(**query):
        page = client.get(SURVEYS, params=query).json()
        assert page["total"] == len(page["items"])
        return {item["title"] for item in page["items"]}

    assert titles() == {"Plazas", "Limpieza", "Calles", "Árboles", "Luces"}
    assert titles(state="draft") == {"Plazas"}
    assert titles(state="open") == {"Limpieza", "Luces"}
    assert titles(state="closed") == {"Calles", "Árboles"}
    assert titles(q="arboles") == {"Árboles"}
    [item] = client.get(SURVEYS, params={"q": "arboles"}).json()["items"]
    assert (item["state"], item["responses"]) == ("closed", 2)
    assert client.get(SURVEYS, params={"limit": 2}).json()["total"] == 5


def test_each_level_does_its_part(client, town):
    draft, answered = make_survey(town, "draft", code="a"), make_survey(town, "open", code="b")
    respond(answered, 5, 0)
    member("viewer", "vera@noetinger.test", town)
    member("editor", "edu@noetinger.test", town)
    login(client, "vera@noetinger.test")
    assert client.get(f"{SURVEYS}/{draft.id}").status_code == 200
    assert client.get(f"{SURVEYS}/{answered.id}/results").status_code == 200
    assert client.post(SURVEYS, json=BODY).status_code == 403
    assert client.delete(f"{SURVEYS}/{draft.id}").status_code == 403

    login(client, "edu@noetinger.test")
    assert client.post(f"{SURVEYS}/{draft.id}/opening").status_code == 403
    assert client.post(f"{SURVEYS}/{answered.id}/closing").status_code == 403
    assert client.patch(f"{SURVEYS}/{answered.id}", json={}).status_code == 403
    assert error(client.delete(f"{SURVEYS}/{answered.id}")) == (403, "forbidden")
    assert client.delete(f"{SURVEYS}/{draft.id}").status_code == 204

    login(client, EMAIL)
    assert client.delete(f"{SURVEYS}/{answered.id}").status_code == 204
    for model in (Survey, models.Question, models.Option, SurveyResponse, models.Answer):
        assert count(model) == 0


def test_a_municipality_sees_nothing_of_the_surveys_of_another(client, town):
    other = member("admin", "otra@saira.test", name="Saira")
    survey = make_survey(other)
    respond(survey, 5, 0, times=9)
    path = f"{SURVEYS}/{survey.id}"
    assert client.get(SURVEYS).json()["total"] == 0
    for method, url, body in (
        ("GET", path, None),
        ("PUT", path, BODY),
        ("PATCH", path, {"is_listed": False}),
        ("DELETE", path, None),
        ("GET", f"{path}/results", None),
        ("GET", f"{path}/results.csv", None),
        ("POST", f"{path}/opening", None),
        ("POST", f"{path}/closing", None),
        ("POST", f"{path}/copies", None),
    ):
        assert client.request(method, url, json=body).status_code == 404, url
    assert client.get(f"{BASE}/summary").json()["responses"] == 0
    assert count(SurveyResponse) == 9
