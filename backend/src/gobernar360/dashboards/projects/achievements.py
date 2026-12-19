"""What Projects offers to be told: the projects that were finished."""

from datetime import date

from sqlalchemy import func, select

from gobernar360.dashboards.projects.models import Milestone, Project
from gobernar360.dashboards.projects.rules import FINISHED
from gobernar360.dashboards.registry import AchievementCandidate
from gobernar360.platform.access import RequestContext
from gobernar360.platform.clock import LOCAL_TIMEZONE


def projects_finished(ctx: RequestContext, first: date, last: date) -> list[AchievementCandidate]:
    """Finished projects, dated by their last completed milestone, else by their planned end,
    else by the day they were last changed: a project does not record when it was finished."""
    last_milestone = dict(
        ctx.db.execute(
            select(Milestone.project_id, func.max(Milestone.completed_on)).group_by(
                Milestone.project_id
            )
        ).all()
    )
    found = []
    for project in ctx.db.scalars(select(Project).where(Project.status == FINISHED)):
        day = (
            last_milestone.get(project.id)
            or project.end_date
            or project.updated_at.astimezone(LOCAL_TIMEZONE).date()
        )
        if first <= day <= last:
            found.append(
                AchievementCandidate(
                    "project_finished", str(project.id), project.name, day, "projects"
                )
            )
    return found
