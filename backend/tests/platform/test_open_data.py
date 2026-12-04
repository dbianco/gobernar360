"""The open-data catalogue: what is published in it, and what never leaves."""

import csv
import io
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError
from typer.testing import CliRunner

from gobernar360 import cli
from gobernar360.core.config import get_settings
from gobernar360.core.db import public_session, tenant_session
from gobernar360.platform import clock
from gobernar360.platform.clock import get_today
from gobernar360.platform.models import AuditLog, MunicipalitySettings, Person
from gobernar360.platform.open_data.models import (
    CatalogSettings,
    OpenDataset,
    PublicCatalog,
    PublicDataset,
)
from gobernar360.platform.snapshots import take_snapshots
from tests.factories import (
    REPOSITORY,
    admin_session,
    enable_dashboards,
    login,
    make_membership,
    make_municipality,
    make_user,
)
from tests.platform.open_data import (
    CATALOG,
    HEALTH,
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

BUDGET_KEY = "presupuesto-por-area"
NOW = datetime(2026, 11, 20, 15, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def pinned(client, monkeypatch):
    client.app.dependency_overrides[get_today] = lambda: TODAY
    at(monkeypatch, NOW)


def at(monkeypatch, moment):
    monkeypatch.setattr(clock, "get_now", lambda: moment)


@pytest.fixture
def anonymous(client):
    """A second client of the same application, with no session cookie at all."""
    with TestClient(client.app) as other:
        yield other


@pytest.fixture
def budget():
    with budget_dashboard() as dataset:
        yield dataset


def public(anonymous, path="/datasets", slug="noetinger", **kwargs):
    return anonymous.get(f"{PUBLIC}/{slug}{path}", **kwargs)


def on_page(anonymous, slug="noetinger"):
    """The datasets of the public catalogue, by their key."""
    return {d["key"]: d for d in public(anonymous, slug=slug).json()["datasets"]}


def rows(anonymous, key, slug="noetinger"):
    """A dataset as a program reads it from its CSV."""
    response = public(anonymous, f"/datasets/{key}.csv", slug)
    assert response.status_code == 200, response.text
    return list(csv.reader(io.StringIO(response.content.decode("utf-8"))))


def choice(client, key):
    return next(d for d in client.get(OPEN_DATA).json()["datasets"] if d["key"] == key)


def error(response):
    return response.status_code, response.json()["error"]


def history_of(client, municipality, values, first_month=1, **kwargs):
    """Published history of demo.day, one value per month from `first_month` of 2026."""
    for month, value in enumerate(values, start=first_month):
        snapshot(municipality, 2026, month, value, **kwargs)
    publish_indicator(client)
    assert publish(client, HISTORY).status_code == 200


# Presenting the catalogue


def test_until_it_is_saved_the_catalogue_is_suggested_and_has_no_address(client, demo_dashboard):
    admin(client)

    state = client.get(OPEN_DATA).json()

    assert (state["page_enabled"], state["ready"], state["slug"]) == (False, False, "noetinger")
    assert state["catalog"] == {
        "title": "Datos abiertos de Noetinger",
        "description": "Conjuntos de datos que la Municipalidad de Noetinger publica para que "
        "cualquier persona los use y los comparta.",
        "publisher_name": "Municipalidad de Noetinger",
        "publisher_email": "",
        "license": "CC-BY-4.0",
    }
    assert [license_["key"] for license_ in state["licenses"]] == [
        "CC-BY-4.0",
        "CC-BY-SA-4.0",
        "CC0-1.0",
        "ODC-BY-1.0",
        "ODC-ODbL-1.0",
        "ODC-PDDL-1.0",
    ]
    assert [(d["key"], d["dashboard"], d["rows"], d["published"]) for d in state["datasets"]] == [
        (HISTORY, None, 0, False),
        (HEALTH, None, 0, False),
        (SCHOOLS, None, 0, False),
        ("nomina-de-funcionarios", None, 0, False),
        ("escala-salarial", None, 0, False),
        ("ordenanza-presupuestaria", None, 0, False),
        ("ordenanza-tarifaria", None, 0, False),
    ]


def test_a_commune_is_suggested_as_what_it_is(client):
    commune = make_municipality("Saira", kind="commune")
    make_membership(make_user("luis@saira.test"), commune, admin=True)
    login(client, "luis@saira.test")

    assert client.get(OPEN_DATA).json()["catalog"]["publisher_name"] == "Comuna de Saira"


def test_nothing_is_published_before_saying_who_publishes_it(client):
    admin(client)
    turn_on(client)

    assert error(publish(client, SCHOOLS)) == (
        422,
        {
            "code": "catalog_not_ready",
            "message": "Save who publishes the catalogue and where to write to them before its "
            "datasets.",
        },
    )
    assert choice(client, SCHOOLS)["published"] is False


def test_the_catalogue_is_presented_as_it_was_saved(client, anonymous):
    open_catalog(client)
    changed = {
        "title": "  Datos de la ciudad ",
        "description": "Otra descripción.",
        "publisher_name": "Secretaría de Hacienda",
        "publisher_email": " Datos@Noetinger.GOB.ar ",
        "license": "ODC-PDDL-1.0",
    }

    state = client.put(f"{OPEN_DATA}/catalog", json=changed).json()

    saved = changed | {
        "title": "Datos de la ciudad",
        "publisher_email": "datos@noetinger.gob.ar",
    }
    assert (state["ready"], state["catalog"]) == (True, saved)
    assert public(anonymous).json() == {
        "slug": "noetinger",
        "name": "Noetinger",
        "kind": "municipality",
        "title": "Datos de la ciudad",
        "description": "Otra descripción.",
        "publisher_name": "Secretaría de Hacienda",
        "publisher_email": "datos@noetinger.gob.ar",
        "license": {
            "name": "Open Data Commons Public Domain Dedication and Licence 1.0",
            "url": "https://opendatacommons.org/licenses/pddl/1-0/",
        },
        "datasets": [],
    }
    with admin_session() as session:
        audited = session.scalars(
            select(AuditLog.action)
            .where(AuditLog.entity_type == "catalog_settings")
            .order_by(AuditLog.created_at)
        ).all()
        assert audited == ["create", "update"]
        assert session.scalar(select(CatalogSettings.updated_by)) is not None


@pytest.mark.parametrize(
    "change",
    [
        {"publisher_email": ""},
        {"publisher_email": "datos"},
        # Valid, but the profile's schema refuses it.
        {"publisher_email": "información@noetinger.gob.ar"},
        {"license": "MIT"},
        {"title": " "},
        {"description": ""},
        {"description": "d" * 1501},
        {"publisher_name": ""},
    ],
)
def test_the_catalogue_needs_what_the_profile_asks_for(client, change):
    admin(client)

    status, body = error(client.put(f"{OPEN_DATA}/catalog", json=CATALOG | change))

    assert (status, body["code"]) == (422, "validation_error")
    assert client.get(OPEN_DATA).json()["ready"] is False


@pytest.mark.parametrize(
    "change",
    [
        {"title": "Datos de Juana Pérez"},
        {"description": "Consultas al DNI 30.222.111."},
        {"publisher_name": "Pérez, Juana"},
        {"publisher_email": "juana.perez@noetinger.gob.ar"},
    ],
)
def test_the_catalogue_does_not_name_anybody_of_the_registry(client, change):
    municipality = admin(client)
    add(Person(municipality_id=municipality.id, first_name="Juana", last_name="Pérez",
               dni="30222111"))  # fmt: skip

    assert error(client.put(f"{OPEN_DATA}/catalog", json=CATALOG | change)) == (
        422,
        {
            "code": "catalog_personal_data",
            "message": "A text of the catalogue names a person or a document number of the "
            "registry.",
        },
    )
    assert client.put(f"{OPEN_DATA}/catalog", json=CATALOG).status_code == 200


def test_only_administrators_of_the_municipality_decide_what_is_published(client, demo_dashboard):
    municipality = admin(client)
    client.put(f"{OPEN_DATA}/catalog", json=CATALOG)
    make_membership(make_user("luis@noetinger.test"), municipality, grants={"demo": "admin"})
    client.post("/api/auth/logout")
    login(client, "luis@noetinger.test")

    assert client.get(OPEN_DATA).status_code == 403
    assert client.put(f"{OPEN_DATA}/catalog", json=CATALOG).status_code == 403
    assert publish(client, SCHOOLS).status_code == 403


# Publishing datasets


def test_a_dataset_is_published_and_withdrawn_at_once(client, anonymous):
    noetinger = open_catalog(client)
    add(facility(noetinger))
    assert public(anonymous, "").json()["catalog_datasets"] == 0

    state = publish(client, SCHOOLS).json()

    assert [d["key"] for d in state["datasets"] if d["published"]] == [SCHOOLS]
    assert public(anonymous, "").json()["catalog_datasets"] == 1
    assert on_page(anonymous).keys() == {SCHOOLS}
    for path in (".csv", ".json"):
        assert public(anonymous, f"/datasets/{SCHOOLS}{path}").status_code == 200

    publish(client, SCHOOLS, published=False)

    assert public(anonymous, "").json()["catalog_datasets"] == 0
    for path in (".csv", ".json"):
        assert public(anonymous, f"/datasets/{SCHOOLS}{path}").status_code == 404
    # An empty catalogue, not a missing one: portals learn the dataset is gone.
    assert public(anonymous, "/data.json").json()["dataset"] == []
    with admin_session() as session:
        assert session.scalar(select(PublicDataset)) is None
        audited = session.scalars(
            select(AuditLog.action)
            .where(AuditLog.entity_type == "open_datasets")
            .order_by(AuditLog.created_at)
        ).all()
    # Kept from the first time, then shown and hidden. The first two are of one moment.
    assert sorted(audited) == ["create", "update", "update"]


def test_publishing_twice_changes_nothing(client, anonymous):
    noetinger = open_catalog(client)
    add(facility(noetinger))
    publish(client, SCHOOLS)
    first = public(anonymous, "/data.json")

    publish(client, SCHOOLS)

    assert public(anonymous, "/data.json").content == first.content
    publish(client, SCHOOLS, published=False)
    assert publish(client, SCHOOLS, published=False).status_code == 200


def test_a_catalogue_needs_the_public_page(client, anonymous):
    noetinger = admin(client)
    client.put(f"{OPEN_DATA}/catalog", json=CATALOG)
    add(facility(noetinger))
    publish(client, SCHOOLS)
    assert public(anonymous, "/data.json").status_code == 404

    turn_on(client)
    assert on_page(anonymous).keys() == {SCHOOLS}

    turn_on(client, enabled=False)
    for path in ("/data.json", "/datasets", f"/datasets/{SCHOOLS}.csv"):
        assert public(anonymous, path).status_code == 404, path
    with admin_session() as session:
        assert session.scalar(select(PublicCatalog)) is None
        assert session.scalar(select(PublicDataset)) is None


def test_a_page_without_a_catalogue_and_what_does_not_exist_answer_the_same(client, anonymous):
    admin(client)
    turn_on(client)

    paths = ("/data.json", "/datasets", f"/datasets/{SCHOOLS}.csv", f"/datasets/{SCHOOLS}.json")
    for path in (*paths, f"/datasets/{HISTORY}/openapi.json"):
        found = error(public(anonymous, path))
        assert found == (404, {"code": "not_found", "message": "Resource not found."}), path
        assert error(public(anonymous, path, slug="nowhere")) == found


def test_only_what_is_on_offer_can_be_published(client, budget):
    admin(client)
    client.put(f"{OPEN_DATA}/catalog", json=CATALOG)
    not_offered = (
        404,
        {
            "code": "not_found",
            "message": "The municipality has no such dataset to offer.",
        },
    )

    assert error(publish(client, "people")) == not_offered
    # Installed, but not enabled for the municipality.
    assert error(publish(client, BUDGET_KEY)) == not_offered


def test_a_dataset_with_nothing_in_it_waits_out_of_the_catalogue(client, anonymous):
    noetinger = open_catalog(client)

    state = publish(client, SCHOOLS).json()
    assert [(d["rows"], d["published"]) for d in state["datasets"] if d["key"] == SCHOOLS] == [
        (0, True)
    ]
    assert on_page(anonymous) == {}
    assert public(anonymous, f"/datasets/{SCHOOLS}.csv").status_code == 404

    add(facility(noetinger))
    turn_on(client)
    assert on_page(anonymous).keys() == {SCHOOLS}


# The indicator history


def test_the_history_has_the_closed_months_of_what_the_page_publishes(
    client, anonymous, demo_dashboard
):
    noetinger = open_catalog(client)
    # Nobody recorded September, and November is not over.
    for month, value in ((7, 10), (8, 12.5), (10, 14), (11, 99)):
        snapshot(noetinger, 2026, month, value)
        snapshot(noetinger, 2026, month, 7, key="demo.state")
    publish(client, HISTORY)
    assert on_page(anonymous) == {}

    publish_indicator(client)

    assert rows(anonymous, HISTORY) == [
        ["indice_tiempo", "demo_day"],
        ["2026-07-01", "10"],
        ["2026-08-01", "12.5"],
        ["2026-09-01", ""],
        ["2026-10-01", "14"],
    ]
    assert public(anonymous, f"/datasets/{HISTORY}.json").json() == [
        {"indice_tiempo": "2026-07-01", "demo_day": 10},
        {"indice_tiempo": "2026-08-01", "demo_day": 12.5},
        {"indice_tiempo": "2026-09-01", "demo_day": None},
        {"indice_tiempo": "2026-10-01", "demo_day": 14},
    ]
    assert on_page(anonymous)[HISTORY]["temporal"] == ["2026-07-01", "2026-10-31"]

    publish_indicator(client, published=False)
    assert on_page(anonymous) == {}


def test_small_counts_are_left_empty_in_the_history(client, anonymous, demo_dashboard):
    noetinger = open_catalog(client)
    history_of(client, noetinger, [0, 1, 4, 5, 6])

    assert [row[1] for row in rows(anonymous, HISTORY)[1:]] == ["0", "", "", "5", "6"]

    # The threshold is the page's, and changing it copies everything again.
    turn_on(client, threshold=6)
    assert [row[1] for row in rows(anonymous, HISTORY)[1:]] == ["0", "", "", "", "6"]
    turn_on(client, threshold=0)
    assert [row[1] for row in rows(anonymous, HISTORY)[1:]] == ["0", "1", "4", "5", "6"]
    [_, column] = on_page(anonymous)[HISTORY]["columns"]
    assert column["description"] == "demo.day. Tablero demo, al cierre del mes."


def test_a_series_waits_until_it_has_two_values_to_show(client, anonymous, demo_dashboard):
    """The national time-series API refuses the file of one that has fewer."""
    noetinger = open_catalog(client)
    history_of(client, noetinger, [3, 8], first_month=8)
    assert on_page(anonymous) == {}
    assert choice(client, HISTORY)["columns"] == []

    snapshot(noetinger, 2026, 10, 9)
    turn_on(client)

    assert [row[1] for row in rows(anonymous, HISTORY)[1:]] == ["", "8", "9"]


def test_the_history_crosses_years_in_order(client, anonymous, demo_dashboard):
    noetinger = open_catalog(client)
    snapshot(noetinger, 2026, 1, 20)
    snapshot(noetinger, 2025, 12, 10)
    history_of(client, noetinger, [30], first_month=2)

    assert [row[0] for row in rows(anonymous, HISTORY)[1:]] == [
        "2025-12-01",
        "2026-01-01",
        "2026-02-01",
    ]


def test_closing_a_month_adds_it_when_snapshots_are_taken(client, anonymous, demo_dashboard):
    noetinger = open_catalog(client)
    history_of(client, noetinger, [8, 9], first_month=9)

    take_snapshots(date(2026, 11, 30))
    assert len(rows(anonymous, HISTORY)) == 3
    take_snapshots(date(2026, 12, 1))

    assert rows(anonymous, HISTORY)[-1] == ["2026-11-01", "30"]


# Facilities


def test_facilities_are_published_as_their_source_has_them(client, anonymous):
    noetinger = open_catalog(client)
    add(
        facility(noetinger, source_id="2", name="I.P.E.T. Nº 411", level="Secundario, Técnico"),
        facility(noetinger, source_id="1", name="=ESCUELA ALEM"),
        facility(noetinger, layer="health", name="HOSPITAL MUNICIPAL", type="Con especialidades"),
    )
    publish(client, SCHOOLS)
    publish(client, HEALTH)

    assert rows(anonymous, SCHOOLS) == [
        ["nombre", "nivel", "domicilio", "sector", "latitud", "longitud"],
        # A spreadsheet would have run it as a formula.
        ["'=ESCUELA ALEM", "", "SARMIENTO 152", "Estatal", "-32.3661", "-62.3055"],
        ["I.P.E.T. Nº 411", "Secundario, Técnico", "SARMIENTO 152", "Estatal", "-32.3661",
         "-62.3055"],
    ]  # fmt: skip
    assert public(anonymous, f"/datasets/{HEALTH}.json").json() == [
        {
            "nombre": "HOSPITAL MUNICIPAL",
            "tipo": "Con especialidades",
            "domicilio": "SARMIENTO 152",
            "sector": "Estatal",
            "latitud": -32.3661,
            "longitud": -62.3055,
        }
    ]
    shown = on_page(anonymous)[SCHOOLS]
    assert shown["source"].startswith("IDECOR, ")
    assert (shown["rows"], shown["periodicity"], shown["themes"], shown["temporal"]) == (
        2,
        "Eventual",
        ["Educación, cultura y deportes"],
        None,
    )
    assert [column["name"] for column in shown["columns"]] == rows(anonymous, SCHOOLS)[0]


def test_a_text_that_names_somebody_of_the_registry_does_not_go_out(client, anonymous):
    noetinger = open_catalog(client)
    other = make_municipality("Saira")
    add(
        Person(municipality_id=noetinger.id, first_name="José Alberto", last_name="Ramón"),
        # Of another municipality: it is nobody here.
        Person(municipality_id=other.id, first_name="Leandro", last_name="Alem"),
        facility(noetinger, name="C.E.N.M.A. JOSE RAMON", address="LEANDRO ALEM 100"),
    )

    publish(client, SCHOOLS)

    [_, [name, _, address, *_]] = rows(anonymous, SCHOOLS)
    assert (name, address) == ("", "LEANDRO ALEM 100")
    assert "RAMON" not in public(anonymous, f"/datasets/{SCHOOLS}.json").text
    assert choice(client, SCHOOLS)["withheld"] == 1


def test_importing_facilities_again_refreshes_what_is_published(client, anonymous):
    noetinger = open_catalog(client)
    add(MunicipalitySettings(municipality_id=noetinger.id, idecor_key="360124"))
    add(facility(noetinger, name="ESCUELA QUE YA NO ESTÁ"))
    publish(client, SCHOOLS)

    result = CliRunner().invoke(
        cli.app,
        ["import-idecor", "noetinger", "--layers", "schools", "--from-dir",
         str(REPOSITORY / "docs/idecor/samples")],
    )  # fmt: skip

    assert result.exit_code == 0, result.output
    names = [row[0] for row in rows(anonymous, SCHOOLS)[1:]]
    assert len(names) == 11
    assert "ESCUELA LEANDRO N. ALEM" in names
    assert "ESCUELA QUE YA NO ESTÁ" not in names


# Datasets of a dashboard


def test_a_dashboard_s_dataset_needs_no_code_of_the_platform(client, anonymous, budget):
    open_catalog(client, enable=("budget",))

    assert publish(client, BUDGET_KEY).status_code == 200

    assert choice(client, BUDGET_KEY)["dashboard"] == "Presupuesto"
    assert rows(anonymous, BUDGET_KEY) == [
        ["corte", "area", "contratos", "gasto"],
        ["2026-03-31", "Obras", "12", "1500.5"],
        # Three contracts are fewer than five; an amount is no count, and never "1e-05".
        ["2026-03-31", "Salud", "", "0.00001"],
    ]
    assert on_page(anonymous)[BUDGET_KEY]["columns"] == [
        {"name": "corte", "type": "date", "description": "Último día del trimestre.",
         "units": ""},
        {"name": "area", "type": "string", "description": "Área del municipio.", "units": ""},
        {"name": "contratos", "type": "integer", "description": "Contratos firmados. Los valores "
         "mayores que 0 y menores que 5 se dejan vacíos.", "units": ""},
        {"name": "gasto", "type": "number", "description": "Gasto.", "units": "Pesos"},
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("row", "written"),
    [
        # Not one of the areas, whatever it says.
        ((TODAY, "Reclamo de un vecino", 12, 1), ["2026-11-20", "", "12", "1"]),
        ((TODAY, 7, 12, 1), ["2026-11-20", "", "12", "1"]),
        # Text where there should be a date, a whole number or an amount.
        (("ayer", "Obras", 12, 1), ["", "Obras", "12", "1"]),
        ((NOW, "Obras", 12, 1), ["", "Obras", "12", "1"]),
        ((TODAY, "Obras", "doce", 1), ["2026-11-20", "Obras", "", "1"]),
        ((TODAY, "Obras", 12.5, 1), ["2026-11-20", "Obras", "", "1"]),
        ((TODAY, "Obras", 12, "mucho"), ["2026-11-20", "Obras", "12", ""]),
        ((TODAY, "Obras", 12, True), ["2026-11-20", "Obras", "12", ""]),
    ],
)
def test_what_is_not_what_its_column_declares_does_not_go_out(
    client, anonymous, budget, row, written
):
    budget.rows = [row]
    open_catalog(client, enable=("budget",))
    publish(client, BUDGET_KEY)

    assert rows(anonymous, BUDGET_KEY)[1:] == [written]
    assert choice(client, BUDGET_KEY)["withheld"] == 1


def test_an_area_called_like_somebody_of_the_registry_does_not_go_out(client, anonymous, budget):
    noetinger = open_catalog(client, enable=("budget",))
    add(Person(municipality_id=noetinger.id, first_name="Salud", last_name="Obras"))
    budget.rows = [(TODAY, "Obras", 12, 1)]
    publish(client, BUDGET_KEY)
    assert rows(anonymous, BUDGET_KEY)[1][1] == "Obras"

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("tests.platform.open_data.AREAS", ("Salud Obras",))
        budget.rows = [(TODAY, "Salud Obras", 12, 1)]
        turn_on(client)

    assert rows(anonymous, BUDGET_KEY)[1][1] == ""


def test_a_disabled_dashboard_takes_its_datasets_with_it_and_leaves_the_others(
    client, anonymous, budget
):
    noetinger = open_catalog(client, enable=("budget",))
    add(facility(noetinger))
    publish(client, SCHOOLS)
    publish(client, BUDGET_KEY)
    assert on_page(anonymous).keys() == {SCHOOLS, BUDGET_KEY}
    client.post("/api/auth/logout")
    make_user("operator@gobernar360.test", operator=True)
    login(client, "operator@gobernar360.test")
    dashboards = f"/api/platform/municipalities/{noetinger.id}/dashboards"

    client.put(dashboards, json={"keys": []})
    assert on_page(anonymous).keys() == {SCHOOLS}

    # Enabling it again does not publish anything by itself.
    client.put(dashboards, json={"keys": ["budget"]})
    assert on_page(anonymous).keys() == {SCHOOLS}


# When a dataset says it changed


def modified(anonymous, key):
    [dataset] = [
        d for d in public(anonymous, "/data.json").json()["dataset"] if d["identifier"] == key
    ]
    dates = {dataset["modified"], dataset["dataModified"]}
    dates |= {d["modified"] for d in dataset["distribution"]}
    [moment] = dates
    return moment


def test_the_date_of_a_dataset_is_that_of_its_data(client, anonymous, budget, monkeypatch):
    open_catalog(client, enable=("budget",))
    publish(client, BUDGET_KEY)
    assert modified(anonymous, BUDGET_KEY) == "2026-04-02T10:30:00-03:00"

    # Copying it again another day, with the same data, does not make it newer: not even when
    # the data was looked at again, as an import of the same facilities does.
    at(monkeypatch, datetime(2026, 12, 1, 12, tzinfo=UTC))
    budget.modified = datetime(2026, 11, 30, 12, tzinfo=UTC)
    turn_on(client)
    take_snapshots(date(2026, 12, 1))
    turn_on(client, enabled=False)
    turn_on(client)
    assert modified(anonymous, BUDGET_KEY) == "2026-04-02T10:30:00-03:00"

    # When it does change, it is at the moment anyone can see the change.
    budget.rows = budget.rows[:1]
    turn_on(client)
    assert modified(anonymous, BUDGET_KEY) == "2026-12-01T09:00:00-03:00"
    assert choice(client, BUDGET_KEY)["modified_at"] == "2026-12-01T12:00:00Z"


def test_data_that_cannot_tell_when_it_changed_did_when_it_was_published(client, anonymous, budget):
    budget.modified = None
    open_catalog(client, enable=("budget",))
    assert choice(client, BUDGET_KEY)["modified_at"] is None

    publish(client, BUDGET_KEY)

    assert modified(anonymous, BUDGET_KEY) == "2026-11-20T12:00:00-03:00"


def test_no_dataset_changed_in_the_future(client, anonymous, budget):
    budget.modified = datetime(2027, 1, 1, tzinfo=UTC)
    open_catalog(client, enable=("budget",))
    publish(client, BUDGET_KEY)

    assert modified(anonymous, BUDGET_KEY) == "2026-11-20T12:00:00-03:00"


def test_the_history_changed_when_its_last_value_was_recorded(client, anonymous, demo_dashboard):
    noetinger = open_catalog(client)
    # The month that is not over does not count, nor an indicator that is not published.
    snapshot(noetinger, 2026, 11, 9, taken_at=datetime(2026, 11, 19, tzinfo=UTC))
    snapshot(noetinger, 2026, 9, 9, key="demo.state", taken_at=datetime(2026, 11, 18, tzinfo=UTC))
    snapshot(noetinger, 2026, 9, 8, taken_at=datetime(2026, 9, 30, 23, 50, tzinfo=UTC))
    snapshot(noetinger, 2026, 10, 9, taken_at=datetime(2026, 10, 31, 23, 50, tzinfo=UTC))
    publish_indicator(client)
    publish(client, HISTORY)

    assert modified(anonymous, HISTORY) == "2026-10-31T20:50:00-03:00"


def test_the_catalogue_changed_when_the_last_of_its_parts_did(
    client, anonymous, budget, monkeypatch
):
    open_catalog(client, enable=("budget",))
    empty = public(anonymous, "/data.json").json()

    publish(client, BUDGET_KEY)
    with_one = public(anonymous, "/data.json").json()
    publish(client, BUDGET_KEY, published=False)
    without = public(anonymous, "/data.json").json()

    moments = [datetime.fromisoformat(c["modified"]) for c in (empty, with_one, without)]
    assert moments == sorted(moments)
    assert len({c["issued"] for c in (empty, with_one, without)}) == 1
    later = datetime(2100, 1, 1, tzinfo=UTC)
    at(monkeypatch, later)
    publish(client, BUDGET_KEY)
    budget.rows = budget.rows[:1]
    turn_on(client)
    assert datetime.fromisoformat(public(anonymous, "/data.json").json()["modified"]) == later


# Serving


def test_the_files_are_downloads_a_program_reads(client, anonymous):
    noetinger = open_catalog(client)
    add(facility(noetinger, name="ESCUELA ÑANDÚ"))
    publish(client, SCHOOLS)

    table = public(anonymous, f"/datasets/{SCHOOLS}.csv")
    records = public(anonymous, f"/datasets/{SCHOOLS}.json")

    assert table.headers["content-type"] == "text/csv; charset=utf-8"
    assert table.headers["content-disposition"] == f'attachment; filename="{SCHOOLS}.csv"'
    # No byte-order mark: the first column would be called "\ufeffnombre".
    assert table.content.startswith(b"nombre,nivel,")
    assert "ÑANDÚ".encode() in table.content
    assert records.headers["content-type"] == "application/json"
    assert records.headers["content-disposition"] == f'attachment; filename="{SCHOOLS}.json"'
    assert "ÑANDÚ".encode() in records.content
    [dataset] = public(anonymous, "/data.json").json()["dataset"]
    assert [d["byteSize"] for d in dataset["distribution"]] == [
        len(table.content),
        len(records.content),
    ]
    assert on_page(anonymous)[SCHOOLS]["downloads"] == [
        {"format": "csv", "path": f"/datasets/{SCHOOLS}.csv", "bytes": len(table.content)},
        {"format": "json", "path": f"/datasets/{SCHOOLS}.json", "bytes": len(records.content)},
    ]


def test_only_some_datasets_describe_their_api(client, anonymous, demo_dashboard):
    noetinger = open_catalog(client)
    add(facility(noetinger))
    history_of(client, noetinger, [8, 9])
    publish(client, SCHOOLS)

    assert public(anonymous, f"/datasets/{SCHOOLS}/openapi.json").status_code == 404
    assert on_page(anonymous)[HISTORY]["downloads"][2] == {
        "format": "api",
        "path": f"/datasets/{HISTORY}/openapi.json",
        "bytes": None,
    }
    described = public(anonymous, f"/datasets/{HISTORY}/openapi.json").json()
    assert described["openapi"] == "3.1.0"
    assert described["servers"] == [{"url": "http://localhost:5173/api/public/noetinger"}]
    assert described["info"]["license"]["url"] == "https://creativecommons.org/licenses/by/4.0/"
    # Its paths are those that answer, and its schema what they answer with.
    for path in described["paths"]:
        assert public(anonymous, path).status_code == 200
    schema = described["paths"][f"/datasets/{HISTORY}.json"]["get"]["responses"]["200"]["content"]
    properties = schema["application/json"]["schema"]["items"]["properties"]
    [first, *_] = public(anonymous, f"/datasets/{HISTORY}.json").json()
    assert properties.keys() == first.keys()
    assert properties["demo_day"]["type"] == ["number", "null"]


def test_every_address_of_the_catalogue_answers_without_its_body(client, anonymous, demo_dashboard):
    """The national portal's tools ask that way whether a link works."""
    noetinger = open_catalog(client)
    history_of(client, noetinger, [8, 9])
    catalog = public(anonymous, "/data.json").json()
    links = [d["downloadURL"] for dataset in catalog["dataset"] for d in dataset["distribution"]]
    assert len(links) == 3

    for link in (f"{PUBLIC}/noetinger/data.json", *links):
        assert anonymous.head(link.removeprefix("http://localhost:5173")).status_code == 200, link


def test_downloads_can_be_cached_but_are_always_checked_again(client, anonymous):
    noetinger = open_catalog(client)
    add(facility(noetinger))
    publish(client, SCHOOLS)

    for path in ("/data.json", "/datasets", f"/datasets/{SCHOOLS}.csv"):
        first = public(anonymous, path)
        again = public(anonymous, path, headers={"If-None-Match": first.headers["etag"]})
        assert (first.headers["cache-control"], again.status_code) == ("public, no-cache", 304)


def test_downloads_are_rate_limited_with_the_page(client, anonymous, monkeypatch):
    noetinger = open_catalog(client)
    add(facility(noetinger))
    publish(client, SCHOOLS)
    monkeypatch.setattr(get_settings(), "public_rate_limit_per_minute", 3)

    paths = ("", "/data.json", f"/datasets/{SCHOOLS}.csv", f"/datasets/{SCHOOLS}.csv")
    answers = [public(anonymous, path) for path in paths]

    assert [answer.status_code for answer in answers] == [200, 200, 200, 429]
    assert answers[-1].json()["error"]["code"] == "rate_limited"


# Isolation


def test_the_public_role_reads_the_copies_and_not_what_they_come_from(client):
    noetinger = open_catalog(client)
    add(facility(noetinger))
    publish(client, SCHOOLS)

    with public_session() as db:
        assert db.scalar(select(PublicDataset.dataset_key)) == SCHOOLS
        assert db.scalar(select(PublicCatalog.identifier)) == "noetinger"
    for table in ("catalog_settings", "open_datasets", "geo_reference_features"):
        with pytest.raises(ProgrammingError, match="permission denied"), public_session() as db:
            db.execute(text(f'SELECT 1 FROM "{table}" LIMIT 1'))


def test_each_municipality_has_its_own_catalogue(client, anonymous, demo_dashboard):
    noetinger = open_catalog(client)
    add(facility(noetinger))
    publish(client, SCHOOLS)
    client.post("/api/auth/logout")
    saira = open_catalog(client, name="Saira", email="luis@saira.test")
    add(facility(saira, layer="health", name="DISPENSARIO"))

    assert choice(client, SCHOOLS)["published"] is False
    assert choice(client, SCHOOLS)["rows"] == 0
    publish(client, HEALTH)

    assert on_page(anonymous).keys() == {SCHOOLS}
    assert on_page(anonymous, "saira").keys() == {HEALTH}
    assert public(anonymous, f"/datasets/{SCHOOLS}.csv", slug="saira").status_code == 404
    assert public(anonymous, "/data.json", slug="saira").json()["identifier"] == "saira"


def test_a_municipality_cannot_change_the_catalogue_of_another(client):
    noetinger = open_catalog(client)
    add(facility(noetinger))
    publish(client, SCHOOLS)
    saira = make_municipality("Saira")

    with tenant_session(saira.id) as db:
        assert db.scalars(select(OpenDataset)).all() == []
        assert db.scalars(select(CatalogSettings)).all() == []
        for table in ("public_catalog_datasets", "public_catalogs"):
            assert db.execute(text(f"DELETE FROM {table}")).rowcount == 0
    with pytest.raises(ProgrammingError, match="row-level security"):
        with tenant_session(saira.id) as db:
            db.add(OpenDataset(municipality_id=noetinger.id, dataset_key=HEALTH))
    with admin_session() as session:
        assert session.scalar(select(PublicDataset.dataset_key)) == SCHOOLS


def test_the_address_of_the_page_may_change_and_the_identifiers_stay(
    client, anonymous, demo_dashboard
):
    noetinger = open_catalog(client)
    history_of(client, noetinger, [8, 9])

    turn_on(client, slug="ciudad-de-noetinger")

    catalog = public(anonymous, "/data.json", slug="ciudad-de-noetinger").json()
    [dataset] = catalog["dataset"]
    table = dataset["distribution"][0]
    assert (catalog["identifier"], table["field"][1]["id"]) == ("noetinger", "noetinger_demo.day")
    assert "/public/ciudad-de-noetinger/datasets/" in table["downloadURL"]
    assert public(anonymous, "/data.json").status_code == 404


def test_an_indicator_of_a_dashboard_that_is_not_enabled_is_not_in_the_history(
    client, anonymous, demo_dashboard, budget
):
    noetinger = open_catalog(client)
    history_of(client, noetinger, [8, 9])
    enable_dashboards(noetinger, ["budget"])
    for month in (1, 2):
        snapshot(noetinger, 2026, month, 20, key="budget.day")
    publish_indicator(client, "budget.day")
    assert rows(anonymous, HISTORY)[0] == ["indice_tiempo", "demo_day", "dia"]

    with admin_session() as session, session.begin():
        session.execute(text("DELETE FROM municipality_dashboards WHERE dashboard_key = 'budget'"))
    turn_on(client)

    assert rows(anonymous, HISTORY)[0] == ["indice_tiempo", "demo_day"]
