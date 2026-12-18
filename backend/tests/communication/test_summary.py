"""The indicators of the month and the year's summary of weeks and accounts."""

from datetime import date

import pytest

from gobernar360.core.db import tenant_session
from gobernar360.dashboards.communication import summary
from gobernar360.platform.access import system_context
from tests.communication.factories import BASE, TODAY, make_account, make_post, member
from tests.factories import current_overview, make_municipality


def ask(municipality, function, *args):
    with tenant_session(municipality.id) as db:
        return function(system_context(db, municipality.id), *args)


def values(municipality, day=TODAY) -> dict:
    return {row.key: row.value for row in ask(municipality, summary.get_summary, day)}


@pytest.fixture
def town(client):
    return member(client, "viewer")


def test_posts_of_the_month_count_up_to_the_day(town):
    account = make_account(town)
    for day in (1, 10, 15, 20):
        make_post(town, account, published_on=date(2026, 6, day))
    make_post(town, account, published_on=date(2026, 5, 31))

    assert values(town)["communication.posts_month"] == 3
    assert values(town, date(2026, 6, 30))["communication.posts_month"] == 4
    assert values(town, date(2026, 5, 31))["communication.posts_month"] == 1


def test_interactions_sum_four_figures_and_ignore_missing_ones(town):
    account = make_account(town)
    make_post(town, account, published_on=date(2026, 6, 1), likes=10, comments=2, shares=3, saves=5)
    make_post(town, account, published_on=date(2026, 6, 2), likes=7)
    make_post(town, account, published_on=date(2026, 6, 3))
    make_post(town, account, published_on=date(2026, 6, 4), reach=900, link_clicks=40)

    assert values(town)["communication.interactions_month"] == 27


def test_the_rate_uses_only_posts_with_reach_and_interactions(town):
    account = make_account(town)
    make_post(town, account, published_on=date(2026, 6, 1), reach=1000, likes=30, comments=10)
    make_post(town, account, published_on=date(2026, 6, 2), reach=1000, likes=20)
    # Without reach, or without any interaction figure, they say nothing about the rate.
    make_post(town, account, published_on=date(2026, 6, 3), likes=500)
    make_post(town, account, published_on=date(2026, 6, 4), reach=5000)
    make_post(town, account, published_on=date(2026, 6, 5), reach=0, likes=4)

    assert values(town)["communication.engagement_rate"] == pytest.approx(0.03)


def test_the_rate_is_none_without_data(town):
    make_post(town, make_account(town), published_on=date(2026, 6, 1))

    assert values(town)["communication.engagement_rate"] is None


def test_nothing_is_given_before_anything_is_loaded(town):
    make_account(town)

    assert ask(town, summary.get_summary, TODAY) == []
    assert ask(make_municipality("Saira"), summary.get_summary, TODAY) == []


def test_every_indicator_key_is_in_the_catalogue_with_its_unit(town):
    make_post(town, make_account(town), published_on=date(2026, 6, 1))
    catalogue = {definition.key: definition for definition in summary.INDICATORS}

    rows = ask(town, summary.get_summary, TODAY)

    assert rows
    assert all(row.key in catalogue and row.unit == catalogue[row.key].unit for row in rows)
    assert catalogue["communication.posts_month"].reconstructible is True
    assert not any(definition.aggregate for definition in summary.INDICATORS)
    assert all(definition.name for definition in summary.INDICATORS)


def test_the_overview_shows_the_indicators(client, town):
    make_post(town, make_account(town), published_on=date(2026, 6, 1))

    [section] = current_overview(client.get("/api/overview").json())

    assert section["dashboard_key"] == "communication"
    assert section["indicators"][0]["key"] == "communication.posts_month"


def test_weeks_start_on_monday_and_split_by_account(client, town):
    city = make_account(town, label="Municipalidad")
    mayor = make_account(town, kind="mayor", label="Intendente")
    # 2026-06-01 is a Monday.
    make_post(town, city, published_on=date(2026, 5, 31))
    make_post(town, city, published_on=date(2026, 6, 1))
    make_post(town, city, published_on=date(2026, 6, 7))
    make_post(town, mayor, published_on=date(2026, 6, 8))

    body = client.get(f"{BASE}/summary", params={"year": 2026}).json()

    weeks = {(row["week_start"], row["account_id"]): row["posts"] for row in body["weekly"]}
    assert weeks == {
        ("2026-05-25", str(city.id)): 1,
        ("2026-06-01", str(city.id)): 2,
        ("2026-06-08", str(mayor.id)): 1,
    }


def test_days_since_the_last_post_uses_the_pinned_today(client, town):
    city = make_account(town, label="Municipalidad")
    make_account(town, kind="mayor", label="Intendente")
    make_post(town, city, published_on=date(2026, 6, 5))
    make_post(town, city, published_on=date(2026, 6, 10))

    body = client.get(f"{BASE}/summary", params={"year": 2026}).json()

    pulse = {row["label"]: row for row in body["accounts"]}
    assert pulse["Municipalidad"]["last_post_on"] == "2026-06-10"
    assert pulse["Municipalidad"]["days_since"] == 5
    assert pulse["Intendente"]["last_post_on"] is None
    assert pulse["Intendente"]["days_since"] is None


def test_an_inactive_account_is_left_out_of_the_pulse(client, town):
    make_account(town, label="Vieja", active=False)

    assert client.get(f"{BASE}/summary").json()["accounts"] == []


def test_the_year_defaults_to_the_current_one_and_other_years_are_empty(client, town):
    make_post(town, make_account(town), published_on=date(2026, 6, 1))

    assert client.get(f"{BASE}/summary").json()["year"] == 2026
    assert client.get(f"{BASE}/summary", params={"year": 2025}).json()["weekly"] == []


def test_posts_are_counted_by_calendar_month_of_the_year(client, town):
    city = make_account(town)
    # A week that starts in May still counts its June days in June.
    for day in (date(2026, 5, 31), date(2026, 6, 1), date(2026, 6, 30), date(2025, 6, 1)):
        make_post(town, city, published_on=day)

    body = client.get(f"{BASE}/summary", params={"year": 2026}).json()

    assert body["monthly"] == [0, 0, 0, 0, 1, 2, 0, 0, 0, 0, 0, 0]
    assert client.get(f"{BASE}/summary", params={"year": 2024}).json()["monthly"] == [0] * 12
