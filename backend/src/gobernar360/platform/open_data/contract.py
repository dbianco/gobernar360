"""What a dataset declares to be offered in the open-data catalogue.

A dashboard lists its own in `DashboardModule.datasets`; the platform never imports them.
The contract has no way of declaring a free-text column: a text is one of a closed list, is
copied from an official source that already publishes it, or is kept by the municipality in a
table made to be published. The texts of a file that somebody uploads (`files`) are the
exception, and whoever uploads it answers for them.
Whatever it is, the platform hides small counts and takes out the names of people before
copying a dataset (`catalogue.prepare`).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from gobernar360.platform.open_data.vocabulary import PERIODICITIES, THEMES

if TYPE_CHECKING:
    from gobernar360.platform.access import RequestContext

type Cell = str | int | float | Decimal | date | None

# What the profile calls the types of a column, of those a dataset here may need.
DATE, INTEGER, NUMBER, STRING = "date", "integer", "number", "string"
COLUMN_TYPES = (DATE, INTEGER, NUMBER, STRING)
CSV, XLSX, JSON = "csv", "xlsx", "json"
FORMATS = (CSV, XLSX, JSON)

# The schema takes 60 characters for a column and 100 for a title, and the profile at most
# 1500 for a description.
_COLUMN_NAME = re.compile(r"[a-z0-9_]{1,60}")
_KEY = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
KEYWORD = re.compile(r"[ 0-9a-zá-źÁ-ŹA-ZñÑ._-]+")
MAX_KEY = 100
MAX_TITLE = 100
MAX_DESCRIPTION = 1500


@dataclass(frozen=True)
class DatasetColumn:
    name: str
    type: str
    description: str
    units: str = ""
    # Numbers must say whether they count records (people, deliveries, complaints...): those
    # under the municipality's threshold are left empty.
    count: bool | None = None
    # Texts must say where they come from: either the closed list they belong to (a fixed
    # vocabulary, or names the municipality set up, such as its areas), never what somebody
    # typed in a record...
    values: Callable[[RequestContext], Collection[str]] | None = None
    # ...or the official source named in the dataset, which already publishes them.
    official: bool = False
    # ...or a table the municipality keeps in order to publish it (`platform.transparency`):
    # whoever writes in it knows that anybody will read it.
    kept: bool = False
    # The name of an official, which goes out only because the municipality decided it. The
    # only texts that are not looked at for names.
    official_name: bool = False
    # ...or a file somebody uploaded. Only `files` makes these: none can be declared.
    uploaded: bool = False
    # Names the series in the national time-series API, where it must never change; the
    # municipality is put before it. Default: the column's name.
    series: str = ""

    def __post_init__(self) -> None:
        if not _COLUMN_NAME.fullmatch(self.name):
            raise ValueError(f"{self.name!r}: only a-z, 0-9 and _, up to 60 characters.")
        if self.type not in COLUMN_TYPES:
            raise ValueError(f"{self.name}: {self.type!r} is not one of {COLUMN_TYPES}.")
        if (self.type in (INTEGER, NUMBER)) != (self.count is not None):
            raise ValueError(f"{self.name}: numbers, and only they, say whether they count.")
        sourced = self.official or self.values is not None or self.kept or self.official_name
        if (self.type == STRING) != sourced and not self.uploaded:
            raise ValueError(
                f"{self.name}: texts, and only they, are of a closed list or an official source "
                "or are kept to be published."
            )


@dataclass(frozen=True)
class StoredFile:
    """A file the municipality attached, as it is in the database."""

    # Gives its bytes: a select of one value.
    body: Any
    sha512: str
    bytes: int
    extension: str


@dataclass(frozen=True)
class Resource:
    """A file a dataset has besides its data: the salary scale of another month, the ordinance
    of a year. It is one of three: a table with the same columns, a file or a link."""

    # Names it among those of the dataset, for good: 2026-09, 2025.
    key: str
    # What tells it apart, in few words: sept-26, 2025.
    label: str
    title: str
    content: DatasetContent | None = None
    file: StoredFile | None = None
    link: str = ""


@dataclass(frozen=True)
class DatasetContent:
    """A dataset as it stands today. Its rows follow the order of the columns."""

    rows: Sequence[tuple[Cell, ...]]
    # When the data last changed, as the data itself tells. None when there is no telling.
    modified: datetime | None = None
    # The days the data is about, both included.
    temporal: tuple[date, date] | None = None
    # For the few whose columns depend on the municipality; otherwise the declared ones.
    columns: tuple[DatasetColumn, ...] | None = None
    # When its data is one of several of its kind, which: sept-26.
    label: str = ""
    resources: tuple[Resource, ...] = ()


@dataclass(frozen=True)
class DatasetDefinition:
    """Something a municipality may choose to publish: figures about many records, or what an
    official source publishes. Never a row per person.

    A dataset with a total next to its parts gives away the part that is hidden for being
    small: leave totals out.
    """

    # Its address and identifier for good: portals that harvested it know it by this.
    key: str
    title: str
    description: str
    themes: tuple[str, ...]
    periodicity: str
    # Given today's date. Reads only the session's municipality, in a fixed order.
    query: Callable[[RequestContext, date], DatasetContent]
    columns: tuple[DatasetColumn, ...] = ()
    keywords: tuple[str, ...] = field(default=())
    # The official source it was copied from, if any.
    source: str = ""
    # The first column is the first day of each period, one row per period with none missing,
    # and every other is a series: what the national time-series API reads.
    time_series: bool = False
    # Whether it also offers a description of its addresses for programs (OpenAPI).
    api: bool = False
    # Its data is not the platform's own: people may replace it with a file, say which day it
    # is from, and its previous versions stay available. What the platform works out from its
    # dashboards is corrected there.
    external: bool = False
    # Whether the files of its previous versions stay available without being external. Never
    # when what goes out depends on a decision that can be taken back.
    keeps_versions: bool = False
    # The formats of its files, in the order they are offered. CSV always.
    formats: tuple[str, ...] = (CSV, JSON)
    # The screen of the web app where its data is kept, when it is not a dashboard.
    kept_in: str = ""

    @property
    def keeps_files(self) -> bool:
        return self.external or self.keeps_versions

    def __post_init__(self) -> None:
        if not _KEY.fullmatch(self.key) or len(self.key) > MAX_KEY:
            raise ValueError(f"{self.key!r}: lower-case words joined by hyphens.")
        if not 0 < len(self.title) <= MAX_TITLE:
            raise ValueError(f"{self.key}: the title takes 1 to {MAX_TITLE} characters.")
        if not 0 < len(self.description) <= MAX_DESCRIPTION:
            raise ValueError(
                f"{self.key}: the description takes 1 to {MAX_DESCRIPTION} characters."
            )
        if not self.themes or not set(self.themes) <= THEMES.keys():
            raise ValueError(f"{self.key}: themes are some of {', '.join(THEMES)}.")
        if self.periodicity not in PERIODICITIES:
            raise ValueError(f"{self.key}: {self.periodicity!r} is not in the profile.")
        if not all(KEYWORD.fullmatch(word) for word in self.keywords):
            raise ValueError(f"{self.key}: keywords take letters, numbers, spaces and . _ -")
        if CSV not in self.formats or not set(self.formats) <= set(FORMATS):
            raise ValueError(f"{self.key}: formats are CSV and some of {', '.join(FORMATS)}.")
        if any(column.uploaded for column in self.columns):
            raise ValueError(f"{self.key}: only a file has columns that were uploaded.")
        self.check(self.columns)

    def check(self, columns: tuple[DatasetColumn, ...]) -> None:
        """What the columns must be like, declared or worked out by the query."""
        names = [column.name for column in columns]
        if len(set(names)) != len(names):
            raise ValueError(f"{self.key}: two columns have the same name.")
        if any(column.official for column in columns) and not self.source:
            raise ValueError(f"{self.key}: official texts need the source they come from.")
        if any(column.kept or column.official_name for column in columns) and not self.kept_in:
            raise ValueError(f"{self.key}: texts kept to be published need where they are kept.")
        if self.time_series and columns:
            index, *series = columns
            if index.type != DATE or any(c.type not in (INTEGER, NUMBER) for c in series):
                raise ValueError(f"{self.key}: a date first, and then only numbers.")
