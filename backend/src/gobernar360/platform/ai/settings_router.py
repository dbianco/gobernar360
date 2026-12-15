"""Who sets what of the assistant: the operator the provider and what each municipality may do,
the administrators whether they use it and its prompt. The token is write-only."""

import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints

from gobernar360.core import secrets
from gobernar360.platform.access import (
    CurrentUser,
    Db,
    RequestContext,
    require_municipality_admin,
    require_operator,
)
from gobernar360.platform.ai import settings
from gobernar360.platform.ai.models import PROMPT_MAX
from gobernar360.platform.audit import record_change
from gobernar360.platform.clock import Today
from gobernar360.platform.operator_router import get_operator_context

logger = logging.getLogger(__name__)

router = APIRouter(tags=["assistant"])

Cap = Annotated[int, Field(ge=0, le=1000)]
OperatorOf = Annotated[RequestContext, Depends(get_operator_context)]
AdminOf = Annotated[RequestContext, Depends(require_municipality_admin)]


class InstallationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # What is left out stays as it is.
    token: Annotated[SecretStr, Field(min_length=1, max_length=20_000)] | None = None
    model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    regenerations_per_day: Cap
    messages_per_user_day: Cap
    messages_per_municipality_day: Cap


class InstallationOut(BaseModel):
    token_loaded: bool
    model: str
    regenerations_per_day: int
    messages_per_user_day: int
    messages_per_municipality_day: int


def _installation_out(db: Db) -> InstallationOut:
    row = settings.installation(db)
    return InstallationOut(
        token_loaded=row.encrypted_token is not None,
        model=row.model,
        regenerations_per_day=row.regenerations_per_day,
        messages_per_user_day=row.messages_per_user_day,
        messages_per_municipality_day=row.messages_per_municipality_day,
    )


@router.get("/platform/ai", dependencies=[Depends(require_operator)])
def get_installation(db: Db) -> InstallationOut:
    return _installation_out(db)


@router.put("/platform/ai", dependencies=[Depends(require_operator)])
def set_installation(payload: InstallationIn, db: Db, user: CurrentUser) -> InstallationOut:
    row = settings.installation(db)
    if payload.token is not None:
        row.encrypted_token = secrets.encrypt(payload.token.get_secret_value(), settings.OWNER)
    row.model = payload.model
    row.regenerations_per_day = payload.regenerations_per_day
    row.messages_per_user_day = payload.messages_per_user_day
    row.messages_per_municipality_day = payload.messages_per_municipality_day
    db.flush()
    # Not a municipality's change, so not in its audit trail: who did it, and not what.
    logger.info("The AI settings of the installation were saved by %s.", user.id)
    return _installation_out(db)


class MunicipalityOperatorIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed: bool
    regenerations_per_day: Cap | None = None
    messages_per_user_day: Cap | None = None
    messages_per_municipality_day: Cap | None = None


class UsageOut(BaseModel):
    reports: int
    messages: int
    input_tokens: int
    output_tokens: int


class MunicipalityOperatorOut(MunicipalityOperatorIn):
    usage: UsageOut


def _operator_out(ctx: RequestContext, today) -> MunicipalityOperatorOut:
    row = settings.municipality(ctx.db, ctx.municipality_id)
    used = settings.usage(ctx.db, ctx.municipality_id, today.replace(day=1))
    return MunicipalityOperatorOut(
        allowed=row.allowed,
        regenerations_per_day=row.regenerations_per_day,
        messages_per_user_day=row.messages_per_user_day,
        messages_per_municipality_day=row.messages_per_municipality_day,
        usage=UsageOut(**used.__dict__),
    )


@router.get(
    "/platform/municipalities/{municipality_id}/ai", dependencies=[Depends(require_operator)]
)
def get_for_municipality(municipality_id: uuid.UUID, ctx: OperatorOf, today: Today):
    return _operator_out(ctx, today)


@router.put(
    "/platform/municipalities/{municipality_id}/ai", dependencies=[Depends(require_operator)]
)
def set_for_municipality(
    municipality_id: uuid.UUID, payload: MunicipalityOperatorIn, ctx: OperatorOf, today: Today
) -> MunicipalityOperatorOut:
    row = settings.municipality(ctx.db, ctx.municipality_id)
    changes = payload.model_dump()
    for name, value in changes.items():
        setattr(row, name, value)
    row.updated_at, row.updated_by = datetime.now(UTC), ctx.user.id
    ctx.db.flush()
    record_change(ctx, "update", row, changes)
    return _operator_out(ctx, today)


class MunicipalityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, max_length=PROMPT_MAX)]


class MunicipalityOut(BaseModel):
    available: bool
    enabled: bool
    allowed: bool
    token_loaded: bool
    prompt: str
    prompt_version: int


def _out(ctx: RequestContext) -> MunicipalityOut:
    row = settings.municipality(ctx.db, ctx.municipality_id)
    return MunicipalityOut(
        available=settings.is_available(ctx.db, ctx.municipality_id),
        enabled=row.enabled,
        allowed=row.allowed,
        token_loaded=settings.installation(ctx.db).encrypted_token is not None,
        prompt=row.prompt,
        prompt_version=row.prompt_version,
    )


@router.get("/admin/settings/ai")
def get_own(ctx: AdminOf) -> MunicipalityOut:
    return _out(ctx)


@router.put("/admin/settings/ai")
def set_own(payload: MunicipalityIn, ctx: AdminOf) -> MunicipalityOut:
    row = settings.municipality(ctx.db, ctx.municipality_id)
    changes: dict = {"enabled": payload.enabled}
    if payload.prompt != row.prompt:
        row.prompt = payload.prompt
        row.prompt_version += 1
        # The version, never the text: it may name what the municipality is worried about.
        changes["prompt_version"] = row.prompt_version
    row.enabled = payload.enabled
    row.updated_at, row.updated_by = datetime.now(UTC), ctx.user.id
    ctx.db.flush()
    record_change(ctx, "update", row, changes)
    return _out(ctx)
