"""Projects, and the objectives of the plan, as something other modules may point at."""

import uuid
from collections.abc import Collection

from sqlalchemy import func, select

from gobernar360.dashboards.projects.models import Axis, Objective, Project, Term
from gobernar360.dashboards.registry import LinkableRecord, SubjectRecord
from gobernar360.platform.access import RequestContext
from gobernar360.platform.geo.geojson import first_place
from gobernar360.platform.listing import every_word

PROJECT, OBJECTIVE = "project", "objective"


def _record(project_id: uuid.UUID, name: str) -> SubjectRecord:
    return SubjectRecord(id=project_id, label=name, path=f"/d/projects/projects/{project_id}")


def _search(ctx: RequestContext, words: str, limit: int) -> list[SubjectRecord]:
    """Projects by name, those of the latest years first."""
    rows = ctx.db.execute(
        select(Project.id, Project.name)
        .where(*every_word(words, Project.name))
        .order_by(Project.year.desc(), func.unaccent(func.lower(Project.name)), Project.id)
        .limit(limit)
    )
    return [_record(*row) for row in rows]


def _describe(ctx: RequestContext, ids: Collection[uuid.UUID]) -> list[SubjectRecord]:
    rows = ctx.db.execute(select(Project.id, Project.name).where(Project.id.in_(ids)))
    return [_record(*row) for row in rows]


def _objective(objective_id: uuid.UUID, name: str) -> SubjectRecord:
    return SubjectRecord(id=objective_id, label=name, path=f"/d/projects/plan/{objective_id}")


def _search_objectives(ctx: RequestContext, words: str, limit: int) -> list[SubjectRecord]:
    """Objectives by name, those of the latest term first."""
    rows = ctx.db.execute(
        select(Objective.id, Objective.name)
        .join(Axis, Objective.axis_id == Axis.id)
        .join(Term, Axis.term_id == Term.id)
        .where(*every_word(words, Objective.name))
        .order_by(Term.start_year.desc(), func.unaccent(func.lower(Objective.name)), Objective.id)
        .limit(limit)
    )
    return [_objective(*row) for row in rows]


def _describe_objectives(ctx: RequestContext, ids: Collection[uuid.UUID]) -> list[SubjectRecord]:
    rows = ctx.db.execute(select(Objective.id, Objective.name).where(Objective.id.in_(ids)))
    return [_objective(*row) for row in rows]


def _places(
    ctx: RequestContext, ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, tuple[float, float]]:
    rows = ctx.db.execute(select(Project.id, Project.location).where(Project.id.in_(ids)))
    return {key: place for key, location in rows if (place := first_place(location)) is not None}


LINKABLE = (
    LinkableRecord(kind=PROJECT, search=_search, describe=_describe, project=True, place=_places),
    LinkableRecord(kind=OBJECTIVE, search=_search_objectives, describe=_describe_objectives),
)
