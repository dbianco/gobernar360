"""The counts of fines, by hand and from a file, and the kinds of infraction."""

import csv
import io
import uuid

import pytest
from sqlalchemy import select

from gobernar360.dashboards.traffic.models import FineCount
from tests.contract import check_reference, check_trace
from tests.factories import admin_session, make_municipality
from tests.imports.helpers import API, apply, choose, problems, rows, upload
from tests.traffic.factories import BASE, make_fines, make_infraction, member


def stored() -> dict[tuple[str, int, int], int]:
    with admin_session() as session:
        return {
            (row.infraction.name, row.year, row.month): row.count
            for row in session.scalars(select(FineCount))
        }


def put(client, infraction, month=5, count=12, year=2026):
    body = {"infraction_id": str(infraction.id), "year": year, "month": month, "count": count}
    return client.put(f"{BASE}/fines", json=body)


def test_a_month_s_count_is_stored_replaced_and_cleared(client):
    municipality = member(client)
    helmet = make_infraction(municipality)

    assert put(client, helmet).json() == {
        "infraction_id": str(helmet.id),
        "year": 2026,
        "month": 5,
        "count": 12,
    }
    assert put(client, helmet, count=0).json()["count"] == 0
    assert stored() == {("Falta de casco", 2026, 5): 0}
    assert len(client.get(f"{BASE}/fines", params={"year": 2026}).json()) == 1
    assert client.get(f"{BASE}/fines", params={"year": 2025}).json() == []
    assert put(client, helmet, count=None).status_code == 204
    assert put(client, helmet, count=None).status_code == 204
    assert stored() == {}


@pytest.mark.parametrize("wrong", [{"month": 0}, {"month": 13}, {"count": -1}, {"count": 1.5}])
def test_a_count_that_is_not_one_is_refused(client, wrong):
    helmet = make_infraction(member(client))
    assert put(client, helmet, **wrong).status_code == 422


def test_writing_leaves_a_trace_and_takes_no_id_of_somebody_else(client):
    municipality = member(client, "admin")
    helmet = make_infraction(municipality)
    fines = {"infraction_id": str(helmet.id), "year": 2026, "month": 5, "count": 12}
    check_trace(client, "PUT", f"{BASE}/fines", fines, "create")
    check_trace(client, "POST", f"{BASE}/infractions", {"name": "Velocidad"}, "create")
    url = f"{BASE}/infractions/{helmet.id}"
    check_trace(client, "PATCH", url, {"name": "Sin casco"}, "update")
    check_reference(client, "PUT", f"{BASE}/fines", fines, "infraction_id")
    theirs = make_infraction(make_municipality("Saira"))
    assert put(client, theirs).status_code == 422
    assert client.patch(f"{BASE}/infractions/{theirs.id}", json={"name": "x"}).status_code == 404
    assert client.delete(f"{BASE}/infractions/{uuid.uuid4()}").status_code == 404


def test_a_kind_in_use_cannot_be_deleted(client):
    municipality = member(client, "admin")
    helmet, speed = make_infraction(municipality), make_infraction(municipality, "Ángulo")
    make_fines(municipality, helmet, 5, 3)
    names = [row["name"] for row in client.get(f"{BASE}/infractions").json()]
    assert names == ["Ángulo", "Falta de casco"]
    assert client.delete(f"{BASE}/infractions/{speed.id}").status_code == 204
    refused = client.delete(f"{BASE}/infractions/{helmet.id}")
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "in_use")


def test_editors_load_counts_and_administrators_name_the_kinds(client):
    municipality = member(client)
    helmet = make_infraction(municipality)
    assert client.post(f"{BASE}/infractions", json={"name": "x"}).status_code == 403
    member(client, "viewer", "leo@noetinger.test", municipality)
    assert put(client, helmet).status_code == 403
    assert client.get(f"{BASE}/infractions").status_code == 200


def test_the_file_of_a_year(client):
    municipality = member(client, "viewer")
    helmet, other = make_infraction(municipality), make_infraction(municipality, "=Velocidad")
    make_fines(municipality, helmet, 5, 3)
    make_fines(municipality, other, 2, 7)
    make_fines(municipality, other, 2, 9, year=2025)
    text = client.get(f"{BASE}/export/fines.csv").text.removeprefix("﻿")
    assert list(csv.reader(io.StringIO(text))) == [
        ["year", "month", "infraction", "fines"],
        # Not a formula for the spreadsheet that opens it.
        ["2026", "2", "'=Velocidad", "7"],
        ["2026", "5", "Falta de casco", "3"],
    ]


# From the file of the fines office


def _upload(client, content, year=2026):
    draft = upload(client, "fines", content, dashboard="traffic")
    return choose(client, draft, options={"year": year})


def test_a_column_per_month_is_loaded_and_can_be_undone(client):
    municipality = member(client)
    helmet = make_infraction(municipality)
    make_infraction(municipality, "Velocidad")
    make_fines(municipality, helmet, 1, 5)
    make_fines(municipality, helmet, 2, 5)
    before = stored()
    file = "Infracción;Ene;Febrero;Marzo\nfalta de casco;5;6;\nVELOCIDAD;;;1.200\n"

    draft = _upload(client, file)

    assert [row["action"] for row in rows(client, draft)] == ["updated", "created"]
    assert draft["preview"]["notes"] == ["Multas de 2026: se agregan 1 cantidades y se corrigen 1."]
    apply(client, draft)
    assert stored() == {
        ("Falta de casco", 2026, 1): 5,
        ("Falta de casco", 2026, 2): 6,
        ("Velocidad", 2026, 3): 1200,
    }
    assert client.post(f"{API}/{draft['id']}/undo").status_code == 200
    assert stored() == before


def test_a_row_per_month_with_what_is_wrong_in_each(client):
    municipality = member(client)
    make_fines(municipality, make_infraction(municipality), 1, 5)
    file = (
        "Tipo;Mes;Cantidad\n"
        "Falta de casco;1;5\n"
        "Falta de casco;Marzo;8\n"
        "Falta de casco;3;9\n"
        "Falta de casco;;9\n"
        "Falta de casco;4;\n"
        "Falta de casco;5;2,5\n"
        "Falta de casco;6;-2\n"
        "Falta de luces;6;2\n"
        ";6;2\n"
    )

    draft = _upload(client, file)

    assert [row["action"] for row in rows(client, draft)] == [
        "skipped",
        "created",
        *["rejected"] * 7,
    ]
    found = problems(client, draft)
    assert sorted(found) == [4, 5, 6, 7, 8, 9, 10]
    assert "Falta de luces" in str(found[9])


def test_nothing_else_of_the_file_is_kept(client):
    municipality = member(client)
    make_infraction(municipality)
    file = "Infracción;Mes;Multas;Patente;Infractor\nFalta de casco;5;1;AB123CD;Juana Pérez\n"
    apply(client, _upload(client, file))
    assert stored() == {("Falta de casco", 2026, 5): 1}
