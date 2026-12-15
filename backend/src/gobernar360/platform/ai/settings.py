"""What the operator and the municipalities set of the assistant, and when it is available."""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from gobernar360.core import secrets
from gobernar360.core.errors import assistant_unavailable
from gobernar360.platform.access import RequestContext
from gobernar360.platform.ai.models import (
    AiInstallationSettings,
    AiMessage,
    AiMunicipalitySettings,
    AiReport,
)

# Who a secret belongs to: what is stored with another owner cannot be read as ours.
OWNER = "ai"


@dataclass(frozen=True)
class Caps:
    regenerations_per_day: int
    messages_per_user_day: int
    messages_per_municipality_day: int


@dataclass(frozen=True)
class Usage:
    reports: int
    messages: int
    input_tokens: int
    output_tokens: int


def installation(db: Session) -> AiInstallationSettings:
    """The installation's row, made the first time anybody asks for it."""
    row = db.get(AiInstallationSettings, 1)
    if row is None:
        row = AiInstallationSettings(id=1)
        db.add(row)
        db.flush()
        # The defaults of the columns are the database's until it is read again.
        db.refresh(row)
    return row


def installation_token(db: Session) -> str | None:
    row = db.get(AiInstallationSettings, 1)
    if row is None or row.encrypted_token is None:
        return None
    return secrets.decrypt(row.encrypted_token, OWNER)


def municipality(db: Session, municipality_id: uuid.UUID) -> AiMunicipalitySettings:
    """What the municipality chose, made with the defaults the first time it is read."""
    row = db.scalar(
        select(AiMunicipalitySettings).where(
            AiMunicipalitySettings.municipality_id == municipality_id
        )
    )
    if row is None:
        row = AiMunicipalitySettings(municipality_id=municipality_id)
        db.add(row)
        db.flush()
        db.refresh(row)
    return row


def caps(db: Session, municipality_id: uuid.UUID) -> Caps:
    base, own = installation(db), municipality(db, municipality_id)

    def pick(name: str) -> int:
        override = getattr(own, name)
        return getattr(base, name) if override is None else override

    return Caps(
        pick("regenerations_per_day"),
        pick("messages_per_user_day"),
        pick("messages_per_municipality_day"),
    )


def is_available(db: Session, municipality_id: uuid.UUID) -> bool:
    """A token is loaded, the operator allows it and the administrators turned it on."""
    base = db.get(AiInstallationSettings, 1)
    if base is None or base.encrypted_token is None:
        return False
    own = db.scalar(
        select(AiMunicipalitySettings).where(
            AiMunicipalitySettings.municipality_id == municipality_id
        )
    )
    return own is not None and own.allowed and own.enabled


def require_available(ctx: RequestContext) -> None:
    if not is_available(ctx.db, ctx.municipality_id):
        raise assistant_unavailable()


def usage(db: Session, municipality_id: uuid.UUID, month_start: date) -> Usage:
    """What the municipality used from `month_start` on, from the rows the db shows: the
    session must be scoped to it."""
    reports = db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(AiReport.input_tokens), 0),
            func.coalesce(func.sum(AiReport.output_tokens), 0),
        ).where(AiReport.municipality_id == municipality_id, AiReport.day >= month_start)
    ).one()
    messages = db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(AiMessage.input_tokens), 0),
            func.coalesce(func.sum(AiMessage.output_tokens), 0),
        ).where(
            AiMessage.municipality_id == municipality_id,
            AiMessage.role == "assistant",
            AiMessage.day >= month_start,
        )
    ).one()
    return Usage(
        reports=reports[0],
        messages=messages[0],
        input_tokens=int(reports[1] + messages[1]),
        output_tokens=int(reports[2] + messages[2]),
    )
