"""The record of what was done with whole municipalities."""

from typing import Any

from sqlalchemy.orm import Session

from gobernar360.platform.lifecycle.models import PlatformEvent
from gobernar360.platform.models import Municipality, User


def record(
    db: Session,
    action: str,
    municipality: Municipality,
    user: User | None,
    details: dict[str, Any],
) -> None:
    db.add(
        PlatformEvent(
            action=action,
            municipality=municipality.id,
            slug=municipality.slug,
            name=municipality.name,
            user_id=user.id if user else None,
            user_name=user.full_name if user else "",
            details=details,
        )
    )
    db.flush()
