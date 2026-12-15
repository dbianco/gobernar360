"""Builders for the assistant's tests."""

from sqlalchemy import select

from gobernar360.core import secrets
from gobernar360.platform.ai import settings
from gobernar360.platform.ai.models import AiInstallationSettings, AiMunicipalitySettings
from tests.factories import admin_session


def load_token(token: str = "sk-test-token") -> None:
    """The operator's token, stored the way the app stores it (the suite's secrets key)."""
    with admin_session() as session, session.begin():
        row = session.get(AiInstallationSettings, 1) or AiInstallationSettings(id=1)
        row.encrypted_token = secrets.encrypt(token, settings.OWNER)
        session.merge(row)


def turn_on(municipality, prompt: str = "", **fields) -> None:
    """What an administrator does in Configuración, plus the operator's token."""
    load_token()
    with admin_session() as session, session.begin():
        row = session.scalar(
            select(AiMunicipalitySettings).where(
                AiMunicipalitySettings.municipality_id == municipality.id
            )
        )
        if row is None:
            row = AiMunicipalitySettings(municipality_id=municipality.id)
            session.add(row)
        row.enabled, row.prompt = fields.pop("enabled", True), prompt
        for name, value in fields.items():
            setattr(row, name, value)
