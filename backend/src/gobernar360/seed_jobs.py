"""Demo job board: what shops and factories of the demo offered in a year, and who applied. Every
person is made up."""

import random
import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from gobernar360.dashboards.economic.models import Actor
from gobernar360.dashboards.economic.parties import ACTOR
from gobernar360.dashboards.jobs.models import (
    APPLIED,
    CALLED,
    CLOSED,
    DISCARDED,
    FILLED,
    HIRED,
    OPEN,
    Applicant,
    Application,
    JobsSettings,
    Offer,
)
from gobernar360.platform.models import Person
from gobernar360.platform.subjects import Subject

SEED = 26
HOW_TO_APPLY = (
    "Acercate a la Oficina de Empleo, en la Municipalidad, de lunes a viernes de 8 a 12, con tu "
    "documento. Te ayudamos a armar el currículum."
)
# Title, employer, openings, opened (days ago), days to apply, state, hired, what is asked for.
OFFERS = (
    ("Soldador", "Metalúrgica Noetinger SRL", 2, 400, 30, FILLED, 2, "Experiencia en MIG-MAG."),
    ("Repartidor", "Panadería La Espiga", 1, 330, 15, CLOSED, 0, "Carné de conducir."),
    ("Operario de depósito", "Corralón Sarmiento", 1, 290, 20, FILLED, 1, "Secundario completo."),
    ("Cosechero", "Agroservicios del Centro", 4, 250, 20, FILLED, 3, "Disponibilidad horaria."),
    ("Ayudante de cocina", "Hospedaje Los Aromos", 1, 190, 30, FILLED, 1, ""),
    ("Tornero", "Metalúrgica Noetinger SRL", 1, 150, 30, CLOSED, 0, "Torno convencional o CNC."),
    (
        "Administrativa o administrativo",
        "Agroservicios del Centro",
        1,
        110,
        20,
        FILLED,
        1,
        "Planillas de cálculo y atención al público.",
    ),
    ("Envasador", "Cooperativa de Trabajo El Molino", 3, 70, 30, FILLED, 2, "Turnos rotativos."),
    (
        "Ayudante de panadería",
        "Panadería La Espiga",
        1,
        16,
        30,
        OPEN,
        0,
        "Madrugada, de martes a domingo. No hace falta experiencia.",
    ),
    (
        "Operario metalúrgico",
        "Metalúrgica Noetinger SRL",
        2,
        9,
        40,
        OPEN,
        0,
        "Secundario técnico o experiencia en taller.",
    ),
    # Of a person: who offers it is told only to those who see the economic registry.
    ("Ayudante de taller textil", "Tejidos Doña Rosa", 1, 45, 30, OPEN, 0, "Costura recta."),
)
# First name, last name, DNI, phone, profile. Some are already in the registry.
APPLICANTS = (
    ("Diego", "Sosa", "36987654", "3537 400101", "Soldador. Busca jornada completa."),
    ("Julián", "Moyano", "40111222", "3537 400102", "Albañilería y depósito. Carné de conducir."),
    ("Carla", "Benítez", "41222333", "3537 400103", "Estudia gastronomía. Disponible a la mañana."),
    ("Sabrina", "Quiroga", "39800111", "3537 400104", "Administración y atención al público."),
    ("Matías", "Ferreyra", "37800222", "3537 400105", "Tornero, seis años de taller."),
    ("Noelia", "Cabral", "35800333", "3537 400106", "Costura y arreglos."),
    ("Franco", "Ludueña", "42800444", "3537 400107", "Primer empleo. Técnico electromecánico."),
    ("Yésica", "Bustos", "38800555", "3537 400108", "Cocina y limpieza."),
    ("Gastón", "Ferrero", "33800666", "3537 400109", "Chofer, carné profesional."),
    ("Micaela", "Godoy", "43800777", "3537 400110", "Primer empleo. Secundario completo."),
    ("Ariel", "Zapata", "31800888", "3537 400111", "Tareas rurales y maquinaria."),
    ("Lorena", "Maidana", "34800999", "3537 400112", "Envasado y control de calidad."),
)


def seed_jobs(db: Session, municipality_id: uuid.UUID, today: date) -> None:
    rng = random.Random(SEED)
    mine = {"municipality_id": municipality_id}
    db.add(JobsSettings(**mine, how_to_apply=HOW_TO_APPLY))
    applicants = []
    for first, last, dni, phone, profile in APPLICANTS:
        person = db.scalar(select(Person).where(Person.dni == dni))
        if person is None:
            person = Person(**mine, first_name=first, last_name=last, dni=dni, phone=phone)
            db.add(person)
            db.flush()
        applicants.append(Applicant(**mine, person_id=person.id, profile=profile))
    db.add_all(applicants)
    db.flush()
    employers = {name: key for name, key in db.execute(select(Actor.name, Actor.id))}
    for title, employer, openings, ago, lasts, state, hired, requirements in OFFERS:
        # Somebody who tries the demo may have taken one out.
        if employer not in employers:
            continue
        opened = today - timedelta(days=ago)
        closes = opened + timedelta(days=lasts)
        offer = Offer(
            **mine,
            title=title,
            requirements=requirements,
            openings=openings,
            opened_on=opened,
            closes_on=closes,
            state=state,
            ended_on=None if state == OPEN else closes,
        )
        offer.subject = Subject("economic", ACTOR, str(employers[employer]))
        db.add(offer)
        db.flush()
        who = rng.sample(applicants, rng.randint(hired + 2, hired + 5))
        for number, applicant in enumerate(who):
            applied = opened + timedelta(days=rng.randint(0, min(ago, lasts)))
            if number < hired:
                how = HIRED
            elif state == OPEN:
                how = rng.choice((APPLIED, APPLIED, CALLED))
            else:
                how = rng.choice((DISCARDED, CALLED))
            db.add(
                Application(
                    **mine,
                    offer_id=offer.id,
                    applicant_id=applicant.id,
                    applied_on=applied,
                    state=how,
                    state_on=applied if how == APPLIED else min(today, closes),
                )
            )
    db.flush()
