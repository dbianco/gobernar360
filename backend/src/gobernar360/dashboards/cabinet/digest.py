"""What the cabinet tells the weekly digest: how its commitments are going."""

from datetime import date, timedelta

from sqlalchemy import func

from gobernar360.dashboards.cabinet.present import taken
from gobernar360.platform.access import RequestContext
from gobernar360.platform.commitment_models import Commitment
from gobernar360.platform.commitment_rules import OPEN
from gobernar360.platform.texts import text


def get_digest(ctx: RequestContext, first: date, last: date) -> list[str]:
    def count(*conditions) -> int:
        query = taken().where(*conditions).with_only_columns(func.count(Commitment.id))
        return ctx.db.scalar(query)

    pending = Commitment.state == OPEN
    counts = {
        "done": count(Commitment.completed_on.between(first, last)),
        "overdue": count(pending, Commitment.due_date <= last),
        "next": count(
            pending,
            Commitment.due_date.between(last + timedelta(days=1), last + timedelta(days=7)),
        ),
    }
    return [text(f"digest.cabinet.{key}", count=number) for key, number in counts.items() if number]
