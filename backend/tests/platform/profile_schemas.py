"""The schemas of the national metadata profile, saved from pydatajson in
docs/standards/schemas/ar-metadata-profile."""

import json
import re
from datetime import datetime
from functools import cache
from urllib.parse import urlsplit

from jsonschema import Draft4Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT4

from tests.factories import REPOSITORY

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


@cache
def _validators():
    names = ("dataset.json", "distribution.json", "field.json", "theme.json", "mixed-types.json")
    schemas = Registry().with_resources(
        [(name, Resource(contents=load(name), specification=DRAFT4)) for name in names]
    )
    return [
        Draft4Validator(load(name), registry=schemas, format_checker=formats)
        for name in ("catalog.json", "required_fields_schema.json")
    ]


def errors_in(catalog):
    """The problems the profile's schemas find in a catalogue, as where and what."""
    return [
        ("/".join(map(str, error.absolute_path)), error.message)
        for validator in _validators()
        for error in validator.iter_errors(catalog)
    ]
