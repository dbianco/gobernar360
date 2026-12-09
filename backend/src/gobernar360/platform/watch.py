"""What the platform itself warns about, besides what each dashboard does: an indicator that drifts
away from its target, a light that turns red and commitments that are overdue.

Each is one event, told once: the streak of an indicator, however long it lasts; the month a light
turned red; the date a commitment passed.
"""

from collections import defaultdict
from datetime import date

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from gobernar360.core.config import get_settings
from gobernar360.dashboards import registry
from gobernar360.dashboards.registry import Alert
from gobernar360.platform import indicators
from gobernar360.platform.commitment_models import Commitment
from gobernar360.platform.commitment_rules import OPEN
from gobernar360.platform.formatting import format_indicator, month_and_year
from gobernar360.platform.indicators import Month, Number, month_of, shift
from gobernar360.platform.models import DashboardStatus, Membership, User
from gobernar360.platform.notification_kinds import (
    COMMITMENT_OVERDUE,
    INDICATOR_OFF_TARGET,
    LIGHT_RED,
)
from gobernar360.platform.texts import dashboard_name, format_date

# Closed months looked at. A streak that began before is told from here, which is long ago.
LOOK_BACK = 12
# How many months in a row an indicator has to get worse: one may be chance.
MONTHS_WORSE = 2
RED = "red"


def drifting_since(
    past: dict[Month, Number | None],
    target: Number | None,
    higher_is_better: bool | None,
    last: Month,
) -> Month | None:
    """The month an indicator began to go away from its target, if at the close of `last` it was
    missing it and had got worse at least two months in a row; None otherwise."""
    gaps = [
        indicators.deviation(past.get(shift(last, -ago)), target, higher_is_better)
        for ago in range(LOOK_BACK + 1)
    ]
    if gaps[0] is None or gaps[0] >= 0:
        return None
    worse = 0
    for newer, older in zip(gaps, gaps[1:], strict=False):
        if newer is None or older is None or newer >= older:
            break
        worse += 1
    return shift(last, 1 - worse) if worse >= MONTHS_WORSE else None


def off_target(db: Session, keys: set[str], today: date) -> list[tuple[str, Alert]]:
    """The indicators of the dashboards that drift away from this year's target, by the last
    month that ended."""
    last = shift(month_of(today), -1)
    alerts = []
    for key in sorted(keys):
        module = registry.get_module(key)
        if module is None or not module.indicators:
            continue
        names = [definition.key for definition in module.indicators]
        goals = indicators.targets(db, names, [last[0]])
        past = indicators.history(db, names, shift(last, -LOOK_BACK), last)
        for definition in module.indicators:
            target = goals[definition.key].get(last[0])
            since = drifting_since(past[definition.key], target, definition.higher_is_better, last)
            if since is None:
                continue
            alerts.append(
                (
                    key,
                    Alert(
                        kind=INDICATOR_OFF_TARGET,
                        # The same while the streak lasts.
                        event_key=f"{definition.key}:{since[0]}-{since[1]:02d}",
                        params={
                            "indicator": definition.display_name,
                            "dashboard": dashboard_name(key),
                            "value": format_indicator(past[definition.key][last], definition.unit),
                            "target": format_indicator(target, definition.unit),
                            "since": month_and_year(*since),
                            "link": get_settings().app_link(f"/d/{key}"),
                        },
                    ),
                )
            )
    return alerts


def red_lights(db: Session, keys: set[str], today: date) -> list[tuple[str, Alert]]:
    """The lights of this month and the last that are red when the month before was not. Older
    months filled in late are history, not news."""
    current = month_of(today)
    months = [shift(current, -ago) for ago in range(3)]
    colors: dict[str, dict[Month, str]] = defaultdict(dict)
    for row in db.scalars(
        select(DashboardStatus).where(
            DashboardStatus.dashboard_key.in_(registry.monthly_keys(keys)),
            tuple_(DashboardStatus.year, DashboardStatus.month).in_(months),
        )
    ):
        colors[row.dashboard_key][row.year, row.month] = row.color
    return [
        (
            key,
            Alert(
                kind=LIGHT_RED,
                event_key=f"{key}:{month[0]}-{month[1]:02d}",
                params={
                    "dashboard": dashboard_name(key),
                    "light_month": month_and_year(*month),
                    "link": get_settings().app_link(f"/d/{key}"),
                },
            ),
        )
        for key, lights in sorted(colors.items())
        for month in reversed(months[:2])
        if lights.get(month) == RED and lights.get(shift(month, -1)) != RED
    ]


def overdue_commitments(
    db: Session, municipality_id, keys: set[str], today: date
) -> tuple[list[tuple[str, Alert]], dict[str, list[Alert]]]:
    """Those of a dashboard, for whoever hears about it, and each person's own, by their address.

    An informal one is between those who are in it (`platform.commitments`): only whoever owes it
    is told, never a dashboard's administrators nor the municipality's list.
    """
    members = (
        select(Membership.user_id)
        .join(User, User.id == Membership.user_id)
        .where(Membership.municipality_id == municipality_id, User.is_active)
    )
    of_dashboards: list[tuple[str, Alert]] = []
    own: dict[str, list[Alert]] = defaultdict(list)
    for commitment in db.scalars(
        select(Commitment)
        .where(Commitment.state == OPEN, Commitment.due_date < today)
        .order_by(Commitment.due_date, Commitment.description, Commitment.id)
    ).unique():
        alert = Alert(
            kind=COMMITMENT_OVERDUE,
            # A new date that passes again is a new event.
            event_key=f"{commitment.id}:{commitment.due_date.isoformat()}",
            params={
                "commitment": commitment.description,
                "owner": commitment.owner.full_name,
                "due_date": format_date(commitment.due_date),
                "link": get_settings().app_link(f"/commitments/{commitment.id}"),
            },
        )
        if commitment.source in keys:
            of_dashboards.append((commitment.source, alert))
        own[commitment.owner.email].append(alert)
    still_here = set(db.scalars(select(User.email).where(User.id.in_(members))))
    return of_dashboards, {email: theirs for email, theirs in own.items() if email in still_here}
