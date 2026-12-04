"""Which datasets a municipality has, how it presents them, and the copies made of them.

`publication` calls `copy` whenever it refreshes what is published. What is copied is safe to
hand to anyone: small counts are out (`masking`), and so is any text that names somebody of
the people registry or is not what its column declares.
"""

import csv
import hashlib
import io
import json
from collections.abc import Collection
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal
from functools import partial
from typing import Any, Protocol

from sqlalchemy import delete, insert, select, tuple_

from gobernar360.dashboards import registry
from gobernar360.dashboards.registry import DashboardModule
from gobernar360.platform import clock
from gobernar360.platform.access import RequestContext, enabled_dashboard_keys
from gobernar360.platform.csv_export import safe_text
from gobernar360.platform.masking import is_masked
from gobernar360.platform.models import Municipality
from gobernar360.platform.open_data import facilities, files, history, versions
from gobernar360.platform.open_data.contract import (
    CSV,
    DATE,
    INTEGER,
    JSON,
    STRING,
    XLSX,
    Cell,
    DatasetColumn,
    DatasetContent,
    DatasetDefinition,
    Resource,
)
from gobernar360.platform.open_data.models import (
    CatalogSettings,
    DatasetVersion,
    OpenDataset,
    PublicCatalog,
    PublicDataset,
    PublicDatasetFile,
    PublicDatasetVersion,
)
from gobernar360.platform.open_data.xlsx import xlsx_file
from gobernar360.platform.transparency import datasets as transparency

# Those of no dashboard: every municipality may publish them.
PLATFORM_DATASETS = (
    history.DATASET,
    facilities.HEALTH_DATASET,
    facilities.SCHOOLS_DATASET,
    *transparency.DATASETS,
)

# The national time-series API refuses a file with a series of fewer values.
MIN_SERIES_VALUES = 2


class NamesSomeone(Protocol):
    """What tells whether a text names somebody: `names.PersonFinder`."""

    def __call__(self, text: str) -> bool: ...

    @property
    def fingerprint(self) -> str: ...


type Plain = str | int | float | None
# A dataset, the name of a file of its own and its digest.
type FileKey = tuple[str, str, str]


@dataclass(frozen=True)
class Offer:
    """A dataset the municipality has, or may have."""

    # As it presents it: with its own texts and, if it uploaded one, its own data.
    definition: DatasetDefinition
    # The dashboard that offers it; None for the platform's own and the municipality's.
    module: DashboardModule | None = None
    # What the municipality keeps of it. None while it has not touched it.
    row: OpenDataset | None = None

    @property
    def visible(self) -> bool:
        return self.row is not None and self.row.visible


def _given(content: DatasetContent, ctx: RequestContext, today: date) -> DatasetContent:
    """The query of a dataset whose data is already there: a file."""
    return content


def presented(definition: DatasetDefinition, row: OpenDataset) -> DatasetDefinition:
    """A dataset with what the municipality says of it and, if there is one, its file."""
    said: dict[str, Any] = {
        name: value for name in versions.TEXT_FIELDS if (value := getattr(row, name)) is not None
    }
    for name in ("themes", "keywords"):
        if name in said:
            said[name] = tuple(said[name])
    if row.content is not None:
        said |= {"query": partial(_given, files.content(row.content)), "columns": ()}
    return replace(definition, **said)


def _with(definition: DatasetDefinition, content: DatasetContent) -> DatasetDefinition:
    """A dataset with other data of the same columns, unless it brings its own."""
    return replace(definition, query=partial(_given, content))


def with_content(offer: Offer, content: DatasetContent) -> DatasetDefinition:
    """A dataset as it would be with other data."""
    return replace(_with(offer.definition, content), columns=(), time_series=False)


def _own(row: OpenDataset) -> DatasetDefinition:
    """The definition of a dataset that only the municipality has."""
    return DatasetDefinition(
        key=row.dataset_key,
        title=row.title,
        description=row.description,
        themes=tuple(row.themes),
        periodicity=row.periodicity,
        query=partial(_given, DatasetContent(rows=[])),
        external=True,
    )


def datasets_of(ctx: RequestContext) -> dict[str, OpenDataset]:
    """What the municipality keeps of each dataset, the oldest first; read again each time,
    because somebody else may have changed it while this request waited for its turn."""
    query = select(OpenDataset).order_by(OpenDataset.created_at, OpenDataset.dataset_key)
    rows = ctx.db.scalars(query, execution_options={"populate_existing": True})
    return {row.dataset_key: row for row in rows}


def offered(ctx: RequestContext) -> list[Offer]:
    """Every dataset of the municipality, in the order they are shown everywhere: the
    platform's, those its dashboards declare and its own."""
    enabled = enabled_dashboard_keys(ctx.db, ctx.municipality_id)
    rows = datasets_of(ctx)
    declared = [(definition, None) for definition in PLATFORM_DATASETS] + [
        (definition, module)
        for module in registry.all_modules()
        if module.key in enabled
        for definition in module.datasets
    ]
    found = []
    for definition, module in declared:
        row = rows.get(definition.key)
        found.append(Offer(presented(definition, row) if row else definition, module, row))
    return found + [Offer(presented(_own(row), row), None, row) for row in rows.values() if row.own]


def taken_keys() -> set[str]:
    """Addresses of the datasets of the platform and of every installed dashboard, enabled or
    not: a municipality's own cannot have them."""
    return {definition.key for definition in PLATFORM_DATASETS} | {
        definition.key for module in registry.all_modules() for definition in module.datasets
    }


def settings_of(ctx: RequestContext) -> CatalogSettings | None:
    return ctx.db.scalar(select(CatalogSettings))


@dataclass(frozen=True)
class Prepared:
    """A dataset ready to hand out. With no rows there is nothing to publish yet."""

    definition: DatasetDefinition
    columns: tuple[DatasetColumn, ...]
    rows: list[tuple[Plain, ...]]
    modified: datetime | None
    temporal: tuple[date, date] | None
    # Cells left empty because they named a person or were not what the column declares, as
    # row and column, counting from 0.
    withheld: list[tuple[int, int]]
    # How many are empty for being small counts.
    masked: int
    # What it is of, when it is one of several, and each of the others.
    label: str
    resources: "list[PreparedResource]"
    # Of each of them, this one included, its label and what tells whether it changed.
    parts: dict[str, str]
    # Changes when what is handed out does. A name that is left empty, or not any more, does
    # not count: a new version would tell the day somebody came into the people registry.
    content_hash: str


@dataclass(frozen=True)
class PreparedResource:
    resource: Resource
    # When it is a table; otherwise it is handed out as it is.
    prepared: Prepared | None

    @property
    def digest(self) -> str:
        """A table has the same whether it is the current one or one of the others: the scale
        of a month did not change because another came."""
        if self.prepared:
            return self.prepared.content_hash
        resource = self.resource
        told = [resource.title, resource.file.sha512 if resource.file else "", resource.link]
        return hashlib.sha256(json.dumps(told).encode()).hexdigest()


class _Withheld(Exception):
    """A cell that must not go out."""


def _hash(columns: tuple[DatasetColumn, ...], rows: list[tuple[Plain, ...]]) -> str:
    content = [[(column.name, column.type) for column in columns], rows]
    return hashlib.sha256(json.dumps(content).encode()).hexdigest()


def _number(value: Cell) -> int | float:
    if isinstance(value, bool) or not isinstance(value, int | float | Decimal):
        raise _Withheld
    return int(value) if value == int(value) else float(value)


def _plain(column: DatasetColumn, value: Cell, allowed: Collection[str]) -> Plain:
    """A cell as it is written in the files, if it is what its column declares."""
    if value is None:
        return None
    if column.type == DATE:
        if not isinstance(value, date) or isinstance(value, datetime):
            raise _Withheld
        return value.isoformat()
    if column.type == STRING:
        free = column.official or column.uploaded or column.kept or column.official_name
        known = free or value in allowed
        if not isinstance(value, str) or not known:
            raise _Withheld
        return value
    number = _number(value)
    if column.type == INTEGER and not isinstance(number, int):
        raise _Withheld
    return number


def _tells_who(column: DatasetColumn, value: Plain, names_someone: NamesSomeone) -> bool:
    if column.official_name:
        return False
    if column.type == STRING:
        return value is not None and names_someone(str(value))
    # A file may have document numbers as numbers. Amounts have a unit; documents do not.
    return (
        column.uploaded
        and column.type != DATE
        and value is not None
        and not column.units
        and names_someone(str(value))
    )


def _long_enough(column: int, rows: list[tuple[Plain, ...]]) -> bool:
    return sum(row[column] is not None for row in rows) >= MIN_SERIES_VALUES


def prepare(
    ctx: RequestContext,
    definition: DatasetDefinition,
    today: date,
    threshold: int,
    names_someone: NamesSomeone,
) -> Prepared:
    """Read a dataset and leave out of it what cannot be published."""
    content = definition.query(ctx, today)
    columns = definition.columns if content.columns is None else content.columns
    definition.check(columns)
    allowed = [frozenset(column.values(ctx)) if column.values else () for column in columns]
    withheld: list[tuple[int, int]] = []
    masked = 0
    rows: list[tuple[Plain, ...]] = []
    # The same with the names in, only to know whether the data is the same.
    whole: list[tuple[Plain, ...]] = []
    for position, values in enumerate(content.rows):
        shown: list[Plain] = []
        known: list[Plain] = []
        for index, (column, value, of_list) in enumerate(
            zip(columns, values, allowed, strict=True)
        ):
            plain = None
            try:
                plain = _plain(column, value, of_list)
            except _Withheld:
                withheld.append((position, index))
            if column.count and is_masked(plain, None, threshold):
                masked += 1
                plain = None
            known.append(plain)
            if _tells_who(column, plain, names_someone):
                withheld.append((position, index))
                plain = None
            shown.append(plain)
        rows.append(tuple(shown))
        whole.append(tuple(known))
    if definition.time_series:
        kept = [0, *(i for i in range(1, len(columns)) if _long_enough(i, rows))]
        columns = tuple(columns[i] for i in kept) if len(kept) > 1 else ()
        rows = [tuple(row[i] for i in kept) for row in rows] if columns else []
        whole = rows
    resources = [
        PreparedResource(
            resource,
            prepare(ctx, _with(definition, resource.content), today, threshold, names_someone)
            if resource.content
            else None,
        )
        for resource in content.resources
    ]
    content_hash = _hash(columns, whole)
    parts = {content.label: content_hash} if content.label else {}
    parts |= {entry.resource.label: entry.digest for entry in resources}
    if parts:
        told = json.dumps([content_hash, content.label, parts])
        content_hash = hashlib.sha256(told.encode()).hexdigest()
    return Prepared(
        definition,
        columns,
        rows,
        content.modified,
        content.temporal,
        withheld,
        masked,
        content.label,
        resources,
        parts,
        content_hash,
    )


def _written(value: Plain) -> str:
    if isinstance(value, str):
        return safe_text(value)
    # Never 1e-05, which not every program reads.
    return "" if value is None else format(Decimal(str(value)), "f")


def csv_file(prepared: Prepared) -> bytes:
    """UTF-8, commas between columns and a point for decimals, as the profile asks. Without
    the byte-order mark of the downloads for spreadsheets: programs would take it as part of
    the first column's name."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([column.name for column in prepared.columns])
    writer.writerows([_written(value) for value in row] for row in prepared.rows)
    return buffer.getvalue().encode()


def json_file(prepared: Prepared) -> bytes:
    names = [column.name for column in prepared.columns]
    records = [dict(zip(names, row, strict=True)) for row in prepared.rows]
    return json.dumps(records, ensure_ascii=False).encode()


def _field(
    column: DatasetColumn, definition: DatasetDefinition, identifier: str, threshold: int
) -> dict[str, Any]:
    description = column.description
    if column.count and threshold > 1:
        description += f" Los valores mayores que 0 y menores que {threshold} se dejan vacíos."
    described = {"name": column.name, "type": column.type, "description": description}
    if column.units:
        described["units"] = column.units
    if definition.time_series and column.type != DATE:
        described["id"] = f"{identifier}_{column.series or column.name}"
    return described


def describe(
    prepared: Prepared, identifier: str, threshold: int, made: dict[str, bytes]
) -> dict[str, Any]:
    """What the catalogue says about a dataset, kept next to its files."""
    definition = prepared.definition
    return {
        "title": definition.title,
        "description": definition.description,
        "themes": list(definition.themes),
        "periodicity": definition.periodicity,
        "keywords": list(definition.keywords),
        "source": definition.source,
        "temporal": [day.isoformat() for day in prepared.temporal] if prepared.temporal else None,
        "time_series": definition.time_series,
        "api": definition.api,
        "rows": len(prepared.rows),
        "columns": [
            _field(column, definition, identifier, threshold) for column in prepared.columns
        ],
        "label": prepared.label,
        "files": {
            name: {"bytes": len(body), "sha512": hashlib.sha512(body).hexdigest()}
            for name, body in made.items()
        },
    }


def _files(prepared: Prepared) -> dict[str, bytes]:
    """The files of a dataset, by their format."""
    title, columns, rows = prepared.definition.title, prepared.columns, prepared.rows
    makers = {
        CSV: lambda: csv_file(prepared),
        XLSX: lambda: xlsx_file(title, columns, rows),
        JSON: lambda: json_file(prepared),
    }
    return {name: makers[name]() for name in prepared.definition.formats}


@dataclass
class _Copy:
    """One rewriting of the public catalogue: the rules it follows and the public log."""

    ctx: RequestContext
    today: date
    threshold: int
    names_someone: NamesSomeone
    by: str | None
    # The municipality in the identifiers of its series.
    identifier: str
    # Copies of old versions there already are, by what they were made from, and those that
    # are still good: making them again is most of the work.
    existing: set[str]
    reused: set[str] = field(default_factory=set)
    entries: list[PublicDatasetVersion] = field(default_factory=list)
    # The other files there already are (dataset, name and digest), and those that are wanted.
    stored: set[FileKey] = field(default_factory=set)
    wanted: set[FileKey] = field(default_factory=set)

    def prepare(self, definition: DatasetDefinition, today: date) -> Prepared:
        return prepare(self.ctx, definition, today, self.threshold, self.names_someone)

    def log(self, offer: Offer, version: DatasetVersion, is_last: bool) -> None:
        """Copy an entry of the log. Its files are made with today's rules: a count or a name
        that is hidden now must not be read in an old version."""
        made: dict[str, Any] = {}
        if not is_last and version.content is not None:
            rules = f"{version.id}/{self.threshold}/{self.names_someone.fingerprint}"
            made["made_from"] = hashlib.sha256(rules.encode()).hexdigest()
            if made["made_from"] in self.existing:
                self.reused.add(made["made_from"])
                return
            then = with_content(offer, files.content(version.content))
            made |= _files(self.prepare(then, version.published_at.date()))
        self.entries.append(
            PublicDatasetVersion(
                municipality_id=self.ctx.municipality_id,
                dataset_key=offer.definition.key,
                number=version.number,
                published_at=version.published_at,
                author_name=version.author_name,
                note=version.note,
                changes=version.changes,
                data_modified_at=version.data_modified_at,
                rows=version.rows,
                withdrawn=version.withdrawn_at is not None,
                label=version.details.get("label", ""),
                **made,
            )
        )

    def _keep(self, key: str, name: str, sha512: str, body: Any) -> None:
        """Have a file among the public copies; `body` is its bytes or a select of them."""
        self.wanted.add((key, name, sha512))
        if (key, name, sha512) in self.stored:
            return
        file = PublicDatasetFile
        mine = file.municipality_id == self.ctx.municipality_id
        self.ctx.db.execute(delete(file).where(mine, file.dataset_key == key, file.name == name))
        # In one statement: an ordinance goes from table to table without coming here.
        self.ctx.db.execute(
            insert(file).values(
                municipality_id=self.ctx.municipality_id,
                dataset_key=key,
                name=name,
                sha512=sha512,
                body=body,
            )
        )

    def resources(self, key: str, prepared: Prepared) -> list[dict[str, Any]]:
        """Copy the files a dataset has besides its data. Answers what the catalogue says of
        each one, a table being one file per format."""
        found: list[dict[str, Any]] = []
        for entry in prepared.resources:
            resource = entry.resource
            identifier = f"{key}-{resource.key}"
            told = {"label": resource.label, "title": resource.title}
            made: dict[str, tuple[str, int, Any]] = {}
            if entry.prepared:
                for extension, body in _files(entry.prepared).items():
                    made[extension] = (hashlib.sha512(body).hexdigest(), len(body), body)
            elif resource.file:
                file = resource.file
                made[file.extension] = (file.sha512, file.bytes, file.body)
            else:
                found.append(told | {"identifier": identifier, "link": resource.link})
            for extension, (sha512, size, body) in made.items():
                name = f"{identifier}.{extension}"
                self._keep(key, name, sha512, body)
                found.append(
                    told
                    | {
                        "identifier": name,
                        "format": extension,
                        "bytes": size,
                        "sha512": sha512,
                        "tabular": entry.prepared is not None,
                    }
                )
        return found

    def dataset(self, offer: Offer, position: int) -> datetime | None:
        """Copy a dataset, its files and its log; None when it has nothing to show yet.
        Answers when it last changed."""
        definition, row = offer.definition, offer.row
        prepared = self.prepare(definition, self.today)
        if not prepared.rows:
            return None
        kept = None
        if definition.keeps_files:
            kept = row.content or files.stored(
                definition.query(self.ctx, self.today), prepared.columns
            )
        log = versions.record(self.ctx, row, prepared, kept, self.by, clock.get_now())
        for version in log:
            self.log(offer, version, version is log[0])
        last, first = log[0], log[-1]
        made = _files(prepared)
        # The first version is as old as its data; whatever came later changed when it was shown.
        modified = last.data_modified_at if last is first else last.published_at
        shown = {
            "number": last.number,
            "published_at": last.published_at.isoformat(),
            "author": last.author_name,
        }
        self.ctx.db.add(
            PublicDataset(
                municipality_id=self.ctx.municipality_id,
                dataset_key=definition.key,
                position=position,
                data=describe(prepared, self.identifier, self.threshold, made)
                | {"version": shown, "resources": self.resources(definition.key, prepared)},
                issued_at=first.published_at,
                modified_at=modified,
                data_modified_at=last.data_modified_at,
                **made,
            )
        )
        return modified


def forget_files(ctx: RequestContext, but: Collection[FileKey] = ()) -> None:
    """Take the other files of the datasets out of the public copies, except some."""
    file = PublicDatasetFile
    known = tuple_(file.dataset_key, file.name, file.sha512)
    ctx.db.execute(
        delete(file).where(file.municipality_id == ctx.municipality_id, known.not_in(but))
    )


def copy(
    ctx: RequestContext,
    threshold: int,
    today: date,
    names_someone: NamesSomeone,
    by: str | None = None,
) -> None:
    """Rewrite the public catalogue from how its datasets stand, making a version of each one
    that changed. The public site must exist. `by` is whoever's choice led here, if any."""
    db = ctx.db
    for model in (PublicDataset, PublicCatalog):
        db.execute(delete(model).where(model.municipality_id == ctx.municipality_id))
    settings = settings_of(ctx)
    if settings is None:
        forget_files(ctx)
        return
    existing = db.scalars(
        select(PublicDatasetVersion.made_from).where(
            PublicDatasetVersion.municipality_id == ctx.municipality_id,
            PublicDatasetVersion.made_from.is_not(None),
        )
    )
    identifier = db.get(Municipality, ctx.municipality_id).slug
    work = _Copy(ctx, today, threshold, names_someone, by, identifier, set(existing))
    file = PublicDatasetFile
    mine = file.municipality_id == ctx.municipality_id
    work.stored = {
        tuple(row)
        for row in db.execute(select(file.dataset_key, file.name, file.sha512).where(mine))
    }
    modified = [settings.updated_at]
    for position, offer in enumerate(offered(ctx)):
        changed = work.dataset(offer, position) if offer.visible else None
        if changed is not None:
            modified.append(changed)
    forget_files(ctx, but=work.wanted)
    made_from = PublicDatasetVersion.made_from
    db.execute(
        delete(PublicDatasetVersion).where(
            PublicDatasetVersion.municipality_id == ctx.municipality_id,
            made_from.is_(None) | made_from.not_in(work.reused),
        )
    )
    db.add_all(work.entries)
    db.add(
        PublicCatalog(
            municipality_id=ctx.municipality_id,
            identifier=identifier,
            title=settings.title,
            description=settings.description,
            publisher_name=settings.publisher_name,
            publisher_email=settings.publisher_email,
            license=settings.license,
            issued_at=settings.created_at,
            modified_at=max(modified),
        )
    )
    db.flush()
