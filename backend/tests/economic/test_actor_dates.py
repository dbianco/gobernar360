"""When an actor started and when it stopped existing."""

import csv
import io
from datetime import date

from gobernar360.platform.clock import get_today
from tests.economic.factories import BASE, EMAIL, economic_member, make_actor
from tests.factories import login

TODAY = date(2026, 6, 15)


def _editor(client):
    municipality = economic_member("editor")
    login(client, EMAIL)
    client.app.dependency_overrides[get_today] = lambda: TODAY
    return municipality


def _names(client, **params):
    response = client.get(f"{BASE}/actors", params=params)
    assert response.status_code == 200, response.text
    return [item["name"] for item in response.json()["items"]]


def test_an_actor_is_created_with_its_start_and_its_end(client):
    _editor(client)

    created = client.post(
        f"{BASE}/actors",
        json={"name": "Molino", "started_on": "2020-03-01", "ended_on": "2026-01-31"},
    )
    plain = client.post(f"{BASE}/actors", json={"name": "Almacén"})

    assert created.status_code == 201
    assert (created.json()["started_on"], created.json()["ended_on"]) == (
        "2020-03-01",
        "2026-01-31",
    )
    assert (plain.json()["started_on"], plain.json()["ended_on"]) == (None, None)


def test_the_end_cannot_come_before_the_start(client):
    municipality = _editor(client)
    actor = make_actor(municipality, "Molino", started_on=date(2020, 3, 1))

    created = client.post(
        f"{BASE}/actors",
        json={"name": "Taller", "started_on": "2020-03-01", "ended_on": "2019-12-31"},
    )
    # Against the start already stored, and then against the one sent along.
    before_stored = client.patch(f"{BASE}/actors/{actor.id}", json={"ended_on": "2020-02-29"})
    before_sent = client.patch(
        f"{BASE}/actors/{actor.id}", json={"started_on": "2021-01-01", "ended_on": "2020-12-31"}
    )
    same_day = client.patch(f"{BASE}/actors/{actor.id}", json={"ended_on": "2020-03-01"})

    assert (created.status_code, before_stored.status_code, before_sent.status_code) == (
        422,
        422,
        422,
    )
    assert created.json()["error"]["code"] == "validation_error"
    assert before_stored.json()["error"]["code"] == "validation_error"
    assert same_day.status_code == 200


def test_the_end_is_given_and_taken_back_with_a_patch(client):
    municipality = _editor(client)
    actor = make_actor(municipality, "Molino")

    ended = client.patch(f"{BASE}/actors/{actor.id}", json={"ended_on": "2026-02-01"})
    resumed = client.patch(f"{BASE}/actors/{actor.id}", json={"ended_on": None})

    assert ended.json()["ended_on"] == "2026-02-01"
    assert resumed.json()["ended_on"] is None


def test_the_list_can_be_of_the_active_the_ended_or_all(client):
    municipality = _editor(client)
    make_actor(municipality, "Activo sin fechas")
    make_actor(municipality, "Activo con alta", started_on=date(2020, 1, 1))
    make_actor(municipality, "Dado de baja", ended_on=date(2026, 6, 14))
    make_actor(municipality, "Baja hoy", ended_on=TODAY)
    make_actor(municipality, "Baja futura", ended_on=date(2026, 12, 31))
    make_actor(municipality, "Empieza después", started_on=date(2026, 7, 1))

    assert _names(client, status="active") == [
        "Activo con alta",
        "Activo sin fechas",
        "Baja futura",
    ]
    assert _names(client, status="ended") == ["Baja hoy", "Dado de baja"]
    assert len(_names(client)) == len(_names(client, status="all")) == 6
    assert client.get(f"{BASE}/actors", params={"status": "otro"}).status_code == 422


def test_the_summary_and_the_reports_count_only_the_active(client):
    municipality = _editor(client)
    make_actor(municipality, "Activo")
    make_actor(municipality, "Dado de baja", ended_on=date(2026, 1, 1))

    summary = client.get(f"{BASE}/summary", params={"year": 2026}).json()
    reports = client.get(f"{BASE}/reports", params={"year": 2026}).json()

    assert summary["actors"]["total"] == 1
    assert sum(item["count"] for item in reports["actors_by_type"]) == 1
    assert sum(item["count"] for item in reports["actors_by_sector"]) == 1


def test_the_indicator_counts_the_actors_active_on_each_day():
    from gobernar360.core.db import tenant_session
    from gobernar360.dashboards.economic import summary
    from gobernar360.platform.access import system_context
    from tests.factories import make_municipality

    municipality = make_municipality()
    make_actor(municipality, "Siempre")
    make_actor(municipality, "Desde marzo", started_on=date(2026, 3, 1))
    make_actor(municipality, "Hasta abril", ended_on=date(2026, 4, 30))

    def actors_on(day):
        with tenant_session(municipality.id) as db:
            values = {
                i.key: i.value
                for i in summary.get_summary(system_context(db, municipality.id), day)
            }
        return values["economic.actors"]

    assert [actors_on(date(2026, month, 1)) for month in (2, 3, 4, 5, 6)] == [2, 3, 3, 2, 2]
    assert actors_on(date(2026, 4, 30)) == 2


def test_the_csv_has_the_dates(client):
    municipality = _editor(client)
    make_actor(municipality, "Molino", started_on=date(2020, 3, 1), ended_on=date(2026, 1, 31))

    text = client.get(f"{BASE}/export/actors.csv").content.decode("utf-8").removeprefix("﻿")
    rows = list(csv.DictReader(io.StringIO(text)))

    assert (rows[0]["started"], rows[0]["ended"]) == ("2020-03-01", "2026-01-31")
