"""Managing the datasets of the catalogue, and the public log of their changes."""

import csv
import io
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError

from gobernar360.core.db import public_session, tenant_session
from gobernar360.platform import clock
from gobernar360.platform.clock import get_today
from gobernar360.platform.models import AuditLog, Membership, Person
from gobernar360.platform.open_data.models import DatasetVersion, OpenDataset, PublicDatasetVersion
from gobernar360.platform.snapshots import take_snapshots
from tests.factories import (
    admin_session,
    login,
    make_membership,
    make_user,
)
from tests.platform.open_data import (
    CATALOG,
    HISTORY,
    OPEN_DATA,
    PUBLIC,
    SCHOOLS,
    TODAY,
    add,
    admin,
    budget_dashboard,
    facility,
    open_catalog,
    publish,
    publish_indicator,
    snapshot,
    turn_on,
)

NOW = datetime(2026, 11, 20, 15, 0, tzinfo=UTC)
LATER = datetime(2026, 12, 4, 15, 0, tzinfo=UTC)
KEY = "compras-por-area"
DETAILS = {
    "title": "Compras por área",
    "description": "Lo que compró cada área.",
    "source": "Secretaría de Hacienda",
    "themes": ["ECON"],
    "keywords": ["compras"],
    "periodicity": "R/P3M",
}
NO_PARTS = {"parts_added": [], "parts_changed": [], "parts_removed": []}
FILE = "Área;Compras;Monto\nObras;12;1.500,50\nSalud;3;800\n"


@pytest.fixture(autouse=True)
def pinned(client, monkeypatch):
    client.app.dependency_overrides[get_today] = lambda: TODAY
    at(monkeypatch, NOW)


def at(monkeypatch, moment):
    monkeypatch.setattr(clock, "get_now", lambda: moment)


@pytest.fixture
def anonymous(client):
    with TestClient(client.app) as other:
        yield other


def create(client, **changes):
    return client.post(f"{OPEN_DATA}/datasets", json=DETAILS | changes)


def upload(client, key=KEY, text=FILE, **fields):
    body = {"csv": text, "updated_on": "2026-10-31"} | fields
    return client.post(f"{OPEN_DATA}/datasets/{key}/versions", json=body)


def preview(client, key=KEY, text=FILE, **fields):
    return client.post(f"{OPEN_DATA}/datasets/{key}/preview", json={"csv": text} | fields)


def set_details(client, key=KEY, **changes):
    return client.put(f"{OPEN_DATA}/datasets/{key}/details", json=DETAILS | changes)


def detail(client, key=KEY):
    return client.get(f"{OPEN_DATA}/datasets/{key}").json()


def log(anonymous, key=KEY):
    return anonymous.get(f"{PUBLIC}/noetinger/datasets/{key}/versions")


def rows(anonymous, path, slug="noetinger"):
    response = anonymous.get(f"{PUBLIC}/{slug}/datasets/{path}")
    assert response.status_code == 200, response.text
    return list(csv.reader(io.StringIO(response.content.decode())))


def harvested(anonymous, key=KEY):
    catalog = anonymous.get(f"{PUBLIC}/noetinger/data.json").json()
    return next((d for d in catalog["dataset"] if d["identifier"] == key), None)


def error(response):
    return response.status_code, response.json()["error"]["code"]


def published(client, **kwargs):
    """Noetinger with its own dataset in the catalogue, at its first version."""
    municipality = open_catalog(client, **kwargs)
    assert create(client).status_code == 201
    assert upload(client).status_code == 201
    return municipality


# Who may


def test_a_member_with_the_permission_manages_the_open_data_and_nothing_else(client, anonymous):
    noetinger = open_catalog(client)
    membership = make_membership(make_user("carla@noetinger.test"), noetinger)
    client.post("/api/auth/logout")
    login(client, "carla@noetinger.test")
    assert client.get(OPEN_DATA).status_code == 403
    assert create(client).status_code == 403

    client.post("/api/auth/logout")
    login(client, "ana@noetinger.test")
    url = f"/api/admin/users/{membership.id}"
    changed = client.patch(url, json={"manages_open_data": True}).json()
    assert (changed["manages_open_data"], changed["is_admin"]) == (True, False)
    client.post("/api/auth/logout")
    login(client, "carla@noetinger.test")

    assert client.get("/api/auth/me").json()["memberships"][0]["manages_open_data"] is True
    assert create(client).status_code == 201
    assert upload(client).status_code == 201
    assert client.put(f"{OPEN_DATA}/catalog", json=CATALOG).status_code == 200
    assert log(anonymous).json()[0]["author"] == "Carla@Noetinger.Test".split("@")[0]
    for other in ("/api/publication", "/api/admin/users"):
        assert client.get(other).status_code == 403


def test_the_permission_is_given_when_adding_somebody_and_audited(client):
    admin(client)
    body = {"email": "leo@noetinger.test", "full_name": "Leo", "manages_open_data": True}

    assert client.post("/api/admin/users", json=body).json()["manages_open_data"] is True

    with admin_session() as session:
        assert session.scalar(
            select(Membership.manages_open_data).where(Membership.is_admin.is_(False))
        )
        assert session.scalar(
            select(AuditLog.changes).where(AuditLog.entity_type == "memberships")
        ) == {
            "email": "leo@noetinger.test",
            "is_admin": False,
            "grants": {},
            "manages_open_data": True,
        }


def test_every_route_needs_the_permission(client):
    noetinger = published(client)
    make_membership(make_user("luis@noetinger.test"), noetinger)
    client.post("/api/auth/logout")
    login(client, "luis@noetinger.test")

    base = f"{OPEN_DATA}/datasets/{KEY}"
    answers = [
        client.get(base),
        client.delete(base),
        client.get(f"{base}/file.csv"),
        client.delete(f"{base}/file"),
        client.delete(f"{base}/versions/1/files"),
        set_details(client),
        preview(client),
        upload(client),
        publish(client, KEY),
    ]
    assert [answer.status_code for answer in answers] == [403] * 9


# The municipality's own datasets


def test_a_dataset_is_created_and_its_file_is_its_first_version(client, anonymous):
    open_catalog(client)

    created = create(client)
    assert (created.status_code, created.json()["key"]) == (201, KEY)
    assert created.json()["versions"] == []
    assert harvested(anonymous) is None

    uploaded = upload(client, note="Primera carga.").json()

    assert rows(anonymous, f"{KEY}.csv") == [
        ["area", "compras", "monto"],
        ["Obras", "12", "1500.5"],
        # Three purchases are fewer than five.
        ["Salud", "", "800"],
    ]
    assert anonymous.get(f"{PUBLIC}/noetinger/datasets/{KEY}.json").json()[0] == {
        "area": "Obras",
        "compras": 12,
        "monto": 1500.5,
    }
    assert (uploaded["origin"], uploaded["own"], uploaded["external"]) == ("file", True, True)
    assert uploaded["signed_as"] == "Ana"
    assert log(anonymous).json() == [
        {
            "number": 1,
            "published_at": "2026-11-20T15:00:00Z",
            "author": "Ana",
            "note": "Primera carga.",
            "label": "",
            "changes": {
                "data": True,
                "fields": [],
                "rows_before": None,
                "columns_added": [],
                "columns_removed": [],
                **NO_PARTS,
            },
            "data_modified_at": "2026-10-31T15:00:00Z",
            "rows": 2,
            "withdrawn": False,
            "downloads": [
                {"format": "csv", "path": f"/datasets/{KEY}/versions/1.csv",
                 "bytes": len(anonymous.get(f"{PUBLIC}/noetinger/datasets/{KEY}.csv").content)},
                {"format": "json", "path": f"/datasets/{KEY}/versions/1.json",
                 "bytes": len(anonymous.get(f"{PUBLIC}/noetinger/datasets/{KEY}.json").content)},
            ],
        }
    ]  # fmt: skip
    dataset = harvested(anonymous)
    assert {name: dataset[name] for name in ("title", "description", "source", "superTheme",
            "keyword", "accrualPeriodicity", "version")} == {
        "title": "Compras por área",
        "description": "Lo que compró cada área.",
        "source": "Secretaría de Hacienda",
        "superTheme": ["ECON"],
        "keyword": ["compras"],
        "accrualPeriodicity": "R/P3M",
        "version": "1",
    }  # fmt: skip


def test_creating_needs_the_catalogue_presented(client):
    admin(client)
    assert error(create(client)) == (422, "catalog_not_ready")


@pytest.mark.parametrize(
    "change",
    [
        {"title": " "},
        {"title": "t" * 101},
        {"description": ""},
        {"themes": []},
        {"themes": ["MUNI"]},
        {"periodicity": "mensual"},
        {"keywords": ["¿qué?"]},
        {"source": "s" * 301},
    ],
)
def test_a_dataset_says_what_the_profile_asks_for(client, change):
    open_catalog(client)

    assert error(create(client, **change)) == (422, "validation_error")
    assert KEY not in [d["key"] for d in client.get(OPEN_DATA).json()["datasets"]]


def test_addresses_are_never_repeated(client):
    open_catalog(client)

    titles = ("Compras por área", "Compras por Área", "Establecimientos educativos", "¡¡¡!!!")
    keys = [create(client, title=title).json()["key"] for title in titles]

    assert keys == [KEY, f"{KEY}-2", f"{SCHOOLS}-2", "datos"]


def test_an_own_dataset_is_deleted_with_its_versions(client, anonymous):
    noetinger = published(client)
    add(facility(noetinger))
    publish(client, SCHOOLS)

    assert client.delete(f"{OPEN_DATA}/datasets/{KEY}").status_code == 204

    assert harvested(anonymous) is None
    assert log(anonymous).status_code == 404
    assert client.get(f"{OPEN_DATA}/datasets/{KEY}").status_code == 404
    # Those of the platform are hidden, not deleted.
    assert error(client.delete(f"{OPEN_DATA}/datasets/{SCHOOLS}")) == (404, "not_found")
    assert harvested(anonymous, SCHOOLS) is not None
    with admin_session() as session:
        assert session.scalars(select(OpenDataset.dataset_key)).all() == [SCHOOLS]


# Versions


def test_a_new_file_is_a_new_version_and_the_old_one_stays(client, anonymous, monkeypatch):
    published(client)
    at(monkeypatch, LATER)
    client.app.dependency_overrides[get_today] = lambda: date(2026, 12, 4)

    new = "Área;Monto;Proveedores\nObras;2000;7\nSalud;900;8\nAmbiente;50;9\n"
    assert upload(client, text=new, updated_on="2026-11-30", note="Noviembre.").status_code == 201

    second, first = log(anonymous).json()
    assert (second["number"], second["author"], second["note"], second["rows"]) == (
        2, "Ana", "Noviembre.", 3)  # fmt: skip
    assert second["changes"] == {
        "data": True,
        "fields": [],
        "rows_before": 2,
        "columns_added": ["proveedores"],
        "columns_removed": ["compras"],
        **NO_PARTS,
    }
    assert (first["number"], first["published_at"]) == (1, "2026-11-20T15:00:00Z")
    assert rows(anonymous, f"{KEY}.csv")[1] == ["Obras", "2000", "7"]
    assert rows(anonymous, f"{KEY}/versions/2.csv") == rows(anonymous, f"{KEY}.csv")
    assert rows(anonymous, f"{KEY}/versions/1.csv")[1] == ["Obras", "12", "1500.5"]
    old = anonymous.get(f"{PUBLIC}/noetinger/datasets/{KEY}/versions/1.json")
    assert old.json()[0]["compras"] == 12
    assert old.headers["content-disposition"] == f'attachment; filename="{KEY}-v1.json"'
    assert anonymous.head(f"{PUBLIC}/noetinger/datasets/{KEY}/versions/1.csv").status_code == 200
    dataset = harvested(anonymous)
    # The day its data is from, and the moment a portal would notice the change.
    assert (dataset["dataModified"], dataset["modified"], dataset["issued"]) == (
        "2026-11-30T12:00:00-03:00",
        "2026-12-04T12:00:00-03:00",
        "2026-11-20T12:00:00-03:00",
    )


@pytest.mark.parametrize("file", ["3.csv", "0.csv", "1.pdf", "x.csv", "1"])
def test_a_version_that_does_not_exist_is_not_found(client, anonymous, file):
    published(client)

    response = anonymous.get(f"{PUBLIC}/noetinger/datasets/{KEY}/versions/{file}")

    assert response.status_code in (404, 422)


def test_the_same_file_again_is_not_a_version(client, anonymous):
    published(client)

    assert error(upload(client)) == (409, "dataset_unchanged")
    assert len(log(anonymous).json()) == 1
    # The same data of another day is.
    assert upload(client, updated_on="2026-11-15").status_code == 201
    assert log(anonymous).json()[0]["changes"] == {
        "data": False,
        "fields": ["updated"],
        "rows_before": 2,
        "columns_added": [],
        "columns_removed": [],
        **NO_PARTS,
    }


def test_correcting_what_it_says_is_a_version_without_new_data(client, anonymous, monkeypatch):
    published(client)
    at(monkeypatch, LATER)

    changed = set_details(client, title="Compras", source="Hacienda", note="Nombre más corto.")

    assert (changed.json()["title"], changed.json()["key"]) == ("Compras", KEY)
    [second, _] = log(anonymous).json()
    assert (second["changes"]["data"], second["changes"]["fields"], second["note"]) == (
        False, ["title", "source"], "Nombre más corto.")  # fmt: skip
    dataset = harvested(anonymous)
    assert (dataset["title"], dataset["source"]) == ("Compras", "Hacienda")
    assert dataset["dataModified"] == "2026-10-31T12:00:00-03:00"
    assert dataset["modified"] == "2026-12-04T12:00:00-03:00"
    # Saving without changing anything says so.
    assert error(set_details(client, title="Compras", source="Hacienda")) == (
        409,
        "dataset_unchanged",
    )


def test_what_a_column_means_is_corrected_with_a_version(client, anonymous):
    published(client)
    columns = preview(client).json()["columns"]
    fields = ("name", "type", "description", "units", "count", "points_are_thousands")
    columns = [{name: column[name] for name in fields} for column in columns]
    columns[2] |= {"description": "Monto con IVA.", "units": "Pesos"}

    assert upload(client, columns=columns).status_code == 201

    assert log(anonymous).json()[0]["changes"]["fields"] == ["columns"]
    [_, _, amount] = harvested(anonymous)["distribution"][0]["field"]
    assert (amount["description"], amount["units"]) == ("Monto con IVA.", "Pesos")
    # The next file keeps it.
    assert preview(client, text=FILE + "Ambiente;9;1\n").json()["columns"][2]["units"] == "Pesos"


def test_a_hidden_dataset_makes_no_version_until_it_is_shown(client, anonymous, monkeypatch):
    published(client)
    publish(client, KEY, published=False)
    assert log(anonymous).status_code == 404

    upload(client, text=FILE + "Ambiente;9;1\n", note="Se agregó Ambiente.")
    set_details(client, title="Compras")
    assert len(detail(client)["versions"]) == 1

    at(monkeypatch, LATER)
    publish(client, KEY)

    second, first = log(anonymous).json()
    # Everything changed while it was hidden, on the day it could be seen.
    assert (second["number"], second["published_at"]) == (2, "2026-12-04T15:00:00Z")
    assert (second["changes"]["data"], second["changes"]["fields"]) == (True, ["title"])
    assert (second["note"], first["number"]) == ("Se agregó Ambiente.", 1)
    # Hiding and showing it again is not a change.
    publish(client, KEY, published=False)
    publish(client, KEY)
    assert len(log(anonymous).json()) == 2


def test_a_change_carries_the_name_of_whoever_made_it_as_it_was(client, anonymous):
    noetinger = published(client)
    carla = make_user("carla@noetinger.test")
    make_membership(carla, noetinger, admin=True)
    publish(client, KEY, published=False)
    client.post("/api/auth/logout")
    login(client, "carla@noetinger.test")
    upload(client, text=FILE + "Ambiente;9;1\n")
    client.post("/api/auth/logout")
    login(client, "ana@noetinger.test")

    # Ana only shows what Carla changed.
    publish(client, KEY)
    with admin_session() as session, session.begin():
        session.execute(text("UPDATE users SET full_name = 'Otro nombre' WHERE id = :id"),
                        {"id": carla.id})  # fmt: skip
    turn_on(client)

    assert [entry["author"] for entry in log(anonymous).json()] == ["Carla", "Ana"]


def test_what_the_platform_brings_by_itself_is_of_nobody(
    client, anonymous, monkeypatch, demo_dashboard
):
    noetinger = open_catalog(client)
    snapshot(noetinger, 2026, 9, 8)
    snapshot(noetinger, 2026, 10, 9)
    publish_indicator(client)
    publish(client, HISTORY)
    assert log(anonymous, HISTORY).json()[0]["author"] == "Ana"

    take_snapshots(date(2026, 11, 30))
    at(monkeypatch, LATER)
    take_snapshots(date(2026, 12, 1))

    [second, first] = log(anonymous, HISTORY).json()
    assert (second["author"], second["rows"], second["changes"]["rows_before"]) == (None, 3, 2)
    # What the platform works out keeps only its last files: an old one may have an
    # indicator that is not published any more.
    assert (len(second["downloads"]), first["downloads"]) == (2, [])
    assert anonymous.get(f"{PUBLIC}/noetinger/datasets/{HISTORY}/versions/1.csv").status_code == 404


def test_what_changed_by_itself_is_not_told_as_the_doing_of_who_came_next(client, anonymous):
    """Ana hides counts from another number the day after an import nobody told the catalogue."""
    noetinger = published(client)
    add(facility(noetinger))
    publish(client, SCHOOLS)
    add(facility(noetinger, source_id="2", name="OTRA"))

    turn_on(client, threshold=20)

    assert [e["author"] for e in log(anonymous, SCHOOLS).json()] == [None, "Ana"]
    # That number is her choice, and it did change this one.
    assert [e["author"] for e in log(anonymous).json()] == ["Ana", "Ana"]
    assert rows(anonymous, f"{KEY}.csv")[1] == ["Obras", "", "1500.5"]


# Old versions follow today's rules


def test_old_files_hide_what_is_hidden_today(client, anonymous):
    noetinger = published(client)
    upload(client, text="Área;Compras\nObras;30\n")

    turn_on(client, threshold=20)
    assert rows(anonymous, f"{KEY}/versions/1.csv")[1] == ["Obras", "", "1500.5"]

    add(Person(municipality_id=noetinger.id, first_name="Obras", last_name="Sanitarias"))
    before = len(log(anonymous).json())
    upload(client, text="Área;Compras\nObras Sanitarias;30\n")
    upload(client, text="Área;Compras\nOtra;30\n")
    turn_on(client, threshold=20)
    assert rows(anonymous, f"{KEY}/versions/{before + 1}.csv")[1] == ["", "30"]


def test_somebody_new_in_the_registry_is_not_told_by_a_version(client, anonymous):
    noetinger = published(client)
    upload(client, text="Escuela;Aulas\nJuana Pérez;8\n")
    assert rows(anonymous, f"{KEY}.csv")[1] == ["Juana Pérez", "8"]

    add(Person(municipality_id=noetinger.id, first_name="Juana", last_name="Pérez"))
    take_snapshots(date(2026, 11, 21))

    assert rows(anonymous, f"{KEY}.csv")[1] == ["", "8"]
    assert len(log(anonymous).json()) == 2


def test_the_files_of_an_old_version_are_taken_out_for_good(client, anonymous):
    published(client)
    upload(client, text="Área;Compras\nObras;30\n")
    withdraw = f"{OPEN_DATA}/datasets/{KEY}/versions"

    assert error(client.delete(f"{withdraw}/2/files")) == (409, "version_is_current")
    state = client.delete(f"{withdraw}/1/files").json()

    assert [(v["number"], v["available"], v["withdrawn"]) for v in state["versions"]] == [
        (2, True, False),
        (1, False, True),
    ]
    [_, first] = log(anonymous).json()
    assert (first["author"], first["withdrawn"], first["downloads"]) == ("Ana", True, [])
    assert anonymous.get(f"{PUBLIC}/noetinger/datasets/{KEY}/versions/1.csv").status_code == 404
    for number in (1, 3):
        assert error(client.delete(f"{withdraw}/{number}/files")) == (404, "not_found")
    with admin_session() as session:
        content = session.execute(
            select(DatasetVersion.number, DatasetVersion.content.is_(None)).order_by(
                DatasetVersion.number
            )
        ).all()
    assert content == [(1, True), (2, False)]


# Files


def test_a_file_is_seen_before_it_is_published(client, anonymous):
    noetinger = published(client)
    add(Person(municipality_id=noetinger.id, first_name="Juana", last_name="Pérez",
               dni="30222111"))  # fmt: skip
    text = "Área;Expediente;Casos\nObras;30222111;2\nPérez Juana;5;7\n"

    shown = preview(client, text=text).json()

    assert [(c["name"], c["header"], c["type"], c["count"], c["personal"], c["ambiguous"])
            for c in shown["columns"]] == [
        ("area", "Área", "string", False, False, False),
        ("expediente", "Expediente", "integer", True, False, False),
        ("casos", "Casos", "integer", True, False, False),
    ]  # fmt: skip
    # A document number is one however the file has it.
    assert shown["sample"] == [["Obras", None, None], [None, 5, 7]]
    assert shown["withheld"] == [
        {"line": 2, "column": "expediente"},
        {"line": 3, "column": "area"},
    ]
    assert (shown["withheld_total"], shown["masked"], shown["rows"]) == (2, 1, 2)
    assert (shown["rows_before"], shown["columns_added"], shown["columns_removed"]) == (
        2, ["expediente", "casos"], ["compras", "monto"])  # fmt: skip
    # Nothing was kept.
    assert len(log(anonymous).json()) == 1
    assert detail(client)["columns"] == ["area", "compras", "monto"]


def test_an_amount_is_not_taken_for_a_document_number(client, anonymous):
    noetinger = published(client)
    add(Person(municipality_id=noetinger.id, first_name="J", last_name="P", dni="30222111"))
    columns = [
        {"name": "area", "type": "string"},
        {"name": "gasto", "type": "integer", "units": "Pesos"},
    ]

    upload(client, text="Área;Gasto\nObras;30222111\n", columns=columns)

    assert rows(anonymous, f"{KEY}.csv")[1] == ["Obras", "30222111"]


def test_columns_of_people_need_somebody_to_say_they_may_be_published(client, anonymous):
    published(client)
    text = "Apellido;Cargo\nGómez;Intendente\n"
    assert preview(client, text=text).json()["columns"][0]["personal"] is True

    refused = upload(client, text=text)
    assert error(refused) == (422, "dataset_needs_review")
    assert refused.json()["error"]["details"] == [{"field": "apellido", "message": "personal"}]

    assert upload(client, text=text, reviewed=True).status_code == 201
    assert rows(anonymous, f"{KEY}.csv")[1] == ["Gómez", "Intendente"]
    with admin_session() as session:
        changes = session.scalars(
            select(AuditLog.changes)
            .where(AuditLog.entity_type == "open_datasets", AuditLog.action == "update")
            .order_by(AuditLog.created_at.desc())
        ).first()
    assert changes == {
        "rows": 1,
        "columns": ["apellido", "cargo"],
        "updated_on": "2026-10-31",
        "reviewed_as_publishable": ["apellido"],
    }


def test_a_file_with_problems_changes_nothing(client, anonymous):
    published(client)
    columns = [{"name": n, "type": "integer"} for n in ("area", "compras", "monto")]

    response = upload(client, columns=columns)

    assert error(response) == (422, "dataset_file_invalid")
    assert response.json()["error"]["details"] == [
        {"line": 2, "code": "not_integer", "column": "area", "value": "Obras"},
        {"line": 2, "code": "not_integer", "column": "monto", "value": "1.500,50"},
        {"line": 3, "code": "not_integer", "column": "area", "value": "Salud"},
    ]
    assert error(upload(client, columns=columns[:2])) == (422, "validation_error")
    assert error(upload(client, updated_on="2026-11-21")) == (422, "validation_error")
    assert len(log(anonymous).json()) == 1


def test_nothing_people_write_names_somebody_of_the_registry(client):
    noetinger = published(client)
    add(Person(municipality_id=noetinger.id, first_name="Juana", last_name="Pérez"))
    name = "Lo pidió Juana Pérez"
    columns = [
        {"name": n, "type": "string", "description": name} for n in ("area", "compras", "monto")
    ]

    for response in (
        create(client, title=name),
        set_details(client, source=name),
        set_details(client, title="x", note=name),
        set_details(client, keywords=["Juana Pérez"]),
        upload(client, note=name),
        upload(client, columns=columns),
    ):
        assert error(response) == (422, "catalog_personal_data")


def test_what_is_kept_is_downloaded_whole_to_correct_it(client, anonymous):
    published(client)

    file = client.get(f"{OPEN_DATA}/datasets/{KEY}/file.csv")

    # The small count is there, which the public does not see.
    assert file.content.decode("utf-8-sig").splitlines()[2] == "Salud,3,800"
    corrected = file.content.decode().replace("Salud,3", "Salud,8")
    assert upload(client, text=corrected).status_code == 201
    assert rows(anonymous, f"{KEY}.csv")[2] == ["Salud", "8", "800"]


# The platform's datasets


def details_of(dataset, **changes):
    fields = ("title", "description", "source", "themes", "keywords")
    return {n: dataset[n] for n in fields} | {"periodicity": dataset["periodicity_key"]} | changes


def put_details(client, key, body):
    return client.put(f"{OPEN_DATA}/datasets/{key}/details", json=body)


def test_what_a_dataset_of_the_platform_says_is_the_municipality_s_to_change(client, anonymous):
    noetinger = open_catalog(client)
    add(facility(noetinger))
    publish(client, SCHOOLS)
    before = detail(client, SCHOOLS)
    body = details_of(
        before,
        title="Escuelas de Noetinger",
        description="Escuelas y jardines.",
        updated_on="2026-08-15",
    )

    assert put_details(client, SCHOOLS, body).status_code == 200

    [second, _] = log(anonymous, SCHOOLS).json()
    assert (second["author"], second["changes"]["data"], second["changes"]["fields"]) == (
        "Ana", False, ["title", "description", "updated"])  # fmt: skip
    dataset = harvested(anonymous, SCHOOLS)
    assert (dataset["title"], dataset["description"], dataset["dataModified"]) == (
        "Escuelas de Noetinger",
        "Escuelas y jardines.",
        "2026-08-15T12:00:00-03:00",
    )
    # What it was copied from an official source has to be named.
    assert error(put_details(client, SCHOOLS, body | {"source": ""})) == (422, "validation_error")
    # Each municipality says its own.
    client.post("/api/auth/logout")
    open_catalog(client, name="Saira", email="luis@saira.test")
    assert detail(client, SCHOOLS)["title"] == "Establecimientos educativos"


def test_new_data_is_of_its_own_day_and_not_of_the_one_somebody_said(
    client, anonymous, monkeypatch
):
    noetinger = open_catalog(client)
    add(facility(noetinger))
    publish(client, SCHOOLS)
    body = details_of(detail(client, SCHOOLS), updated_on="2026-08-15")
    put_details(client, SCHOOLS, body)

    add(facility(noetinger, source_id="2", name="OTRA"))
    at(monkeypatch, LATER)
    take_snapshots(date(2026, 12, 4))

    assert harvested(anonymous, SCHOOLS)["dataModified"] == "2026-12-04T12:00:00-03:00"


def test_a_file_takes_the_place_of_what_the_platform_brings_until_it_is_removed(client, anonymous):
    noetinger = open_catalog(client)
    add(facility(noetinger, name="ESCUELA ALEM", level='["0. Inicial"]|["1. Primario"]'))
    publish(client, SCHOOLS)
    file = client.get(f"{OPEN_DATA}/datasets/{SCHOOLS}/file.csv").content.decode()

    corrected = file.replace('"[""0. Inicial""]|[""1. Primario""]"', "Inicial y primario")
    state = upload(client, SCHOOLS, corrected, note="Niveles corregidos.").json()

    assert (state["origin"], state["own"], state["replaced"]) == ("file", False, True)
    assert rows(anonymous, f"{SCHOOLS}.csv")[1][:2] == ["ESCUELA ALEM", "Inicial y primario"]
    assert "Primario" in rows(anonymous, f"{SCHOOLS}/versions/1.csv")[1][1]
    # An import does not undo the correction.
    add(facility(noetinger, source_id="2", name="OTRA"))
    take_snapshots(date(2026, 11, 21))
    assert len(rows(anonymous, f"{SCHOOLS}.csv")) == 2

    back = client.delete(f"{OPEN_DATA}/datasets/{SCHOOLS}/file").json()

    assert (back["origin"], back["replaced"], back["rows"]) == ("platform", False, 2)
    assert [(e["number"], e["author"], e["rows"]) for e in log(anonymous, SCHOOLS).json()] == [
        (3, "Ana", 2),
        (2, "Ana", 1),
        (1, "Ana", 1),
    ]
    assert error(client.delete(f"{OPEN_DATA}/datasets/{SCHOOLS}/file")) == (404, "not_found")


def test_an_own_dataset_has_nothing_to_go_back_to(client):
    published(client)
    assert error(client.delete(f"{OPEN_DATA}/datasets/{KEY}/file")) == (404, "not_found")


def test_what_comes_out_of_the_dashboards_is_not_uploaded(client, demo_dashboard):
    noetinger = open_catalog(client)
    snapshot(noetinger, 2026, 9, 8)
    snapshot(noetinger, 2026, 10, 9)
    publish_indicator(client)
    state = detail(client, HISTORY)
    assert (state["external"], state["periodicity_fixed"]) == (False, True)

    refused = (409, "dataset_not_uploadable")
    assert error(upload(client, HISTORY)) == refused
    assert error(preview(client, HISTORY)) == refused
    assert error(client.get(f"{OPEN_DATA}/datasets/{HISTORY}/file.csv")) == refused
    body = details_of(state)
    assert error(put_details(client, HISTORY, body | {"updated_on": "2026-01-01"})) == refused
    assert error(put_details(client, HISTORY, body | {"periodicity": "R/P1Y"})) == (
        422,
        "validation_error",
    )
    # What it says of itself is.
    assert put_details(client, HISTORY, body | {"title": "Indicadores"}).status_code == 200


def test_a_dashboard_that_is_disabled_keeps_the_log_of_its_datasets(client, anonymous):
    with budget_dashboard():
        noetinger = open_catalog(client, enable=("budget",))
        publish(client, "presupuesto-por-area")
        make_user("operator@gobernar360.test", operator=True)
        client.post("/api/auth/logout")
        login(client, "operator@gobernar360.test")
        url = f"/api/platform/municipalities/{noetinger.id}/dashboards"
        client.put(url, json={"keys": []})
        client.put(url, json={"keys": ["budget"]})
        assert harvested(anonymous, "presupuesto-por-area") is None
        client.post("/api/auth/logout")
        login(client, "ana@noetinger.test")

        publish(client, "presupuesto-por-area")

        assert [e["number"] for e in log(anonymous, "presupuesto-por-area").json()] == [1]


# Isolation


def test_each_municipality_manages_its_own(client, anonymous):
    noetinger = published(client)
    upload(client, text="Área;Compras\nObras;30\n")
    client.post("/api/auth/logout")
    saira = open_catalog(client, name="Saira", email="luis@saira.test")

    for response in (
        client.get(f"{OPEN_DATA}/datasets/{KEY}"),
        client.delete(f"{OPEN_DATA}/datasets/{KEY}"),
        client.delete(f"{OPEN_DATA}/datasets/{KEY}/versions/1/files"),
        upload(client),
        set_details(client),
        publish(client, KEY),
    ):
        assert error(response) == (404, "not_found")
    # The same name is another dataset.
    assert create(client).json()["key"] == KEY
    upload(client, text="Área;Compras\nCultura;30\n")

    assert [e["number"] for e in log(anonymous).json()] == [2, 1]
    assert rows(anonymous, f"{KEY}.csv", "saira")[1] == ["Cultura", "30"]
    with tenant_session(saira.id) as db:
        assert {v.municipality_id for v in db.scalars(select(DatasetVersion))} == {saira.id}
        assert (
            db.execute(
                text("DELETE FROM public_dataset_versions WHERE municipality_id = :id"),
                {"id": noetinger.id},
            ).rowcount
            == 0
        )


def test_the_public_reads_the_log_and_not_where_it_comes_from(client):
    published(client)

    with public_session() as db:
        assert db.scalar(select(PublicDatasetVersion.author_name)) == "Ana"
    for table in ("open_datasets", "dataset_versions"):
        with pytest.raises(ProgrammingError, match="permission denied"), public_session() as db:
            db.execute(text(f'SELECT 1 FROM "{table}" LIMIT 1'))


def test_old_files_are_made_again_only_when_the_rules_change(client, anonymous, monkeypatch):
    from gobernar360.platform.open_data import catalogue

    noetinger = published(client)
    upload(client, text="Área;Compras\nObras;30\n")
    upload(client, text="Área;Compras\nObras;31\n")
    made = []
    whole = catalogue.with_content
    monkeypatch.setattr(catalogue, "with_content", lambda *a: made.append(1) or whole(*a))

    set_details(client, title="Compras")
    # The third version is no longer the last.
    assert len(made) == 1
    set_details(client, title="Compras de cada área")
    # And now the fourth: the first three stay as they are.
    assert len(made) == 2
    assert [len(e["downloads"]) for e in log(anonymous).json()] == [2] * 5

    add(Person(municipality_id=noetinger.id, first_name="Juana", last_name="Pérez"))
    take_snapshots(date(2026, 11, 21))
    assert len(made) == 6
    assert [e["number"] for e in log(anonymous).json()] == [5, 4, 3, 2, 1]


# What goes with each change


def audited(entity_type="open_datasets"):
    with admin_session() as session:
        return session.execute(
            select(AuditLog.action, AuditLog.changes)
            .where(AuditLog.entity_type == entity_type)
            .order_by(AuditLog.created_at, AuditLog.id)
        ).all()


def test_every_change_is_in_the_audit_log(client):
    noetinger = published(client)
    upload(client, text="Área;Compras\nObras;30\n")
    set_details(client, title="Compras", updated_on="2026-11-01")
    publish(client, KEY, published=False)
    client.delete(f"{OPEN_DATA}/datasets/{KEY}/versions/1/files")
    client.delete(f"{OPEN_DATA}/datasets/{KEY}")

    file = {"columns": ["area", "compras"], "updated_on": "2026-10-31"}
    assert audited() == [
        ("create", {"dataset_key": KEY, "own": True, **DETAILS}),
        ("update", {"rows": 2, **file, "columns": ["area", "compras", "monto"]}),
        ("update", {"rows": 1, **file}),
        ("update", {"title": "Compras", "updated_on": "2026-11-01"}),
        ("update", {"visible": False}),
        ("delete", None),
    ]
    assert audited("dataset_versions") == [("update", {"withdrawn": True, "number": 1})]

    add(facility(noetinger))
    upload(client, SCHOOLS, "Nombre\nALEM\n")
    client.delete(f"{OPEN_DATA}/datasets/{SCHOOLS}/file")
    assert audited()[-1] == ("update", {"file": None})


def test_the_data_may_be_of_today_and_not_of_tomorrow(client, anonymous):
    open_catalog(client)
    create(client)

    assert upload(client, updated_on="2026-11-20").status_code == 201
    # Noon has not come yet somewhere: it is never later than now.
    assert harvested(anonymous)["dataModified"] == "2026-11-20T12:00:00-03:00"
    refused = upload(client, text=FILE + "Otra;9;1\n", updated_on="2026-11-21").json()["error"]
    assert refused["message"] == "updated_on cannot be in the future."
    assert error(set_details(client, updated_on="2026-11-21")) == (422, "validation_error")


def test_a_detail_says_whether_the_public_sees_it_and_where(client):
    open_catalog(client)
    create(client)
    turn_on(client, slug="la-ciudad")
    assert (detail(client)["page_enabled"], detail(client)["slug"]) == (True, "la-ciudad")

    turn_on(client, slug="la-ciudad", enabled=False)
    assert detail(client)["page_enabled"] is False
    upload(client)
    assert detail(client)["versions"] == []
    assert [c["count"] for c in detail(client)["column_details"]] == [False, True, False]


def test_without_a_page_the_address_is_that_of_the_municipality(client):
    admin(client)
    client.put(f"{OPEN_DATA}/catalog", json=CATALOG)
    create(client)

    assert (detail(client)["page_enabled"], detail(client)["slug"]) == (False, "noetinger")


@pytest.mark.parametrize("field", ["title", "description", "source", "keywords"])
def test_no_text_of_a_new_dataset_names_somebody_of_the_registry(client, field):
    noetinger = open_catalog(client)
    add(Person(municipality_id=noetinger.id, first_name="Juana", last_name="Pérez"))
    value = ["Juana Pérez"] if field == "keywords" else "Juana Pérez"

    assert error(create(client, **{field: value})) == (422, "catalog_personal_data")


def test_the_third_dataset_of_the_same_name_has_its_own_address_too(client):
    open_catalog(client)

    assert [create(client).json()["key"] for _ in range(4)] == [
        KEY,
        f"{KEY}-2",
        f"{KEY}-3",
        f"{KEY}-4",
    ]
    # A long name does not make a long address, nor one that ends in a hyphen.
    key = create(client, title="c" * 79 + " de compras").json()["key"]
    assert key == "c" * 79


def test_the_file_to_correct_has_numbers_as_numbers(client):
    """A place is negative here: it is not a formula to neutralise."""
    noetinger = open_catalog(client)
    add(facility(noetinger, name="=ALEM"))

    file = client.get(f"{OPEN_DATA}/datasets/{SCHOOLS}/file.csv")

    assert file.headers["content-disposition"] == f'attachment; filename="{SCHOOLS}.csv"'
    assert file.content.decode("utf-8-sig").splitlines()[1] == (
        "'=ALEM,,SARMIENTO 152,Estatal,-32.3661,-62.3055"
    )


def test_hiding_and_showing_changes_the_catalogue_and_not_the_dataset(client, anonymous):
    published(client)

    def catalog_changed():
        return anonymous.get(f"{PUBLIC}/noetinger/data.json").json()["modified"]

    with admin_session() as session, session.begin():
        session.execute(text("UPDATE catalog_settings SET updated_at = '2026-01-01'"))
    turn_on(client)
    before = catalog_changed()
    publish(client, KEY, published=False)

    assert catalog_changed() > before


def test_refusals_say_why(client):
    open_catalog(client)
    add_message = {
        "no file": client.delete(f"{OPEN_DATA}/datasets/{SCHOOLS}/file"),
        "not own": client.delete(f"{OPEN_DATA}/datasets/{SCHOOLS}"),
    }
    assert {key: r.json()["error"]["message"] for key, r in add_message.items()} == {
        "no file": "The dataset has no file in place of the platform's data.",
        "not own": "Only the datasets the municipality created are deleted.",
    }
    create(client)
    columns = [{"name": "otra", "type": "string"}]
    assert upload(client, columns=columns).json()["error"]["message"] == (
        "columns has to say how to read every column of the file."
    )
    # Nothing was published, so there are no files to take out.
    assert error(client.delete(f"{OPEN_DATA}/datasets/{SCHOOLS}/versions/1/files")) == (
        404,
        "not_found",
    )


def test_two_people_who_publish_at_once_make_a_version_each(client, anonymous):
    """One waits for the other: neither fails, and no version is lost or repeated."""
    published(client)
    texts = [f"Área;Compras\nObras;{number}\n" for number in range(30, 36)]

    with ThreadPoolExecutor(len(texts)) as people:
        answers = list(people.map(lambda text: upload(client, text=text).status_code, texts))

    assert answers == [201] * len(texts)
    numbers = range(len(texts) + 1, 0, -1)
    assert [entry["number"] for entry in log(anonymous).json()] == list(numbers)
    files = [rows(anonymous, f"{KEY}/versions/{number}.csv")[1][1] for number in numbers]
    assert sorted(files) == ["12", "30", "31", "32", "33", "34", "35"]
