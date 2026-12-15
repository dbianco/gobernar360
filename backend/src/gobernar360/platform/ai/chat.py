"""Questions about the day's report, in conversations nobody but their author reads.

An answer is a job like the report's: the request writes the question and a pending answer,
and the job fills it in without holding a connection while the provider answers.
"""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import func, select

from gobernar360.core.db import tenant_session
from gobernar360.core.errors import (
    answer_pending,
    assistant_limit,
    conversation_outdated,
    not_found,
    report_not_ready,
)
from gobernar360.platform.access import RequestContext
from gobernar360.platform.ai import context as context_of
from gobernar360.platform.ai import reports, rules, settings
from gobernar360.platform.ai.models import TITLE_MAX, AiConversation, AiMessage, AiReport
from gobernar360.platform.ai.ports import AiError, AiPort, Turn

logger = logging.getLogger(__name__)

MAX_TOKENS = 1200
# The assistant's message is saved a moment after the question, so they stay in order.
_AFTER = timedelta(microseconds=1)


class MessageOut(BaseModel):
    id: uuid.UUID
    role: str
    text: str
    state: str
    created_at: datetime


class ConversationOut(BaseModel):
    id: uuid.UUID
    title: str
    # The report it is about was replaced or belongs to a past day: it can be read, not written.
    outdated: bool
    messages: list[MessageOut]


class ConversationItem(BaseModel):
    id: uuid.UUID
    title: str
    created_at: datetime
    outdated: bool
    messages: int


class Started(BaseModel):
    id: uuid.UUID


def _now() -> datetime:
    return datetime.now(UTC)


def _lost(message: AiMessage) -> bool:
    return message.state == "pending" and _now() - message.created_at >= reports.GENERATION_TIMEOUT


def _outdated(conversation: AiConversation, report: AiReport, today: date, scope: str) -> bool:
    """Of another day, replaced, or built for dashboards the member no longer has exactly:
    taking a dashboard away must not leave its figures answerable."""
    return (
        report.day != today
        or conversation.generation != report.regenerations
        or report.scope != scope
    )


def _owned(ctx: RequestContext, conversation_id: uuid.UUID) -> AiConversation:
    """Somebody else's conversation, an administrator's included, does not exist."""
    conversation = ctx.db.get(AiConversation, conversation_id)
    if conversation is None or conversation.user_id != ctx.user.id:
        raise not_found()
    return conversation


def _messages(ctx: RequestContext, conversation: AiConversation) -> list[AiMessage]:
    return list(
        ctx.db.scalars(
            select(AiMessage)
            .where(AiMessage.conversation_id == conversation.id)
            .order_by(AiMessage.created_at, AiMessage.id)
        )
    )


def _out(ctx: RequestContext, conversation: AiConversation, today: date) -> ConversationOut:
    report = ctx.db.get(AiReport, conversation.report_id)
    return ConversationOut(
        id=conversation.id,
        title=conversation.title,
        outdated=_outdated(conversation, report, today, context_of.scope_of(ctx)),
        messages=[
            MessageOut(
                id=m.id,
                role=m.role,
                text=m.text,
                state="failed" if _lost(m) else m.state,
                created_at=m.created_at,
            )
            for m in _messages(ctx, conversation)
        ],
    )


def listed(ctx: RequestContext, today: date) -> list[ConversationItem]:
    counts = (
        select(AiMessage.conversation_id, func.count().label("n"))
        .group_by(AiMessage.conversation_id)
        .subquery()
    )
    rows = ctx.db.execute(
        select(AiConversation, AiReport, func.coalesce(counts.c.n, 0))
        .join(AiReport, AiReport.id == AiConversation.report_id)
        .outerjoin(counts, counts.c.conversation_id == AiConversation.id)
        .where(AiConversation.user_id == ctx.user.id)
        .order_by(AiConversation.created_at.desc(), AiConversation.id)
    )
    scope = context_of.scope_of(ctx)
    return [
        ConversationItem(
            id=conversation.id,
            title=conversation.title,
            created_at=conversation.created_at,
            outdated=_outdated(conversation, report, today, scope),
            messages=count,
        )
        for conversation, report, count in rows
    ]


def read(ctx: RequestContext, conversation_id: uuid.UUID, today: date) -> ConversationOut:
    return _out(ctx, _owned(ctx, conversation_id), today)


def start(ctx: RequestContext, today: date) -> Started:
    built = context_of.build(ctx, today)
    report = reports.find(ctx, built.scope, today) if built.scope else None
    if report is None or report.state != "ready":
        raise report_not_ready()
    conversation = AiConversation(
        municipality_id=ctx.municipality_id,
        user_id=ctx.user.id,
        report_id=report.id,
        generation=report.regenerations,
        title="",
    )
    ctx.db.add(conversation)
    ctx.db.flush()
    return Started(id=conversation.id)


def _forget_lost(ctx: RequestContext, conversation: AiConversation) -> None:
    """An answer that never came is a failed one, and its question stops counting."""
    messages = _messages(ctx, conversation)
    for index, message in enumerate(messages):
        if _lost(message):
            message.state = "failed"
            if index and messages[index - 1].role == "user":
                messages[index - 1].state = "failed"
    ctx.db.flush()


def _spent(ctx: RequestContext, today: date, **where) -> int:
    return ctx.db.scalar(
        select(func.count()).where(
            AiMessage.municipality_id == ctx.municipality_id,
            AiMessage.role == "user",
            AiMessage.state == "ready",
            AiMessage.day == today,
            *(getattr(AiMessage, name) == value for name, value in where.items()),
        )
    )


def ask(
    ctx: RequestContext,
    today: date,
    conversation_id: uuid.UUID,
    text: str,
    work: list[Callable[[], None]],
    port: AiPort,
) -> ConversationOut:
    conversation = _owned(ctx, conversation_id)
    report = ctx.db.get(AiReport, conversation.report_id)
    if _outdated(conversation, report, today, context_of.scope_of(ctx)):
        raise conversation_outdated()
    if report.state != "ready":
        raise report_not_ready()
    _forget_lost(ctx, conversation)
    if any(m.state == "pending" for m in _messages(ctx, conversation)):
        raise answer_pending()
    caps = settings.caps(ctx.db, ctx.municipality_id)
    if (
        _spent(ctx, today, user_id=ctx.user.id) >= caps.messages_per_user_day
        or _spent(ctx, today) >= caps.messages_per_municipality_day
    ):
        raise assistant_limit()
    if not conversation.title:
        conversation.title = text[:TITLE_MAX]
    moment = _now()
    common = {
        "municipality_id": ctx.municipality_id,
        "conversation_id": conversation.id,
        "user_id": ctx.user.id,
        "day": today,
    }
    ctx.db.add(AiMessage(**common, role="user", text=text, state="ready", created_at=moment))
    answer_to = AiMessage(
        **common, role="assistant", text="", state="pending", created_at=moment + _AFTER
    )
    ctx.db.add(answer_to)
    ctx.db.flush()
    work.append(lambda: answer(ctx.municipality_id, answer_to.id, port))
    return _out(ctx, conversation, today)


def answer(municipality_id: uuid.UUID, message_id: uuid.UUID, port: AiPort) -> None:
    """The job. The provider is called with no connection open."""
    with tenant_session(municipality_id) as db:
        pending = db.get(AiMessage, message_id)
        if pending is None or pending.state != "pending":
            return
        conversation = db.get(AiConversation, pending.conversation_id)
        report = db.get(AiReport, conversation.report_id)
        turns = [Turn("user", reports.ASK), Turn("assistant", report.diagnosis)]
        turns += [
            Turn(m.role, m.text)  # type: ignore[arg-type]
            for m in db.scalars(
                select(AiMessage)
                .where(AiMessage.conversation_id == conversation.id, AiMessage.state == "ready")
                .order_by(AiMessage.created_at, AiMessage.id)
            )
        ]
        data = rules.data_block(report.context)
        system = rules.system_prompt(settings.municipality(db, municipality_id).prompt)
        model = report.model
    try:
        completion = port.complete(
            system=system, data=data, turns=turns, model=model, max_tokens=MAX_TOKENS
        )
    except AiError as error:
        completion = None
        logger.warning("The AI answer %s failed: %s", message_id, error.reason)
    with tenant_session(municipality_id) as db:
        pending = db.get(AiMessage, message_id)
        if pending is None or pending.state != "pending":
            return
        if completion is None:
            pending.state = "failed"
            # The question that got no answer does not count toward the day's limit.
            asked = db.scalar(
                select(AiMessage)
                .where(
                    AiMessage.conversation_id == pending.conversation_id,
                    AiMessage.role == "user",
                    AiMessage.created_at < pending.created_at,
                )
                .order_by(AiMessage.created_at.desc())
                .limit(1)
            )
            if asked is not None:
                asked.state = "failed"
            return
        pending.state, pending.text = "ready", completion.text
        pending.input_tokens, pending.output_tokens = (
            completion.input_tokens,
            completion.output_tokens,
        )
