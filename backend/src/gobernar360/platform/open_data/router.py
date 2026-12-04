"""The open-data catalogue for whoever manages it: the administrators of the municipality and
the members they let.

Like everything else that is published, each change is copied in the same transaction: it is
in the public catalogue, or gone from it, as soon as the request ends.
"""

import re
from datetime import date, datetime, time
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from gobernar360.core.errors import (
    catalog_not_ready,
    catalog_personal_data,
    dataset_needs_review,
    dataset_not_uploadable,
    dataset_unchanged,
    not_found,
    validation_error,
    version_is_current,
)
from gobernar360.platform import clock, publication
from gobernar360.platform.access import RequestContext, require_open_data_manager
from gobernar360.platform.api_types import Name
from gobernar360.platform.audit import apply_audit_fields, record_change
from gobernar360.platform.clock import LOCAL_TIMEZONE, Today
from gobernar360.platform.csv_export import csv_response, safe_text
from gobernar360.platform.models import Municipality
from gobernar360.platform.open_data import catalogue, files, versions
from gobernar360.platform.open_data.contract import (
    KEYWORD,
    MAX_DESCRIPTION,
    MAX_TITLE,
    DatasetColumn,
)
from gobernar360.platform.open_data.models import CatalogSettings, DatasetVersion, OpenDataset
from gobernar360.platform.open_data.vocabulary import (
    DEFAULT_LICENSE,
    LICENSES,
    PERIODICITIES,
    THEMES,
)
from gobernar360.platform.publication_router import DEFAULT_THRESHOLD, PublishIn
from gobernar360.platform.schemas import Email
from gobernar360.platform.tenant_crud import create_entity, delete_entity, update_entity
from gobernar360.platform.texts import text

router = APIRouter(prefix="/publication/open-data", tags=["publication"])

Manager = Annotated[RequestContext, Depends(require_open_data_manager)]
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


class Choice(BaseModel):
    key: str
    name: str


class VersionRef(BaseModel):
    number: int
    published_at: datetime
    # None when the platform did it by itself.
    author: str | None


class DatasetItem(BaseModel):
    key: str
    title: str
    description: str
    source: str
    # The dashboard that offers it; None for the platform's own and the municipality's.
    dashboard: str | None
    # Where its data is from: the platform works it out, or a file somebody uploaded.
    origin: Literal["platform", "file"]
    # Created by the municipality, which can delete it.
    own: bool
    periodicity: str
    columns: list[str]
    # What would go out today. With no rows it is not in the catalogue, shown or not.
    rows: int
    # Cells left empty for naming somebody of the people registry.
    withheld: int
    modified_at: datetime | None
    published: bool
    # The last one the public saw.
    version: VersionRef | None


class OpenDataOut(BaseModel):
    # Whether the public page is on: without it there is no catalogue.
    page_enabled: bool
    slug: str
    # False until it is saved once; what is shown until then are suggestions.
    ready: bool
    catalog: CatalogOut
    licenses: list[LicenseChoice]
    themes: list[Choice]
    periodicities: list[Choice]
    datasets: list[DatasetItem]


class ColumnDetail(BaseModel):
    name: str
    type: str
    description: str
    units: str
    count: bool


class VersionOut(VersionRef):
    note: str
    changes: dict[str, Any]
    data_modified_at: datetime
    rows: int
    # Whether the public can still download it, and whether somebody took it out.
    available: bool
    withdrawn: bool


class DatasetDetail(DatasetItem):
    themes: list[str]
    keywords: list[str]
    periodicity_key: str
    # Whether people keep its data: they may upload a file and say the day it is from.
    external: bool
    # A file replaced what the platform brings: it can go back.
    replaced: bool
    # Its first column is a period of this length, which cannot be another.
    periodicity_fixed: bool
    column_details: list[ColumnDetail]
    versions: list[VersionOut]
    # The name that goes to the public log with the next change.
    signed_as: str
    page_enabled: bool
    slug: str


def _keyword(value: str) -> str:
    if not KEYWORD.fullmatch(value):
        raise ValueError("takes letters, numbers, spaces and . _ -")
    return value


Keyword = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=60),
    AfterValidator(_keyword),
]
Theme = Annotated[str, AfterValidator(lambda value: _one_of(value, THEMES))]
Periodicity = Annotated[str, AfterValidator(lambda value: _one_of(value, PERIODICITIES))]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


def _one_of(value: str, known: dict[str, str]) -> str:
    if value not in known:
        raise ValueError(f"is not one of {', '.join(known)}")
    return value


class DetailsIn(BaseModel):
    """What a dataset says of itself."""

    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TITLE)
    ]
    description: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_DESCRIPTION)
    ]
    source: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    themes: Annotated[list[Theme], Field(min_length=1, max_length=3)]
    keywords: Annotated[list[Keyword], Field(max_length=20)] = []
    periodicity: Periodicity


class DetailsChange(DetailsIn):
    # The day its data is from. None leaves it as it is.
    updated_on: date | None = None
    # Told to the public with the new version.
    note: Note = ""


class ColumnIn(BaseModel):
    name: str
    type: Literal["date", "integer", "number", "string"]
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    units: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] = ""
    count: bool = False
    points_are_thousands: bool = False


class FileIn(BaseModel):
    # The file's text; the browser decodes it (UTF-8, or Windows-1252 from older Excel).
    csv: Annotated[str, Field(max_length=files.MAX_CHARACTERS)]
    # How to read its columns, in their order. None: as they seem to be.
    columns: Annotated[list[ColumnIn], Field(max_length=files.MAX_COLUMNS)] | None = None


class UploadIn(FileIn):
    # The day its data is from.
    updated_on: date
    note: Note = ""
    # Whoever uploads it says that the columns that look like data of people may be published.
    reviewed: bool = False


class ColumnReading(ColumnIn):
    # What the file calls it.
    header: str
    # Its points may be thousands or decimals: only whoever knows the data can tell.
    ambiguous: bool
    personal: bool


class WithheldCell(BaseModel):
    # The line of the file.
    line: int
    column: str


class PreviewOut(BaseModel):
    columns: list[ColumnReading]
    rows: int
    # The first rows, as the public would see them.
    sample: list[list[str | int | float | None]]
    # Cells that would be left empty: for naming somebody of the registry (the first ones, and
    # how many) and for being small counts.
    withheld: list[WithheldCell]
    withheld_total: int
    masked: int
    # The rows and columns of what it would replace, if anything.
    rows_before: int | None
    columns_added: list[str]
    columns_removed: list[str]


SAMPLE_ROWS = 10
SHOWN_CELLS = 20


def _suggested(municipality: Municipality) -> CatalogOut:
    publisher = text(f"openData.publisher.{municipality.kind}", name=municipality.name)
    return CatalogOut(
        title=text("openData.title", name=municipality.name),
        description=text("openData.description", publisher=publisher),
        publisher_name=publisher,
        publisher_email="",
        license=DEFAULT_LICENSE,
    )


def _threshold(ctx: RequestContext) -> int:
    page = publication.settings_of(ctx)
    return page.small_count_threshold if page else DEFAULT_THRESHOLD


def _item(
    ctx: RequestContext,
    offer: catalogue.Offer,
    prepared: catalogue.Prepared,
    log: list[DatasetVersion],
) -> dict[str, Any]:
    definition, row = offer.definition, offer.row
    last = log[0] if log else None
    return {
        "key": definition.key,
        "title": definition.title,
        "description": definition.description,
        "source": definition.source,
        "dashboard": (offer.module.name or offer.module.key) if offer.module else None,
        "origin": "file" if row and (row.own or row.content is not None) else "platform",
        "own": row is not None and row.own,
        "periodicity": PERIODICITIES[definition.periodicity],
        "columns": [column.name for column in prepared.columns],
        "rows": len(prepared.rows),
        "withheld": len(prepared.withheld),
        "modified_at": (row.data_modified_at if row else None) or prepared.modified,
        "published": offer.visible,
        "version": _ref(last) if last else None,
    }


def _ref(version: DatasetVersion) -> dict[str, Any]:
    return {
        "number": version.number,
        "published_at": version.published_at,
        "author": version.author_name,
    }


def _state(ctx: RequestContext, today: date) -> OpenDataOut:
    municipality = ctx.db.get(Municipality, ctx.municipality_id)
    page = publication.settings_of(ctx)
    settings = catalogue.settings_of(ctx)
    rules = (_threshold(ctx), publication.PersonFinder(ctx))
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
        themes=[Choice(key=key, name=name) for key, name in THEMES.items()],
        periodicities=[Choice(key=key, name=name) for key, name in PERIODICITIES.items()],
        datasets=[
            DatasetItem(
                **_item(
                    ctx,
                    offer,
                    catalogue.prepare(ctx, offer.definition, today, *rules),
                    versions.of(ctx, offer.row) if offer.row else [],
                )
            )
            for offer in catalogue.offered(ctx)
        ],
    )


def _offer(ctx: RequestContext, key: str) -> catalogue.Offer:
    offer = next((o for o in catalogue.offered(ctx) if o.definition.key == key), None)
    if offer is None:
        raise not_found("The municipality has no such dataset to offer.")
    return offer


def _detail(ctx: RequestContext, today: date, key: str) -> DatasetDetail:
    offer = _offer(ctx, key)
    definition, row = offer.definition, offer.row
    prepared = catalogue.prepare(
        ctx, definition, today, _threshold(ctx), publication.PersonFinder(ctx)
    )
    log = versions.of(ctx, row) if row else []
    page = publication.settings_of(ctx)
    return DatasetDetail(
        **_item(ctx, offer, prepared, log),
        themes=list(definition.themes),
        keywords=list(definition.keywords),
        periodicity_key=definition.periodicity,
        external=definition.external,
        replaced=row is not None and row.content is not None and not row.own,
        periodicity_fixed=definition.time_series,
        column_details=[
            ColumnDetail(
                name=column.name,
                type=column.type,
                description=column.description,
                units=column.units,
                count=bool(column.count),
            )
            for column in prepared.columns
        ],
        versions=[
            VersionOut(
                **_ref(version),
                note=version.note,
                changes=version.changes,
                data_modified_at=version.data_modified_at,
                rows=version.rows,
                available=index == 0 or version.content is not None,
                withdrawn=version.withdrawn_at is not None,
            )
            for index, version in enumerate(log)
        ],
        signed_as=ctx.user.full_name,
        page_enabled=page is not None and page.enabled,
        slug=page.slug if page else ctx.db.get(Municipality, ctx.municipality_id).slug,
    )


def _refuse_names(ctx: RequestContext, *said: str) -> None:
    """The registry's names do not go out in what people write either."""
    if any(map(publication.PersonFinder(ctx), said)):
        raise catalog_personal_data()


def _require_ready(ctx: RequestContext) -> CatalogSettings:
    settings = catalogue.settings_of(ctx)
    if settings is None:
        raise catalog_not_ready()
    return settings


def _kept(ctx: RequestContext, offer: catalogue.Offer) -> OpenDataset:
    """What the municipality keeps of a dataset, from now on if it kept nothing. To be asked
    for once it is this request's turn (`publication.refresh_datasets`)."""
    row = catalogue.datasets_of(ctx).get(offer.definition.key)
    if row is not None:
        return row
    fields = {
        "dataset_key": offer.definition.key,
        "dashboard_key": offer.module.key if offer.module else None,
        "visible": False,
    }
    return create_entity(ctx, OpenDataset(**fields), fields)


def _sign(ctx: RequestContext, row: OpenDataset, changes: dict[str, Any], note: str = "") -> None:
    """Leave who changed a dataset for its next version, and in the audit log."""
    row.pending_author, row.pending_note = ctx.user.full_name, note or row.pending_note
    apply_audit_fields(ctx, row, creating=False)
    ctx.db.flush()
    record_change(ctx, "update", row, changes)


def _moment(day: date, today: date) -> datetime:
    """A day as a moment of it, which is the same day wherever it is read."""
    if day > today:
        raise validation_error("updated_on cannot be in the future.")
    return min(datetime.combine(day, time(12), LOCAL_TIMEZONE), clock.get_now())


def _day(moment: datetime | None) -> date | None:
    return moment.astimezone(LOCAL_TIMEZONE).date() if moment else None


@router.get("")
def get_open_data(ctx: Manager, today: Today) -> OpenDataOut:
    return _state(ctx, today)


@router.put("/catalog")
def set_catalog(ctx: Manager, today: Today, body: CatalogIn) -> OpenDataOut:
    """Say who publishes the catalogue, where to write to them and under which licence."""
    fields = body.model_dump()
    _refuse_names(ctx, body.title, body.description, body.publisher_name, body.publisher_email)
    settings = catalogue.settings_of(ctx)
    if settings is None:
        create_entity(ctx, CatalogSettings(**fields), fields)
    else:
        update_entity(ctx, settings, fields)
    publication.refresh_datasets(ctx, today)
    return _state(ctx, today)


@router.post("/datasets", status_code=201)
def create_dataset(ctx: Manager, today: Today, body: DetailsIn) -> DatasetDetail:
    """A dataset of the municipality's own. It is in the catalogue once it has a file."""
    _require_ready(ctx)
    _refuse_names(ctx, body.title, body.description, body.source, *body.keywords)
    taken = catalogue.taken_keys() | catalogue.datasets_of(ctx).keys()
    base = files.column_name(body.title)[:80].strip("_").replace("_", "-") or "datos"
    key, number = base, 2
    while key in taken:
        key, number = f"{base}-{number}", number + 1
    fields = {"dataset_key": key, "own": True, **body.model_dump()}
    create_entity(ctx, OpenDataset(**fields), fields)
    return _detail(ctx, today, key)


@router.get("/datasets/{dataset_key}")
def get_dataset(ctx: Manager, today: Today, dataset_key: str) -> DatasetDetail:
    return _detail(ctx, today, dataset_key)


@router.put("/datasets/{dataset_key}")
def publish_dataset(ctx: Manager, today: Today, dataset_key: str, body: PublishIn) -> OpenDataOut:
    """Show a dataset in the catalogue, or hide it with everything it has."""
    settings_of = _require_ready if body.published else catalogue.settings_of
    offer = _offer(ctx, dataset_key)
    settings = settings_of(ctx)
    publication.refresh_datasets(ctx, today)
    if body.published != offer.visible:
        row = _kept(ctx, offer)
        row.visible = body.published
        author = row.pending_author
        _sign(ctx, row, {"visible": body.published})
        # Whoever shows it publishes it, unless somebody else changed it while it was hidden.
        row.pending_author = author or row.pending_author
        if settings is not None:
            # The catalogue says when its list of datasets last changed.
            apply_audit_fields(ctx, settings, creating=False)
        ctx.db.flush()
    publication.refresh_datasets(ctx, today)
    return _state(ctx, today)


@router.put("/datasets/{dataset_key}/details")
def set_details(ctx: Manager, today: Today, dataset_key: str, body: DetailsChange) -> DatasetDetail:
    """Change what a dataset says of itself. The public sees it as a new version."""
    offer = _offer(ctx, dataset_key)
    definition = offer.definition
    _refuse_names(ctx, body.title, body.description, body.source, body.note, *body.keywords)
    if not body.source and any(column.official for column in definition.columns):
        raise validation_error("A dataset copied from an official source has to name it.")
    if definition.time_series and body.periodicity != definition.periodicity:
        raise validation_error("The periodicity of a time series is that of its data.")
    publication.refresh_datasets(ctx, today)
    row = _kept(ctx, offer)
    known = (
        row.data_modified_at
        or catalogue.prepare(
            ctx, definition, today, _threshold(ctx), publication.PersonFinder(ctx)
        ).modified
    )
    changes: dict[str, Any] = {}
    for name in versions.TEXT_FIELDS:
        value, before = getattr(body, name), getattr(definition, name)
        if value != (list(before) if isinstance(before, tuple) else before):
            changes[name] = value
            setattr(row, name, value)
    if body.updated_on is not None and body.updated_on != _day(known):
        if not definition.external:
            raise dataset_not_uploadable()
        row.data_modified_at = _moment(body.updated_on, today)
        changes["updated_on"] = body.updated_on.isoformat()
    if not changes:
        raise dataset_unchanged()
    _sign(ctx, row, changes, body.note)
    publication.refresh_datasets(ctx, today)
    return _detail(ctx, today, dataset_key)


def _uploadable(ctx: RequestContext, key: str) -> catalogue.Offer:
    offer = _offer(ctx, key)
    if not offer.definition.external:
        raise dataset_not_uploadable()
    return offer


def _known_columns(
    ctx: RequestContext, offer: catalogue.Offer, today: date
) -> tuple[DatasetColumn, ...]:
    definition = offer.definition
    return definition.columns or definition.query(ctx, today).columns or ()


def _readings(
    table: files.Table, body: FileIn, known: tuple[DatasetColumn, ...]
) -> list[files.Reading]:
    if body.columns is None:
        return files.propose(table, known)
    if [column.name for column in body.columns] != table.names:
        raise validation_error("columns has to say how to read every column of the file.")
    return [files.Reading(**column.model_dump()) for column in body.columns]


@router.post("/datasets/{dataset_key}/preview")
def preview_file(ctx: Manager, today: Today, dataset_key: str, body: FileIn) -> PreviewOut:
    """What a file would look like to the public. Nothing is kept."""
    offer = _uploadable(ctx, dataset_key)
    table = files.read(body.csv)
    known = _known_columns(ctx, offer, today)
    readings = _readings(table, body, known)
    content = files.convert(table, readings)
    rules = (_threshold(ctx), publication.PersonFinder(ctx))
    prepared = catalogue.prepare(ctx, catalogue.with_content(offer, content), today, *rules)
    before = len(offer.definition.query(ctx, today).rows)
    names = {column.name for column in known}
    return PreviewOut(
        columns=[
            ColumnReading(
                **vars(reading),
                header=table.headers[index],
                ambiguous=files.is_ambiguous(list(table.cells(index))),
                personal=files.may_be_personal(table, index),
            )
            for index, reading in enumerate(readings)
        ],
        rows=len(prepared.rows),
        sample=[list(row) for row in prepared.rows[:SAMPLE_ROWS]],
        withheld=[
            WithheldCell(line=table.rows[row][0], column=table.names[column])
            for row, column in prepared.withheld[:SHOWN_CELLS]
        ],
        withheld_total=len(prepared.withheld),
        masked=prepared.masked,
        rows_before=before or None,
        columns_added=[name for name in table.names if before and name not in names],
        columns_removed=[c.name for c in known if before and c.name not in table.names],
    )


@router.post("/datasets/{dataset_key}/versions", status_code=201)
def upload_file(ctx: Manager, today: Today, dataset_key: str, body: UploadIn) -> DatasetDetail:
    """Make a file the data of a dataset. If the dataset is shown, it is its next version."""
    _require_ready(ctx)
    offer = _uploadable(ctx, dataset_key)
    table = files.read(body.csv)
    readings = _readings(table, body, _known_columns(ctx, offer, today))
    content = files.convert(table, readings)
    _refuse_names(ctx, body.note, *(t for r in readings for t in (r.description, r.units)))
    personal = [
        name for index, name in enumerate(table.names) if files.may_be_personal(table, index)
    ]
    if personal and not body.reviewed:
        raise dataset_needs_review(personal)
    moment = _moment(body.updated_on, today)
    publication.refresh_datasets(ctx, today)
    row = _kept(ctx, offer)
    kept = files.stored(content, content.columns)
    if kept == row.content and body.updated_on == _day(row.data_modified_at):
        raise dataset_unchanged()
    row.content, row.data_modified_at = kept, moment
    changes = {"rows": len(table.rows), "columns": table.names, "updated_on": body.updated_on}
    if personal:
        changes["reviewed_as_publishable"] = personal
    _sign(ctx, row, changes | {"updated_on": body.updated_on.isoformat()}, body.note)
    publication.refresh_datasets(ctx, today)
    return _detail(ctx, today, dataset_key)


@router.get("/datasets/{dataset_key}/file.csv")
def download_file(ctx: Manager, today: Today, dataset_key: str) -> Response:
    """The data as it is kept, with nothing hidden: to correct it and upload it again."""
    offer = _uploadable(ctx, dataset_key)
    content = offer.definition.query(ctx, today)
    return csv_response(
        f"{dataset_key}.csv",
        [column.name for column in _known_columns(ctx, offer, today)],
        [
            [safe_text(value) if isinstance(value, str) else value for value in row]
            for row in content.rows
        ],
    )


@router.delete("/datasets/{dataset_key}/file")
def remove_file(ctx: Manager, today: Today, dataset_key: str) -> DatasetDetail:
    """Go back from a file to what the platform brings."""
    offer = _offer(ctx, dataset_key)
    row = offer.row
    if row is None or row.own or row.content is None:
        raise not_found("The dataset has no file in place of the platform's data.")
    row.content, row.data_modified_at = None, None
    _sign(ctx, row, {"file": None})
    publication.refresh_datasets(ctx, today)
    return _detail(ctx, today, dataset_key)


@router.delete("/datasets/{dataset_key}/versions/{number}/files")
def withdraw_version(ctx: Manager, today: Today, dataset_key: str, number: int) -> DatasetDetail:
    """Take the files of an old version out for good, e.g. for something that should not have
    been published. The log still says that the version existed."""
    row = _offer(ctx, dataset_key).row
    log = versions.of(ctx, row) if row else []
    version = next((v for v in log if v.number == number), None)
    if version is None or version.withdrawn_at is not None:
        raise not_found()
    if version is log[0]:
        raise version_is_current()
    version.content, version.withdrawn_at = None, clock.get_now()
    ctx.db.flush()
    record_change(ctx, "update", version, {"withdrawn": True, "number": number})
    publication.refresh_datasets(ctx, today)
    return _detail(ctx, today, dataset_key)


@router.delete("/datasets/{dataset_key}", status_code=204)
def delete_dataset(ctx: Manager, today: Today, dataset_key: str) -> None:
    """Delete a dataset of the municipality's own, with its versions."""
    row = _offer(ctx, dataset_key).row
    if row is None or not row.own:
        raise not_found("Only the datasets the municipality created are deleted.")
    delete_entity(ctx, row)
    publication.refresh_datasets(ctx, today)
