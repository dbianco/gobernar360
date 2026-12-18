"""Builders for the communication dashboard, written through the owner connection."""

import uuid
from datetime import date

from gobernar360.dashboards.communication.models import (
    Account,
    Achievement,
    Post,
    PostAchievement,
)
from tests.factories import admin_session

BASE = "/api/dashboards/communication"


def _add(entity):
    with admin_session() as session, session.begin():
        session.add(entity)
    return entity


def make_account(
    municipality, *, network="instagram", kind="municipality", label="Municipalidad", active=True
) -> Account:
    return _add(
        Account(
            municipality_id=municipality.id,
            network=network,
            kind=kind,
            label=label,
            active=active,
        )
    )


def make_post(municipality, account, *, published_on: date, url=None, **figures) -> Post:
    if figures and "metrics_as_of" not in figures:
        figures["metrics_as_of"] = published_on
    return _add(
        Post(
            municipality_id=municipality.id,
            account_id=account.id,
            published_on=published_on,
            url=url or f"https://example.test/p/{uuid.uuid4().hex[:10]}",
            format=figures.pop("format", "photo"),
            summary=figures.pop("summary", ""),
            **figures,
        )
    )


def make_achievement(
    municipality,
    *,
    source_kind="manual",
    ref=None,
    title="Logro",
    occurred_on: date,
    state="open",
    dashboard_key=None,
) -> Achievement:
    return _add(
        Achievement(
            municipality_id=municipality.id,
            source_kind=source_kind,
            ref=ref or str(uuid.uuid4()),
            title=title,
            occurred_on=occurred_on,
            state=state,
            dashboard_key=dashboard_key,
        )
    )


def link(municipality, post, achievement) -> None:
    _add(
        PostAchievement(
            municipality_id=municipality.id, post_id=post.id, achievement_id=achievement.id
        )
    )
