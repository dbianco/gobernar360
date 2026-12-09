"""How the government plan is going, worked out from what it is made of.

Nobody types the progress of an objective: it is the average of its projects' and of its
indicators', each from 0 to 100. An indicator advances from where it started to its target. What
has no figure (an indicator without a target, or without data) does not count, and an objective
with nothing that counts has no progress rather than zero. The plan and each axis are the average
of their objectives that have one. Every figure is rounded before it is averaged, so that whoever
adds up what the screen says gets the same.
"""

import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select

from gobernar360.dashboards import registry
from gobernar360.dashboards.projects.access import KEY
from gobernar360.dashboards.projects.models import (
    Axis,
    Indicator,
    Objective,
    ObjectiveMeasure,
    Project,
    Term,
)
from gobernar360.dashboards.projects.projects_router import (
    project_effective_status,
    project_progress,
)
from gobernar360.dashboards.projects.rules import advance, average, target_progress
from gobernar360.dashboards.projects.summary import PLAN_PROGRESS, of_projects
from gobernar360.dashboards.registry import IndicatorDefinition
from gobernar360.platform.access import RequestContext, enabled_dashboard_keys
from gobernar360.platform.indicators import Number, current_values, plain, targets


@dataclass(frozen=True)
class ProjectPart:
    project: Project
    status: str
    progress: int

    @property
    def by_hand(self) -> bool:
        """Whether its progress is what somebody typed: it has no milestones to count."""
        return self.status != "finished" and not self.project.milestones


@dataclass(frozen=True)
class IndicatorPart:
    """A strategic indicator, which the municipality loads in this dashboard."""

    indicator: Indicator
    progress: int | None


@dataclass(frozen=True)
class MeasurePart:
    """An indicator a dashboard works out, against this year's target."""

    measure: ObjectiveMeasure
    dashboard_key: str
    definition: IndicatorDefinition
    value: Number | None
    target: Number | None
    progress: int | None


@dataclass
class ObjectiveState:
    objective: Objective
    projects: list[ProjectPart] = field(default_factory=list)
    indicators: list[IndicatorPart] = field(default_factory=list)
    measures: list[MeasurePart] = field(default_factory=list)

    @property
    def progress(self) -> int | None:
        parts = (*self.projects, *self.indicators, *self.measures)
        return average(part.progress for part in parts)


@dataclass
class AxisState:
    axis: Axis
    objectives: list[ObjectiveState]

    @property
    def progress(self) -> int | None:
        return average(state.progress for state in self.objectives)


@dataclass
class PlanState:
    term: Term
    axes: list[AxisState]

    @property
    def objectives(self) -> list[ObjectiveState]:
        return [state for axis in self.axes for state in axis.objectives]

    @property
    def progress(self) -> int | None:
        return average(state.progress for state in self.objectives)


def measurable(ctx: RequestContext) -> dict[str, tuple[str, IndicatorDefinition]]:
    """The indicators of the municipality's dashboards that can measure an objective, with the
    dashboard of each: those that summarise many records and have a better direction."""
    enabled = enabled_dashboard_keys(ctx.db, ctx.municipality_id)
    return {
        definition.key: (module.key, definition)
        for module in registry.all_modules()
        if module.key in enabled
        for definition in module.indicators
        if definition.aggregate
        and definition.higher_is_better is not None
        # The plan does not measure itself.
        and definition.key != PLAN_PROGRESS
    }


def _values(ctx: RequestContext, dashboard_key: str, today: date) -> dict[str, Number | None]:
    if dashboard_key == KEY:
        # Without the plan's, which is what is being worked out.
        return {indicator.key: indicator.value for indicator in of_projects(ctx, today)}
    return current_values(ctx, registry.get_module(dashboard_key), today)


def _measures(
    ctx: RequestContext, rows: Collection[ObjectiveMeasure], today: date
) -> dict[uuid.UUID, list[MeasurePart]]:
    """Those of each objective, without the ones of a dashboard that is disabled now."""
    known = measurable(ctx)
    used = [row for row in rows if row.indicator_key in known]
    keys = {row.indicator_key for row in used}
    values: dict[str, Number | None] = {}
    for dashboard_key in {known[key][0] for key in keys}:
        values |= _values(ctx, dashboard_key, today)
    goals = targets(ctx.db, keys, [today.year])
    parts: dict[uuid.UUID, list[MeasurePart]] = defaultdict(list)
    # In the order of the catalogue.
    order = {key: position for position, key in enumerate(known)}
    for row in sorted(used, key=lambda row: order[row.indicator_key]):
        dashboard_key, definition = known[row.indicator_key]
        value = plain(values.get(definition.key))
        target = goals[definition.key].get(today.year)
        parts[row.objective_id].append(
            MeasurePart(
                measure=row,
                dashboard_key=dashboard_key,
                definition=definition,
                value=value,
                target=target,
                progress=target_progress(value, target, definition.higher_is_better),
            )
        )
    return parts


def states_of(
    ctx: RequestContext, objectives: Iterable[Objective], today: date
) -> list[ObjectiveState]:
    """How each objective is, in the order given."""
    states = {objective.id: ObjectiveState(objective) for objective in objectives}
    if not states:
        return []
    for project in ctx.db.scalars(
        select(Project).where(Project.objective_id.in_(states)).order_by(Project.name, Project.id)
    ).unique():
        states[project.objective_id].projects.append(
            ProjectPart(
                project, project_effective_status(project, today), project_progress(project)
            )
        )
    for indicator in ctx.db.scalars(
        select(Indicator)
        .where(Indicator.objective_id.in_(states))
        .order_by(Indicator.name, Indicator.id)
    ).unique():
        states[indicator.objective_id].indicators.append(
            IndicatorPart(
                indicator,
                advance(indicator.baseline, indicator.current_value, indicator.target),
            )
        )
    rows = ctx.db.scalars(
        select(ObjectiveMeasure).where(ObjectiveMeasure.objective_id.in_(states))
    ).all()
    for objective_id, parts in _measures(ctx, rows, today).items():
        states[objective_id].measures = parts
    return list(states.values())


def plan_of(ctx: RequestContext, term: Term, today: date) -> PlanState:
    axes = ctx.db.scalars(
        select(Axis).where(Axis.term_id == term.id).order_by(Axis.name, Axis.id)
    ).all()
    objectives = ctx.db.scalars(
        select(Objective)
        .where(Objective.axis_id.in_([axis.id for axis in axes]))
        .order_by(Objective.name, Objective.id)
    ).all()
    states = states_of(ctx, objectives, today)
    return PlanState(
        term,
        [
            AxisState(axis, [state for state in states if state.objective.axis_id == axis.id])
            for axis in axes
        ],
    )
