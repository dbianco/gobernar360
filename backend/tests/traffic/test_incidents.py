"""The register of road incidents, and who learns where one was."""

import csv
import io
import uuid
from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from gobernar360.core.db import Base
from gobernar360.dashboards.traffic.models import Incident
from gobernar360.platform.models import MonthlyReport
from tests.contract import trail
from tests.factories import admin_session, login, make_membership, make_municipality, make_user
from tests.platform.geo.factories import make_zone, point, square
from tests.platform.open_data import CATALOG, OPEN_DATA, PUBLICATION, publish, turn_on
from tests.traffic.factories import BASE, MAP, RESERVED, make_fines, make_incident, make_infraction
from tests.traffic.factories import member as sign_in

ADDRESS = "San Martín y Belgrano"
NEW = {
    "date": "2026-06-14",
    "time": "21:05",
    "kind": "run_over",
    "injured": 1,
    "killed": 0,
    "vehicles": ["motorcycle", "car", "car"],
    "address": f" {ADDRESS} ",
    "circumstances": RESERVED,
}


def incidents(client, **params) -> list[dict]:
    response = client.get(f"{BASE}/incidents", params=params)
    assert response.status_code == 200, response.text
    return response.json()["items"]


def test_an_incident_is_recorded_corrected_and_deleted(client):
    sign_in(client)

    made = client.post(f"{BASE}/incidents", json=NEW)

    assert made.status_code == 201, made.text
    incident = made.json()
    assert incident == {
        "id": incident["id"],
        "date": "2026-06-14",
        "time": "21:05",
        "kind": "run_over",
        "severity": "injured",
        "injured": 1,
        "killed": 0,
        # Each once, in the order they are always in.
        "vehicles": ["car", "motorcycle"],
        "address": ADDRESS,
        "zones": [],
        "circumstances": RESERVED,
    }
    url = f"{BASE}/incidents/{incident['id']}"
    changed = client.patch(url, json={"killed": 1, "time": None, "circumstances": "Otra cosa"})
    assert changed.json() == incident | {
        "killed": 1,
        "severity": "fatal",
        "time": None,
        "circumstances": "Otra cosa",
    }
    assert client.get(url).json() == changed.json()
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


def test_the_trail_says_the_circumstances_were_written_and_not_what_they_say(client):
    sign_in(client)
    made = client.post(f"{BASE}/incidents", json=NEW).json()
    client.patch(f"{BASE}/incidents/{made['id']}", json={"circumstances": f"{RESERVED}!"})
    client.patch(f"{BASE}/incidents/{made['id']}", json={"injured": 2})
    client.delete(f"{BASE}/incidents/{made['id']}")

    entries = [entry for entry in trail() if entry.entity_type == "traffic_incidents"]

    assert [entry.action for entry in entries] == ["create", "update", "update", "delete"]
    assert entries[0].changes["circumstances"] == "[reserved]"
    assert entries[0].changes["kind"] == "run_over"
    assert entries[1].changes == {"circumstances": "[reserved]"}
    assert entries[2].changes == {"injured": 2}
    assert "Juana" not in str([entry.changes for entry in entries])


@pytest.mark.parametrize(
    "wrong",
    [
        {"date": "2026-06-16"},  # Tomorrow.
        {"date": None},
        {"time": "24:00"},
        {"time": "8:30"},
        {"time": "08:30\n"},
        {"kind": "theft"},
        {"injured": -1},
        {"killed": 1000},
        {"vehicles": ["plane"]},
        {"address": "a" * 201},
        {"circumstances": "a" * 5001},
        # There is no place for who it was.
        {"plate": "AB123CD"},
        {"driver": "Juana Pérez"},
        {"dni": "30222111"},
    ],
)
def test_what_is_not_an_incident_is_refused(client, wrong):
    municipality = sign_in(client)
    existing = make_incident(municipality)
    assert client.post(f"{BASE}/incidents", json=NEW | wrong).status_code == 422
    assert client.patch(f"{BASE}/incidents/{existing.id}", json=wrong).status_code == 422


def test_the_database_refuses_it_too(client):
    municipality = make_municipality()
    for wrong in (
        {"kind": "theft"},
        {"time": "25:00"},
        {"killed": -1},
        {"vehicles": ["car", "plane"]},
    ):
        with pytest.raises(IntegrityError):
            make_incident(municipality, **wrong)


def test_the_list_is_narrowed_and_the_last_ones_come_first(client):
    municipality = sign_in(client)
    make_incident(municipality, date(2026, 6, 1), time="09:00", address="Uno")
    make_incident(municipality, date(2026, 6, 1), time="10:00", address="Dos", injured=1)
    make_incident(municipality, date(2026, 6, 1), time=None, address="Tres", injured=2, killed=1)
    make_incident(municipality, date(2025, 12, 31), address="Bulevar Sur", kind="fall")

    def found(**params):
        return [row["address"] for row in incidents(client, **params)]

    assert found() == ["Dos", "Uno", "Tres", "Bulevar Sur"]
    assert found(year=2025) == ["Bulevar Sur"]
    assert found(kind="fall") == ["Bulevar Sur"]
    assert found(severity="fatal") == ["Tres"]
    assert found(severity="injured") == ["Dos"]
    assert found(severity="damage") == ["Uno", "Bulevar Sur"]
    assert found(q="sur bulevar") == ["Bulevar Sur"]
    # Never what is reserved.
    assert found(q="Juana") == []
    assert found(limit=1, offset=1) == ["Uno"]
    assert client.get(f"{BASE}/incidents", params={"kind": "theft"}).status_code == 422


# What viewers learn


def test_a_viewer_gets_neither_the_place_nor_what_was_written(client):
    municipality = make_municipality()
    make_zone(municipality, "Centro", square(0, 0))
    incident = make_incident(municipality, location=point(0.25, 0.75))
    sign_in(client, "viewer", municipality=municipality)

    [row] = incidents(client)

    assert (row["date"], row["kind"], row["vehicles"]) == ("2026-06-01", "collision", ["car"])
    assert (row["address"], row["zones"], row["circumstances"]) == (None, None, None)
    for url in (
        f"{BASE}/incidents",
        f"{BASE}/incidents/{incident.id}",
        f"{BASE}/summary",
        f"{BASE}/export/incidents.csv",
        f"{MAP}/features?bbox=-180,-90,180,90&zoom=18",
        f"{MAP}/zones",
        f"{MAP}/zones.csv",
        "/api/overview",
    ):
        answer = client.get(url)
        assert answer.status_code == 200, url
        for secret in ("Juana", "AB123CD", "Belgrano", "61.9975", "31.9925", "coordinates"):
            assert secret not in answer.text, url
    assert client.get(f"{MAP}/{incident.id}/location").status_code == 403
    assert client.get(f"{MAP}/unzoned").status_code == 403


def test_a_viewer_cannot_find_out_by_searching(client):
    municipality = make_municipality()
    make_incident(municipality)
    sign_in(client, "viewer", municipality=municipality)
    assert client.get(f"{BASE}/incidents", params={"q": "Belgrano"}).status_code == 403
    # The box left empty is not a search.
    assert len(incidents(client, q=" ")) == 1


def test_few_in_a_zone_are_not_counted_for_a_viewer(client):
    municipality = make_municipality()
    for index, (name, count) in enumerate((("Centro", 6), ("Norte", 2), ("Sur", 7))):
        make_zone(municipality, name, square(index * 2, 0))
        for number in range(count):
            make_incident(municipality, location=point(index * 2 + 0.1 + number / 100, 0.5))

    def counts():
        rows = client.get(f"{MAP}/zones").json()["zones"]
        return {row["zone"]["name"]: row["values"]["incidents"] for row in rows}

    sign_in(client, municipality=municipality)
    assert counts() == {"Centro": 6, "Norte": 2, "Sur": 7}
    sign_in(client, "viewer", "leo@noetinger.test", municipality)
    # The smallest of the rest too: two would be the total minus the others.
    assert counts() == {"Centro": None, "Norte": None, "Sur": 7}


def test_the_breakdown_is_of_the_year_asked_for(client):
    municipality = make_municipality()
    make_zone(municipality, "Centro", square(0, 0))
    make_incident(municipality, location=point(0.5, 0.5), injured=2, killed=1)
    make_incident(municipality, date(2025, 3, 1), location=point(0.5, 0.5), injured=1)
    sign_in(client, municipality=municipality)

    def values(**params):
        return client.get(f"{MAP}/zones", params=params).json()["zones"][0]["values"]

    assert values() == {"incidents": 1, "hurt": 3}
    assert values(year=2025) == {"incidents": 1, "hurt": 1}


def test_outside_every_zone_it_is_accepted_and_listed_to_be_looked_at(client):
    municipality = make_municipality()
    make_zone(municipality, "Centro", square(0, 0))
    sign_in(client, municipality=municipality)
    made = client.post(f"{BASE}/incidents", json=NEW).json()

    placed = client.put(f"{MAP}/{made['id']}/location", json={"location": point(5, 5)})

    assert placed.status_code == 200, placed.text
    assert client.get(f"{BASE}/incidents/{made['id']}").json()["zones"] == []
    unzoned = client.get(f"{MAP}/unzoned").json()
    assert "14/06/2026 · San Martín y Belgrano" in str(unzoned)
    client.put(f"{MAP}/{made['id']}/location", json={"location": point(0.5, 0.5)})
    [zone] = client.get(f"{BASE}/incidents/{made['id']}").json()["zones"]
    assert zone["name"] == "Centro"


def test_the_file_of_a_year(client):
    municipality = make_municipality()
    make_zone(municipality, "Centro", square(0, 0))
    make_incident(
        municipality, location=point(0.5, 0.25), injured=1, vehicles=["car", "truck"], time=None
    )
    make_incident(municipality, date(2025, 3, 1))

    def rows(**params):
        response = client.get(f"{BASE}/export/incidents.csv", params=params)
        return list(csv.DictReader(io.StringIO(response.text.removeprefix("﻿"))))

    sign_in(client, municipality=municipality)
    assert rows() == [
        {
            "date": "2026-06-01",
            "time": "",
            "kind": "collision",
            "severity": "injured",
            "injured": "1",
            "killed": "0",
            "vehicles": "car;truck",
            "address": ADDRESS,
            "zones": "Centro",
            "latitude": "-31.9975",
            "longitude": "-61.995",
            "circumstances": RESERVED,
        }
    ]
    assert [row["date"] for row in rows(year=2025)] == ["2025-03-01"]
    sign_in(client, "viewer", "leo@noetinger.test", municipality)
    [row] = rows()
    assert list(row) == ["date", "time", "kind", "severity", "injured", "killed", "vehicles"]


# Who may do what


def test_only_editors_load_and_only_who_has_the_dashboard_sees_it(client):
    municipality = make_municipality()
    incident = make_incident(municipality)
    url = f"{BASE}/incidents/{incident.id}"
    sign_in(client, "viewer", municipality=municipality)
    assert client.post(f"{BASE}/incidents", json=NEW).status_code == 403
    assert client.patch(url, json={"injured": 1}).status_code == 403
    assert client.delete(url).status_code == 403
    make_membership(make_user("nadie@noetinger.test"), municipality)
    client.post("/api/auth/logout")
    login(client, "nadie@noetinger.test")
    assert client.get(f"{BASE}/incidents").status_code == 403


def test_another_municipality_s_do_not_exist(client):
    other = make_municipality("Saira")
    theirs = make_incident(other)
    make_fines(other, make_infraction(other), 5, 40)
    sign_in(client)
    url = f"{BASE}/incidents/{theirs.id}"
    assert incidents(client) == []
    assert client.get(url).status_code == 404
    assert client.patch(url, json={"injured": 1}).status_code == 404
    assert client.delete(url).status_code == 404
    assert client.get(f"{MAP}/{theirs.id}/location").status_code == 404
    assert client.get(f"{BASE}/infractions").json() == []
    assert client.get(f"{BASE}/fines", params={"year": 2026}).json() == []
    summary = client.get(f"{BASE}/summary").json()
    assert (summary["totals"]["incidents"], summary["fines"]) == (0, 0)
    assert client.get(f"{BASE}/incidents/{uuid.uuid4()}").status_code == 404


# What is published


def test_nothing_reserved_is_in_any_public_copy(client):
    """Everything the municipality can publish of it, published, and every public table read."""
    municipality = make_municipality()
    make_membership(make_user("ana@noetinger.test"), municipality, admin=True, enable=["traffic"])
    make_zone(municipality, "Centro", square(0, 0))
    for day in range(1, 9):
        make_incident(municipality, date(2026, 5, day), location=point(0.25, 0.75), injured=1)
    make_fines(municipality, make_infraction(municipality), 5, 40)
    sign_in(client, "editor", municipality=municipality)
    client.post("/api/auth/logout")
    login(client, "ana@noetinger.test")
    turn_on(client)
    client.put(f"{PUBLICATION}/dashboards/traffic", json={"published": True})
    for key in ("incidents_year", "injured_year", "killed_year", "fines_month"):
        done = client.put(f"{PUBLICATION}/indicators/traffic.{key}", json={"published": True})
        assert done.status_code == 200, done.text
    assert client.put(f"{OPEN_DATA}/catalog", json=CATALOG).status_code == 200
    for key in ("siniestros-viales", "multas-de-transito"):
        done = publish(client, key)
        assert done.status_code in (200, 204), done.text
    closed = client.post("/api/reports/2026/5/close", json={"comments": {}})
    assert closed.status_code == 201, closed.text
    report = closed.json()["id"]
    done = client.put(f"/api/reports/{report}/publication", json={"published": True})
    assert done.status_code == 204, done.text

    public = [name for name in Base.metadata.tables if name.startswith("public_")]
    with admin_session() as session:
        copies = "".join(
            str(session.execute(text(f"SELECT string_agg(t::text, '') FROM {name} t")).scalar())
            for name in public
        )
        content = str(session.query(MonthlyReport).one().content)

    assert "siniestros-viales" in copies and "traffic.incidents_year" in copies
    assert "Siniestros viales del mes" in content
    for secret in ("Juana", "AB123CD", "Belgrano", "61.9975", "08:30"):
        assert secret not in copies and secret not in content, secret
    anonymous = client.get("/api/public/noetinger/datasets/siniestros-viales.csv")
    assert anonymous.status_code == 200
    assert "2026-01-01,Choque,8,8," in anonymous.text
    fines = client.get("/api/public/noetinger/datasets/multas-de-transito.csv").text
    assert "2026-05-01,Falta de casco,40" in fines


def test_there_is_no_column_for_who_it_was():
    columns = set(Incident.__table__.columns.keys())
    assert columns == {
        "id",
        "municipality_id",
        "date",
        "time",
        "kind",
        "injured",
        "killed",
        "vehicles",
        "address",
        "circumstances",
        "location",
        "created_at",
        "updated_at",
        "created_by",
        "updated_by",
    }
