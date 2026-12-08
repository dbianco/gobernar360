"""What the projects tell the weekly digest."""

from datetime import date, timedelta

from sqlalchemy import select

from gobernar360.dashboards.projects.headline import get_summary
from gobernar360.dashboards.projects.models import Milestone, Project
from gobernar360.dashboards.projects.rules import FINISHED
from gobernar360.dashboards.projects.summary import PLAN_PROGRESS
from gobernar360.platform.access import RequestContext
from gobernar360.platform.texts import text

# Named one by one; the rest are counted.
NAMED = 5


def _milestones(ctx: RequestContext, key: str, *conditions) -> list[str]:
    rows = ctx.db.execute(
        select(Milestone.name, Project.name)
        .join(Project, Milestone.project_id == Project.id)
        .where(*conditions)
        .order_by(Milestone.due_date, Project.name, Milestone.name)
    ).all()
    if not rows:
        return []
    names = "; ".join(f"{project} («{milestone}»)" for milestone, project in rows[:NAMED])
    if len(rows) > NAMED:
        names += text("digest.projects.andMore", count=len(rows) - NAMED)
    return [text(f"digest.projects.{key}", count=len(rows), names=names)]


def get_digest(ctx: RequestContext, first: date, last: date) -> list[str]:
    progress = {one.key: one.value for one in get_summary(ctx, last)}.get(PLAN_PROGRESS)
    return [
        *_milestones(ctx, "completed", Milestone.completed_on.between(first, last)),
        # Those whose date passed in the week: the day after it they are late.
        *_milestones(
            ctx,
            "overdue",
            Milestone.completed_on.is_(None),
            Milestone.due_date.between(first - timedelta(days=1), last - timedelta(days=1)),
            Project.status != FINISHED,
        ),
        *([] if progress is None else [text("digest.projects.plan", progress=progress)]),
    ]
