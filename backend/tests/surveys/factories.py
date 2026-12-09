"""Builders for the surveys dashboard, written through the owner connection."""

from datetime import date, datetime

from gobernar360.dashboards.surveys.models import (
    Answer,
    Option,
    Question,
    Survey,
    SurveyResponse,
)
from gobernar360.platform.clock import LOCAL_TIMEZONE, get_now, get_today
from gobernar360.platform.models import PublicSite
from tests.factories import admin_session, make_membership, make_municipality, make_user

BASE = "/api/dashboards/surveys"
PUBLIC = "/api/public/noetinger/surveys"
EMAIL = "ana@noetinger.test"
TODAY = date(2026, 11, 20)


def pin(client, day: date) -> None:
    client.app.dependency_overrides[get_today] = lambda: day
    moment = datetime(day.year, day.month, day.day, 10, tzinfo=LOCAL_TIMEZONE)
    client.app.dependency_overrides[get_now] = lambda: moment


def member(level="admin", email=EMAIL, municipality=None, name="Noetinger"):
    municipality = municipality or make_municipality(name)
    make_membership(make_user(email), municipality, grants={"surveys": level}, enable=["surveys"])
    return municipality


def publish(municipality, slug="noetinger") -> None:
    with admin_session() as session, session.begin():
        session.add(
            PublicSite(
                municipality_id=municipality.id,
                slug=slug,
                name=municipality.name,
                kind="municipality",
                small_count_threshold=5,
            )
        )


def make_survey(
    municipality,
    state="open",
    questions=(("rating", "¿Cómo está la limpieza?", "cleaning"), ("choice", "¿Qué falta?", None)),
    options=("Árboles", "Luces"),
    code="abcd2345",
    **fields,
) -> Survey:
    opened = datetime(2026, 1, 2, tzinfo=LOCAL_TIMEZONE)
    mine = {"municipality_id": municipality.id}
    survey = Survey(
        **mine,
        **{"title": "Servicios", "state": state, "code": code} | fields,
        opened_at=None if state == "draft" else opened,
        closed_at=opened if state == "closed" else None,
        questions=[
            Question(
                **mine,
                position=position,
                kind=kind,
                text=text,
                topic=topic,
                options=[
                    Option(**mine, position=index, text=option)
                    for index, option in enumerate(options if kind == "choice" else ())
                ],
            )
            for position, (kind, text, topic) in enumerate(questions)
        ],
    )
    with admin_session() as session, session.begin():
        session.add(survey)
        session.flush()
        for question in survey.questions:
            list(question.options)
    return survey


def respond(survey, *answers, day=TODAY, zone=None, times=1) -> None:
    """`answers` in the order of the questions: a rating, the position of an option, or None."""
    mine = {"municipality_id": survey.municipality_id}
    with admin_session() as session, session.begin():
        for _ in range(times):
            response = SurveyResponse(
                **mine, survey_id=survey.id, answered_on=day, zone_id=zone.id if zone else None
            )
            session.add(response)
            session.flush()
            for question, value in zip(survey.questions, answers, strict=False):
                if value is None:
                    continue
                given = (
                    {"rating": value}
                    if question.kind == "rating"
                    else {"option_id": question.options[value].id}
                )
                session.add(
                    Answer(**mine, response_id=response.id, question_id=question.id, **given)
                )
