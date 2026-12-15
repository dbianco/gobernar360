"""The AI provider: what the Anthropic adapter sends, and how its failures are told."""

import json

import httpx2
import pytest

from gobernar360.platform.ai.anthropic_port import AnthropicPort
from gobernar360.platform.ai.fake import FakePort
from gobernar360.platform.ai.ports import AiError, Completion, Turn

KEY = "sk-test"


def _port(handler) -> AnthropicPort:
    return AnthropicPort(httpx2.Client(transport=httpx2.MockTransport(handler)), KEY)


def _ask(port: AnthropicPort) -> Completion:
    return port.complete(
        system="S", data="D", turns=[Turn("user", "Q")], model="claude-sonnet-5-5", max_tokens=100
    )


def test_the_adapter_sends_the_system_and_the_data_as_cacheable_blocks():
    seen = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(
            200,
            json={
                "content": [{"type": "text", "text": "A"}],
                "usage": {"input_tokens": 7, "output_tokens": 3},
            },
        )

    result = _ask(_port(handler))

    assert result == Completion("A", 7, 3)
    (request,) = seen
    assert (request.method, str(request.url)) == ("POST", "https://api.anthropic.com/v1/messages")
    assert request.headers["x-api-key"] == KEY
    assert request.headers["anthropic-version"] == "2023-06-01"
    assert json.loads(request.content) == {
        "model": "claude-sonnet-5-5",
        "max_tokens": 100,
        # Thinking would spend the token budget before a single word of the answer.
        "thinking": {"type": "between_tools"},
        "system": [
            {"type": "text", "text": "S"},
            {"type": "text", "text": "D", "cache_control": {"type": "ephemeral"}},
        ],
        "messages": [{"role": "user", "content": "Q"}],
    }


@pytest.mark.parametrize(
    ("status", "reason"),
    [(401, "rejected"), (403, "rejected"), (429, "limit"), (529, "limit"), (500, "unavailable")],
)
def test_provider_errors_become_ai_errors_without_the_key_or_the_body(status, reason):
    port = _port(lambda request: httpx2.Response(status, text=f"secret body {KEY}"))

    with pytest.raises(AiError) as raised:
        _ask(port)

    assert raised.value.reason == reason
    for text in (str(raised.value), repr(raised.value)):
        assert KEY not in text
        assert "secret body" not in text


def test_a_transport_failure_is_unavailable():
    def handler(request):
        raise httpx2.ConnectError(f"cannot reach, key {KEY}")

    with pytest.raises(AiError) as raised:
        _ask(_port(handler))

    assert raised.value.reason == "unavailable"
    assert KEY not in str(raised.value) + repr(raised.value)


def test_an_answer_without_text_is_empty():
    port = _port(lambda request: httpx2.Response(200, json={"content": [], "usage": {}}))

    with pytest.raises(AiError) as raised:
        _ask(port)

    assert raised.value.reason == "empty"


def test_the_fake_records_calls_and_can_fail():
    fake = FakePort()

    first = fake.complete(
        system="S", data="D", turns=[Turn("user", "hola")], model="m", max_tokens=10
    )

    assert first == Completion("Respuesta de prueba.", 10, 5)
    assert fake.calls == [
        {"system": "S", "data": "D", "turns": [Turn("user", "hola")], "model": "m"}
    ]
    with pytest.raises(AiError) as raised:
        fake.complete(system="S", data="D", turns=[Turn("user", "FAIL")], model="m", max_tokens=1)
    assert raised.value.reason == "unavailable"
