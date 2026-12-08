"""The government plan of a term and each of its objectives, with the indicators that measure them.

Everybody with access reads it; only dashboard administrators say what an objective commits to and
which indicators measure it. Projects are linked from each project.
"""

import uuid

from fastapi import APIRouter
from sqlalchemy import select

from gobernar360.core.errors import conflict, invalid_reference
from gobernar360.dashboards.projects import publishing
from gobernar360.dashboards.projects.access import Admin, Viewer
from gobernar360.dashboards.projects.models import Objective, ObjectiveMeasure, Term
from gobernar360.dashboards.projects.plan import (
    MeasurePart,
    ObjectiveState,
    measurable,
    plan_of,
    states_of,
)
from gobernar360.dashboards.projects.schemas import (
    AxisPlanOut,
    MeasurableOut,
    MeasureIn,
    MeasureOut,
    NamedRef,
    ObjectiveDetail,
    ObjectiveRow,
    PlanIndicatorOut,
    PlanOut,
    PlanProjectOut,
    TermOut,
)
from gobernar360.dashboards.projects.summary import latest_term
from gobernar360.platform.access import RequestContext, effective_levels
from gobernar360.platform.clock import Today
from gobernar360.platform.tenant_crud import create_entity, delete_entity, get_or_404

router = APIRouter()


def _row(state: ObjectiveState) -> ObjectiveRow:
    statuses = [part.status for part in state.projects]
    return ObjectiveRow(
        id=state.objective.id,
        name=state.objective.name,
        description=state.objective.description,
        progress=state.progress,
        projects=len(statuses),
        finished=statuses.count("finished"),
        delayed=statuses.count("delayed"),
        indicators=len(state.indicators) + len(state.measures),
    )


@router.get("/plan")
def get_plan(ctx: Viewer, today: Today, term_id: uuid.UUID | None = None) -> PlanOut | None:
    """The plan of a term; of the most recent one if none is said, and null when there is none."""
    term = latest_term(ctx) if term_id is None else get_or_404(ctx, Term, term_id)
    if term is None:
        return None
    plan = plan_of(ctx, term, today)
    return PlanOut(
        term=TermOut.model_validate(plan.term),
        progress=plan.progress,
        unmeasured=sum(state.progress is None for state in plan.objectives),
        axes=[
            AxisPlanOut(
                id=state.axis.id,
                name=state.axis.name,
                progress=state.progress,
                objectives=[_row(objective) for objective in state.objectives],
            )
            for state in plan.axes
        ],
    )


def _measure_out(part: MeasurePart, visible: bool) -> MeasureOut:
    """Whoever has no access to its dashboard learns that there is one, and nothing of it."""
    if not visible:
        return MeasureOut(id=part.measure.id, access="restricted")
    return MeasureOut(
        id=part.measure.id,
        access="visible",
        indicator_key=part.definition.key,
        dashboard_key=part.dashboard_key,
        unit=part.definition.unit,
        higher_is_better=part.definition.higher_is_better,
        value=part.value,
        target=part.target,
        progress=part.progress,
    )


def _detail(ctx: RequestContext, objective: Objective, today) -> ObjectiveDetail:
    [state] = states_of(ctx, [objective], today)
    seen = effective_levels(ctx.db, ctx.membership)
    return ObjectiveDetail(
        id=objective.id,
        name=objective.name,
        description=objective.description,
        axis=NamedRef.model_validate(objective.axis),
        term_id=objective.axis.term_id,
        progress=state.progress,
        projects=[
            PlanProjectOut(
                id=part.project.id,
                name=part.project.name,
                effective_status=part.status,
                progress=part.progress,
                by_hand=part.by_hand,
            )
            for part in state.projects
        ],
        indicators=[
            PlanIndicatorOut(
                id=part.indicator.id,
                name=part.indicator.name,
                unit=part.indicator.unit,
                baseline=part.indicator.baseline,
                current_value=part.indicator.current_value,
                target=part.indicator.target,
                progress=part.progress,
            )
            for part in state.indicators
        ],
        measures=[_measure_out(part, part.dashboard_key in seen) for part in state.measures],
    )


@router.get("/objectives/{objective_id}")
def get_objective(objective_id: uuid.UUID, ctx: Viewer, today: Today) -> ObjectiveDetail:
    return _detail(ctx, get_or_404(ctx, Objective, objective_id), today)


@router.get("/measurable-indicators")
def list_measurable(ctx: Viewer) -> list[MeasurableOut]:
    """The indicators of the dashboards the member sees that can measure an objective."""
    seen = effective_levels(ctx.db, ctx.membership)
    return [
        MeasurableOut(indicator_key=key, dashboard_key=dashboard_key)
        for key, (dashboard_key, _) in measurable(ctx).items()
        if dashboard_key in seen
    ]


@router.post("/objectives/{objective_id}/measures", status_code=201)
def add_measure(
    objective_id: uuid.UUID, payload: MeasureIn, ctx: Admin, today: Today
) -> ObjectiveDetail:
    objective = get_or_404(ctx, Objective, objective_id)
    # Unknown, not measurable and not visible get the same answer.
    if payload.indicator_key not in {option.indicator_key for option in list_measurable(ctx)}:
        raise invalid_reference("indicator_key does not reference an existing record.")
    linked = select(ObjectiveMeasure.id).where(
        ObjectiveMeasure.objective_id == objective_id,
        ObjectiveMeasure.indicator_key == payload.indicator_key,
    )
    if ctx.db.scalar(linked) is not None:
        raise conflict("That indicator already measures the objective.")
    fields = {"objective_id": objective_id, "indicator_key": payload.indicator_key}
    create_entity(ctx, ObjectiveMeasure(**fields), fields)
    publishing.refresh(ctx)
    return _detail(ctx, objective, today)


@router.delete("/measures/{measure_id}", status_code=204)
def remove_measure(measure_id: uuid.UUID, ctx: Admin) -> None:
    delete_entity(ctx, get_or_404(ctx, ObjectiveMeasure, measure_id))
    publishing.refresh(ctx)
