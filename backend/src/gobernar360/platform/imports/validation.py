"""The rules of a typed record applied to a row: its Pydantic shape, with reasons in Spanish."""

from typing import Any

from pydantic import BaseModel, ValidationError

from gobernar360.platform.imports.contract import Problem

# Pydantic's error types as the reasons people read, with the limits each one says.
_REASONS = {
    "missing": "required",
    "string_too_short": "required",
    "string_too_long": "too_long",
    "greater_than_equal": "negative",
    "decimal_max_digits": "too_large",
    "decimal_whole_digits": "too_large",
    "decimal_max_places": "too_many_decimals",
}


def validate[T: BaseModel](
    model: type[T], values: dict[str, Any], fields: dict[str, str] | None = None
) -> tuple[T | None, list[Problem]]:
    """The record, or what is wrong with each of its fields. `fields` gives the import field
    of a model's field when it has another name."""
    try:
        return model.model_validate(values), []
    except ValidationError as error:
        problems = []
        for entry in error.errors():
            name = str(entry["loc"][0]) if entry["loc"] else None
            # An empty cell is a missing value, whatever type it should have been.
            missing = entry["input"] is None
            code = "required" if missing else _REASONS.get(entry["type"], "invalid")
            context = entry.get("ctx", {})
            params = {"value": entry["input"], "limit": context.get("max_length", "")}
            problems.append(Problem(code, (fields or {}).get(name, name), **params))
        return None, problems
