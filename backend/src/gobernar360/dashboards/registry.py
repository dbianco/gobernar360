"""Contract every dashboard module implements, and the registry of installed modules."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import TYPE_CHECKING, Any, Literal

from fastapi import APIRouter

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from gobernar360.platform.access import RequestContext
    from gobernar360.platform.geo.contract import LocatedRecord
    from gobernar360.platform.imports.contract import ImportableEntity
    from gobernar360.platform.open_data.contract import DatasetDefinition


@dataclass(frozen=True)
class SummaryIndicator:
    """One headline number a dashboard contributes to the general overview."""

    key: str
    value: float | int | None
    unit: str | None = None


# Units an indicator can have; None is a plain count or amount, and "money" is pesos.
UNITS = (None, "percent", "ratio", "money")


@dataclass(frozen=True)
class IndicatorDefinition:
    """An entry of a dashboard's indicator catalogue.

    `reconstructible` says whether `get_summary` gives an honest value for a past date.
    Only indicators computed from records that carry their own date (a delivery, an
    assignment) are; those that depend on how things stand today (a project's status,
    the actors loaded) are not, and their past months are only known from snapshots
    taken at the time.
    """

    key: str
    unit: str | None = None
    # None when neither direction is better in itself: what was awarded, for example.
    higher_is_better: bool | None = True
    reconstructible: bool = False
    # Its name, in Spanish, for documents and pages rendered on the server.
    name: str = ""
    # Whether it summarises many records, so it can be shown outside the municipality.
    # Only aggregate indicators can be published; none is unless the dashboard says so.
    aggregate: bool = False

    @property
    def display_name(self) -> str:
        return self.name or self.key


REPORT_COLUMN_KINDS = ("text", "date", "number", "money", "ratio")


@dataclass(frozen=True)
class ReportColumn:
    title: str
    # How the values are written in the report: dates as ISO strings; amounts of money as
    # decimal strings, which the report keeps whole and rounds only when it is drawn.
    kind: str = "text"


@dataclass(frozen=True)
class ReportTable:
    """A table a dashboard adds to a month's report, e.g. the milestones reached.

    It must hold no personal data: the report can be handed out and published.
    """

    key: str
    title: str
    columns: tuple[ReportColumn, ...]
    rows: list[tuple[str | int | float | None, ...]] = field(default_factory=list)


@dataclass(frozen=True)
class Alert:
    """Something in a dashboard its administrators are told about by email."""

    kind: str
    # Identifies the event. Nobody is emailed twice about the same key.
    event_key: str
    # Placeholders of the kind's `item` text in the backend locale file.
    params: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class AchievementCandidate:
    """Something the administration achieved that Communication may tell.

    Only what anybody could be told: a name and a day, never a record of the dashboard. The
    reader of Communication may not have access to the dashboard it comes from.
    """

    # Which rule found it: `project_finished` or `target_met`; a new one needs a place in the
    # communication table's check.
    source_kind: str
    # Stable, so the same thing is never offered twice: a record's id, `indicator:year`.
    ref: str
    title: str
    occurred_on: date
    dashboard_key: str


# The kind of subject every dashboard has without declaring it: one of its months.
MONTH = "month"


@dataclass(frozen=True)
class SubjectRecord:
    """A record of a dashboard as the others show it: its name and where it opens."""

    id: uuid.UUID
    label: str
    # Path in the web app, for whoever may open it.
    path: str
    # How it is known outside the platform, e.g. a budget line by its year and code. Empty when
    # it has nothing of the sort.
    reference: str = ""


@dataclass(frozen=True)
class PartyRecord(SubjectRecord):
    """Somebody to buy from. Whether it is an organisation or a person is in its tax number."""

    # CUIT, digits only; empty when it is not known.
    tax_id: str = ""


@dataclass(frozen=True)
class PartyRegistry:
    """A kind of record that can be a party to a contract: a supplier, somebody who made an offer.

    It is apart from `LinkableRecord` because who may know a party is decided otherwise, by
    `platform.parties`. The functions only read the session's municipality.
    """

    kind: str
    # Those that match the text typed, at most `limit`, in the order to offer them; organisations
    # alone when the last argument says so.
    search: Callable[[RequestContext, str, int, bool], list[PartyRecord]]
    # Those with these ids; ids that do not exist in the municipality are left out.
    describe: Callable[[RequestContext, Collection[uuid.UUID]], list[PartyRecord]]


@dataclass(frozen=True)
class LinkableRecord:
    """A kind of record that other modules may point at, e.g. the projects of Projects.

    The functions only read the session's municipality; neither checks who is asking:
    `platform.subjects` does, with `min_level`, before calling or showing anything.
    """

    kind: str
    # Records whose name matches the text typed, at most `limit`, in the order to offer them.
    search: Callable[[RequestContext, str, int], list[SubjectRecord]]
    # The records with these ids; ids that do not exist in the municipality are left out.
    describe: Callable[[RequestContext, Collection[uuid.UUID]], list[SubjectRecord]]
    # Level on the declaring dashboard a member needs to know what the record is.
    min_level: Literal["viewer", "editor", "admin"] = "viewer"
    # Whether the record is money that something else (a project's budget) can be charged to.
    funds: bool = False
    # Whether it is a project that something else (a purchase) can be part of.
    project: bool = False
    # Where the records with these ids are, as (latitude, longitude), for those that have a
    # place. Like the others, it does not check who is asking.
    place: (
        Callable[[RequestContext, Collection[uuid.UUID]], dict[uuid.UUID, tuple[float, float]]]
        | None
    ) = None

    def __post_init__(self) -> None:
        if self.kind == MONTH:
            raise ValueError(f"{MONTH!r} is every dashboard's own month, not a kind of record.")


@dataclass(frozen=True)
class CommitmentOrigin:
    """Where a dashboard recorded a commitment, e.g. a meeting."""

    label: str
    # Path in the web app, for whoever may open it.
    path: str
    times_postponed: int = 0


@dataclass(frozen=True)
class PublicChoice:
    """Something of a dashboard an administrator can show on the public page, or not."""

    # Names it for good: it must never come to mean something else, or what was chosen once
    # would publish it.
    key: str
    label: str


@dataclass(frozen=True)
class PublicChoiceGroup:
    title: str
    choices: tuple[PublicChoice, ...]
    hint: str = ""


@dataclass(frozen=True)
class PublicDataset:
    """A file of open data for anyone to download from the public page."""

    # Unique in the whole platform: it is part of its address.
    key: str
    title: str
    # When what it says last changed.
    updated_at: datetime
    # Plain JSON, downloaded as it is.
    data: dict[str, Any]


@dataclass(frozen=True)
class PublicContent:
    """What a dashboard can show on the public page besides its lights and indicators.

    The platform keeps what was chosen, copies what `build` and `datasets` give to the public
    tables and refuses it when any of its texts names somebody of the people registry.
    """

    choices: Callable[[RequestContext], list[PublicChoiceGroup]]
    # Plain JSON holding only what is among the chosen keys; None when they come to nothing.
    # Keys that no longer exist are ignored.
    build: Callable[[RequestContext, frozenset[str]], dict[str, Any] | None]
    # Files of open data, with the same rules.
    datasets: Callable[[RequestContext, frozenset[str]], list[PublicDataset]] | None = None
    # Names of organisations that are shown whole although they carry somebody's: "Juan Pérez
    # S.R.L." is a company. Only texts equal to one of them are let through.
    organisations: Callable[[RequestContext, frozenset[str]], Collection[str]] | None = None


@dataclass(frozen=True)
class DashboardModule:
    key: str
    router: APIRouter
    # Headline indicators as of the end of the given date: today for the general overview,
    # the last day of a past month when monthly snapshots are rebuilt.
    get_summary: Callable[[RequestContext, date], list[SummaryIndicator]]
    # Kinds of email notification the dashboard raises; users may turn each one off.
    alert_kinds: tuple[str, ...] = ()
    # Current alerts, given a session scoped to one municipality and today's date.
    get_alerts: Callable[[Session, date], list[Alert]] | None = None
    # What happened in it between two days, for the weekly digest: short sentences with no data of
    # residents. Empty when there is nothing to tell.
    get_digest: Callable[[RequestContext, date, date], list[str]] | None = None
    # What was achieved between two days (both included) that may be worth telling.
    achievements: Callable[[RequestContext, date, date], list[AchievementCandidate]] | None = None
    # Kinds of notice to residents the dashboard asks for (`platform.resident_notices`). Each
    # needs its text, `email.templates.notice.<kind>`.
    notice_kinds: tuple[str, ...] = ()
    # Every indicator get_summary may return. The platform keeps their monthly history
    # and targets without knowing the dashboard.
    indicators: tuple[IndicatorDefinition, ...] = ()
    # The dashboard's name, in Spanish, for documents and pages rendered on the server.
    name: str = ""
    # Tables for a month's report, given the first and last day of the month.
    report_tables: Callable[[RequestContext, date, date], list[ReportTable]] | None = None

    def indicator(self, key: str) -> IndicatorDefinition | None:
        return next((entry for entry in self.indicators if entry.key == key), None)

    # Records of this dashboard that others may point at.
    linkable: tuple[LinkableRecord, ...] = ()
    # Records of this dashboard that others may buy from.
    parties: tuple[PartyRegistry, ...] = ()
    # Where the commitments it recorded (`Commitment.source`) were taken, by their id.
    # Only members with access to the dashboard are shown the label and the path.
    get_commitment_origins: (
        Callable[[RequestContext, Collection[uuid.UUID]], dict[uuid.UUID, CommitmentOrigin]] | None
    ) = None
    # What it can show on the public page besides its lights and indicators.
    public_content: PublicContent | None = None
    # Whether something of this dashboard needs a record of another one, given its dashboard,
    # its kind and its id. A record that is needed cannot be deleted (`subjects.refuse_if_used`).
    # What it publishes is written again when such a record changes.
    needs: Callable[[RequestContext, str, str, uuid.UUID], bool] | None = None
    # What anyone can do without signing in, at /api/public/<slug>/<key>. Its routes take their
    # context from `platform.public_door` and answer nothing the visitor did not bring.
    public_router: APIRouter | None = None
    # What residents signed in with CiDi can do, at /api/resident/<slug>/<key>. Its routes take a
    # `platform.residents.Resident` or `VerifiedResident`, and look at whether the municipality has
    # the dashboard.
    resident_router: APIRouter | None = None
    # Records that can be loaded from a spreadsheet (`platform.imports`).
    importable: tuple[ImportableEntity, ...] = ()
    # Records with a place: they get maps, zones and breakdowns by zone from the platform.
    located: tuple[LocatedRecord, ...] = ()
    # What the municipality may publish of it in its open-data catalogue.
    datasets: tuple[DatasetDefinition, ...] = ()
    # Whether its administrators set a status light each month. One that does not (maps) has
    # no light, no section in the monthly report and nothing to show on the public page.
    monthly: bool = True


_modules: dict[str, DashboardModule] = {}


def register(module: DashboardModule) -> None:
    _modules[module.key] = module


def unregister(key: str) -> None:
    _modules.pop(key, None)


def clear() -> None:
    _modules.clear()


def all_modules() -> list[DashboardModule]:
    return list(_modules.values())


def monthly_keys(keys: Collection[str]) -> set[str]:
    """Those of the keys whose installed dashboard has a monthly light, report and page."""
    return {key for key in keys if (module := _modules.get(key)) is not None and module.monthly}


def get_module(key: str) -> DashboardModule | None:
    return _modules.get(key)


def find_indicator(key: str) -> tuple[DashboardModule, IndicatorDefinition] | None:
    """The installed module that declares an indicator, with its definition."""
    for module in _modules.values():
        definition = module.indicator(key)
        if definition is not None:
            return module, definition
    return None
