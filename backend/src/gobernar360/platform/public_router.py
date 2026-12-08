"""The public transparency page: what a municipality published, for anyone, without a session.

These routes connect as the public database role, which can read the published copies
(`public_*`) and nothing else: no tenant table, no account, no session. They never set a
municipality. An address that does not exist, a page that is off and anything not
published all answer the same 404. What a visitor can do besides reading is not here: see
`public_door`.
"""

import hashlib
import json
import time
from collections import defaultdict, deque
from collections.abc import Callable
from datetime import date, datetime
from threading import Lock
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Request, Response
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from gobernar360.core.config import get_settings
from gobernar360.core.db import get_public_db
from gobernar360.core.errors import not_found, rate_limited
from gobernar360.platform.api_types import Year
from gobernar360.platform.models import (
    PublicContentCopy,
    PublicDashboard,
    PublicDatasetCopy,
    PublicIndicator,
    PublicReport,
    PublicSite,
)
from gobernar360.platform.open_data import profile
from gobernar360.platform.open_data.contract import FORMATS
from gobernar360.platform.open_data.models import (
    PublicCatalog,
    PublicDataset,
    PublicDatasetFile,
    PublicDatasetVersion,
)
from gobernar360.platform.open_data.vocabulary import LICENSES, PERIODICITIES, THEMES

WINDOW_SECONDS = 60


class RateLimiter:
    """At most N requests per client address in any minute, kept in memory per process."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._seen: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()
        self._swept = 0.0

    def check(self, client: str, limit: int) -> None:
        now = self._clock()
        with self._lock:
            if now - self._swept >= WINDOW_SECONDS:
                self._sweep(now)
            seen = self._seen[client]
            while seen and seen[0] <= now - WINDOW_SECONDS:
                seen.popleft()
            if len(seen) >= limit:
                raise rate_limited(int(seen[0] + WINDOW_SECONDS - now) + 1)
            seen.append(now)

    def _sweep(self, now: float) -> None:
        """Forget the addresses that asked nothing in the last window, so the table does not
        grow with every address ever seen."""
        for client in [c for c, seen in self._seen.items() if seen[-1] <= now - WINDOW_SECONDS]:
            del self._seen[client]
        self._swept = now

    def tracked(self) -> int:
        """How many addresses are being counted."""
        with self._lock:
            return len(self._seen)

    def reset(self) -> None:
        with self._lock:
            self._seen.clear()


limiter = RateLimiter()


def limit_rate(request: Request) -> None:
    client = request.client.host if request.client else "unknown"
    limiter.check(client, get_settings().public_rate_limit_per_minute)


router = APIRouter(prefix="/public", tags=["public"], dependencies=[Depends(limit_rate)])

PublicDb = Annotated[Session, Depends(get_public_db)]
Month = Annotated[int, Path(ge=1, le=12)]


class LightOut(BaseModel):
    year: int
    month: int
    color: str


class PublicDashboardOut(BaseModel):
    key: str
    name: str
    lights: list[LightOut]


class PublicReportOut(BaseModel):
    year: int
    month: int
    version: int
    closed_at: datetime


class PublicDatasetOut(BaseModel):
    key: str
    dashboard_key: str
    title: str
    updated_at: datetime


class PublicSiteOut(BaseModel):
    slug: str
    name: str
    kind: str
    # Counts below it are shown as "fewer than" it.
    small_count_threshold: int
    dashboards: list[PublicDashboardOut]
    indicators: list[dict[str, Any]]
    # What each dashboard shows besides those, by its key: the budget, for example.
    contents: dict[str, dict[str, Any]]
    # Files of open data: each is at /datasets/{key}.
    datasets: list[PublicDatasetOut]
    reports: list[PublicReportOut]
    # How many datasets its open-data catalogue has.
    catalog_datasets: int


class ColumnOut(BaseModel):
    name: str
    type: str
    description: str
    units: str = ""


class DownloadOut(BaseModel):
    format: Literal["csv", "xlsx", "json", "api"]
    # Under the address of the public routes.
    path: str
    # None for the description of the API, which is written when it is asked for.
    bytes: int | None


class VersionRefOut(BaseModel):
    number: int
    published_at: datetime
    # Who changed it; None when the platform brought new data by itself.
    author: str | None


class ChangesOut(BaseModel):
    # Whether the data is not what it was, and what else is not.
    data: bool
    fields: list[str]
    # None in the first version.
    rows_before: int | None
    columns_added: list[str]
    columns_removed: list[str]
    # Of the parts it is made of, if it is: the scale of each month, the ordinance of each year.
    parts_added: list[str] = []
    parts_changed: list[str] = []
    parts_removed: list[str] = []


class PublicVersionOut(VersionRefOut):
    note: str
    # What its data was of, when it is one of several: sept-26.
    label: str
    changes: ChangesOut
    data_modified_at: datetime
    rows: int
    # Its files were taken out after it was published.
    withdrawn: bool
    # Empty when its files are not kept.
    downloads: list[DownloadOut]


class ResourceOut(BaseModel):
    """A file of a dataset besides its data, or a link to one."""

    label: str
    title: str
    # None for a link, which leads to another site.
    format: Literal["csv", "xlsx", "json", "pdf"] | None
    path: str | None
    link: str | None
    bytes: int | None


class PublicCatalogDatasetOut(BaseModel):
    key: str
    title: str
    description: str
    themes: list[str]
    periodicity: str
    source: str
    # First and last day the data is about, when it is about a period.
    temporal: tuple[date, date] | None
    # When its data last changed.
    modified_at: datetime
    version: VersionRefOut
    rows: int
    columns: list[ColumnOut]
    # What its data is of, when it is one of several, and the others.
    label: str
    downloads: list[DownloadOut]
    resources: list[ResourceOut]


class LicenseOut(BaseModel):
    name: str
    url: str


class PublicCatalogOut(BaseModel):
    slug: str
    name: str
    kind: str
    title: str
    description: str
    publisher_name: str
    publisher_email: str
    license: LicenseOut
    datasets: list[PublicCatalogDatasetOut]


def _cached(request: Request, body: bytes, media_type: str, **headers: str) -> Response:
    """A response shared caches may keep, but must check again before every use: what is
    unpublished disappears on the next request."""
    tag = f'"{hashlib.sha256(body).hexdigest()[:32]}"'
    cache = {"ETag": tag, "Cache-Control": "public, no-cache", **headers}
    if request.headers.get("if-none-match") == tag:
        return Response(status_code=304, headers=cache)
    return Response(body, media_type=media_type, headers=cache)


def _json(
    request: Request, payload: BaseModel | dict[str, Any] | list[Any], **headers: str
) -> Response:
    data = payload.model_dump(mode="json") if isinstance(payload, BaseModel) else payload
    body = json.dumps(jsonable_encoder(data), ensure_ascii=False, sort_keys=True).encode()
    return _cached(request, body, "application/json", **headers)


def _site(db: Session, slug: str) -> PublicSite:
    site = db.scalar(select(PublicSite).where(PublicSite.slug == slug))
    if site is None:
        raise not_found()
    return site


@router.get("/{slug}", response_model=PublicSiteOut)
def get_site(request: Request, db: PublicDb, slug: str) -> Response:
    site = _site(db, slug)
    dashboards = db.scalars(
        select(PublicDashboard)
        .where(PublicDashboard.municipality_id == site.municipality_id)
        .order_by(PublicDashboard.position)
    )
    indicators = db.scalars(
        select(PublicIndicator)
        .where(PublicIndicator.municipality_id == site.municipality_id)
        .order_by(PublicIndicator.position)
    )
    contents = db.execute(
        select(PublicContentCopy.dashboard_key, PublicContentCopy.data).where(
            PublicContentCopy.municipality_id == site.municipality_id
        )
    )
    datasets = db.scalars(
        select(PublicDatasetCopy)
        .where(PublicDatasetCopy.municipality_id == site.municipality_id)
        .order_by(PublicDatasetCopy.title, PublicDatasetCopy.key)
    )
    reports = db.scalars(
        select(PublicReport)
        .where(PublicReport.municipality_id == site.municipality_id)
        .order_by(PublicReport.year.desc(), PublicReport.month.desc())
    )
    return _json(
        request,
        PublicSiteOut(
            slug=site.slug,
            name=site.name,
            kind=site.kind,
            small_count_threshold=site.small_count_threshold,
            dashboards=[
                PublicDashboardOut(key=row.dashboard_key, name=row.name, lights=row.lights)
                for row in dashboards
            ],
            indicators=[row.data for row in indicators],
            contents={row.dashboard_key: row.data for row in contents},
            datasets=[
                PublicDatasetOut(
                    key=row.key,
                    dashboard_key=row.dashboard_key,
                    title=row.title,
                    updated_at=row.updated_at,
                )
                for row in datasets
            ],
            reports=[
                PublicReportOut(
                    year=row.year, month=row.month, version=row.version, closed_at=row.closed_at
                )
                for row in reports
            ],
            catalog_datasets=db.scalar(
                select(func.count()).where(PublicDataset.municipality_id == site.municipality_id)
            ),
        ),
    )


@router.get("/{slug}/indicators/{indicator_key}")
def get_indicator(request: Request, db: PublicDb, slug: str, indicator_key: str) -> Response:
    site = _site(db, slug)
    row = db.scalar(
        select(PublicIndicator).where(
            PublicIndicator.municipality_id == site.municipality_id,
            PublicIndicator.indicator_key == indicator_key,
        )
    )
    if row is None:
        raise not_found()
    return _json(request, row.data)


@router.get("/{slug}/reports/{year}/{month}")
def get_report(
    request: Request, db: PublicDb, slug: str, year: Annotated[Year, Path()], month: Month
) -> Response:
    """The published rendition of the month's report, small counts masked."""
    site = _site(db, slug)
    row = db.scalar(
        select(PublicReport).where(
            PublicReport.municipality_id == site.municipality_id,
            PublicReport.year == year,
            PublicReport.month == month,
        )
    )
    if row is None:
        raise not_found()
    filename = f"informe-{site.slug}-{year}-{month:02d}.pdf"
    return _cached(
        request,
        row.pdf,
        "application/pdf",
        **{"Content-Disposition": f'inline; filename="{filename}"'},
    )


# The open-data catalogue


def _catalog(db: Session, slug: str) -> tuple[PublicSite, PublicCatalog, list[PublicDataset]]:
    """A municipality's catalogue; one without datasets is an empty one, so that a portal that
    had harvested them learns they are gone."""
    site = _site(db, slug)
    catalog = db.scalar(
        select(PublicCatalog).where(PublicCatalog.municipality_id == site.municipality_id)
    )
    if catalog is None:
        raise not_found()
    datasets = db.scalars(
        select(PublicDataset)
        .where(PublicDataset.municipality_id == site.municipality_id)
        .order_by(PublicDataset.position)
    )
    return site, catalog, list(datasets)


def _one(db: Session, slug: str, key: str) -> tuple[PublicSite, PublicCatalog, PublicDataset]:
    site, catalog, datasets = _catalog(db, slug)
    dataset = next((row for row in datasets if row.dataset_key == key), None)
    if dataset is None:
        raise not_found()
    return site, catalog, dataset


def _file(name: str) -> dict[str, str]:
    return {"Content-Disposition": f'attachment; filename="{name}"'}


def _downloads(dataset: PublicDataset) -> list[DownloadOut]:
    path = f"/datasets/{dataset.dataset_key}"
    files = dataset.data["files"]
    found = [
        DownloadOut(format=name, path=f"{path}.{name}", bytes=files[name]["bytes"])
        for name in FORMATS
        if name in files
    ]
    if dataset.data["api"]:
        found.append(DownloadOut(format="api", path=f"{path}/openapi.json", bytes=None))
    return found


def _resources(dataset: PublicDataset) -> list[ResourceOut]:
    path = f"/datasets/{dataset.dataset_key}/files"
    return [
        ResourceOut(
            label=resource["label"],
            title=resource["title"],
            format=resource.get("format"),
            path=f"{path}/{resource['identifier']}" if "format" in resource else None,
            link=resource.get("link"),
            bytes=resource.get("bytes"),
        )
        for resource in dataset.data.get("resources", [])
    ]


# HEAD too: the national portal's tools ask for each address that way to see that it works.


@router.head("/{slug}/data.json", include_in_schema=False)
@router.get("/{slug}/data.json")
def get_data_json(request: Request, db: PublicDb, slug: str) -> Response:
    """The catalogue in the national metadata profile, for portals to harvest."""
    site, catalog, datasets = _catalog(db, slug)
    return _json(request, profile.catalog_file(site.slug, catalog, datasets))


@router.get("/{slug}/datasets", response_model=PublicCatalogOut)
def get_catalog(request: Request, db: PublicDb, slug: str) -> Response:
    """The catalogue as the public page shows it."""
    site, catalog, datasets = _catalog(db, slug)
    license_ = LICENSES[catalog.license]
    return _json(
        request,
        PublicCatalogOut(
            slug=site.slug,
            name=site.name,
            kind=site.kind,
            title=catalog.title,
            description=catalog.description,
            publisher_name=catalog.publisher_name,
            publisher_email=catalog.publisher_email,
            license=LicenseOut(name=license_.name, url=license_.url),
            datasets=[
                PublicCatalogDatasetOut(
                    key=row.dataset_key,
                    title=row.data["title"],
                    description=row.data["description"],
                    themes=[THEMES[code] for code in row.data["themes"]],
                    periodicity=PERIODICITIES[row.data["periodicity"]],
                    source=row.data["source"],
                    temporal=row.data["temporal"],
                    modified_at=row.data_modified_at,
                    version=row.data["version"],
                    rows=row.data["rows"],
                    columns=row.data["columns"],
                    label=row.data.get("label", ""),
                    downloads=_downloads(row),
                    resources=_resources(row),
                )
                for row in datasets
            ],
        ),
    )


def _data(request: Request, dataset: PublicDataset, extension: str) -> Response:
    """The data of a dataset in one of its formats."""
    body = getattr(dataset, extension)
    if body is None:
        raise not_found()
    return _download(request, body, f"{dataset.dataset_key}.{extension}")


def _download(request: Request, body: bytes, name: str) -> Response:
    media_type = profile.MEDIA_TYPES[name.rpartition(".")[2]]
    if media_type == "text/csv":
        media_type += "; charset=utf-8"
    return _cached(request, body, media_type, **_file(name))


@router.head("/{slug}/datasets/{dataset_key}.csv", include_in_schema=False)
@router.get("/{slug}/datasets/{dataset_key}.csv")
def get_dataset_csv(request: Request, db: PublicDb, slug: str, dataset_key: str) -> Response:
    _, _, dataset = _one(db, slug, dataset_key)
    return _data(request, dataset, "csv")


@router.head("/{slug}/datasets/{dataset_key}.xlsx", include_in_schema=False)
@router.get("/{slug}/datasets/{dataset_key}.xlsx")
def get_dataset_xlsx(request: Request, db: PublicDb, slug: str, dataset_key: str) -> Response:
    """As a spreadsheet, for the datasets that offer it."""
    _, _, dataset = _one(db, slug, dataset_key)
    return _data(request, dataset, "xlsx")


@router.head("/{slug}/datasets/{dataset_key}.json", include_in_schema=False)
@router.get("/{slug}/datasets/{dataset_key}.json")
def get_dataset_json(request: Request, db: PublicDb, slug: str, dataset_key: str) -> Response:
    """One object per row, with the names of the columns."""
    _, _, dataset = _one(db, slug, dataset_key)
    return _data(request, dataset, "json")


@router.head("/{slug}/datasets/{dataset_key}/files/{name}", include_in_schema=False)
@router.get("/{slug}/datasets/{dataset_key}/files/{name}")
def get_dataset_file(
    request: Request, db: PublicDb, slug: str, dataset_key: str, name: str
) -> Response:
    """A file of the dataset besides its data: the scale of another month, an ordinance."""
    _, _, dataset = _one(db, slug, dataset_key)
    # It has to be one the catalogue tells of, and not only be there.
    if not any(
        r["identifier"] == name and "format" in r for r in dataset.data.get("resources", [])
    ):
        raise not_found()
    body = db.scalar(
        select(PublicDatasetFile.body).where(
            PublicDatasetFile.municipality_id == dataset.municipality_id,
            PublicDatasetFile.dataset_key == dataset_key,
            PublicDatasetFile.name == name,
        )
    )
    return _download(request, body, name)


@router.head("/{slug}/datasets/{dataset_key}/openapi.json", include_in_schema=False)
@router.get("/{slug}/datasets/{dataset_key}/openapi.json")
def get_dataset_api(request: Request, db: PublicDb, slug: str, dataset_key: str) -> Response:
    """How a program reads a dataset, for those that offer it."""
    site, catalog, dataset = _one(db, slug, dataset_key)
    if not dataset.data["api"]:
        raise not_found()
    return _json(request, profile.api_description(site.slug, catalog, dataset))


def _log(db: Session, dataset: PublicDataset) -> list[PublicDatasetVersion]:
    return list(
        db.scalars(
            select(PublicDatasetVersion)
            .where(
                PublicDatasetVersion.municipality_id == dataset.municipality_id,
                PublicDatasetVersion.dataset_key == dataset.dataset_key,
            )
            .order_by(PublicDatasetVersion.number.desc())
        )
    )


@router.get("/{slug}/datasets/{dataset_key}/versions", response_model=list[PublicVersionOut])
def get_dataset_versions(request: Request, db: PublicDb, slug: str, dataset_key: str) -> Response:
    """The public log of a dataset, the last version first: what changed, when and who did it."""
    _, _, dataset = _one(db, slug, dataset_key)
    # Asked without bringing the files.
    version = PublicDatasetVersion
    lengths = [func.length(getattr(version, name)).label(name) for name in FORMATS]
    sizes = {
        number: {name: size for name, size in zip(FORMATS, found, strict=True) if size}
        for number, *found in db.execute(
            select(version.number, *lengths).where(
                version.municipality_id == dataset.municipality_id,
                version.dataset_key == dataset_key,
            )
        )
    }
    files = dataset.data["files"]
    sizes[dataset.data["version"]["number"]] = {n: f["bytes"] for n, f in files.items()}
    entries = [
        PublicVersionOut(
            number=version.number,
            published_at=version.published_at,
            author=version.author_name,
            note=version.note,
            label=version.label,
            changes=version.changes,
            data_modified_at=version.data_modified_at,
            rows=version.rows,
            withdrawn=version.withdrawn,
            downloads=[
                DownloadOut(
                    format=name,
                    path=f"/datasets/{dataset_key}/versions/{version.number}.{name}",
                    bytes=size,
                )
                for name in FORMATS
                if (size := sizes[version.number].get(name)) is not None
            ],
        )
        for version in _log(db, dataset)
    ]
    return _json(request, [entry.model_dump(mode="json") for entry in entries])


@router.head("/{slug}/datasets/{dataset_key}/versions/{file}", include_in_schema=False)
@router.get("/{slug}/datasets/{dataset_key}/versions/{file}")
def get_dataset_version(
    request: Request,
    db: PublicDb,
    slug: str,
    dataset_key: str,
    file: Annotated[str, Path(pattern=r"^[1-9]\d{0,8}\.(csv|xlsx|json)$")],
) -> Response:
    """The data of one version, for those whose files are kept: 3.csv, 3.json."""
    _, _, dataset = _one(db, slug, dataset_key)
    number, extension = file.split(".")
    kept: PublicDataset | PublicDatasetVersion | None = dataset
    if int(number) != dataset.data["version"]["number"]:
        kept = next((row for row in _log(db, dataset) if row.number == int(number)), None)
    body = getattr(kept, extension) if kept else None
    if body is None:
        raise not_found()
    return _download(request, body, f"{dataset_key}-v{number}.{extension}")


# Registered after the catalogue's `/datasets/{key}.csv` and `.json`: `{key}` would take them too.


@router.get("/{slug}/datasets/{key}")
def get_dataset(request: Request, db: PublicDb, slug: str, key: str) -> Response:
    """A published file of open data, as JSON."""
    site = _site(db, slug)
    row = db.scalar(
        select(PublicDatasetCopy).where(
            PublicDatasetCopy.municipality_id == site.municipality_id,
            PublicDatasetCopy.key == key,
        )
    )
    if row is None:
        raise not_found()
    # Shown by a browser and read by other sites' programs: it is open data.
    return _json(
        request,
        row.data,
        **{
            "Content-Disposition": f'inline; filename="{site.slug}-{row.key}.json"',
            "Access-Control-Allow-Origin": "*",
        },
    )
