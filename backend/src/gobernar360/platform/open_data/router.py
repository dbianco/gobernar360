"""The open-data catalogue as the municipality's administrators set it up.

Like everything else they publish, each change is copied in the same transaction: it is in
the public catalogue, or gone from it, as soon as the request ends.
"""

import re
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import AfterValidator, BaseModel, StringConstraints

from gobernar360.core.errors import catalog_not_ready, catalog_personal_data, not_found
from gobernar360.platform import publication
from gobernar360.platform.access import RequestContext
from gobernar360.platform.api_types import Name
from gobernar360.platform.audit import apply_audit_fields
from gobernar360.platform.clock import Today
from gobernar360.platform.models import Municipality
from gobernar360.platform.open_data import catalogue
from gobernar360.platform.open_data.models import CatalogSettings, PublishedDataset
from gobernar360.platform.open_data.vocabulary import DEFAULT_LICENSE, LICENSES, PERIODICITIES
from gobernar360.platform.publication_router import DEFAULT_THRESHOLD, Admin, PublishIn
from gobernar360.platform.schemas import Email
from gobernar360.platform.tenant_crud import create_entity, delete_entity, update_entity
from gobernar360.platform.texts import text

router = APIRouter(prefix="/publication/open-data", tags=["publication"])

LicenseKey = Literal[
    "CC-BY-4.0", "CC-BY-SA-4.0", "CC0-1.0", "ODC-BY-1.0", "ODC-ODbL-1.0", "ODC-PDDL-1.0"
]
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)
]


# What the profile's schema takes, which is less than an address may have.
_PROFILE_EMAIL = re.compile(r"[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9-]+(\.[a-zA-Z0-9-]+)+")


def _in_profile(email: str) -> str:
    if not _PROFILE_EMAIL.fullmatch(email):
        raise ValueError("must have only letters without accents, numbers and the usual signs")
    return email


class CatalogIn(BaseModel):
    title: Name
    description: Description
    publisher_name: Name
    publisher_email: Annotated[Email, AfterValidator(_in_profile)]
    license: LicenseKey


class CatalogOut(BaseModel):
    title: str
    description: str
    publisher_name: str
    publisher_email: str
    license: str


class LicenseChoice(BaseModel):
    key: str
    name: str
    url: str


class ColumnChoice(BaseModel):
    name: str
    description: str


class DatasetChoice(BaseModel):
    key: str
    title: str
    description: str
    # The dashboard that offers it; None for the platform's own.
    dashboard: str | None
    periodicity: str
    columns: list[ColumnChoice]
    # What would go out today. With no rows it is not in the catalogue, chosen or not.
    rows: int
    # Cells left empty for naming somebody of the people registry.
    withheld: int
    modified_at: datetime | None
    published: bool


class OpenDataOut(BaseModel):
    # Whether the public page is on: without it there is no catalogue.
    page_enabled: bool
    slug: str
    # False until it is saved once; what is shown until then are suggestions.
    ready: bool
    catalog: CatalogOut
    licenses: list[LicenseChoice]
    datasets: list[DatasetChoice]


def _suggested(municipality: Municipality) -> CatalogOut:
    publisher = text(f"openData.publisher.{municipality.kind}", name=municipality.name)
    return CatalogOut(
        title=text("openData.title", name=municipality.name),
        description=text("openData.description", publisher=publisher),
        publisher_name=publisher,
        publisher_email="",
        license=DEFAULT_LICENSE,
    )


def _state(ctx: RequestContext, today: Today) -> OpenDataOut:
    municipality = ctx.db.get(Municipality, ctx.municipality_id)
    page = publication.settings_of(ctx)
    settings = catalogue.settings_of(ctx)
    chosen = catalogue.chosen(ctx)
    threshold = page.small_count_threshold if page else DEFAULT_THRESHOLD
    names_someone = publication.person_finder(ctx)
    datasets = []
    for offer in catalogue.offered(ctx):
        definition = offer.definition
        prepared = catalogue.prepare(ctx, definition, today, threshold, names_someone)
        row = chosen.get(definition.key)
        datasets.append(
            DatasetChoice(
                key=definition.key,
                title=definition.title,
                description=definition.description,
                dashboard=(offer.module.name or offer.module.key) if offer.module else None,
                periodicity=PERIODICITIES[definition.periodicity],
                columns=[
                    ColumnChoice(name=column.name, description=column.description)
                    for column in prepared.columns
                ],
                rows=len(prepared.rows),
                withheld=prepared.withheld,
                modified_at=(row.data_modified_at if row else None) or prepared.modified,
                published=row is not None,
            )
        )
    return OpenDataOut(
        page_enabled=page is not None and page.enabled,
        slug=page.slug if page else municipality.slug,
        ready=settings is not None,
        catalog=CatalogOut.model_validate(settings, from_attributes=True)
        if settings
        else _suggested(municipality),
        licenses=[
            LicenseChoice(key=key, name=license_.name, url=license_.url)
            for key, license_ in LICENSES.items()
        ],
        datasets=datasets,
    )


@router.get("")
def get_open_data(ctx: Admin, today: Today) -> OpenDataOut:
    return _state(ctx, today)


@router.put("/catalog")
def set_catalog(ctx: Admin, today: Today, body: CatalogIn) -> OpenDataOut:
    """Say who publishes the catalogue, where to write to them and under which licence."""
    fields = body.model_dump()
    published = (body.title, body.description, body.publisher_name, body.publisher_email)
    if any(publication.names_a_person(ctx, value) for value in published):
        raise catalog_personal_data()
    settings = catalogue.settings_of(ctx)
    if settings is None:
        create_entity(ctx, CatalogSettings(**fields), fields)
    else:
        update_entity(ctx, settings, fields)
    publication.refresh_datasets(ctx, today)
    return _state(ctx, today)


@router.put("/datasets/{dataset_key}")
def publish_dataset(ctx: Admin, today: Today, dataset_key: str, body: PublishIn) -> OpenDataOut:
    """Put a dataset in the catalogue, or take it out."""
    offer = next((o for o in catalogue.offered(ctx) if o.definition.key == dataset_key), None)
    if offer is None:
        raise not_found("The municipality has no such dataset to offer.")
    settings = catalogue.settings_of(ctx)
    if settings is None:
        raise catalog_not_ready()
    row = catalogue.chosen(ctx).get(dataset_key)
    if body.published != (row is not None):
        if row is None:
            fields = {
                "dataset_key": dataset_key,
                "dashboard_key": offer.module.key if offer.module else None,
            }
            create_entity(ctx, PublishedDataset(**fields), fields)
        else:
            delete_entity(ctx, row)
        # The catalogue says when its list of datasets last changed.
        apply_audit_fields(ctx, settings, creating=False)
        ctx.db.flush()
    publication.refresh_datasets(ctx, today)
    return _state(ctx, today)
