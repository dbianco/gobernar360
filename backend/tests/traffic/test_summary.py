"""Incidents and fines of a year, the indicators, the report, the digest and the open data."""

from datetime import date

import pytest

from gobernar360.core.db import tenant_session
from gobernar360.dashboards.traffic import datasets, digest, report, summary
from gobernar360.platform.access import system_context
from tests.factories import current_overview, make_municipality
from tests.traffic.factories import BASE, TODAY, make_fines, make_incident, make_infraction, member


@pytest.fixture
def town(client):
    municipality = member(client, "viewer")
    make_incident(municipality, date(2026, 1, 5), time="05:59", vehicles=["car", "truck"])
    make_incident(municipality, date(2026, 1, 31), time="06:00", injured=2)
    make_incident(municipality, date(2026, 6, 15), time="19:00", kind="fall", killed=1, vehicles=[])
    make_incident(municipality, date(2026, 6, 15), time=None, kind="fall", injured=1)
    make_incident(municipality, date(2025, 6, 15), injured=4)
    make_incident(municipality, date(2025, 6, 16))
    speed, helmet = make_infraction(municipality, "Velocidad"), make_infraction(municipality)
    make_infraction(municipality, "Sin cargar")
    make_fines(municipality, speed, 4, 10)
    make_fines(municipality, speed, 5, 5)
    make_fines(municipality, helmet, 5, 20)
    make_fines(municipality, helmet, 12, 99, year=2025)
    return municipality


def ask(municipality, function, *args):
    with tenant_session(municipality.id) as db:
        return function(system_context(db, municipality.id), *args)


def test_a_year_against_the_same_days_of_the_one_before(client, town):
    body = client.get(f"{BASE}/summary").json()

    assert (body["year"], body["compared_to"]) == (2026, "2026-06-15")
    assert body["totals"] == {"incidents": 4, "injured": 3, "killed": 1}
    assert body["before"] == {"incidents": 1, "injured": 4, "killed": 0}
    assert body["by_kind"] == [
        {"kind": "collision", "incidents": 2, "injured": 2, "killed": 0},
        {"kind": "run_over", "incidents": 0, "injured": 0, "killed": 0},
        {"kind": "fall", "incidents": 2, "injured": 1, "killed": 1},
        {"kind": "other", "incidents": 0, "injured": 0, "killed": 0},
    ]
    assert body["by_vehicle"] == [
        {"vehicle": "car", "incidents": 3},
        {"vehicle": "truck", "incidents": 1},
    ]
    assert {row["band"]: row["incidents"] for row in body["by_band"]} == {
        "dawn": 1,
        "morning": 1,
        "afternoon": 0,
        "night": 1,
        "unknown": 1,
    }
    months = {row.pop("month"): row for row in body["monthly"]}
    assert months[1] == {"incidents": 2, "incidents_before": 0, "fines": None}
    assert months[5] == {"incidents": 0, "incidents_before": 0, "fines": 25}
    assert months[6] == {"incidents": 2, "incidents_before": 2, "fines": None}
    assert len(months) == 12
    assert body["fines"] == 35
    assert body["by_infraction"] == [
        {"infraction": "Falta de casco", "fines": 20},
        {"infraction": "Velocidad", "fines": 15},
    ]


def test_a_past_year_is_whole(client, town):
    body = client.get(f"{BASE}/summary", params={"year": 2025}).json()
    assert body["compared_to"] == "2025-12-31"
    assert body["totals"] == {"incidents": 2, "injured": 4, "killed": 0}
    assert [row["band"] for row in body["by_band"]] == ["dawn", "morning", "afternoon", "night"]
    later = client.get(f"{BASE}/summary", params={"year": 2027}).json()
    assert later["before"]["incidents"] == 4


def test_the_day_that_only_some_years_have():
    assert summary.a_year_before(date(2028, 2, 29)) == date(2027, 2, 28)
    assert summary.a_year_before(date(2028, 2, 28)) == date(2027, 2, 28)


def test_the_indicators_are_of_the_year_up_to_the_day(client, town):
    def values(day):
        return {row.key: row.value for row in ask(town, summary.get_summary, day)}

    assert values(TODAY) == {
        "traffic.incidents_year": 4,
        "traffic.injured_year": 3,
        "traffic.killed_year": 1,
        "traffic.fines_month": 25,
    }
    assert values(date(2026, 4, 30))["traffic.fines_month"] == 10
    assert values(date(2026, 3, 31)) == {
        "traffic.incidents_year": 2,
        "traffic.injured_year": 2,
        "traffic.killed_year": 0,
        "traffic.fines_month": 99,
    }
    assert values(date(2025, 6, 15))["traffic.fines_month"] is None
    # Before anything was loaded.
    assert values(date(2025, 6, 14)) == {}
    [section] = current_overview(client.get("/api/overview").json())
    assert section["indicators"][0] == {"key": "traffic.incidents_year", "value": 4, "unit": None}


def test_the_report_has_counts_and_no_place(town):
    incidents = ask(town, report.report_tables, date(2026, 1, 1), date(2026, 1, 31))
    assert [table.rows for table in incidents] == [[("Choque", 2, 2, 0)]]
    fines = ask(town, report.report_tables, date(2026, 5, 1), date(2026, 5, 31))
    assert [(table.key, table.rows) for table in fines] == [
        ("traffic.fines", [("Falta de casco", 20), ("Velocidad", 5)])
    ]
    assert ask(town, report.report_tables, date(2026, 2, 1), date(2026, 2, 28)) == []


def test_the_digest_says_how_many(town):
    assert ask(town, digest.get_digest, date(2026, 6, 15), date(2026, 6, 21)) == [
        "Siniestros viales: 2. Personas heridas: 1. Fallecidas: 1."
    ]
    assert ask(town, digest.get_digest, date(2026, 6, 8), date(2026, 6, 14)) == []


def test_the_open_data_is_by_year_and_kind_and_by_month_and_infraction(town):
    incidents, fines = (ask(town, one.query, TODAY) for one in datasets.DATASETS)
    assert incidents.rows == [
        (date(2025, 1, 1), "Choque", 2, 4, 0),
        (date(2026, 1, 1), "Choque", 2, 2, 0),
        (date(2026, 1, 1), "Caída", 2, 1, 1),
    ]
    assert incidents.temporal == (date(2025, 1, 1), TODAY)
    assert fines.rows == [
        (date(2025, 12, 1), "Falta de casco", 99),
        (date(2026, 4, 1), "Velocidad", 10),
        (date(2026, 5, 1), "Falta de casco", 20),
        (date(2026, 5, 1), "Velocidad", 5),
    ]
    assert fines.temporal == (date(2025, 12, 1), date(2026, 5, 31))
    assert incidents.modified is not None and fines.modified is not None


def test_with_nothing_loaded_there_is_nothing_to_say(client):
    empty = make_municipality()
    assert ask(empty, summary.get_summary, TODAY) == []
    assert [ask(empty, one.query, TODAY).rows for one in datasets.DATASETS] == [[], []]
