"""The diagnosis of the day: one per municipality, set of dashboards and day.

It is made once and read by everyone who sees the same dashboards. Generating takes as long
as the provider takes, so it is a job that runs after the request commits and never holds a
connection while the provider answers: the request only records that one is under way.
"""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select, text

from gobernar360.core.db import tenant_session
from gobernar360.core.errors import assistant_limit
from gobernar360.platform.access import RequestContext
from gobernar360.platform.ai import context as context_of
from gobernar360.platform.ai import rules, settings
from gobernar360.platform.ai.models import AiReport
from gobernar360.platform.ai.ports import AiError, AiPort, Turn
from gobernar360.platform.clock import LOCAL_TIMEZONE

logger = logging.getLogger(__name__)

# A generation that has not finished by then was lost (the process went down): it counts as
# failed and may be asked for again.
GENERATION_TIMEOUT = timedelta(minutes=5)
MAX_TOKENS = 1500
ASK = (
    "Hacé el diagnóstico de la situación actual con los datos que tenés: lo más importante "
    "primero, qué mejoró, qué empeoró y qué conviene mirar. Cerrá con tres puntos a atender."
)

State = Literal["none", "generating", "ready", "failed"]


class ReportView(BaseModel):
    state: State
    day: date
    diagnosis: str
    generated_at: datetime | None
    regenerations_left: int
    # What the report may be regenerated in a day, whoever sets it.
    regenerations_cap: int
    # The municipality changed its prompt after this report was made.
    outdated: bool
    dashboards: list[str]
    error: str


def today_of(moment: datetime) -> date:
    return moment.astimezone(LOCAL_TIMEZONE).date()


def find(ctx: RequestContext, scope: str, day: date) -> AiReport | None:
    return ctx.db.scalar(
        select(AiReport).where(
            AiReport.municipality_id == ctx.municipality_id,
            AiReport.scope == scope,
            AiReport.day == day,
        )
    )


def _lost(row: AiReport, now: datetime) -> bool:
    return row.state == "generating" and now - row.requested_at >= GENERATION_TIMEOUT


def _view(
    ctx: RequestContext,
    row: AiReport | None,
    day: date,
    dashboards: list[str],
    now: datetime,
) -> ReportView:
    cap = settings.caps(ctx.db, ctx.municipality_id).regenerations_per_day
    if row is None:
        return ReportView(
            state="none",
            day=day,
            diagnosis="",
            generated_at=None,
            regenerations_left=cap,
            regenerations_cap=cap,
            outdated=False,
            dashboards=dashboards,
            error="",
        )
    lost = _lost(row, now)
    return ReportView(
        state="failed" if lost else row.state,
        day=row.day,
        diagnosis=row.diagnosis,
        generated_at=row.finished_at,
        regenerations_left=max(0, cap - row.regenerations),
        regenerations_cap=cap,
        outdated=row.prompt_version
        != settings.municipality(ctx.db, ctx.municipality_id).prompt_version,
        dashboards=dashboards,
        error="timeout" if lost else row.error,
    )


def current(ctx: RequestContext, today: date, now: datetime) -> ReportView:
    built = context_of.build(ctx, today)
    row = find(ctx, built.scope, today) if built.scope else None
    return _view(ctx, row, today, built.dashboards, now)


def _lock(ctx: RequestContext, scope: str, day: date) -> None:
    """One request at a time decides what to do with a report: two at once would both spend."""
    ctx.db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"ai-report:{ctx.municipality_id}:{scope}:{day}"},
    )


def request(
    ctx: RequestContext,
    today: date,
    now: datetime,
    work: list[Callable[[], None]],
    port: AiPort,
    *,
    regenerate: bool,
) -> ReportView:
    """Make sure the day's report exists or is on its way, spending a regeneration only when
    somebody asks for a new one of a report that was already made."""
    built = context_of.build(ctx, today)
    if not built.scope:
        return _view(ctx, None, today, [], now)
    _lock(ctx, built.scope, today)
    row = find(ctx, built.scope, today)
    own = settings.municipality(ctx.db, ctx.municipality_id)
    model = settings.installation(ctx.db).model
    spend = False
    if row is None:
        row = AiReport(
            municipality_id=ctx.municipality_id,
            scope=built.scope,
            day=today,
            requested_by=ctx.user.id,
        )
        ctx.db.add(row)
    elif row.state == "ready" and not regenerate:
        return _view(ctx, row, today, built.dashboards, now)
    elif row.state == "generating" and not _lost(row, now):
        return _view(ctx, row, today, built.dashboards, now)
    elif row.state == "ready":
        if row.regenerations >= settings.caps(ctx.db, ctx.municipality_id).regenerations_per_day:
            raise assistant_limit()
        spend = True
    # What is left is a lost or failed attempt: asking again is free, since nothing was made.
    row.state, row.error = "generating", ""
    row.context, row.model, row.prompt_version = built.text, model, own.prompt_version
    row.requested_by, row.requested_at, row.finished_at = ctx.user.id, now, None
    ctx.db.flush()
    work.append(lambda: generate(ctx.municipality_id, row.id, port, spend=spend))
    return _view(ctx, row, today, built.dashboards, now)


def generate(
    municipality_id: uuid.UUID, report_id: uuid.UUID, port: AiPort, *, spend: bool = False
) -> None:
    """The job. The provider is called with no connection open."""
    with tenant_session(municipality_id) as db:
        row = db.get(AiReport, report_id)
        if row is None or row.state != "generating":
            return
        data = rules.data_block(row.context)
        system = rules.system_prompt(settings.municipality(db, municipality_id).prompt)
        model = row.model
    try:
        completion = port.complete(
            system=system,
            data=data,
            turns=[Turn("user", ASK)],
            model=model,
            max_tokens=MAX_TOKENS,
        )
    except AiError as error:
        outcome: dict = {"state": "failed", "error": error.reason}
        logger.warning("The AI report %s failed: %s", report_id, error.reason)
    else:
        outcome = {
            "state": "ready",
            "diagnosis": completion.text,
            "input_tokens": completion.input_tokens,
            "output_tokens": completion.output_tokens,
        }
    with tenant_session(municipality_id) as db:
        row = db.get(AiReport, report_id)
        if row is None or row.state != "generating":
            return
        for name, value in outcome.items():
            setattr(row, name, value)
        if outcome["state"] == "ready" and spend:
            row.regenerations += 1
        row.finished_at = datetime.now(UTC)
