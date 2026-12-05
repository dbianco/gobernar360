"""The official schemas of OCDS 1.1.5, as downloaded in docs/standards/schemas."""

import json
from typing import Any

from jsonschema import Draft4Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT4

from tests.factories import REPOSITORY

SCHEMAS = REPOSITORY / "docs/standards/schemas"


def _schema(name: str) -> dict[str, Any]:
    return json.loads((SCHEMAS / f"{name}.json").read_text("utf-8"))


RELEASE, PACKAGE = _schema("release-schema"), _schema("release-package-schema")
_registry = Registry().with_resource(
    RELEASE["id"], Resource.from_contents(RELEASE, default_specification=DRAFT4)
)
# Dates and addresses are only checked if the format checker knows how.
_formats = FormatChecker(["date-time", "uri"])
assert {"date-time", "uri"} <= set(FormatChecker.checkers)


def problems(data: Any, schema: dict[str, Any] = RELEASE) -> list[str]:
    """What the schema finds wrong, each with its place."""
    validator = Draft4Validator(schema, registry=_registry, format_checker=_formats)
    return sorted(
        f"{'/'.join(map(str, error.absolute_path))}: {error.message}"
        for error in validator.iter_errors(data)
    )


def assert_release(release: dict[str, Any]) -> None:
    """Valid for the schema and for what the schema cannot say."""
    assert problems(release) == []
    parties = [party["id"] for party in release["parties"]]
    assert len(parties) == len(set(parties))
    assert [name for name in references(release) if name not in parties] == []
    assert [path for path, value in _values(release) if value in (None, "", [], {})] == []


def assert_package(package: dict[str, Any]) -> None:
    assert problems(package, PACKAGE) == []
    for release in package["releases"]:
        assert_release(release)
    for key in ("id", "ocid"):
        ids = [release[key] for release in package["releases"]]
        assert len(ids) == len(set(ids))


def references(release: dict[str, Any]) -> list[str]:
    """The ids of the organisations a release mentions outside its `parties`."""
    tender = release["tender"]
    mentioned = [release["buyer"], *tender.get("tenderers", [])]
    if "procuringEntity" in tender:
        mentioned.append(tender["procuringEntity"])
    for award in release.get("awards", []):
        mentioned += award["suppliers"]
    for contract in release.get("contracts", []):
        for payment in contract.get("implementation", {}).get("transactions", []):
            mentioned += [payment["payer"], payment["payee"]]
    return [entry["id"] for entry in mentioned]


def _values(data: Any, path: str = ""):
    yield path, data
    if isinstance(data, dict):
        for key, value in data.items():
            yield from _values(value, f"{path}/{key}")
    elif isinstance(data, list):
        for index, value in enumerate(data):
            yield from _values(value, f"{path}/{index}")
