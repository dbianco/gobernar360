"""What is handed over to the Province: the published files with the names its template gives
them, what to write in its portal about each one, and the catalogue of the four.

Only what is published goes in, and it is read from the public copies: the package can never
have more than what anybody can already download.
"""

import json
import zipfile
from collections.abc import Iterator
from tempfile import SpooledTemporaryFile
from typing import IO

from sqlalchemy import select

from gobernar360.core.errors import nothing_published
from gobernar360.platform.access import RequestContext
from gobernar360.platform.models import PublicSite
from gobernar360.platform.open_data import profile
from gobernar360.platform.open_data.models import PublicCatalog, PublicDataset, PublicDatasetFile
from gobernar360.platform.texts import text
from gobernar360.platform.transparency.datasets import KEYS, ORDINANCES, SALARY_SCALE, STAFF

# More than this goes to the disk while it is made.
_IN_MEMORY = 20 * 1024 * 1024
# The number the Province gives each of its templates.
_NAMES = {STAFF: "plantilla-1-nomina-de-funcionarios", SALARY_SCALE: "plantilla-3-escala-salarial"}
# The Province takes CSV and XLSX of the first two, and the document of each ordinance.
_TAKEN = ("csv", "xlsx")


def _file(ctx: RequestContext, dataset: PublicDataset, name: str) -> bytes:
    file = PublicDatasetFile
    return ctx.db.scalar(
        select(file.body).where(
            file.municipality_id == dataset.municipality_id,
            file.dataset_key == dataset.dataset_key,
            file.name == name,
        )
    )


def _entries(
    ctx: RequestContext, site: PublicSite, dataset: PublicDataset
) -> Iterator[tuple[str, str, bytes | None, str]]:
    """Of each file of a dataset: what it is called here, the title it has in the Province's
    portal, its bytes (None when it is only a link) and its public address."""
    key, data, slug = dataset.dataset_key, dataset.data, site.slug
    place = site.name.upper()
    name = f"{_NAMES.get(key, key)}-{slug}"
    if key not in ORDINANCES.values():
        label = f" ({data['label']})" if data["label"] else ""
        suffix = f"-{data['label']}" if data["label"] else ""
        for extension in _TAKEN:
            yield (
                f"{name}{suffix}.{extension}",
                f"{place} - {data['title']}{label}",
                getattr(dataset, extension),
                profile.file_url(slug, key, extension),
            )
    for resource in data["resources"]:
        title = f"{place} - {resource['title']}"
        if "link" in resource:
            yield "", title, None, resource["link"]
        elif resource["format"] in (*_TAKEN, "pdf"):
            folder = "anteriores/" if resource["tabular"] else ""
            yield (
                f"{folder}{name}-{resource['label']}.{resource['format']}",
                title,
                _file(ctx, dataset, resource["identifier"]),
                profile.resource_url(slug, key, resource),
            )


def make(ctx: RequestContext) -> tuple[str, IO[bytes]]:
    """The package, as a ZIP file, and its name."""
    mine = ctx.municipality_id
    site = ctx.db.get(PublicSite, mine)
    catalog = ctx.db.scalar(select(PublicCatalog).where(PublicCatalog.municipality_id == mine))
    found = {
        dataset.dataset_key: dataset
        for dataset in ctx.db.scalars(
            select(PublicDataset).where(
                PublicDataset.municipality_id == mine, PublicDataset.dataset_key.in_(KEYS)
            )
        )
    }
    if site is None or catalog is None or not found:
        raise nothing_published()
    datasets = [found[key] for key in KEYS if key in found]
    target: IO[bytes] = SpooledTemporaryFile(max_size=_IN_MEMORY)  # noqa: SIM115
    told = [text("transparency.package.intro", publisher=catalog.publisher_name), ""]
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as package:
        for dataset in datasets:
            told += [f"## {dataset.data['title']}", dataset.data["description"], ""]
            if dataset.dataset_key == STAFF and "apellido" not in {
                column["name"] for column in dataset.data["columns"]
            }:
                told += [text("transparency.package.withoutNames"), ""]
            for name, title, body, address in _entries(ctx, site, dataset):
                if body is not None:
                    package.writestr(name, body)
                file = text("transparency.package.file", name=name) if name else ""
                link = text("transparency.package.address", address=address)
                told += [title, *([file] if file else []), link, ""]
        catalogue = profile.catalog_file(site.slug, catalog, datasets)
        package.writestr("data.json", json.dumps(catalogue, ensure_ascii=False, indent=2))
        address = profile.api_url(site.slug, "/data.json")
        told.append(text("transparency.package.catalogue", address=address))
        package.writestr("LEEME.txt", "\n".join(told))
    target.seek(0)
    return f"transparencia-activa-{site.slug}.zip", target
