"""What a member does with the assistant: read the day's report and ask for another."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, StringConstraints

from gobernar360.platform.access import Context
from gobernar360.platform.ai import chat, reports, settings
from gobernar360.platform.ai.ports import AiPort
from gobernar360.platform.ai.provider import get_port
from gobernar360.platform.clock import Now, Today
from gobernar360.platform.jobs import AfterCommit

router = APIRouter(prefix="/assistant", tags=["assistant"])

Port = Annotated[AiPort, Depends(get_port)]


class Status(BaseModel):
    available: bool


@router.get("/status")
def status(ctx: Context) -> Status:
    """Whether the menu shows it: never an error, so a screen can ask on every page."""
    return Status(available=settings.is_available(ctx.db, ctx.municipality_id))


@router.get("/report")
def get_report(ctx: Context, today: Today, now: Now) -> reports.ReportView:
    settings.require_available(ctx)
    return reports.current(ctx, today, now)


@router.post("/report")
def start_report(
    work: AfterCommit, ctx: Context, today: Today, now: Now, port: Port
) -> reports.ReportView:
    settings.require_available(ctx)
    return reports.request(ctx, today, now, work, port, regenerate=False)


@router.post("/report/regenerate")
def regenerate_report(
    work: AfterCommit, ctx: Context, today: Today, now: Now, port: Port
) -> reports.ReportView:
    settings.require_available(ctx)
    return reports.request(ctx, today, now, work, port, regenerate=True)


class MessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


@router.get("/conversations")
def list_conversations(ctx: Context, today: Today) -> list[chat.ConversationItem]:
    settings.require_available(ctx)
    return chat.listed(ctx, today)


@router.post("/conversations", status_code=201)
def start_conversation(ctx: Context, today: Today) -> chat.Started:
    settings.require_available(ctx)
    return chat.start(ctx, today)


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: uuid.UUID, ctx: Context, today: Today
) -> chat.ConversationOut:
    settings.require_available(ctx)
    return chat.read(ctx, conversation_id, today)


@router.post("/conversations/{conversation_id}/messages", status_code=202)
def ask(
    conversation_id: uuid.UUID,
    payload: MessageIn,
    work: AfterCommit,
    ctx: Context,
    today: Today,
    port: Port,
) -> chat.ConversationOut:
    settings.require_available(ctx)
    return chat.ask(ctx, today, conversation_id, payload.text, work, port)
