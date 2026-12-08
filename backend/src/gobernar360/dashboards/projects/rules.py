"""Rules that derive a project's delay, alerts and progress. Pure functions, no database."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

FINISHED = "finished"
DELAYED = "delayed"
EFFECTIVE_STATUSES = ("not_started", "in_progress", DELAYED, FINISHED)


@dataclass(frozen=True)
class MilestoneState:
    due_date: date
    completed_on: date | None


def milestone_in_alert(milestone: MilestoneState, today: date) -> bool:
    """A milestone is in alert once its due date has passed without being completed."""
    return milestone.completed_on is None and milestone.due_date < today


def effective_status(
    status: str, end_date: date | None, milestones: Sequence[MilestoneState], today: date
) -> str:
    """The stored status, or "delayed" when the project is behind its dates."""
    if status == FINISHED:
        return FINISHED
    past_end_date = end_date is not None and end_date < today
    if past_end_date or any(milestone_in_alert(m, today) for m in milestones):
        return DELAYED
    return status


def progress_percent(
    status: str, milestones: Sequence[MilestoneState], manual_progress: int | None
) -> int:
    """Progress from 0 to 100: completed milestones, or the manual value when there are none."""
    if status == FINISHED:
        return 100
    if milestones:
        completed = sum(1 for m in milestones if m.completed_on is not None)
        return round(100 * completed / len(milestones))
    return manual_progress or 0


def _percent(part: Decimal | float) -> int:
    """From 0 to 100, rounded as people do: a half goes up."""
    return int(min(max(float(part), 0.0), 1.0) * 100 + 0.5)


def average(values: Iterable[int | None]) -> int | None:
    """The average of those that have a value, rounded as people do; None when none has."""
    known = [value for value in values if value is not None]
    return (2 * sum(known) + len(known)) // (2 * len(known)) if known else None


def advance(
    baseline: Decimal | None, current: Decimal | None, target: Decimal | None
) -> int | None:
    """How much of the way from where it started (0 if nobody said) to its target an indicator has
    gone. Whether it has to go up or down follows from which is greater."""
    start = baseline or Decimal(0)
    if current is None or target is None or target == start:
        return None
    return _percent((current - start) / (target - start))


def target_progress(
    value: int | float | None, target: int | float | None, higher_is_better: bool
) -> int | None:
    """How near this year's target an indicator is. It has no starting point: reaching half of a
    target of more is 50, and so is having twice as much as a target of less."""
    if value is None or target is None:
        return None
    if value >= target if higher_is_better else value <= target:
        return 100
    part, whole = (value, target) if higher_is_better else (target, value)
    return _percent(part / whole) if whole > 0 else 0
