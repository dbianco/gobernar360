"""The file of posts: one row per publication, with the figures copied from the network's
statistics.

Accounts are found by name and never created: they are the administrator's to name. A post is
known by its address: a row with one that is already loaded fills what was missing and, for what
differs, follows the decision (the file's option, or each row's). Of two rows with the same
address, the last one counts.
"""

from datetime import date
from typing import Any

from sqlalchemy import select

from gobernar360.dashboards.communication.models import FIGURES, Account, Post
from gobernar360.dashboards.communication.posts_router import check_names_finders
from gobernar360.dashboards.communication.schemas import PostIn
from gobernar360.dashboards.communication.urls import normalise_url
from gobernar360.platform.access import RequestContext
from gobernar360.platform.imports.catalogue import Catalogue
from gobernar360.platform.imports.contract import (
    ASK,
    CREATED,
    KEEP,
    REJECTED,
    REPLACE,
    SKIPPED,
    UPDATED,
    Conflict,
    ImportableEntity,
    ImportField,
    ImportOption,
    ImportPlan,
    Options,
    Problem,
    RowResult,
    SourceRow,
    new_id,
)
from gobernar360.platform.imports.reader import cell_text
from gobernar360.platform.imports.validation import validate
from gobernar360.platform.imports.values import read_cell, read_choice, read_date, read_integer
from gobernar360.platform.imports.writer import Writer
from gobernar360.platform.names import NameFinder
from gobernar360.platform.texts import text


def _label(key: str, **params: object) -> str:
    return text(f"imports.communication.{key}", **params)


FORMAT_WORDS = {
    "text": ("texto", "text"),
    "photo": ("foto", "imagen", "photo"),
    "video": ("video",),
    "reel": ("reel", "reels"),
    "story": ("historia", "story"),
    "other": ("otro", "otra", "other"),
}

FIELDS = (
    ImportField(
        "date",
        _label("fields.date"),
        required=True,
        aliases=("publicado", "dia", "fecha de publicacion"),
    ),
    ImportField("account", _label("fields.account"), required=True, aliases=("perfil", "red")),
    ImportField(
        "url", _label("fields.url"), required=True, aliases=("link", "vinculo", "direccion")
    ),
    ImportField("format", _label("fields.format"), aliases=("tipo",)),
    ImportField("summary", _label("fields.summary"), aliases=("descripcion", "texto", "detalle")),
    ImportField("reach", _label("fields.reach"), aliases=("cuentas alcanzadas",)),
    ImportField("impressions", _label("fields.impressions"), aliases=("visualizaciones",)),
    ImportField("likes", _label("fields.likes"), aliases=("likes", "reacciones")),
    ImportField("comments", _label("fields.comments")),
    ImportField("shares", _label("fields.shares"), aliases=("compartidas", "veces compartido")),
    ImportField("saves", _label("fields.saves"), aliases=("guardadas",)),
    ImportField("link_clicks", _label("fields.link_clicks"), aliases=("clics", "clicks")),
    ImportField("metrics_as_of", _label("fields.metrics_as_of"), aliases=("cifras al",)),
)

# The model's field for each field of the file that is named otherwise.
NAMED = {
    "published_on": "date",
    "account_id": "account",
    "metrics_as_of": "metrics_as_of",
}


def _options(ctx: RequestContext, today: date) -> list[ImportOption]:
    return [
        ImportOption(
            "conflicts",
            _label("options.conflicts"),
            "choice",
            ASK,
            tuple((value, _label(f"options.{value}")) for value in (ASK, KEEP, REPLACE)),
            hint=_label("options.conflicts_hint"),
        )
    ]


class _Read:
    """A row as the file gives it."""

    def __init__(self, source: SourceRow, today: date) -> None:
        self.source = source
        self.problems: list[Problem] = []
        self.label = cell_text(source.cells.get("url")).strip()
        self.account: Account | None = None
        self.url: str | None = None
        self.values: dict[str, Any] = {}
        self.format_given = False
        self.today = today


def _read(
    row: SourceRow,
    accounts: Catalogue[Account],
    today: date,
    finders: tuple[NameFinder, NameFinder],
) -> _Read:
    read = _Read(row, today)
    problems = read.problems
    day = read_cell(row, "date", read_date, problems)
    if day is None and not problems:
        problems.append(Problem("required", "date"))
    elif day is not None and day > today:
        problems.append(Problem("future_day", "date", value=day.strftime("%d/%m/%Y")))
    try:
        read.account = accounts.find(row.cells.get("account"), "account")
        if read.account is None:
            problems.append(Problem("required", "account"))
    except Problem as problem:
        problems.append(problem)
    written = cell_text(row.cells.get("url")).strip()
    if not written:
        problems.append(Problem("required", "url"))
    else:
        try:
            read.url = normalise_url(written)
        except ValueError:
            problems.append(Problem("not_an_address", "url", value=written))
    chosen = read_cell(row, "format", lambda cell: read_choice(cell, FORMAT_WORDS), problems)
    read.format_given = chosen is not None
    summary = cell_text(row.cells.get("summary")).strip()
    if summary and any(finder(summary) for finder in finders):
        problems.append(Problem("names_someone", "summary"))
    figures = {name: read_cell(row, name, read_integer, problems) for name in FIGURES}
    as_of = read_cell(row, "metrics_as_of", read_date, problems)
    if as_of is None and any(value is not None for value in figures.values()):
        # They were copied the day of the file, when nobody says otherwise.
        as_of = today
    read.values = {
        "published_on": day,
        "format": chosen or "other",
        "summary": summary,
        "url": read.url or written,
        "account_id": None if read.account is None else read.account.id,
        "metrics_as_of": as_of,
        **figures,
    }
    if not problems:
        _, found = validate(PostIn, read.values, NAMED)
        problems += found
    return read


def _compare(given: _Read, current: Post, replace: bool) -> tuple[dict[str, Any], list[Conflict]]:
    """What the file adds to a loaded post, and what it says otherwise."""
    wanted = {
        key: value
        for key, value in given.values.items()
        if key not in ("url", "metrics_as_of")
        and value not in (None, "")
        and (key != "format" or given.format_given)
    }
    changes: dict[str, Any] = {}
    conflicts: list[Conflict] = []
    for key, value in wanted.items():
        held = getattr(current, key)
        if held == value:
            continue
        if held in (None, ""):
            changes[key] = value
            continue
        conflicts.append(Conflict(NAMED.get(key, key), str(held), str(value)))
        if replace:
            changes[key] = value
    if any(key in changes for key in FIGURES):
        changes["metrics_as_of"] = given.values["metrics_as_of"]
    return changes, conflicts


def _check(ctx: RequestContext, rows: list[SourceRow], options: Options, today: date) -> ImportPlan:
    accounts = Catalogue(
        _label("accounts"),
        ctx.db.scalars(select(Account)),
        None,
        name=lambda account: account.label,
    )
    stored = {post.url: post for post in ctx.db.scalars(select(Post))}
    finders = check_names_finders(ctx)
    read = [_read(row, accounts, today, finders) for row in rows]
    last = {item.url: index for index, item in enumerate(read) if item.url and not item.problems}
    created: list[Post] = []
    updated: list[tuple[Post, dict[str, Any]]] = []
    results: list[RowResult] = []
    for index, item in enumerate(read):
        line = item.source.line
        if item.problems:
            results.append(RowResult(line, REJECTED, item.label, item.problems))
        elif last[item.url] != index:
            results.append(RowResult(line, SKIPPED, item.label))
        elif item.url not in stored:
            created.append(Post(id=new_id(), **item.values))
            results.append(RowResult(line, CREATED, item.label))
        else:
            decision = item.source.decision or options["conflicts"]
            changes, conflicts = _compare(item, stored[item.url], decision == REPLACE)
            if conflicts and decision == ASK:
                results.append(
                    RowResult(line, REJECTED, item.label, [Problem("conflict")], conflicts)
                )
                continue
            if changes:
                updated.append((stored[item.url], changes))
            action = UPDATED if changes else SKIPPED
            results.append(RowResult(line, action, item.label, conflicts=conflicts))

    def write(writer: Writer) -> None:
        writer.create(created)
        writer.update(updated)

    return ImportPlan(
        results,
        write,
        notes=[
            *accounts.notes(),
            _label("notes.posts", created=len(created), updated=len(updated)),
        ],
        records=len(created) + len(updated),
    )


def _examples(ctx: RequestContext) -> list[dict[str, Any]]:
    names = ctx.db.scalars(
        select(Account.label).order_by(Account.kind, Account.label).limit(2)
    ).all() or [_label("example.account")]
    return [
        {
            "date": date(2026, 6, 1),
            "account": names[0],
            "url": "https://www.instagram.com/p/ejemplo1",
            "format": _label("example.format"),
            "summary": _label("example.summary"),
            "reach": 1500,
            "likes": 120,
            "comments": 7,
        },
        {
            "date": date(2026, 6, 3),
            "account": names[-1],
            "url": "https://www.instagram.com/p/ejemplo2",
        },
    ]


POSTS = ImportableEntity(
    kind="posts",
    name=_label("name"),
    description=_label("description"),
    options=_options,
    fields=lambda ctx: list(FIELDS),
    check=_check,
    examples=_examples,
)
