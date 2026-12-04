"""The catalogue file against the schemas of the national metadata profile.

The schemas are those of pydatajson, saved in docs/standards/schemas/ar-metadata-profile.
"""

import copy
import json
import re
from datetime import datetime
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft4Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT4

from gobernar360.platform.clock import get_today
from gobernar360.platform.open_data.vocabulary import PERIODICITIES, THEMES
from tests.factories import REPOSITORY
from tests.platform.open_data import (
    HEALTH,
    HISTORY,
    PUBLIC,
    SCHOOLS,
    TODAY,
    add,
    budget_dashboard,
    facility,
    open_catalog,
    publish,
    publish_indicator,
    snapshot,
)

PROFILE = REPOSITORY / "docs/standards/schemas/ar-metadata-profile"


def load(name):
    """One of the profile's files. Its references are written the old way, `file#name`; the
    standard one, which today's validators follow, is `file#/name`."""
    text = re.sub(r"(mixed-types\.json#)(?=\w)", r"\1/", (PROFILE / name).read_text("utf-8"))
    return json.loads(text)


formats = FormatChecker(formats=("date", "email"))


@formats.checks("uri")
def is_uri(value):
    parts = urlsplit(value)
    return bool(parts.scheme and parts.netloc) and " " not in value


@formats.checks("date-time", raises=ValueError)
def is_moment(value):
    return "T" in value and datetime.fromisoformat(value).tzinfo is not None


@pytest.fixture(scope="module")
def errors_in():
    """The problems the profile's schemas find in a catalogue, as where and what."""
    names = ("dataset.json", "distribution.json", "field.json", "theme.json", "mixed-types.json")
    schemas = Registry().with_resources(
        [(name, Resource(contents=load(name), specification=DRAFT4)) for name in names]
    )
    validators = [
        Draft4Validator(load(name), registry=schemas, format_checker=formats)
        for name in ("catalog.json", "required_fields_schema.json")
    ]

    def check(catalog):
        return [
            ("/".join(map(str, error.absolute_path)), error.message)
            for validator in validators
            for error in validator.iter_errors(catalog)
        ]

    return check


@pytest.fixture
def catalog(client, demo_dashboard):
    """The catalogue file with every kind of dataset: the history, facilities and one that a
    dashboard declares."""
    client.app.dependency_overrides[get_today] = lambda: TODAY
    with budget_dashboard():
        noetinger = open_catalog(client, enable=("demo", "budget"))
        for month in (8, 9, 10):
            snapshot(noetinger, 2026, month, 20 + month)
        publish_indicator(client)
        for layer in ("health", "schools"):
            add(facility(noetinger, layer))
        for key in (HISTORY, HEALTH, SCHOOLS, "presupuesto-por-area"):
            assert publish(client, key).status_code == 200
        with TestClient(client.app) as anonymous:
            response = anonymous.get(f"{PUBLIC}/noetinger/data.json")
    assert response.headers["content-type"] == "application/json"
    return response.json()


def test_the_catalogue_follows_the_national_profile(catalog, errors_in):
    assert [dataset["identifier"] for dataset in catalog["dataset"]] == [
        HISTORY,
        HEALTH,
        SCHOOLS,
        "presupuesto-por-area",
    ]
    assert errors_in(catalog) == []


@pytest.mark.parametrize(
    ("break_it", "where"),
    [
        (lambda c: c.pop("superThemeTaxonomy"), ""),
        (lambda c: c["publisher"].pop("mbox"), "publisher"),
        (lambda c: c["dataset"][0].update(superTheme=["MUNI"]), "dataset/0/superTheme/0"),
        (lambda c: c["dataset"][0].update(issued="ayer"), "dataset/0/issued"),
        (lambda c: c["dataset"][0].update(accrualPeriodicity="mensual"),
         "dataset/0/accrualPeriodicity"),
        (lambda c: c["dataset"][0]["distribution"][0].update(downloadURL="/datos.csv"),
         "dataset/0/distribution/0/downloadURL"),
        (lambda c: c["dataset"][0]["distribution"][0]["field"][0].update(title="g" * 61),
         "dataset/0/distribution/0/field/0/title"),
    ],
)  # fmt: skip
def test_the_check_finds_what_the_profile_refuses(catalog, errors_in, break_it, where):
    broken = copy.deepcopy(catalog)
    break_it(broken)

    assert where in [path for path, _ in errors_in(broken)]


def test_it_has_what_the_profile_asks_for_and_the_schemas_do_not_check(catalog):
    datasets = catalog["dataset"]
    distributions = [d for dataset in datasets for d in dataset["distribution"]]
    fields = [f for distribution in distributions for f in distribution.get("field", [])]

    assert catalog["superThemeTaxonomy"] == "https://datos.gob.ar/superThemeTaxonomy.json"
    # Every theme in use is explained.
    assert [theme["id"] for theme in catalog["themeTaxonomy"]] == ["ECON", "EDUC", "GOVE", "HEAL"]
    assert {t for d in datasets for t in d["theme"]} == {"ECON", "EDUC", "GOVE", "HEAL"}
    for distribution in distributions:
        assert re.fullmatch(r"[a-z0-9_.-]+", distribution["identifier"])
        assert distribution["license"] == "Creative Commons Attribution 4.0"
    assert len({d["identifier"] for d in distributions}) == len(distributions)
    # A tabular file describes its columns, once.
    assert [d["format"] for d in distributions if "field" in d] == ["CSV"] * 4
    for field in fields:
        assert re.fullmatch(r"[a-z0-9_]+", field["title"])
        assert field["type"] in ("date", "integer", "number", "string")
    for dataset in datasets:
        formats_ = [(d["format"], d["type"]) for d in dataset["distribution"]]
        assert formats_[:2] == [("CSV", "file"), ("JSON", "file")]


def test_the_history_is_a_time_series_of_the_profile(catalog):
    history = catalog["dataset"][0]
    [csv] = [d for d in history["distribution"] if d["format"] == "CSV"]

    assert (history["accrualPeriodicity"], history["temporal"]) == (
        "R/P1M",
        "2026-08-01/2026-10-31",
    )
    assert csv["field"] == [
        {
            "title": "indice_tiempo",
            "type": "date",
            "description": "Primer día del mes.",
            "specialType": "time_index",
            "specialTypeDetail": "R/P1M",
        },
        {
            "title": "demo_day",
            "type": "number",
            "description": "demo.day. Tablero demo, al cierre del mes. Los valores mayores que 0 "
            "y menores que 5 se dejan vacíos.",
            "units": "Cantidad",
            "id": "noetinger_demo.day",
        },
    ]
    assert [d["type"] for d in history["distribution"]] == ["file", "file", "api"]


def test_a_dataset_of_a_dashboard_is_presented_as_it_declares(catalog):
    budget = catalog["dataset"][3]
    distributions = budget.pop("distribution")

    assert budget.pop("issued") > "2026"
    assert budget == {
        "identifier": "presupuesto-por-area",
        "title": "Presupuesto por área",
        "description": "Gasto de cada área.",
        "publisher": {
            "name": "Municipalidad de Noetinger",
            "mbox": "transparencia@noetinger.gob.ar",
        },
        "contactPoint": {
            "fn": "Municipalidad de Noetinger",
            "hasEmail": "transparencia@noetinger.gob.ar",
        },
        "superTheme": ["ECON", "GOVE"],
        "theme": ["ECON", "GOVE"],
        "keyword": ["presupuesto"],
        "accrualPeriodicity": "R/P3M",
        "modified": "2026-04-02T10:30:00-03:00",
        "dataModified": "2026-04-02T10:30:00-03:00",
        "version": "1",
        "language": ["spa"],
        "license": "Creative Commons Attribution 4.0",
        "landingPage": "http://localhost:5173/p/noetinger/datos#presupuesto-por-area",
        "temporal": "2026-01-01/2026-03-31",
    }
    # Only facilities come from somebody else.
    assert ["source" in dataset for dataset in catalog["dataset"]] == [False, True, True, False]
    csv = distributions[0]
    base = "http://localhost:5173/api/public/noetinger/datasets/presupuesto-por-area"
    assert csv["downloadURL"] == f"{base}.csv"
    assert csv["accessURL"] == budget["landingPage"]
    assert csv["modified"] == "2026-04-02T10:30:00-03:00"
    assert [field.get("units") for field in csv["field"]] == [None, None, None, "Pesos"]
    assert not any("id" in field or "specialType" in field for field in csv["field"])


def test_the_vocabularies_are_those_of_the_profile():
    assert {entry["id"]: entry["label"] for entry in load("superThemeTaxonomy.json")} == THEMES
    assert {
        entry["id"]: entry["description"] for entry in load("accrualPeriodicity.json")
    } == PERIODICITIES
