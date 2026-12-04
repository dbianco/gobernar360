"""Which datasets a municipality can publish, which it chose, and the copies made of them.

`publication` calls `copy` whenever it refreshes what is published. What is copied is safe to
hand to anyone: small counts are out (`masking`), and so is any text that names somebody of
the people registry or is not what its column declares.
"""

import csv
import hashlib
import io
import json
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select

from gobernar360.dashboards import registry
from gobernar360.dashboards.registry import DashboardModule
from gobernar360.platform import clock
from gobernar360.platform.access import RequestContext, enabled_dashboard_keys
from gobernar360.platform.csv_export import safe_text
from gobernar360.platform.masking import is_masked
from gobernar360.platform.models import Municipality
from gobernar360.platform.open_data import facilities, history
from gobernar360.platform.open_data.contract import (
    DATE,
    INTEGER,
    STRING,
    Cell,
    DatasetColumn,
    DatasetDefinition,
)
from gobernar360.platform.open_data.models import (
    CatalogSettings,
    PublicCatalog,
    PublicDataset,
    PublishedDataset,
)

# Those of no dashboard: every municipality may publish them.
PLATFORM_DATASETS = (history.DATASET, facilities.HEALTH_DATASET, facilities.SCHOOLS_DATASET)

# The national time-series API refuses a file with a series of fewer values.
MIN_SERIES_VALUES = 2

type NamesSomeone = Callable[[str], bool]
type Plain = str | int | float | None


@dataclass(frozen=True)
class Offer:
    definition: DatasetDefinition
    # The dashboard that offers it; None for the platform's own.
    module: DashboardModule | None


def offered(ctx: RequestContext) -> list[Offer]:
    """What the municipality may publish: the platform's datasets and those its dashboards
    declare, in the order they are shown everywhere."""
    enabled = enabled_dashboard_keys(ctx.db, ctx.municipality_id)
    return [Offer(definition, None) for definition in PLATFORM_DATASETS] + [
        Offer(definition, module)
        for module in registry.all_modules()
        if module.key in enabled
        for definition in module.datasets
    ]


def settings_of(ctx: RequestContext) -> CatalogSettings | None:
    return ctx.db.scalar(select(CatalogSettings))


def chosen(ctx: RequestContext) -> dict[str, PublishedDataset]:
    return {row.dataset_key: row for row in ctx.db.scalars(select(PublishedDataset))}


@dataclass(frozen=True)
class Prepared:
    """A dataset ready to hand out. With no rows there is nothing to publish yet."""

    definition: DatasetDefinition
    columns: tuple[DatasetColumn, ...]
    rows: list[tuple[Plain, ...]]
    modified: datetime | None
    temporal: tuple[date, date] | None
    # Cells left empty because they named a person or were not what the column declares.
    withheld: int

    @property
    def content_hash(self) -> str:
        """Changes when what is handed out does, and only then."""
        content = [[(column.name, column.type) for column in self.columns], self.rows]
        return hashlib.sha256(json.dumps(content).encode()).hexdigest()


class _Withheld(Exception):
    """A cell that must not go out."""


def _number(value: Cell) -> int | float:
    if isinstance(value, bool) or not isinstance(value, int | float | Decimal):
        raise _Withheld
    return int(value) if value == int(value) else float(value)


def _plain(
    column: DatasetColumn, value: Cell, allowed: Collection[str], names_someone: NamesSomeone
) -> Plain:
    """A cell as it is written in the files, if it is what its column declares."""
    if value is None:
        return None
    if column.type == DATE:
        if not isinstance(value, date) or isinstance(value, datetime):
            raise _Withheld
        return value.isoformat()
    if column.type == STRING:
        if not isinstance(value, str) or names_someone(value):
            raise _Withheld
        if not column.official and value not in allowed:
            raise _Withheld
        return value
    number = _number(value)
    if column.type == INTEGER and not isinstance(number, int):
        raise _Withheld
    return number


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
    withheld = 0
    rows = []
    for values in content.rows:
        row = []
        for column, value, of_list in zip(columns, values, allowed, strict=True):
            try:
                plain = _plain(column, value, of_list, names_someone)
            except _Withheld:
                withheld += 1
                plain = None
            row.append(None if column.count and is_masked(plain, None, threshold) else plain)
        rows.append(tuple(row))
    if definition.time_series:
        kept = [0, *(i for i in range(1, len(columns)) if _long_enough(i, rows))]
        columns = tuple(columns[i] for i in kept) if len(kept) > 1 else ()
        rows = [tuple(row[i] for i in kept) for row in rows] if columns else []
    return Prepared(definition, columns, rows, content.modified, content.temporal, withheld)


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
    prepared: Prepared, identifier: str, threshold: int, files: dict[str, bytes]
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
        "files": {
            name: {"bytes": len(body), "sha512": hashlib.sha512(body).hexdigest()}
            for name, body in files.items()
        },
    }


def _note_change(row: PublishedDataset, prepared: Prepared) -> datetime:
    """When the dataset last changed: the first time, what its data says; later, the moment a
    different content was copied, so whoever comes looking for changes does not miss one."""
    found = prepared.content_hash
    if row.content_hash != found:
        now = clock.get_now()
        first_time = row.content_hash is None and prepared.modified is not None
        row.data_modified_at = min(prepared.modified, now) if first_time else now
        row.content_hash = found
    return row.data_modified_at


def copy(ctx: RequestContext, threshold: int, today: date, names_someone: NamesSomeone) -> None:
    """Rewrite the public catalogue from what is chosen. The public site must exist."""
    db = ctx.db
    for model in (PublicDataset, PublicCatalog):
        db.execute(delete(model).where(model.municipality_id == ctx.municipality_id))
    settings = settings_of(ctx)
    if settings is None:
        return
    identifier = db.get(Municipality, ctx.municipality_id).slug
    rows = chosen(ctx)
    modified = [settings.updated_at]
    for position, offer in enumerate(offered(ctx)):
        row = rows.get(offer.definition.key)
        if row is None:
            continue
        prepared = prepare(ctx, offer.definition, today, threshold, names_someone)
        if not prepared.rows:
            continue
        files = {"csv": csv_file(prepared), "json": json_file(prepared)}
        changed = _note_change(row, prepared)
        modified.append(changed)
        db.add(
            PublicDataset(
                municipality_id=ctx.municipality_id,
                dataset_key=offer.definition.key,
                position=position,
                data=describe(prepared, identifier, threshold, files),
                issued_at=row.created_at,
                modified_at=changed,
                **files,
            )
        )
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
