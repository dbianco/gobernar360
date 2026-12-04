"""What a municipality publishes, copied to the tables the public page reads.

Publishing is opt-in at three levels: the page itself (`public_settings`), each dashboard
and each indicator or other thing the dashboard offers (`registry.PublicContent`, such as an
area of the budget). The copies (`public_*`) are written here, in the municipality's own
transaction, whenever the selection changes and on every snapshot run; the public routes
read nothing else. Removing the site row removes everything published under it.

The open-data catalogue is copied with the rest (`open_data.catalogue`).
"""

import hashlib
import logging
import re
import unicodedata
from collections.abc import Iterable, Iterator
from datetime import date
from functools import cached_property
from typing import Any

from sqlalchemy import delete, select, update

from gobernar360.core.errors import ApiError, personal_data, published_personal_data
from gobernar360.dashboards import registry
from gobernar360.platform import indicators
from gobernar360.platform.access import RequestContext, enabled_dashboard_keys
from gobernar360.platform.indicators import IndicatorEvolution, month_of, months_between, shift
from gobernar360.platform.masking import masked
from gobernar360.platform.models import (
    DashboardStatus,
    MonthlyReport,
    Municipality,
    Person,
    PublicContentCopy,
    PublicDashboard,
    PublicDatasetCopy,
    PublicIndicator,
    PublicReport,
    PublicSettings,
    PublicSite,
    PublishedDashboard,
    PublishedIndicator,
    PublishedItem,
)
from gobernar360.platform.open_data import catalogue
from gobernar360.platform.open_data.models import OpenDataset
from gobernar360.platform.report_pdf import ReportDocument, render_report

LIGHT_MONTHS = 12

logger = logging.getLogger(__name__)


def settings_of(ctx: RequestContext) -> PublicSettings | None:
    return ctx.db.scalar(select(PublicSettings))


def _locked_settings(ctx: RequestContext) -> PublicSettings | None:
    """The settings, kept from anybody else until this transaction ends. Copies are rewritten by
    deleting and adding them: two at once would add the same ones, or make one version twice."""
    return ctx.db.scalar(
        select(PublicSettings).with_for_update().execution_options(populate_existing=True)
    )


def _site(ctx: RequestContext) -> PublicSite | None:
    return ctx.db.get(PublicSite, ctx.municipality_id)


def public_report(
    document: MonthlyReport, threshold: int, selection: dict[str, frozenset[str]] | None = None
) -> bytes:
    """The rendition of a closed report that can be handed to anyone: with `selection`, only
    the dashboards and indicators the municipality publishes."""
    return render_report(
        ReportDocument(
            content=document.content,
            comments=document.comments,
            version=document.version,
            closed_at=document.closed_at,
            public_threshold=threshold,
            public_selection=selection,
        )
    )


def public_evolution(evolution: IndicatorEvolution, threshold: int) -> dict[str, Any]:
    """An indicator's evolution as the public sees it: small counts hidden, and whatever
    would let them be worked out (changes, deviation, whether the target is met) with them."""
    unit = evolution.unit
    value, value_below = masked(evolution.value, unit, threshold)
    previous, previous_below = masked(evolution.previous_value, unit, threshold)
    last_year, last_year_below = masked(evolution.last_year_value, unit, threshold)
    series = []
    for point in evolution.series:
        shown, below = masked(point.value, unit, threshold)
        series.append(
            {
                "year": point.year,
                "month": point.month,
                "value": shown,
                "below": below,
                "target": point.target,
            }
        )
    return {
        "key": evolution.key,
        "unit": unit,
        "higher_is_better": evolution.higher_is_better,
        "value": value,
        "value_below": value_below,
        "previous_value": previous,
        "previous_below": previous_below,
        "change_previous_month": None
        if value_below or previous_below
        else evolution.change_previous_month,
        "last_year_value": last_year,
        "last_year_below": last_year_below,
        "change_last_year": None if value_below or last_year_below else evolution.change_last_year,
        "target": evolution.target,
        "on_track": None if value_below else evolution.on_track,
        "series": series,
    }


def _published_modules(ctx: RequestContext) -> list[registry.DashboardModule]:
    """Published dashboards that are still enabled and installed, in install order."""
    published = set(ctx.db.scalars(select(PublishedDashboard.dashboard_key)))
    enabled = registry.monthly_keys(enabled_dashboard_keys(ctx.db, ctx.municipality_id))
    return [m for m in registry.all_modules() if m.key in published and m.key in enabled]


def _copy_dashboards(ctx: RequestContext, settings: PublicSettings, today: date) -> None:
    db = ctx.db
    db.execute(
        delete(PublicIndicator).where(PublicIndicator.municipality_id == ctx.municipality_id)
    )
    db.execute(
        delete(PublicDashboard).where(PublicDashboard.municipality_id == ctx.municipality_id)
    )
    chosen = set(db.scalars(select(PublishedIndicator.indicator_key)))
    first = shift(month_of(today), 1 - LIGHT_MONTHS)
    position = 0
    for order, module in enumerate(_published_modules(ctx)):
        lights = {
            (row.year, row.month): row.color
            for row in db.scalars(
                select(DashboardStatus).where(DashboardStatus.dashboard_key == module.key)
            )
        }
        db.add(
            PublicDashboard(
                municipality_id=ctx.municipality_id,
                dashboard_key=module.key,
                name=module.name or module.key,
                position=order,
                lights=[
                    {"year": year, "month": month, "color": lights[(year, month)]}
                    for year, month in months_between(first, month_of(today))
                    if (year, month) in lights
                ],
            )
        )
        keys = [d.key for d in module.indicators if d.aggregate and d.key in chosen]
        if not keys:
            continue
        values = indicators.current_values(ctx, module, today)
        for evolution in indicators.dashboard_evolution(ctx, module, today, values, keys=keys):
            data = public_evolution(evolution, settings.small_count_threshold)
            data |= {"name": module.indicator(evolution.key).display_name}
            data |= {"dashboard_key": module.key}
            db.add(
                PublicIndicator(
                    municipality_id=ctx.municipality_id,
                    dashboard_key=module.key,
                    indicator_key=evolution.key,
                    position=position,
                    data=data,
                )
            )
            position += 1


# Amounts of money travel as text: one can have the digits of a document number.
_AMOUNT = re.compile(r"-?\d+\.\d\d")


def _texts(data: Any) -> Iterator[str]:
    """Every text inside plain JSON, leaving out amounts."""
    if isinstance(data, str):
        if not _AMOUNT.fullmatch(data):
            yield data
    elif isinstance(data, dict):
        for value in data.values():
            yield from _texts(value)
    elif isinstance(data, list):
        for value in data:
            yield from _texts(value)


def _copy_content(ctx: RequestContext, module: registry.DashboardModule) -> None:
    """Write what the dashboard shows of what was chosen. Texts in it are typed by people (the
    name of an area, what it does): one that names somebody of the registry is refused."""
    chosen = frozenset(
        ctx.db.scalars(
            select(PublishedItem.item_key).where(PublishedItem.dashboard_key == module.key)
        )
    )
    if not chosen:
        return
    content = module.public_content
    data = content.build(ctx, chosen)
    datasets = content.datasets(ctx, chosen) if content.datasets else []
    shown = [text for piece in (data, *(each.data for each in datasets)) for text in _texts(piece)]
    public_names = frozenset(content.organisations(ctx, chosen)) if content.organisations else ()
    if names_anybody(ctx, (text for text in shown if text not in public_names)):
        raise published_personal_data()
    if data is not None:
        ctx.db.add(
            PublicContentCopy(
                municipality_id=ctx.municipality_id, dashboard_key=module.key, data=data
            )
        )
    for dataset in datasets:
        ctx.db.add(
            PublicDatasetCopy(
                municipality_id=ctx.municipality_id,
                dashboard_key=module.key,
                key=dataset.key,
                title=dataset.title,
                updated_at=dataset.updated_at,
                data=dataset.data,
            )
        )


def _delete_contents(ctx: RequestContext, dashboard_key: str | None = None) -> None:
    """Remove the copies of one dashboard, or of all."""
    for model in (PublicContentCopy, PublicDatasetCopy):
        copies = delete(model).where(model.municipality_id == ctx.municipality_id)
        if dashboard_key is not None:
            copies = copies.where(model.dashboard_key == dashboard_key)
        ctx.db.execute(copies)


def _copy_contents(ctx: RequestContext) -> None:
    for module in _published_modules(ctx):
        if module.public_content is not None:
            _copy_content(ctx, module)


def refresh_content(ctx: RequestContext, dashboard_key: str) -> None:
    """Write again what a published dashboard shows, after its data changed. A dashboard with
    `public_content` calls it in the transaction of every change to what it can show."""
    if _site(ctx) is None:
        return
    _delete_contents(ctx, dashboard_key)
    for module in _published_modules(ctx):
        if module.key == dashboard_key:
            _copy_content(ctx, module)
    ctx.db.flush()


def _copy_or_withdraw(ctx: RequestContext, module: registry.DashboardModule) -> None:
    """Write what a dashboard shows when nobody who could correct it is waiting for an answer:
    if a text names somebody, nothing is left published."""
    try:
        _copy_content(ctx, module)
    except ApiError:
        logger.warning(
            "What %s publishes in municipality %s was withdrawn: a text names a person.",
            module.key,
            ctx.municipality_id,
        )


def refresh_dependents(ctx: RequestContext) -> None:
    """Write again what is shown by the dashboards that need records of others, after one of
    those changed: a company's name is in what the municipality bought from it."""
    if _site(ctx) is None:
        return
    for module in _published_modules(ctx):
        if module.needs is not None and module.public_content is not None:
            _delete_contents(ctx, module.key)
            _copy_or_withdraw(ctx, module)
    ctx.db.flush()


def _selection(ctx: RequestContext) -> dict[str, frozenset[str]]:
    """The published indicators of each published dashboard."""
    chosen = set(ctx.db.scalars(select(PublishedIndicator.indicator_key)))
    return {
        module.key: frozenset(d.key for d in module.indicators if d.aggregate and d.key in chosen)
        for module in _published_modules(ctx)
    }


def _copy_report(ctx: RequestContext, settings: PublicSettings, report: MonthlyReport) -> None:
    ctx.db.add(
        PublicReport(
            municipality_id=ctx.municipality_id,
            year=report.year,
            month=report.month,
            version=report.version,
            closed_at=report.closed_at,
            pdf=public_report(report, settings.small_count_threshold, _selection(ctx)),
        )
    )


def forget_dashboards(ctx: RequestContext, keep: set[str]) -> None:
    """Drop what was chosen to publish of every dashboard not in `keep`: one the operator
    disables must not come back on the public page by itself when it is enabled again."""
    for model in (PublishedIndicator, PublishedItem, PublishedDashboard):
        ctx.db.execute(delete(model).where(model.dashboard_key.not_in(keep)))
    # A dataset is hidden instead: its versions and what was said of it stay. Those of no
    # dashboard have to be said to stay shown: when `keep` is empty, "not in it" is true of them.
    ctx.db.execute(
        update(OpenDataset)
        .where(OpenDataset.dashboard_key.is_not(None), OpenDataset.dashboard_key.not_in(keep))
        .values(visible=False)
    )
    ctx.db.flush()


def refresh_site(ctx: RequestContext, today: date, by: str | None = None) -> None:
    """Rewrite every copy of the municipality from its current selection. `by` is the name of
    whoever changed it, for the public log of the datasets that change with it."""
    db = ctx.db
    settings = _locked_settings(ctx)
    db.execute(delete(PublicSite).where(PublicSite.municipality_id == ctx.municipality_id))
    db.flush()
    if settings is None or not settings.enabled:
        return
    municipality = db.get(Municipality, ctx.municipality_id)
    db.add(
        PublicSite(
            municipality_id=ctx.municipality_id,
            slug=settings.slug,
            name=municipality.name,
            kind=municipality.kind,
            small_count_threshold=settings.small_count_threshold,
        )
    )
    db.flush()
    _copy_dashboards(ctx, settings, today)
    _copy_contents(ctx)
    for report in db.scalars(
        select(MonthlyReport).where(
            MonthlyReport.published.is_(True), MonthlyReport.status == "closed"
        )
    ):
        _copy_report(ctx, settings, report)
    _copy_datasets(ctx, settings, today, by)


def _copy_datasets(
    ctx: RequestContext, settings: PublicSettings, today: date, by: str | None = None
) -> None:
    catalogue.copy(ctx, settings.small_count_threshold, today, PersonFinder(ctx), by)


def refresh_indicators(ctx: RequestContext, today: date) -> None:
    """Rewrite the published lights, indicators and datasets after new snapshots. A change of
    what is published needs `refresh_site`, which also renders the published reports again."""
    settings = _locked_settings(ctx)
    if settings is None or not settings.enabled or _site(ctx) is None:
        return
    _copy_dashboards(ctx, settings, today)
    _delete_contents(ctx)
    for module in _published_modules(ctx):
        # Somebody may have joined the registry with the name of something already published.
        if module.public_content is not None:
            _copy_or_withdraw(ctx, module)
    _copy_datasets(ctx, settings, today)
    ctx.db.flush()


def refresh_datasets(ctx: RequestContext, today: date) -> None:
    """Rewrite the open-data catalogue, when what it offers or the data behind it changed.

    Done before somebody changes something too, so that what had already changed by itself is
    not told as their doing.
    """
    settings = _locked_settings(ctx)
    if settings is not None and settings.enabled and _site(ctx) is not None:
        _copy_datasets(ctx, settings, today)


def _normalized(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", plain).strip()


# A document number however it is written: 30222111, 30.222.111, 30 222 111, 30-222-111.
_DIGIT_RUNS = re.compile(r"\d+(?:[.\- ]\d+)*")


def _documents_in(text: str, longest: int) -> Iterator[str]:
    """Every number of up to `longest` digits a text has as whole groups of digits, one after
    another."""
    for run in _DIGIT_RUNS.findall(text):
        groups = re.split(r"[.\- ]", run)
        for start in range(len(groups)):
            joined = ""
            for group in groups[start:]:
                joined += group
                if len(joined) > longest:
                    break
                yield joined


def names_anybody(ctx: RequestContext, texts: Iterable[str]) -> bool:
    """Whether any of the texts names somebody of the registry (`PersonFinder`, read once)."""
    names_someone = PersonFinder(ctx)
    return any(names_someone(text) for text in texts if text.strip())


class PersonFinder:
    """Tells whether a text has a document number or the name of someone in the registry:
    their last name next to any of their first names, in either order. The registry is read
    once, here, for however many texts are asked about."""

    def __init__(self, ctx: RequestContext) -> None:
        self._documents: set[str] = set()
        self._names: set[str] = set()
        for first_name, last_name, dni, cuil in ctx.db.execute(
            select(Person.first_name, Person.last_name, Person.dni, Person.cuil)
        ):
            self._documents.update(document for document in (dni, cuil) if document)
            if last := _normalized(last_name):
                for first in _normalized(first_name).split():
                    self._names.update((f"{first} {last}", f"{last} {first}"))
        self._longest_document = max(map(len, self._documents), default=0)
        self._longest_name = max((len(name.split()) for name in self._names), default=0)
        # The same few texts are repeated down a column.
        self._answers: dict[str, bool] = {}

    @cached_property
    def fingerprint(self) -> str:
        """Changes when somebody it would find does."""
        known = "\n".join([*sorted(self._documents), *sorted(self._names)])
        return hashlib.sha256(known.encode()).hexdigest()

    def __call__(self, text: str) -> bool:
        if text not in self._answers:
            self._answers[text] = self._find(text)
        return self._answers[text]

    def _find(self, text: str) -> bool:
        if any(n in self._documents for n in _documents_in(text, self._longest_document)):
            return True
        words = _normalized(text).split()
        return any(
            " ".join(words[start : start + length]) in self._names
            for start in range(len(words))
            for length in range(2, self._longest_name + 1)
        )


def names_a_person(ctx: RequestContext, text: str) -> bool:
    """Whether a text names somebody of the registry. For many texts, use `PersonFinder`."""
    return PersonFinder(ctx)(text)


def publish_report(ctx: RequestContext, report: MonthlyReport) -> None:
    """Mark a closed report published and copy its public rendition, if the page is on."""
    if any(names_a_person(ctx, text) for text in report.comments.values()):
        raise personal_data()
    report.published = True
    ctx.db.flush()
    settings = settings_of(ctx)
    if settings is not None and settings.enabled and _site(ctx) is not None:
        _delete_report_copy(ctx, report)
        _copy_report(ctx, settings, report)
        ctx.db.flush()


def _delete_report_copy(ctx: RequestContext, report: MonthlyReport) -> None:
    ctx.db.execute(
        delete(PublicReport).where(
            PublicReport.municipality_id == ctx.municipality_id,
            PublicReport.year == report.year,
            PublicReport.month == report.month,
        )
    )


def unpublish_report(ctx: RequestContext, report: MonthlyReport) -> None:
    report.published = False
    _delete_report_copy(ctx, report)
    ctx.db.flush()
