"""What the complaints tell the weekly digest: how many, never whose."""

from datetime import date

from gobernar360.dashboards.complaints.clock import OVERDUE
from gobernar360.dashboards.complaints.models import WEB
from gobernar360.dashboards.complaints.summary import Window, load_cases, received_in
from gobernar360.platform.access import RequestContext
from gobernar360.platform.texts import text


def get_digest(ctx: RequestContext, first: date, last: date) -> list[str]:
    cases = load_cases(ctx, last)
    week = Window(first, last)
    received = received_in(cases, week)
    resolved = sum(
        case.reading.resolved_on is not None and case.reading.resolved_on in week for case in cases
    )
    overdue = sum(case.open and case.reading.status == OVERDUE for case in cases)
    lines = []
    if received or resolved:
        web = sum(case.complaint.origin == WEB for case in received)
        lines.append(
            text("digest.complaints.week", received=len(received), web=web, resolved=resolved)
        )
    if overdue:
        lines.append(text("digest.complaints.overdue", count=overdue))
    return lines
