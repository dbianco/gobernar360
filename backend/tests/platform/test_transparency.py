"""Transparencia activa: the staff list, the salary scale and the ordinances."""

import csv
import io
import json
import zipfile
from datetime import UTC, date, datetime

import openpyxl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import ProgrammingError

from gobernar360.core.db import public_session, tenant_session
from gobernar360.platform import clock
from gobernar360.platform.clock import get_today
from gobernar360.platform.models import AuditLog, Person
from gobernar360.platform.open_data.models import PublicDatasetFile
from gobernar360.platform.snapshots import take_snapshots
from gobernar360.platform.transparency import router as transparency_router
from gobernar360.platform.transparency.models import (
    Official,
    Ordinance,
    OrdinanceFile,
    SalaryScale,
    StaffNamesDecision,
)
from tests.factories import admin_session, login, make_membership, make_user
from tests.platform.open_data import (
    CATALOG,
    OPEN_DATA,
    PUBLIC,
    add,
    admin,
    open_catalog,
    publish,
    turn_on,
)
from tests.platform.profile_schemas import errors_in

API = "/api/transparency"
TODAY = date(2026, 11, 20)
NOW = datetime(2026, 11, 20, 15, 0, tzinfo=UTC)
SCALE, STAFF = "escala-salarial", "nomina-de-funcionarios"
BUDGET, TARIFF = "ordenanza-presupuestaria", "ordenanza-tarifaria"
ITEMS = [
    {"post": "Intendente", "category": "A", "basic_salary": "2500000"},
    {"post": "Secretario", "category": "B", "basic_salary": "1250300.50"},
]
STAFF_ROWS = [
    {
        "last_name": "Zabala",
        "first_name": "Berta Inés",
        "level": "Secretaría",
        "post": "Secretario",
        "category": "b",
        "duties": "Hacienda y compras.",
        "reports_to": "Intendencia",
        "start_date": "2023-12-10",
        "end_date": None,
    },
    {
        "last_name": "Acosta",
        "first_name": "Ramiro",
        "level": "Intendencia",
        "post": "Intendente",
        "category": "A",
        "duties": "",
        "reports_to": "",
        "start_date": "2023-12-10",
        "end_date": "2027-12-10",
    },
]
NAMES = ("zabala", "berta", "acosta", "ramiro")
PDF = b"%PDF-1.4 ordenanza"


@pytest.fixture(autouse=True)
def pinned(client, monkeypatch):
    on(client, TODAY)
    at(monkeypatch, NOW)


def at(monkeypatch, moment):
    monkeypatch.setattr(clock, "get_now", lambda: moment)


def on(client, day):
    client.app.dependency_overrides[get_today] = lambda: day


@pytest.fixture
def anonymous(client):
    with TestClient(client.app) as other:
        yield other


def error(response):
    return response.status_code, response.json()["error"]["code"]


def scales(client):
    return client.get(f"{API}/salary-scales").json()


def save_scale(client, month="2026-09", items=None, **fields):
    base = next((s["revision"] for s in scales(client) if s["month"] == month), None)
    body = {"items": items or ITEMS, "base": base} | fields
    return client.put(f"{API}/salary-scales/{month}", json=body)


def staff(client):
    return client.get(f"{API}/staff").json()


def save_staff(client, rows=None, **fields):
    body = {"rows": STAFF_ROWS if rows is None else rows, "base": staff(client)["revision"]}
    return client.put(f"{API}/staff", json=body | fields)


def decide(client, publish_names, reason=""):
    return client.put(f"{API}/staff/names", json={"publish": publish_names, "reason": reason})


def attach(client, kind="budget", year=2026, body=PDF, **query):
    return client.put(f"{API}/ordinances/{kind}/{year}/file", content=body, params=query)


def link(client, kind="tariff", year=2026, **fields):
    body = {"link": "https://noetinger.test/tarifaria.pdf"} | fields
    return client.put(f"{API}/ordinances/{kind}/{year}", json=body)


def public(anonymous, path):
    return anonymous.get(f"{PUBLIC}/noetinger{path}")


def rows(anonymous, key, path=None):
    response = public(anonymous, f"/datasets/{path or f'{key}.csv'}")
    assert response.status_code == 200, response.text
    return list(csv.reader(io.StringIO(response.content.decode("utf-8"))))


def sheet(content):
    """A spreadsheet as another program reads it."""
    book = openpyxl.load_workbook(io.BytesIO(content))
    return [list(row) for row in book.active.iter_rows(values_only=True)]


def harvested(anonymous, key):
    catalog = public(anonymous, "/data.json").json()
    return next((d for d in catalog["dataset"] if d["identifier"] == key), None)


def log(anonymous, key):
    return public(anonymous, f"/datasets/{key}/versions").json()


def whole_catalogue(anonymous):
    """Everything anybody can read of a municipality, in one text."""
    catalog = public(anonymous, "/data.json")
    found = [catalog.text, public(anonymous, "/datasets").text, public(anonymous, "").text]
    for dataset in catalog.json()["dataset"]:
        found.append(public(anonymous, f"/datasets/{dataset['identifier']}/versions").text)
        for distribution in dataset["distribution"]:
            url = distribution["downloadURL"]
            if not url.startswith("http://localhost:5173/"):
                continue
            content = anonymous.get(url.removeprefix("http://localhost:5173")).content
            if distribution["format"] == "XLSX":
                found.append(json.dumps(sheet(content), default=str, ensure_ascii=False))
            else:
                found.append(content.decode("utf-8", "replace"))
    return "\n".join(found).lower()


def everything(client):
    """Noetinger with the four datasets loaded and shown."""
    noetinger = open_catalog(client)
    for response in (save_scale(client), save_staff(client), attach(client), link(client)):
        assert response.status_code == 200, response.text
    for key in (SCALE, STAFF, BUDGET, TARIFF):
        assert publish(client, key).status_code == 200
    return noetinger


# Publishing is a decision


def test_nothing_goes_out_until_each_dataset_is_shown(client, anonymous):
    open_catalog(client)
    save_scale(client)
    save_staff(client)
    attach(client)
    link(client)

    assert public(anonymous, "/data.json").json()["dataset"] == []
    assert public(anonymous, f"/datasets/{SCALE}.csv").status_code == 404
    publish(client, SCALE)
    keys = [d["identifier"] for d in public(anonymous, "/data.json").json()["dataset"]]
    assert keys == [SCALE]

    publish(client, SCALE, published=False)
    assert public(anonymous, f"/datasets/{SCALE}.csv").status_code == 404
    assert public(anonymous, f"/datasets/{SCALE}/versions").status_code == 404


def test_the_four_are_in_the_catalogue_as_the_profile_asks(client, anonymous):
    everything(client)
    save_scale(client, "2026-10", [{**ITEMS[0], "basic_salary": "2600000"}, ITEMS[1]])
    catalog = public(anonymous, "/data.json").json()

    assert errors_in(catalog) == []
    assert [d["identifier"] for d in catalog["dataset"]] == [STAFF, SCALE, BUDGET, TARIFF]
    for dataset in catalog["dataset"]:
        assert (dataset["accrualPeriodicity"], dataset["superTheme"], dataset["theme"]) == (
            "eventual",
            ["GOVE"],
            ["GOVE"],
        )
        assert dataset["publisher"]["mbox"] == CATALOG["publisher_email"]
        assert [d["format"] for d in dataset["distribution"]][:3] == ["CSV", "XLSX", "JSON"]
        for distribution in dataset["distribution"]:
            url = distribution["downloadURL"].removeprefix("http://localhost:5173")
            if url.startswith("/"):
                assert anonymous.head(url).status_code == 200, url
                assert len(anonymous.get(url).content) == distribution["byteSize"], url
    identifiers = [x["identifier"] for d in catalog["dataset"] for x in d["distribution"]]
    assert len(set(identifiers)) == len(identifiers)
    assert "número con punto decimal" in harvested(anonymous, SCALE)["description"]


# The salary scale


def test_the_scale_goes_out_with_the_columns_of_the_template_and_numbers_as_numbers(
    client, anonymous
):
    open_catalog(client)
    save_scale(client)
    publish(client, SCALE)

    assert rows(anonymous, SCALE) == [
        ["denominacion_cargo", "categoria", "salario_basico"],
        ["Intendente", "A", "2500000"],
        ["Secretario", "B", "1250300.5"],
    ]
    response = public(anonymous, f"/datasets/{SCALE}.xlsx")
    assert response.headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert response.headers["content-disposition"] == f'attachment; filename="{SCALE}.xlsx"'
    assert sheet(response.content) == [
        ["denominacion_cargo", "categoria", "salario_basico"],
        ["Intendente", "A", 2500000],
        ["Secretario", "B", 1250300.5],
    ]
    dataset = harvested(anonymous, SCALE)
    assert dataset["temporal"] == "2026-09-01/2026-09-30"
    assert [d["title"] for d in dataset["distribution"]] == [
        "Escala salarial (sept-26, CSV)",
        "Escala salarial (sept-26, XLSX)",
        "Escala salarial (sept-26, JSON)",
    ]
    [_, _, salary] = dataset["distribution"][0]["field"]
    assert (salary["type"], salary["units"]) == ("number", "Pesos por mes")


def test_each_scale_is_a_dated_version_and_the_earlier_ones_stay(client, anonymous):
    open_catalog(client)
    save_scale(client, "2025-07")
    publish(client, SCALE)
    raised = [{**item, "basic_salary": "3000000"} for item in ITEMS]
    save_scale(client, "2026-09", raised, note="Paritaria de septiembre.")

    [shown] = public(anonymous, "/datasets").json()["datasets"]
    assert shown["label"] == "sept-26"
    assert [(r["label"], r["title"], r["format"]) for r in shown["resources"]] == [
        ("jul-25", "Escala salarial (jul-25)", "csv"),
        ("jul-25", "Escala salarial (jul-25)", "xlsx"),
        ("jul-25", "Escala salarial (jul-25)", "json"),
    ]
    assert rows(anonymous, SCALE)[1] == ["Intendente", "A", "3000000"]
    before = public(anonymous, shown["resources"][1]["path"])
    assert sheet(before.content)[1] == ["Intendente", "A", 2500000]
    second, first = log(anonymous, SCALE)
    assert (second["number"], second["label"], second["author"], second["note"]) == (
        2,
        "sept-26",
        "Ana",
        "Paritaria de septiembre.",
    )
    # The one that was in force is the same it was.
    assert (second["changes"]["parts_added"], second["changes"]["parts_changed"]) == (
        ["sept-26"],
        [],
    )
    assert (first["label"], len(first["downloads"])) == ("jul-25", 3)


def test_correcting_an_earlier_scale_is_told_as_that(client, anonymous):
    open_catalog(client)
    save_scale(client, "2025-07")
    save_scale(client, "2026-09")
    publish(client, SCALE)

    save_scale(client, "2025-07", [ITEMS[0]])

    changes = log(anonymous, SCALE)[0]["changes"]
    assert (changes["data"], changes["parts_changed"], changes["parts_added"]) == (
        True,
        ["jul-25"],
        [],
    )
    assert len(rows(anonymous, SCALE, f"{SCALE}/files/{SCALE}-2025-07.csv")) == 2


def test_a_scale_of_a_month_to_come_waits_for_it(client, anonymous):
    open_catalog(client)
    save_scale(client, "2026-11")
    publish(client, SCALE)
    save_scale(client, "2026-12", [{**ITEMS[0], "basic_salary": "9999999"}])

    assert [(s["label"], s["in_force"]) for s in scales(client)] == [
        ("dic-26", False),
        ("nov-26", True),
    ]
    assert "9999999" not in whole_catalogue(anonymous)
    assert len(log(anonymous, SCALE)) == 1

    on(client, date(2026, 12, 1))
    take_snapshots(date(2026, 12, 1))

    assert rows(anonymous, SCALE)[1] == ["Intendente", "A", "9999999"]
    # Nobody did it that day.
    assert log(anonymous, SCALE)[0]["author"] is None


def test_a_scale_is_deleted(client, anonymous):
    open_catalog(client)
    save_scale(client, "2025-07")
    save_scale(client, "2026-09")
    publish(client, SCALE)

    assert [s["month"] for s in client.delete(f"{API}/salary-scales/2026-09").json()] == ["2025-07"]

    assert harvested(anonymous, SCALE)["temporal"] == "2025-07-01/2025-07-31"
    assert public(anonymous, f"/datasets/{SCALE}/files/{SCALE}-2025-07.csv").status_code == 404
    changes = log(anonymous, SCALE)[0]["changes"]
    assert (changes["parts_removed"], changes["parts_changed"]) == (["sept-26"], [])
    assert error(client.delete(f"{API}/salary-scales/2026-09")) == (404, "not_found")


@pytest.mark.parametrize(
    "items",
    [
        [],
        [{**ITEMS[0], "post": " "}],
        [{**ITEMS[0], "basic_salary": "-1"}],
        [{**ITEMS[0], "basic_salary": "1.005"}],
        # However they are typed, they are one.
        [ITEMS[0], {**ITEMS[0], "post": "INTENDENTE "}],
        [{**ITEMS[0], "post": "p" * 201}],
    ],
)
def test_a_scale_has_each_post_once_and_what_it_is_paid(client, items):
    open_catalog(client)
    body = {"items": items, "base": None}

    response = client.put(f"{API}/salary-scales/2026-09", json=body)

    assert error(response) == (422, "validation_error")
    assert scales(client) == []


@pytest.mark.parametrize("month", ["2026-13", "2026-9", "26-09", "2026-09-01"])
def test_a_scale_is_of_a_month(client, month):
    open_catalog(client)
    response = client.put(f"{API}/salary-scales/{month}", json={"items": ITEMS, "base": None})
    assert error(response) == (422, "validation_error")


def test_a_table_somebody_else_changed_is_not_overwritten(client):
    open_catalog(client)
    save_scale(client)
    opened = scales(client)[0]["revision"]
    save_scale(client, items=[ITEMS[0]])

    for base in (opened, None, "x"):
        assert error(save_scale(client, base=base)) == (409, "table_changed")
    assert error(save_scale(client, "2026-10", base=opened)) == (409, "table_changed")
    assert error(save_scale(client, items=[ITEMS[0]])) == (409, "dataset_unchanged")
    save_staff(client)
    assert error(save_staff(client, [], base=opened)) == (409, "table_changed")
    assert error(save_staff(client)) == (409, "dataset_unchanged")


# The staff list


def test_by_default_no_name_goes_out_in_anything_anybody_can_read(client, anonymous):
    everything(client)

    assert rows(anonymous, STAFF) == [
        ["cargo", "categoria", "salario_basico"],
        # In the order of the scale, not of the list.
        ["Intendente", "A", "2500000"],
        ["Secretario", "b", "1250300.5"],
    ]
    found = whole_catalogue(anonymous)
    assert "intendente" in found
    for name in NAMES:
        assert name not in found
    # Nor what else the list has.
    for other in ("hacienda y compras", "2023-12-10", "intendencia"):
        assert other not in found


def test_the_names_go_out_when_an_administrator_decides_it(client, anonymous, monkeypatch):
    everything(client)
    at(monkeypatch, datetime(2026, 11, 25, 13, 30, tzinfo=UTC))

    state = decide(client, True, "Decreto 45/2026").json()

    assert state["publishes_names"] is True
    assert state["decisions"] == [
        {
            "publish": True,
            "reason": "Decreto 45/2026",
            "decided_at": "2026-11-25T13:30:00Z",
            "decided_by": "Ana",
        }
    ]
    assert rows(anonymous, STAFF) == [
        ["apellido", "nombre", "nivel_jerarquico", "cargo", "funciones",
         "dependencia_jerarquica", "fecha_inicio", "fecha_fin"],
        ["Zabala", "Berta Inés", "Secretaría", "Secretario", "Hacienda y compras.", "Intendencia",
         "2023-12-10", ""],
        ["Acosta", "Ramiro", "Intendencia", "Intendente", "", "", "2023-12-10", "2027-12-10"],
    ]  # fmt: skip
    workbook = sheet(public(anonymous, f"/datasets/{STAFF}.xlsx").content)
    assert workbook[2][-2:] == [datetime(2023, 12, 10), datetime(2027, 12, 10)]
    assert errors_in(public(anonymous, "/data.json").json()) == []
    last = log(anonymous, STAFF)[0]
    assert (last["number"], last["author"]) == (2, "Ana")
    assert last["changes"]["columns_added"][:2] == ["apellido", "nombre"]
    # Nobody else's name went out with them.
    assert error(decide(client, True)) == (409, "dataset_unchanged")


def test_when_it_is_taken_back_the_names_are_gone_at_once_old_files_included(client, anonymous):
    everything(client)
    decide(client, True)
    assert "zabala" in whole_catalogue(anonymous)

    state = decide(client, False, "Pedido de los interesados").json()

    found = whole_catalogue(anonymous)
    for name in NAMES:
        assert name not in found
    assert [entry["downloads"] for entry in log(anonymous, STAFF)[1:]] == [[], []]
    for number in (1, 2):
        path = f"/datasets/{STAFF}/versions/{number}.csv"
        assert public(anonymous, path).status_code == 404
    with public_session() as db:
        for table in ("public_catalog_datasets", "public_dataset_versions", "public_dataset_files"):
            kept = db.execute(text(f'SELECT "{table}"::text FROM "{table}"')).scalars().all()
            assert not any(name in row.lower() for row in kept for name in NAMES), table
    # Each decision stays, with who took it.
    assert [(d["publish"], d["reason"]) for d in state["decisions"]] == [
        (False, "Pedido de los interesados"),
        (True, ""),
    ]


def test_only_administrators_decide_about_the_names(client, anonymous):
    noetinger = everything(client)
    membership = make_membership(make_user("carla@noetinger.test"), noetinger)
    client.patch(f"/api/admin/users/{membership.id}", json={"manages_open_data": True})
    client.post("/api/auth/logout")
    login(client, "carla@noetinger.test")

    assert (staff(client)["can_decide"], staff(client)["publishes_names"]) == (False, False)
    assert error(decide(client, True)) == (403, "forbidden")
    # Keeping the tables is another thing.
    assert save_scale(client, "2026-10").status_code == 200
    with admin_session() as session:
        assert session.scalar(select(func.count()).select_from(StaffNamesDecision)) == 0


def test_a_decision_stays_in_the_audit_log_too(client):
    open_catalog(client)
    decide(client, True, "Decreto 45/2026")

    with admin_session() as session:
        entry = session.scalar(
            select(AuditLog).where(AuditLog.entity_type == "staff_names_decisions")
        )
    assert (entry.action, entry.changes) == (
        "create",
        {"publish": True, "reason": "Decreto 45/2026"},
    )
    assert entry.user_id is not None


def test_only_those_in_office_are_in_the_list(client, anonymous):
    open_catalog(client)
    save_scale(client)
    people = [
        {**STAFF_ROWS[0], "last_name": "Antes", "end_date": "2026-11-19"},
        {**STAFF_ROWS[0], "last_name": "Hasta", "end_date": "2026-11-20"},
        {**STAFF_ROWS[0], "last_name": "Desde", "start_date": "2026-11-20"},
        {**STAFF_ROWS[0], "last_name": "Despues", "start_date": "2026-11-21"},
        {**STAFF_ROWS[0], "last_name": "Siempre", "start_date": None},
    ]
    save_staff(client, people)
    decide(client, True)
    publish(client, STAFF)

    def shown():
        return [row[0] for row in rows(anonymous, STAFF)[1:]]

    assert [r["in_office"] for r in staff(client)["rows"]] == [False, True, True, False, True]
    assert shown() == ["Hasta", "Desde", "Siempre"]
    # Nobody has to remember it: the day after, one left and one came.
    take_snapshots(date(2026, 11, 21))
    assert shown() == ["Desde", "Despues", "Siempre"]


def test_the_salary_is_that_of_the_scale_in_force(client, anonymous):
    open_catalog(client)
    save_scale(client, "2025-07")
    save_staff(client, [*STAFF_ROWS, {**STAFF_ROWS[0], "last_name": "Otra", "post": "Asesor"}])
    publish(client, STAFF)
    assert [r["basic_salary"] for r in staff(client)["rows"]] == [1250300.5, 2500000, None]

    save_scale(client, "2026-09", [{**ITEMS[1], "basic_salary": "1500000"}])

    # What the scale does not have goes after it, without a salary.
    assert rows(anonymous, STAFF)[1:] == [
        ["Secretario", "b", "1500000"],
        ["Asesor", "b", ""],
        ["Intendente", "A", ""],
    ]
    assert [e["author"] for e in log(anonymous, STAFF)] == ["Ana", "Ana"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("post", "Secretaria Berta Zabala"),
        ("category", "Zabala, Berta"),
        ("duties", "Reemplaza a Ramiro Acosta."),
        ("reports_to", "Intendente Ramiro Acosta"),
        ("level", "Juana Pérez"),
    ],
)
def test_no_other_column_names_anybody(client, field, value):
    noetinger = open_catalog(client)
    add(Person(municipality_id=noetinger.id, first_name="Juana", last_name="Pérez"))

    response = save_staff(client, [STAFF_ROWS[1], {**STAFF_ROWS[0], field: value}])

    assert error(response) == (422, "table_names_someone")
    assert response.json()["error"]["details"] == [{"row": 2, "field": field}]
    assert staff(client)["rows"] == []


def test_neither_does_the_scale_nor_a_note(client):
    open_catalog(client)
    save_staff(client)
    items = [ITEMS[0], {**ITEMS[1], "post": "Secretaria Berta Zabala"}]

    assert save_scale(client, items=items).json()["error"]["details"] == [
        {"row": 2, "field": "post"}
    ]
    noted = save_scale(client, note="Por pedido de Ramiro Acosta")
    assert noted.json()["error"]["details"] == [{"row": 0, "field": "note"}]
    assert scales(client) == []


def test_a_post_that_came_to_name_an_official_is_left_empty(client, anonymous):
    """It was saved before the official came to the list, so nobody could refuse it."""
    noetinger = open_catalog(client)
    save_scale(client)
    save_staff(client, [STAFF_ROWS[1]])
    add(
        Official(
            municipality_id=noetinger.id, position=5, last_name="Zabala", first_name="Berta",
            level="", post="Asesoría Berta Zabala", category="", duties="", reports_to="",
        )
    )  # fmt: skip
    publish(client, STAFF)

    assert rows(anonymous, STAFF)[2] == ["", "", ""]
    assert "zabala" not in whole_catalogue(anonymous)


@pytest.mark.parametrize(
    "change",
    [
        {"last_name": ""},
        {"first_name": " "},
        {"post": ""},
        {"end_date": "2020-01-01"},
        {"duties": "d" * 1001},
        {"start_date": "ayer"},
    ],
)
def test_the_list_says_who_does_what(client, change):
    open_catalog(client)
    response = save_staff(client, [{**STAFF_ROWS[0], **change}])
    assert error(response) == (422, "validation_error")


def test_the_audit_log_says_who_came_changed_and_left(client):
    open_catalog(client)
    save_staff(client)
    save_staff(
        client,
        [{**STAFF_ROWS[0], "post": "Asesora"}, {**STAFF_ROWS[1], "last_name": "Nuevo"}],
    )
    save_staff(client, [])

    with admin_session() as session:
        changes = session.scalars(
            select(AuditLog.changes)
            .where(AuditLog.entity_type == "officials")
            .order_by(AuditLog.created_at)
        ).all()
    assert changes == [
        {"added": ["Zabala, Berta Inés", "Acosta, Ramiro"], "changed": [], "removed": [],
         "officials": 2},
        {"added": ["Nuevo, Ramiro"], "changed": ["Zabala, Berta Inés"],
         "removed": ["Acosta, Ramiro"], "officials": 2},
        {"added": [], "changed": [], "removed": ["Zabala, Berta Inés", "Nuevo, Ramiro"],
         "officials": 0},
    ]  # fmt: skip


# The ordinances


def test_an_ordinance_is_attached_and_downloaded_by_anybody(client, anonymous):
    open_catalog(client)
    publish(client, BUDGET)
    saved = attach(client, number=" 1234/2025 ", approved_on="2025-12-15", note="La de este año.")

    assert saved.json() == [
        {
            "kind": "budget",
            "year": 2026,
            "number": "1234/2025",
            "approved_on": "2025-12-15",
            "link": "",
            "bytes": len(PDF),
        }
    ]
    assert rows(anonymous, BUDGET) == [
        ["anio", "ordenanza", "fecha_aprobacion", "archivo", "enlace"],
        ["2026", "1234/2025", "2025-12-15", f"{BUDGET}-2026.pdf", ""],
    ]
    document = public(anonymous, f"/datasets/{BUDGET}/files/{BUDGET}-2026.pdf")
    assert (document.content, document.headers["content-type"]) == (PDF, "application/pdf")
    distribution = harvested(anonymous, BUDGET)["distribution"][3]
    assert {k: distribution[k] for k in ("identifier", "title", "format", "type", "fileName")} == {
        "identifier": f"{BUDGET}-2026.pdf",
        "title": "Ordenanza presupuestaria 2026 (PDF)",
        "format": "PDF",
        "type": "documentation",
        "fileName": f"{BUDGET}-2026.pdf",
    }
    first = log(anonymous, BUDGET)[0]
    assert (first["number"], first["author"], first["note"]) == (1, "Ana", "La de este año.")


def test_earlier_years_stay_and_a_link_is_as_good_as_a_document(client, anonymous):
    open_catalog(client)
    publish(client, TARIFF)
    attach(client, "tariff", 2025)
    link(client, "tariff", 2026, number="1300")

    assert [row[0] for row in rows(anonymous, TARIFF)[1:]] == ["2026", "2025"]
    dataset = harvested(anonymous, TARIFF)
    assert dataset["temporal"] == "2025-01-01/2026-12-31"
    assert [(d["title"], d["format"]) for d in dataset["distribution"][3:]] == [
        ("Ordenanza tarifaria 2026", "PDF"),
        ("Ordenanza tarifaria 2025 (PDF)", "PDF"),
    ]
    assert dataset["distribution"][3]["downloadURL"] == "https://noetinger.test/tarifaria.pdf"
    [shown] = public(anonymous, "/datasets").json()["datasets"]
    assert shown["resources"][0] == {
        "label": "2026",
        "title": "Ordenanza tarifaria 2026",
        "format": None,
        "path": None,
        "link": "https://noetinger.test/tarifaria.pdf",
        "bytes": None,
    }
    assert log(anonymous, TARIFF)[0]["changes"]["parts_added"] == ["2026"]


def test_a_document_takes_the_place_of_a_link_and_the_other_way_round(client, anonymous):
    open_catalog(client)
    publish(client, TARIFF)
    link(client)
    attach(client, "tariff")
    assert public(anonymous, f"/datasets/{TARIFF}/files/{TARIFF}-2026.pdf").content == PDF

    new = b"%PDF-1.7 corregida"
    attach(client, "tariff", body=new)
    assert public(anonymous, f"/datasets/{TARIFF}/files/{TARIFF}-2026.pdf").content == new
    assert log(anonymous, TARIFF)[0]["changes"]["parts_changed"] == ["2026"]
    # New details keep the document.
    assert link(client, link="", number="77").json()[0]["bytes"] == len(new)

    link(client, link="https://noetinger.test/otra")
    assert public(anonymous, f"/datasets/{TARIFF}/files/{TARIFF}-2026.pdf").status_code == 404
    assert harvested(anonymous, TARIFF)["distribution"][3]["format"] == "HTML"
    with admin_session() as session:
        assert session.scalar(select(func.count()).select_from(OrdinanceFile)) == 0
        assert session.scalar(select(func.count()).select_from(PublicDatasetFile)) == 0
    assert error(link(client, link="https://noetinger.test/otra")) == (409, "dataset_unchanged")


def test_an_ordinance_is_deleted_with_its_document(client, anonymous):
    open_catalog(client)
    publish(client, BUDGET)
    attach(client, year=2025)
    attach(client)

    assert [o["year"] for o in client.delete(f"{API}/ordinances/budget/2026").json()] == [2025]

    assert public(anonymous, f"/datasets/{BUDGET}/files/{BUDGET}-2026.pdf").status_code == 404
    assert public(anonymous, f"/datasets/{BUDGET}/files/{BUDGET}-2025.pdf").status_code == 200
    assert log(anonymous, BUDGET)[0]["changes"]["parts_removed"] == ["2026"]
    assert error(client.delete(f"{API}/ordinances/budget/2026")) == (404, "not_found")


def test_what_is_not_a_pdf_or_is_too_large_is_refused(client, monkeypatch):
    open_catalog(client)
    assert error(attach(client, body=b"PK\x03\x04 un Word")) == (422, "not_a_pdf")
    assert error(attach(client, body=b"")) == (422, "not_a_pdf")
    monkeypatch.setattr(transparency_router, "MAX_DOCUMENT_BYTES", len(PDF))
    assert attach(client).status_code == 200
    assert error(attach(client, body=PDF + b"!")) == (413, "document_too_large")


def test_an_ordinance_needs_a_document_or_a_link_and_a_year_that_makes_sense(client):
    noetinger = open_catalog(client)
    add(Person(municipality_id=noetinger.id, first_name="Juana", last_name="Pérez"))

    assert error(link(client, link="")) == (422, "ordinance_needs_document")
    for bad in ("ftp://noetinger.test", "javascript:alert(1)", "https://a b"):
        assert error(link(client, link=bad)) == (422, "validation_error")
    for year in (1989, 2028):
        assert error(link(client, year=year)) == (422, "validation_error")
    assert error(link(client, approved_on="2026-11-21")) == (422, "validation_error")
    assert error(link(client, number="Juana Pérez")) == (422, "table_names_someone")
    assert error(attach(client, note="Juana Pérez")) == (422, "table_names_someone")
    assert error(client.put(f"{API}/ordinances/otra/2026", json={})) == (422, "validation_error")
    assert link(client, year=2027, approved_on="2026-11-20").status_code == 200
    assert link(client, year=1990).status_code == 200


def test_whoever_manages_them_opens_a_document_before_it_is_published(client, anonymous):
    open_catalog(client)
    attach(client)
    link(client)

    found = client.get(f"{API}/ordinances/budget/2026/file")

    assert (found.content, found.headers["content-disposition"]) == (
        PDF,
        f'inline; filename="{BUDGET}-2026.pdf"',
    )
    assert error(client.get(f"{API}/ordinances/budget/2025/file")) == (404, "not_found")
    assert error(client.get(f"{API}/ordinances/tariff/2026/file")) == (404, "not_found")
    assert anonymous.get(f"{API}/ordinances/budget/2026/file").status_code == 401


def test_large_documents_are_copied_once(client, anonymous):
    open_catalog(client)
    publish(client, BUDGET)
    attach(client)

    def copies():
        with admin_session() as session:
            return session.scalars(select(PublicDatasetFile.id)).all()

    before = copies()
    turn_on(client, threshold=7)
    assert copies() == before
    turn_on(client, enabled=False)
    assert copies() == []
    turn_on(client)
    assert len(copies()) == 1


def test_only_a_file_the_catalogue_tells_of_is_handed_out(client, anonymous):
    noetinger = open_catalog(client)
    publish(client, BUDGET)
    attach(client)
    add(
        PublicDatasetFile(
            municipality_id=noetinger.id, dataset_key=BUDGET, name="otro.pdf", sha512="x",
            body=b"%PDF-",
        )
    )  # fmt: skip

    for name in ("otro.pdf", f"{BUDGET}-2025.pdf", "x"):
        assert public(anonymous, f"/datasets/{BUDGET}/files/{name}").status_code == 404


# Reading the template of the Province


def read(client, what, text):
    return client.post(f"{API}/{what}/read", json={"csv": text})


@pytest.mark.parametrize(
    "amounts",
    [
        ("1250300,50", "980000"),
        ("$ 1.250.300,50", "$ 980.000"),
        ("1250300.5", "980000"),
    ],
)
def test_a_scale_in_the_template_is_read_to_be_looked_at(client, amounts):
    open_catalog(client)
    one, two = amounts
    text = f"denominacion_cargo;categoria;salario_basico\nSecretario ;B;{one}\nAsesor;;{two}\n"

    found = read(client, "salary-scales", text).json()

    assert [(r["post"], r["category"], float(r["basic_salary"])) for r in found] == [
        ("Secretario", "B", 1250300.5),
        ("Asesor", "", 980000),
    ]
    assert scales(client) == []


def test_amounts_with_points_are_thousands_of_pesos(client):
    open_catalog(client)
    text = "denominacion_cargo;salario_basico\nA;980.000\nB;95.400\n"
    found = read(client, "salary-scales", text).json()
    assert [float(r["basic_salary"]) for r in found] == [980000, 95400]


def test_a_staff_list_in_the_template_is_read_to_be_looked_at(client):
    open_catalog(client)
    header = (
        "apellido,nombre,nivel_jerarquico,cargo,funciones,dependencia_jerarquica,fecha_inicio,"
        "fecha_fin"
    )
    text = f"{header}\nZabala,Berta,Secretaría,Secretaria,Hacienda,Intendencia,10/12/2023,\n"
    text += "Acosta,Ramiro,,Intendente,,,2023-12-10 00:00:00,10-12-2027\n"

    first, second = read(client, "staff", text).json()

    assert first == {
        "last_name": "Zabala",
        "first_name": "Berta",
        "level": "Secretaría",
        "post": "Secretaria",
        "category": "",
        "duties": "Hacienda",
        "reports_to": "Intendencia",
        "start_date": "2023-12-10",
        "end_date": None,
    }
    assert (second["start_date"], second["end_date"]) == ("2023-12-10", "2027-12-10")
    assert staff(client)["rows"] == []


def test_what_a_template_is_missing_is_told_line_by_line(client):
    open_catalog(client)

    def problems(what, text):
        response = read(client, what, text)
        assert error(response) == (422, "dataset_file_invalid")
        return [
            (e["line"], e["code"], e["column"], e["value"])
            for e in response.json()["error"]["details"]
        ]

    assert problems("salary-scales", "cargo;x\nA;1\n") == [
        (1, "missing_column", "salario_basico", "")
    ]
    assert problems("staff", "x\n1\n") == [
        (1, "missing_column", "apellido", ""),
        (1, "missing_column", "nombre", ""),
        (1, "missing_column", "cargo", ""),
    ]
    scale = f"cargo;salario_basico\n;5\nB;mucho\nC;-4\nD;\n{'x' * 201};7\n"
    assert problems("salary-scales", scale) == [
        (2, "missing_value", "denominacion_cargo", ""),
        (3, "not_number", "salario_basico", "mucho"),
        (4, "not_number", "salario_basico", "-4"),
        (5, "missing_value", "salario_basico", ""),
        (6, "text_too_long", "denominacion_cargo", "x" * 100),
    ]
    assert problems("staff", "apellido;nombre;cargo;fecha_fin\nA;B;C;pronto\n") == [
        (2, "not_date", "fecha_fin", "pronto")
    ]


# What is missing


def overview(client):
    return client.get(API).json()


def pending(client, key):
    [state] = [d for d in overview(client)["datasets"] if d["key"] == key]
    return [(p["code"], p["params"]) for p in state["pending"]]


def test_it_says_what_each_dataset_is_missing(client):
    open_catalog(client)
    assert {d["key"]: [p["code"] for p in d["pending"]] for d in overview(client)["datasets"]} == {
        STAFF: ["no_staff"],
        SCALE: ["no_scale"],
        BUDGET: ["missing_year"],
        TARIFF: ["missing_year"],
    }
    assert pending(client, BUDGET) == [("missing_year", {"year": 2026})]

    save_scale(client, "2026-06")
    save_staff(
        client,
        [*STAFF_ROWS, {**STAFF_ROWS[0], "last_name": "Otra", "post": "Asesor"},
         {**STAFF_ROWS[0], "last_name": "Ida", "end_date": "2026-11-19"}],
    )  # fmt: skip
    attach(client)
    link(client, year=2025)

    assert pending(client, SCALE) == []
    assert pending(client, STAFF) == [("without_salary", {"count": 1}), ("ended", {"count": 1})]
    assert pending(client, BUDGET) == []
    assert pending(client, TARIFF) == [("missing_year", {"year": 2026})]
    decide(client, True)
    # With names there are no salaries in it.
    assert pending(client, STAFF) == [("ended", {"count": 1})]

    client.delete(f"{API}/salary-scales/2026-06")
    save_scale(client, "2026-05")
    assert pending(client, SCALE) == [("old_scale", {"label": "may-26", "months": 6})]


def test_the_overview_says_what_is_shown(client):
    admin(client)
    assert (overview(client)["page_enabled"], overview(client)["ready"]) == (False, False)
    turn_on(client)
    client.put(f"{OPEN_DATA}/catalog", json=CATALOG)
    save_scale(client)
    publish(client, SCALE)

    found = overview(client)

    assert (found["page_enabled"], found["ready"], found["slug"]) == (True, True, "noetinger")
    assert [(d["key"], d["published"], d["rows"], d["version"]) for d in found["datasets"]] == [
        (STAFF, False, 0, None),
        (SCALE, True, 2, 1),
        (BUDGET, False, 0, None),
        (TARIFF, False, 0, None),
    ]


# Handing over to the Province


def package(client):
    response = client.get(f"{API}/package.zip")
    assert response.status_code == 200, response.text
    return response, zipfile.ZipFile(io.BytesIO(response.content))


def test_the_package_has_the_files_as_the_province_calls_them(client, anonymous):
    everything(client)
    save_scale(client, "2025-07")

    response, found = package(client)

    assert response.headers["content-disposition"] == (
        'attachment; filename="transparencia-activa-noetinger.zip"'
    )
    assert sorted(found.namelist()) == [
        "LEEME.txt",
        "anteriores/plantilla-3-escala-salarial-noetinger-jul-25.csv",
        "anteriores/plantilla-3-escala-salarial-noetinger-jul-25.xlsx",
        "data.json",
        "ordenanza-presupuestaria-noetinger-2026.pdf",
        "plantilla-1-nomina-de-funcionarios-noetinger.csv",
        "plantilla-1-nomina-de-funcionarios-noetinger.xlsx",
        "plantilla-3-escala-salarial-noetinger-sept-26.csv",
        "plantilla-3-escala-salarial-noetinger-sept-26.xlsx",
    ]
    assert found.read("ordenanza-presupuestaria-noetinger-2026.pdf") == PDF
    scale = found.read("plantilla-3-escala-salarial-noetinger-sept-26.csv")
    assert scale == public(anonymous, f"/datasets/{SCALE}.csv").content
    catalog = json.loads(found.read("data.json"))
    assert errors_in(catalog) == []
    assert len(catalog["dataset"]) == 4
    notes = found.read("LEEME.txt").decode()
    # The titles its portal gives them.
    for told in (
        "NOETINGER - Escala salarial (sept-26)",
        "NOETINGER - Escala salarial (jul-25)",
        "NOETINGER - Ordenanza presupuestaria 2026",
        "Dirección pública: https://noetinger.test/tarifaria.pdf",
        "Sin nombres:",
    ):
        assert told in notes
    assert not any(
        name in found.read(entry).decode("utf-8", "replace").lower()
        for entry in found.namelist()
        if not entry.endswith(".xlsx")
        for name in NAMES
    )


def test_the_package_has_only_what_is_published(client):
    open_catalog(client)
    save_scale(client)
    save_staff(client)
    assert error(client.get(f"{API}/package.zip")) == (409, "nothing_published")

    publish(client, STAFF)
    decide(client, True)
    _, found = package(client)

    assert sorted(found.namelist()) == [
        "LEEME.txt",
        "data.json",
        "plantilla-1-nomina-de-funcionarios-noetinger.csv",
        "plantilla-1-nomina-de-funcionarios-noetinger.xlsx",
    ]
    assert "Sin nombres" not in found.read("LEEME.txt").decode()
    turn_on(client, enabled=False)
    assert error(client.get(f"{API}/package.zip")) == (409, "nothing_published")


# Who may, and of which municipality


ROUTES = [
    ("get", ""),
    ("get", "/salary-scales"),
    ("post", "/salary-scales/read"),
    ("put", "/salary-scales/2026-09"),
    ("delete", "/salary-scales/2026-09"),
    ("get", "/staff"),
    ("post", "/staff/read"),
    ("put", "/staff"),
    ("put", "/staff/names"),
    ("get", "/ordinances"),
    ("put", "/ordinances/budget/2026"),
    ("put", "/ordinances/budget/2026/file"),
    ("get", "/ordinances/budget/2026/file"),
    ("delete", "/ordinances/budget/2026"),
    ("get", "/package.zip"),
]


def test_every_route_needs_the_permission(client, anonymous):
    routes = {
        (method.lower(), route.path.removeprefix("/transparency"))
        for route in transparency_router.router.routes
        for method in route.methods
    }
    assert len(routes) == len(ROUTES)
    noetinger = everything(client)
    make_membership(make_user("luis@noetinger.test"), noetinger)
    client.post("/api/auth/logout")
    login(client, "luis@noetinger.test")

    for method, path in ROUTES:
        assert client.request(method, f"{API}{path}", json={}).status_code == 403, path
        headers = {"X-Requested-With": "gobernar360"}
        response = anonymous.request(method, f"{API}{path}", json={}, headers=headers)
        assert response.status_code == 401, path


def test_each_municipality_keeps_its_own(client, anonymous):
    noetinger = everything(client)
    decide(client, True)
    client.post("/api/auth/logout")
    saira = open_catalog(client, name="Saira", email="luis@saira.test")

    assert (scales(client), staff(client)["rows"], staff(client)["decisions"]) == ([], [], [])
    assert client.get(f"{API}/ordinances").json() == []
    assert client.get(f"{API}/ordinances/budget/2026/file").status_code == 404
    assert client.delete(f"{API}/salary-scales/2026-09").status_code == 404
    save_scale(client, items=[{**ITEMS[0], "basic_salary": "1"}])
    attach(client, body=b"%PDF-1.4 de Saira")
    publish(client, SCALE)
    publish(client, BUDGET)

    assert rows(anonymous, SCALE)[1][2] == "2500000"
    assert public(anonymous, f"/datasets/{BUDGET}/files/{BUDGET}-2026.pdf").content == PDF
    other = anonymous.get(f"{PUBLIC}/saira/datasets/{BUDGET}/files/{BUDGET}-2026.pdf")
    assert other.content == b"%PDF-1.4 de Saira"
    with tenant_session(saira.id) as db:
        for model in (SalaryScale, Official, Ordinance, OrdinanceFile, StaffNamesDecision):
            assert {row.municipality_id for row in db.scalars(select(model))} <= {saira.id}
        sentence = "DELETE FROM public_dataset_files WHERE municipality_id = :id"
        assert db.execute(text(sentence), {"id": noetinger.id}).rowcount == 0


def test_the_public_role_reads_none_of_the_tables(client):
    everything(client)

    for table in ("salary_scales", "salary_scale_items", "officials", "staff_names_decisions",
                  "ordinances", "ordinance_files"):  # fmt: skip
        with pytest.raises(ProgrammingError, match="permission denied"), public_session() as db:
            db.execute(text(f'SELECT 1 FROM "{table}" LIMIT 1'))
