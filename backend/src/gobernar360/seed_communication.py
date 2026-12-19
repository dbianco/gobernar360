"""Demo communication dashboard: the accounts of the municipality and of the mayor, a year of
posts with the figures of each network, and a few achievements already told. Nothing here is a
real publication."""

import random
import uuid
from datetime import date, timedelta

from sqlalchemy.orm import Session

from gobernar360.dashboards.communication.models import (
    Account,
    Achievement,
    Post,
    PostAchievement,
)

SEED = 31
# Network, kind, label, posts per week (about), how far each reaches.
ACCOUNTS = (
    ("instagram", "municipality", "Municipalidad en Instagram", 2.0, 1800),
    ("facebook", "municipality", "Municipalidad en Facebook", 1.5, 2600),
    ("instagram", "mayor", "Intendente en Instagram", 0.8, 3200),
)
FORMATS = ("photo", "photo", "video", "reel", "text", "story")
SUMMARIES = (
    "Obras en la calle San Martín",
    "Jornada de vacunación en el centro de salud",
    "Reunión con vecinos del barrio Norte",
    "Se entregaron luminarias nuevas",
    "Operativo de limpieza de zanjones",
    "Festival de la cosecha en la plaza",
    "Taller de oficios en la biblioteca",
    "Inscripción abierta al curso de soldadura",
    "Recorrida por el parque industrial",
    "Mejoras en el camino rural",
)
# Title, days ago: achievements that were already told in a post of the demo.
TOLD = (
    ("Se terminó la ampliación del centro de salud", 140),
    ("Nueva iluminación LED en el acceso norte", 75),
    ("Primera entrega del programa de pavimento", 30),
)


def seed_communication(db: Session, municipality_id: uuid.UUID, today: date) -> None:
    rng = random.Random(SEED)
    mine = {"municipality_id": municipality_id}
    posts: list[Post] = []
    for network, kind, label, per_week, reach in ACCOUNTS:
        account = Account(**mine, network=network, kind=kind, label=label, active=True)
        db.add(account)
        db.flush()
        count = round(per_week * 52 / 4)
        for number in range(count):
            published = today - timedelta(days=rng.randint(1, 364))
            copied = min(today, published + timedelta(days=rng.randint(3, 10)))
            people = max(50, int(rng.gauss(reach, reach / 4)))
            likes = int(people * rng.uniform(0.03, 0.09))
            post = Post(
                **mine,
                account_id=account.id,
                published_on=published,
                url=f"https://example.test/{network}/{kind}/{number}",
                format=rng.choice(FORMATS),
                summary=rng.choice(SUMMARIES) if number % 3 else "",
                reach=people,
                impressions=int(people * rng.uniform(1.2, 1.8)),
                likes=likes,
                comments=int(likes * rng.uniform(0.05, 0.2)),
                shares=int(likes * rng.uniform(0.02, 0.15)),
                saves=int(likes * rng.uniform(0.01, 0.1)),
                metrics_as_of=copied,
            )
            posts.append(post)
    db.add_all(posts)
    db.flush()
    # The ones the demo tells: each is linked to the post that came out on the day or after.
    recent = sorted(posts, key=lambda post: post.published_on)
    for title, ago in TOLD:
        day = today - timedelta(days=ago)
        achievement = Achievement(
            **mine,
            source_kind="manual",
            ref=str(uuid.uuid4()),
            title=title,
            occurred_on=day,
            state="open",
        )
        db.add(achievement)
        db.flush()
        told = next((post for post in recent if post.published_on >= day), recent[-1])
        db.add(PostAchievement(**mine, post_id=told.id, achievement_id=achievement.id))
    db.flush()
