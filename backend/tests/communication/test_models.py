from datetime import date

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from gobernar360.core.db import tenant_session
from gobernar360.dashboards.communication.models import (
    Account,
    Achievement,
    Post,
    PostAchievement,
)
from tests.communication.factories import link, make_account, make_achievement, make_post
from tests.factories import admin_session, make_municipality

DAY = date(2026, 6, 15)


def test_the_four_tables_are_tenant_isolated():
    a, b = make_municipality("Alfa"), make_municipality("Beta")
    account = make_account(a)
    post = make_post(a, account, published_on=DAY, likes=3)
    achievement = make_achievement(a, occurred_on=DAY)
    link(a, post, achievement)

    with tenant_session(b.id) as db:
        for model in (Account, Post, Achievement, PostAchievement):
            assert db.scalars(select(model)).all() == []
    with tenant_session(a.id) as db:
        for model in (Account, Post, Achievement, PostAchievement):
            assert len(db.scalars(select(model)).all()) == 1


def test_a_url_is_unique_per_municipality_but_not_across_them():
    a, b = make_municipality("Alfa"), make_municipality("Beta")
    make_post(a, make_account(a), published_on=DAY, url="https://example.test/p/1")
    make_post(b, make_account(b), published_on=DAY, url="https://example.test/p/1")

    with pytest.raises(IntegrityError):
        make_post(
            a, make_account(a, label="Otra"), published_on=DAY, url="https://example.test/p/1"
        )


@pytest.mark.parametrize(
    "figure", ["reach", "impressions", "likes", "comments", "shares", "saves", "link_clicks"]
)
def test_figures_cannot_be_negative(figure):
    town = make_municipality()
    with pytest.raises(IntegrityError):
        make_post(town, make_account(town), published_on=DAY, **{figure: -1})


def test_a_post_with_figures_needs_the_date_they_were_copied():
    town = make_municipality()
    account = make_account(town)
    with pytest.raises(IntegrityError):
        make_post(town, account, published_on=DAY, likes=1, metrics_as_of=None)
    make_post(town, account, published_on=DAY)


def test_an_achievement_is_unique_by_source_and_ref():
    town = make_municipality()
    make_achievement(town, source_kind="target_met", ref="x:2026", occurred_on=DAY)
    with pytest.raises(IntegrityError):
        make_achievement(town, source_kind="target_met", ref="x:2026", occurred_on=DAY)
    make_achievement(town, source_kind="project_finished", ref="x:2026", occurred_on=DAY)


def test_only_a_dismissed_achievement_has_a_reason():
    town = make_municipality()
    from gobernar360.dashboards.communication.models import Achievement as A

    with admin_session() as session, pytest.raises(IntegrityError):
        with session.begin():
            session.add(
                A(
                    municipality_id=town.id,
                    source_kind="manual",
                    ref="r",
                    title="t",
                    occurred_on=DAY,
                    state="open",
                    dismissed_reason="no",
                )
            )


def test_linking_cascades_when_a_post_is_deleted():
    town = make_municipality()
    post = make_post(town, make_account(town), published_on=DAY)
    achievement = make_achievement(town, occurred_on=DAY)
    link(town, post, achievement)

    with admin_session() as session, session.begin():
        session.execute(delete(Post).where(Post.id == post.id))
    with admin_session() as session:
        assert session.scalars(select(PostAchievement)).all() == []
        assert session.scalars(select(Achievement)).one().id == achievement.id
