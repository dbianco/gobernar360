"""Demo surveys: two already closed and one being answered, which ask again about the same services
so that their indicators have a history, and a draft. Every answer is made up from a fixed seed."""

import random
import uuid
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from gobernar360.dashboards.surveys.models import (
    CHOICE,
    CLOSED,
    DRAFT,
    OPEN,
    RATING,
    Answer,
    Option,
    Question,
    Survey,
    SurveyResponse,
)
from gobernar360.platform.clock import LOCAL_TIMEZONE
from gobernar360.platform.geo import zones
from gobernar360.platform.geo.models import Zone, ZoneVersion

SEED = 13
# What the address of the one being answered ends with, to try it.
OPEN_CODE = "barrio24"

GENERAL = (RATING, "En general, ¿cómo ves la gestión del municipio?", "general", ())
CLEANING = (RATING, "¿Cómo están la limpieza y la recolección en tu barrio?", "cleaning", ())
LIGHTING = (RATING, "¿Cómo está el alumbrado de tu cuadra?", "lighting", ())
STREETS = (RATING, "¿Cómo están las calles?", "streets", ())
PARKS = (RATING, "¿Cómo están las plazas?", "parks", ())
ATTENTION = (RATING, "¿Cómo te atendieron la última vez que fuiste al municipio?", "attention", ())
PRIORITY = (
    CHOICE,
    "¿Qué habría que mejorar primero?",
    None,
    ("Las calles", "El alumbrado", "Las plazas", "La limpieza", "La seguridad"),
)
# How good the answers are, from 1 to 5, by topic and from the first survey to the last.
MOODS = {
    "general": (3.2, 3.3, 3.6),
    "cleaning": (3.1, 3.5, 3.9),
    "lighting": (2.8, 3.0, 3.4),
    "streets": (2.6, 2.5, 2.7),
    "parks": (3.9, 4.0, 4.1),
    "attention": (3.6, 3.7, 3.9),
}
SERVICES = (GENERAL, CLEANING, LIGHTING, STREETS, PARKS, ATTENTION)
# title, code, state, first day (days ago), days it lasted, answers, questions. Indicators are of
# the year before each day: with these days they have a value in every month of their history.
SURVEYS = (
    (
        "¿Cómo están los servicios?",
        "barrio22",
        CLOSED,
        430,
        30,
        140,
        (*SERVICES, PRIORITY),
    ),
    ("Los servicios, a mitad de año", "barrio23", CLOSED, 190, 21, 90, SERVICES),
    (
        "¿Cómo está tu barrio?",
        OPEN_CODE,
        OPEN,
        20,
        20,
        75,
        (GENERAL, CLEANING, LIGHTING, STREETS, PARKS, PRIORITY),
    ),
    ("Actividades para el verano", "verano25", DRAFT, 0, 0, 0, (PARKS,)),
)
INTRO = "Son dos minutos y es anónima: no te pedimos ningún dato."


def _rating(rng: random.Random, mood: float) -> int:
    return min(5, max(1, round(rng.gauss(mood, 1.1))))


def seed_surveys(db: Session, municipality_id: uuid.UUID, today: date) -> None:
    rng = random.Random(SEED)
    mine = {"municipality_id": municipality_id}
    current = select(ZoneVersion.zone_id).where(zones.is_current())
    # The last one is of who did not say it.
    places = [*db.scalars(select(Zone).where(Zone.id.in_(current)).order_by(Zone.name)), None]
    # Few live in the last zones: their answers are few enough to be hidden.
    weights = [max(0.3, 9 - 3 * index) for index in range(len(places) - 1)] + [4]

    for number, (title, code, state, ago, lasted, answers, questions) in enumerate(SURVEYS):
        first = today - timedelta(days=ago)
        opened = datetime.combine(first, time(8), LOCAL_TIMEZONE)
        survey = Survey(
            **mine,
            code=code,
            title=title,
            intro=INTRO,
            state=state,
            opened_at=None if state == DRAFT else opened,
            closed_at=opened + timedelta(days=lasted) if state == CLOSED else None,
            asks_zone=True,
            created_at=opened,
            questions=[
                Question(
                    **mine,
                    position=position,
                    kind=kind,
                    text=text,
                    topic=topic,
                    options=[
                        Option(**mine, position=index, text=option)
                        for index, option in enumerate(options)
                    ],
                )
                for position, (kind, text, topic, options) in enumerate(questions)
            ],
        )
        db.add(survey)
        db.flush()
        for _ in range(answers):
            place = rng.choices(places, weights)[0]
            response = SurveyResponse(
                **mine,
                id=uuid.uuid4(),
                survey_id=survey.id,
                answered_on=first + timedelta(days=rng.randint(0, lasted)),
                zone_id=place.id if place else None,
            )
            db.add(response)
            db.flush()
            for question in survey.questions:
                if rng.random() < 0.06:
                    continue
                given = (
                    {"rating": _rating(rng, MOODS[question.topic][min(number, 2)])}
                    if question.kind == RATING
                    else {"option_id": rng.choices(question.options, [5, 4, 1, 2, 3])[0].id}
                )
                db.add(Answer(**mine, response_id=response.id, question_id=question.id, **given))
    db.flush()
