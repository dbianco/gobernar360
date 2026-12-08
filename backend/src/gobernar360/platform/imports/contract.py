"""What a dashboard declares to let some of its records be loaded from a file."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Literal

from gobernar360.platform.texts import text

if TYPE_CHECKING:
    from gobernar360.platform.access import RequestContext
    from gobernar360.platform.imports.models import DataImportChange
    from gobernar360.platform.imports.reader import Cell
    from gobernar360.platform.imports.writer import Writer

Options = dict[str, Any]
CREATED, UPDATED, SKIPPED, REJECTED = "created", "updated", "skipped", "rejected"
ACTIONS = (CREATED, UPDATED, SKIPPED, REJECTED)
# What to do when the file says something else than what is loaded.
KEEP, REPLACE, ASK = "keep", "replace", "ask"


@dataclass(frozen=True)
class ImportField:
    """Something a row can bring. Which column it comes from is chosen for each file."""

    key: str
    # In Spanish: what people see when they choose the column, and the template's header.
    label: str
    required: bool = False
    # Other headers it is usually under; case, accents and punctuation do not matter.
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class ImportOption:
    """Something said once for the whole file, such as the year it is about."""

    key: str
    label: str
    # A choice has `choices`; an integer and a switch do not.
    kind: Literal["choice", "integer", "switch"]
    default: Any
    choices: tuple[tuple[str, str], ...] = ()
    hint: str = ""


@dataclass(frozen=True)
class SourceRow:
    """A row of the file as it is written there, by field."""

    line: int
    cells: dict[str, Cell]
    # What somebody chose for this row's conflicts: KEEP or REPLACE.
    decision: str | None = None


class Problem(ValueError):
    """Why a row cannot be loaded. The reason is `imports.problems.<code>` of the locale."""

    def __init__(self, code: str, field_key: str | None = None, **params: object) -> None:
        self.code = code
        self.field_key = field_key
        self.message = text(f"imports.problems.{code}", **params)
        super().__init__(self.message)


@dataclass(frozen=True)
class Conflict:
    """Something of a record that the file says otherwise, for somebody to decide."""

    field_key: str
    current: str
    given: str


@dataclass
class RowResult:
    """What applying the file would do with a row."""

    line: int
    action: str
    # What the row is, to recognise it: a code and a name. Data of a person only if the kind
    # of file is `personal`.
    label: str = ""
    problems: list[Problem] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)


@dataclass(frozen=True)
class ControlTotal:
    """A sum to compare with the one in the paper the file came from."""

    label: str
    amount: Decimal
    currency: str


@dataclass
class ImportPlan:
    """A file checked against the data as it is now. Nothing is written until `write` runs."""

    results: list[RowResult]
    write: Callable[[Writer], None]
    totals: list[ControlTotal] = field(default_factory=list)
    # What else will happen, in Spanish: entries that will be created, for example.
    notes: list[str] = field(default_factory=list)
    # How many records `write` writes, to tell how far it got. As many as rows if not said.
    records: int | None = None


@dataclass(frozen=True)
class Loaded:
    """What a file just wrote, or what undoing it just took back."""

    file_name: str
    undone: bool
    # Each record as it was and as the file left it, in the order they were written.
    changes: Sequence[DataImportChange]


@dataclass(frozen=True)
class ImportableEntity:
    """A kind of file a dashboard can load.

    `check` must judge a row by the same rules the API applies to a typed record, and must
    reject a row that cannot be loaded rather than raise: only something wrong with the whole
    file (an option) raises. It is called again, on the data of that moment, when the file is
    applied.
    """

    kind: str
    name: str
    description: str
    options: Callable[[RequestContext, date], list[ImportOption]]
    fields: Callable[[RequestContext], list[ImportField]]
    check: Callable[[RequestContext, list[SourceRow], Options, date], ImportPlan]
    # Rows for the template to download, by field key.
    examples: Callable[[RequestContext], list[dict[str, Any]]]
    min_level: Literal["editor", "admin"] = "editor"
    # Run after a file is applied or undone, in the same transaction.
    changed: Callable[[RequestContext, Loaded], None] | None = None
    # Its rows are about people: once loaded, the import forgets who each one was.
    personal: bool = False


def new_id() -> uuid.UUID:
    """The id of a record about to be created, known before it is written so that others in
    the same file can point at it."""
    return uuid.uuid4()
