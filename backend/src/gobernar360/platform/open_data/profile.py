"""The files of the catalogue for programs: `data.json`, in the national metadata profile, and
the description of a dataset's addresses. Built only from the published copies."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from urllib.parse import quote

from gobernar360.core.config import get_settings
from gobernar360.platform.clock import LOCAL_TIMEZONE
from gobernar360.platform.open_data.models import PublicCatalog, PublicDataset
from gobernar360.platform.open_data.vocabulary import (
    LICENSES,
    PROFILE_VERSION,
    THEME_TAXONOMY_URL,
    THEMES,
)

LANGUAGE = ["spa"]
MEDIA_TYPES = {
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "json": "application/json",
    "pdf": "application/pdf",
}
OPENAPI_TYPES = {
    "date": {"type": ["string", "null"], "format": "date"},
    "integer": {"type": ["integer", "null"]},
    "number": {"type": ["number", "null"]},
    "string": {"type": ["string", "null"]},
}


def moment(value: datetime) -> str:
    """In Argentine time, as the profile's dates: 2026-11-30T23:50:00-03:00."""
    return value.astimezone(LOCAL_TIMEZONE).isoformat(timespec="seconds")


def page_url(slug: str, key: str = "") -> str:
    """The catalogue for people, at one of its datasets."""
    return get_settings().app_link(f"/p/{quote(slug)}/datos{f'#{key}' if key else ''}")


def api_url(slug: str, path: str = "") -> str:
    return get_settings().app_link(f"/api/public/{quote(slug)}{path}")


def file_url(slug: str, key: str, extension: str) -> str:
    return api_url(slug, f"/datasets/{key}.{extension}")


def resource_url(slug: str, key: str, resource: dict[str, Any]) -> str:
    """Where a file of a dataset besides its data is."""
    if "link" in resource:
        return resource["link"]
    return api_url(slug, f"/datasets/{key}/files/{resource['identifier']}")


def _fields(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        _field(column, data["periodicity"] if data["time_series"] and index == 0 else None)
        for index, column in enumerate(data["columns"])
    ]


def _link_format(link: str) -> str:
    """What a link leads to, as far as its address tells."""
    return "PDF" if link.split("?")[0].lower().endswith(".pdf") else "HTML"


def _resource(
    slug: str, dataset: PublicDataset, resource: dict[str, Any], common: dict[str, str]
) -> dict[str, Any]:
    key = dataset.dataset_key
    described = {
        "identifier": resource["identifier"],
        "title": resource["title"],
        "accessURL": page_url(slug, key),
        "downloadURL": resource_url(slug, key, resource),
        "type": "file" if resource.get("tabular") else "documentation",
        **common,
    }
    if "link" in resource:
        return described | {"format": _link_format(resource["link"])}
    extension = resource["format"]
    described |= {
        "title": f"{resource['title']} ({extension.upper()})",
        "format": extension.upper(),
        "mediaType": MEDIA_TYPES[extension],
        "fileName": resource["identifier"],
        "byteSize": resource["bytes"],
        "hash": resource["sha512"],
    }
    if resource["tabular"] and extension == "csv":
        described["field"] = _fields(dataset.data)
    return described


def _field(column: dict[str, Any], periodicity: str | None) -> dict[str, Any]:
    """A column in the profile; `periodicity` only for the index of a time series."""
    described = {"title": column["name"], "type": column["type"]}
    described |= {key: column[key] for key in ("description", "units", "id") if key in column}
    if periodicity is not None:
        described |= {"specialType": "time_index", "specialTypeDetail": periodicity}
    return described


def _distributions(slug: str, dataset: PublicDataset, license_name: str) -> list[dict[str, Any]]:
    data, key = dataset.data, dataset.dataset_key
    dates = {"issued": moment(dataset.issued_at), "modified": moment(dataset.modified_at)}
    label = f"{data['label']}, " if data.get("label") else ""
    found = [
        {
            "identifier": f"{key}.{extension}",
            "title": f"{data['title']} ({label}{extension.upper()})",
            "accessURL": page_url(slug, key),
            "downloadURL": file_url(slug, key, extension),
            "type": "file",
            "format": extension.upper(),
            "mediaType": MEDIA_TYPES[extension],
            "fileName": f"{key}.{extension}",
            "byteSize": data["files"][extension]["bytes"],
            "hash": data["files"][extension]["sha512"],
            "license": license_name,
            **dates,
        }
        for extension in MEDIA_TYPES
        if extension in data["files"]
    ]
    # Only in the CSV: a series may be described once in the whole catalogue.
    found[0]["field"] = _fields(data)
    common = {"license": license_name, **dates}
    found += [_resource(slug, dataset, resource, common) for resource in data.get("resources", [])]
    if data["api"]:
        found.append(
            {
                "identifier": f"{key}.api",
                "title": f"{data['title']} (descripción de la API)",
                "description": "Descripción OpenAPI de las direcciones donde un programa lee el "
                "conjunto de datos, siempre en su última versión.",
                "accessURL": file_url(slug, key, "json"),
                "downloadURL": api_url(slug, f"/datasets/{key}/openapi.json"),
                "type": "api",
                "format": "JSON",
                "mediaType": MEDIA_TYPES["json"],
                "fileName": f"{key}-openapi.json",
                "license": license_name,
                **dates,
            }
        )
    return found


def _dataset(slug: str, catalog: PublicCatalog, dataset: PublicDataset) -> dict[str, Any]:
    data = dataset.data
    license_name = LICENSES[catalog.license].name
    described = {
        "identifier": dataset.dataset_key,
        "title": data["title"],
        "description": data["description"],
        "publisher": {"name": catalog.publisher_name, "mbox": catalog.publisher_email},
        "contactPoint": {"fn": catalog.publisher_name, "hasEmail": catalog.publisher_email},
        "superTheme": data["themes"],
        "theme": data["themes"],
        "keyword": data["keywords"],
        "accrualPeriodicity": data["periodicity"],
        "issued": moment(dataset.issued_at),
        # Correcting its name changes the dataset and not its data.
        "modified": moment(dataset.modified_at),
        "dataModified": moment(dataset.data_modified_at),
        "version": str(data["version"]["number"]),
        "language": LANGUAGE,
        "license": license_name,
        "landingPage": page_url(slug, dataset.dataset_key),
        "distribution": _distributions(slug, dataset, license_name),
    }
    if data["temporal"]:
        described["temporal"] = "/".join(data["temporal"])
    if data["source"]:
        described["source"] = data["source"]
    return described


def catalog_file(
    slug: str, catalog: PublicCatalog, datasets: Sequence[PublicDataset]
) -> dict[str, Any]:
    """The whole catalogue, for the national portal to harvest."""
    themes = {theme for dataset in datasets for theme in dataset.data["themes"]}
    return {
        "version": PROFILE_VERSION,
        "identifier": catalog.identifier,
        "title": catalog.title,
        "description": catalog.description,
        "publisher": {"name": catalog.publisher_name, "mbox": catalog.publisher_email},
        "issued": moment(catalog.issued_at),
        "modified": moment(catalog.modified_at),
        "language": LANGUAGE,
        "license": LICENSES[catalog.license].name,
        "homepage": page_url(slug),
        "superThemeTaxonomy": THEME_TAXONOMY_URL,
        "themeTaxonomy": [
            {"id": code, "label": label, "description": label}
            for code, label in THEMES.items()
            if code in themes
        ],
        "dataset": [_dataset(slug, catalog, dataset) for dataset in datasets],
    }


def api_description(slug: str, catalog: PublicCatalog, dataset: PublicDataset) -> dict[str, Any]:
    """How a program reads one dataset, in OpenAPI."""
    data, key = dataset.data, dataset.dataset_key
    license_ = LICENSES[catalog.license]
    record = {
        "type": "object",
        "properties": {
            column["name"]: OPENAPI_TYPES[column["type"]] | {"description": column["description"]}
            for column in data["columns"]
        },
    }
    contents = {
        "csv": {"text/csv": {"schema": {"type": "string"}}},
        "json": {"application/json": {"schema": {"type": "array", "items": record}}},
    }
    return {
        "openapi": "3.1.0",
        "info": {
            "title": data["title"],
            "description": data["description"],
            "version": "1",
            "contact": {"name": catalog.publisher_name, "email": catalog.publisher_email},
            "license": {"name": license_.name, "url": license_.url},
        },
        "servers": [{"url": api_url(slug)}],
        "paths": {
            f"/datasets/{key}.{extension}": {
                "get": {
                    "summary": f"El conjunto de datos completo, en {extension.upper()}",
                    "operationId": extension,
                    "responses": {
                        "200": {
                            "description": "Los datos. Su ETag cambia solo cuando cambian ellos.",
                            "content": content,
                        },
                        "304": {"description": "No cambió desde el ETag de If-None-Match."},
                        "404": {"description": "El municipio ya no lo publica."},
                        "429": {
                            "description": "Demasiados pedidos; Retry-After dice cuánto esperar."
                        },
                    },
                }
            }
            for extension, content in contents.items()
        },
    }
