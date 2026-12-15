"""Which provider answers: the fake in development, the installation's own in production."""

from typing import Annotated

import httpx2
from fastapi import Depends

from gobernar360.core.config import get_settings
from gobernar360.core.errors import assistant_unavailable
from gobernar360.platform.access import Db
from gobernar360.platform.ai.anthropic_port import AnthropicPort
from gobernar360.platform.ai.fake import FakePort
from gobernar360.platform.ai.ports import AiPort

FAKE = FakePort()


_client: httpx2.Client | None = None


def get_ai_client() -> httpx2.Client:
    """One client for the process. The job that asks the provider runs after the request's
    dependencies are closed, so a client opened per request would be closed by then."""
    global _client
    if _client is None or _client.is_closed:
        _client = httpx2.Client(timeout=90, follow_redirects=False)
    return _client


def get_port(db: Db, client: Annotated[httpx2.Client, Depends(get_ai_client)]) -> AiPort:
    """FastAPI dependency, so tests can put their own port behind it."""
    if get_settings().ai_mode == "fake":
        return FAKE
    from gobernar360.platform.ai import settings

    token = settings.installation_token(db)
    if token is None:
        raise assistant_unavailable()
    return AnthropicPort(client, token)
