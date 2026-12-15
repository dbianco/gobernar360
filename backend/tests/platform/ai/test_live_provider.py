"""Which provider answers: the installation's own, with the token the operator loaded."""

import pytest

from gobernar360.core.config import get_settings
from gobernar360.core.errors import ApiError
from gobernar360.platform.ai import provider
from gobernar360.platform.ai.anthropic_port import AnthropicPort
from tests.factories import admin_session
from tests.platform.ai.factories import load_token


def test_live_mode_asks_the_provider_with_the_loaded_token(monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_mode", "live")
    load_token("sk-live")

    with admin_session() as db:
        port = provider.get_port(db, client=object())

    assert isinstance(port, AnthropicPort)


def test_live_mode_without_a_token_is_unavailable(monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_mode", "live")

    with admin_session() as db, pytest.raises(ApiError) as caught:
        provider.get_port(db, client=object())

    assert caught.value.code == "assistant_unavailable"


def test_fake_mode_answers_with_the_fake(monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_mode", "fake")

    with admin_session() as db:
        assert provider.get_port(db, client=object()) is provider.FAKE


def test_the_client_has_a_long_timeout_and_follows_no_redirects():
    client = provider.get_ai_client()

    assert client.timeout.read == 90
    assert client.follow_redirects is False


def test_the_client_is_still_open_for_the_job_that_runs_after_the_request():
    assert provider.get_ai_client() is provider.get_ai_client()
    assert not provider.get_ai_client().is_closed
