"""What residents can be shown of the projects: the government plan and how it is going.

An administrator chooses each term's plan, and whether the page names the projects of each
objective. Of the indicators other dashboards work out it says the name and how near the target
they are, never the figure: publishing those is another choice.
"""

from typing import Any

from sqlalchemy import select

from gobernar360.dashboards.projects.models import Term
from gobernar360.dashboards.projects.plan import ObjectiveState, plan_of
from gobernar360.dashboards.registry import PublicChoice, PublicChoiceGroup, PublicContent
from gobernar360.platform import clock
from gobernar360.platform.access import RequestContext
from gobernar360.platform.texts import text

WITH_PROJECTS = "plan:projects"


def _key(term: Term) -> str:
    return f"plan:{term.id}"


def _terms(ctx: RequestContext) -> list[Term]:
    return list(ctx.db.scalars(select(Term).order_by(Term.start_year.desc(), Term.name, Term.id)))


def choices(ctx: RequestContext) -> list[PublicChoiceGroup]:
    terms = _terms(ctx)
    if not terms:
        return []
    return [
        PublicChoiceGroup(
            title=text("projects.public.title"),
            hint=text("projects.public.hint"),
            choices=(
                *(
                    PublicChoice(_key(term), text("projects.public.plan", term=term.name))
                    for term in terms
                ),
                PublicChoice(WITH_PROJECTS, text("projects.public.projects")),
            ),
        )
    ]


def _number(value) -> float | int | None:
    return None if value is None else int(value) if value == int(value) else float(value)


def _objective(state: ObjectiveState, with_projects: bool) -> dict[str, Any]:
    return {
        "name": state.objective.name,
        "description": state.objective.description,
        "progress": state.progress,
        "projects_total": len(state.projects),
        "projects_finished": sum(part.status == "finished" for part in state.projects),
        "projects": [
            {"name": part.project.name, "status": part.status, "progress": part.progress}
            for part in state.projects
        ]
        if with_projects
        else [],
        "indicators": [
            {
                "name": part.indicator.name,
                "unit": part.indicator.unit,
                "baseline": _number(part.indicator.baseline),
                "current": _number(part.indicator.current_value),
                "target": _number(part.indicator.target),
                "progress": part.progress,
            }
            for part in state.indicators
        ],
        "measures": [
            {"name": part.definition.display_name, "progress": part.progress}
            for part in state.measures
        ],
    }


def build(ctx: RequestContext, chosen: frozenset[str]) -> dict[str, Any] | None:
    terms = [term for term in _terms(ctx) if _key(term) in chosen]
    if not terms:
        return None
    today = clock.get_today()
    plans = [plan_of(ctx, term, today) for term in terms]
    return {
        "plans": [
            {
                "name": plan.term.name,
                "start_year": plan.term.start_year,
                "end_year": plan.term.end_year,
                "progress": plan.progress,
                "axes": [
                    {
                        "name": state.axis.name,
                        "progress": state.progress,
                        "objectives": [
                            _objective(objective, WITH_PROJECTS in chosen)
                            for objective in state.objectives
                        ],
                    }
                    for state in plan.axes
                ],
            }
            for plan in plans
        ]
    }


CONTENT = PublicContent(choices=choices, build=build)
