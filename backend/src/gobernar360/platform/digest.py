"""The weekly digest: one email with what changed in the municipality in the week that ended, for
whoever leads it.

`gobernar360 notify` sends it the first time it runs in a week, to the addresses chosen in
Configuración; without any, nobody receives it. It says figures and names of projects and services,
never of a resident.
"""

import html
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from gobernar360.core.config import get_settings
from gobernar360.dashboards import registry
from gobernar360.platform import indicators
from gobernar360.platform.access import RequestContext, enabled_dashboard_keys
from gobernar360.platform.clock import LOCAL_TIMEZONE
from gobernar360.platform.email_templates import Html
from gobernar360.platform.formatting import format_indicator, month_and_year
from gobernar360.platform.indicators import on_track
from gobernar360.platform.models import DashboardStatus
from gobernar360.platform.texts import dashboard_name, format_date, text

# Indicators named one by one; the rest are counted.
MOST_INDICATORS = 10
type Section = tuple[str, list[str]]


def week_before(today: date) -> tuple[date, date]:
    """Monday and Sunday of the last week that ended."""
    monday = today - timedelta(days=today.weekday() + 7)
    return monday, monday + timedelta(days=6)


def moments(first: date, last: date) -> tuple[datetime, datetime]:
    """From the first instant of a day to the first after another, in Argentina."""
    return (
        datetime.combine(first, time(), LOCAL_TIMEZONE),
        datetime.combine(last + timedelta(days=1), time(), LOCAL_TIMEZONE),
    )


def _lights(db: Session, keys: set[str], first: date, last: date) -> list[str]:
    """The lights somebody set or changed in the week."""
    start, end = moments(first, last)
    rows = db.scalars(
        select(DashboardStatus)
        .where(
            DashboardStatus.dashboard_key.in_(registry.monthly_keys(keys)),
            DashboardStatus.updated_at >= start,
            DashboardStatus.updated_at < end,
        )
        .order_by(DashboardStatus.year, DashboardStatus.month, DashboardStatus.dashboard_key)
    )
    return [
        text(
            "digest.light",
            dashboard=dashboard_name(row.dashboard_key),
            month=month_and_year(row.year, row.month),
            state=text(f"subjects.states.{row.color}"),
        )
        for row in rows
    ]


def _off_target(ctx: RequestContext, keys: set[str], today: date) -> list[str]:
    """The indicators that miss this year's target today."""
    missed = []
    for key in sorted(keys):
        module = registry.get_module(key)
        goals = indicators.targets(ctx.db, [d.key for d in module.indicators], [today.year])
        wanted = {name: years[today.year] for name, years in goals.items() if today.year in years}
        if not wanted:
            continue
        values = indicators.current_values(ctx, module, today)
        for definition in module.indicators:
            value, target = values.get(definition.key), wanted.get(definition.key)
            if on_track(indicators.plain(value), target, definition.higher_is_better) is False:
                missed.append(
                    text(
                        "digest.offTarget",
                        dashboard=dashboard_name(key),
                        indicator=definition.display_name,
                        value=format_indicator(value, definition.unit),
                        target=format_indicator(target, definition.unit),
                    )
                )
    more = len(missed) - MOST_INDICATORS
    return missed if more <= 0 else [*missed[:MOST_INDICATORS], text("digest.more", count=more)]


def sections(ctx: RequestContext, today: date) -> list[Section]:
    """What there is to tell, with its titles; empty when nothing happened."""
    first, last = week_before(today)
    keys = enabled_dashboard_keys(ctx.db, ctx.municipality_id)
    found: list[Section] = [
        (text("digest.lights"), _lights(ctx.db, keys, first, last)),
        (text("digest.targets"), _off_target(ctx, keys, today)),
    ]
    for module in registry.all_modules():
        if module.key in keys and module.get_digest is not None:
            found.append((dashboard_name(module.key), module.get_digest(ctx, first, last)))
    return [(title, lines) for title, lines in found if lines]


def _html(found: Iterable[Section]) -> Html:
    return Html(
        "".join(
            f"<h3>{html.escape(title)}</h3><ul>"
            + "".join(f"<li>{html.escape(line)}</li>" for line in lines)
            + "</ul>"
            for title, lines in found
        )
    )


def params(ctx: RequestContext, today: date) -> dict[str, object] | None:
    """What fills the email's text, besides the municipality; None when there is nothing to tell."""
    found = sections(ctx, today)
    if not found:
        return None
    first, last = week_before(today)
    return {
        "items": _html(found),
        "from": format_date(first),
        "to": format_date(last),
        "link": get_settings().app_link("/"),
        "account_link": get_settings().app_link("/account"),
    }
