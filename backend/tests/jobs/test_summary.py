"""Offers, applications and people hired in a year, the indicators, the report and the digest."""

from datetime import date

import pytest

from gobernar360.core.db import tenant_session
from gobernar360.dashboards.jobs import report, summary
from gobernar360.platform.access import system_context
from tests.economic.factories import make_actor
from tests.factories import current_overview, make_municipality
from tests.jobs.factories import (
    BASE,
    TODAY,
    make_applicant,
    make_application,
    make_company,
    make_offer,
    member,
)


def ask(municipality, function, *args):
    with tenant_session(municipality.id) as db:
        return function(system_context(db, municipality.id), *args)


@pytest.fixture
def town(client):
    municipality = member(client, "viewer")
    bakery = make_company(municipality)
    yard = make_actor(municipality, "Corralón", cuit="30777777776")
    january = date(2026, 1, 10)
    first = make_offer(municipality, bakery, "A", openings=2, opened_on=january, state="filled")
    second = make_offer(municipality, bakery, "B", openings=3)
    make_offer(municipality, yard, "C", closes_on=date(2026, 6, 14))
    make_offer(municipality, yard, "D", opened_on=date(2025, 12, 1), state="closed")
    juana, hugo = make_applicant(municipality), make_applicant(municipality, first_name="Hugo")
    make_application(municipality, first, juana, "hired", january, state_on=date(2026, 2, 3))
    make_application(municipality, first, hugo, "discarded", january)
    make_application(municipality, second, hugo, "applied", date(2026, 6, 5))
    return municipality


def test_the_year_in_counts(client, town):
    body = client.get(f"{BASE}/summary").json()

    months = {row.pop("month"): row for row in body.pop("monthly")}
    employers = body.pop("employers")
    assert body == {
        "year": 2026,
        "open_offers": 1,
        "openings": 3,
        "expired": 1,
        "offers": 3,
        "applications": 3,
        "applicants": 2,
        "hired": 1,
    }
    assert months[1] == {"offers": 1, "applications": 2, "hired": 0}
    assert months[2] == {"offers": 0, "applications": 0, "hired": 1}
    assert months[6] == {"offers": 2, "applications": 1, "hired": 0}
    assert len(months) == 12
    assert [
        (row["employer"]["name"], row["offers"], row["openings"], row["hired"]) for row in employers
    ] == [("Panadería La Espiga", 2, 5, 1), ("Corralón", 1, 1, 0)]
    before = client.get(f"{BASE}/summary", params={"year": 2025}).json()
    assert (before["offers"], before["applications"], before["open_offers"]) == (1, 0, 1)


def test_the_indicators_are_of_the_year_up_to_the_day(client, town):
    def values(day):
        return {row.key: row.value for row in ask(town, summary.get_summary, day)}

    assert values(TODAY) == {
        "jobs.open_offers": 1,
        "jobs.applications_year": 3,
        "jobs.hired_year": 1,
    }
    assert values(date(2026, 1, 31))["jobs.applications_year"] == 2
    assert values(date(2026, 1, 31))["jobs.hired_year"] == 0
    assert ask(make_municipality("Saira"), summary.get_summary, TODAY) == []
    [section] = current_overview(client.get("/api/overview").json())
    assert section["indicators"][0] == {"key": "jobs.open_offers", "value": 1, "unit": None}


def test_the_report_and_the_digest_say_how_many(town):
    [table] = ask(town, report.report_tables, date(2026, 1, 1), date(2026, 1, 31))
    assert table.rows == [("Ofertas nuevas", 1), ("Postulaciones", 2), ("Personas contratadas", 0)]
    assert ask(town, report.report_tables, date(2026, 3, 1), date(2026, 3, 31)) == []
    assert ask(town, report.get_digest, date(2026, 2, 2), date(2026, 2, 8)) == [
        "Ofertas de empleo nuevas: 0. Postulaciones: 0. Personas contratadas: 1."
    ]
    assert ask(town, report.get_digest, date(2026, 3, 2), date(2026, 3, 8)) == []
