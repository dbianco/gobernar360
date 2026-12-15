"""The Anthropic messages API behind the port."""

import httpx2

from gobernar360.platform.ai.ports import AiError, Completion, Reason, Turn

URL = "https://api.anthropic.com/v1/messages"
VERSION = "2023-06-01"
# Rejected: the key is wrong or may not do this. Limit: try again later, it is not ours.
_REASONS: dict[int, Reason] = {401: "rejected", 403: "rejected", 429: "limit", 529: "limit"}


class AnthropicPort:
    def __init__(self, client: httpx2.Client, api_key: str) -> None:
        self._client = client
        self._api_key = api_key

    def complete(
        self, *, system: str, data: str, turns: list[Turn], model: str, max_tokens: int
    ) -> Completion:
        body = {
            "model": model,
            "max_tokens": max_tokens,
            # This model thinks before answering unless told not to, and the thinking spends
            # the budget of a long report before the first word of it.
            "thinking": {"type": "between_tools"},
            "system": [
                {"type": "text", "text": system},
                {"type": "text", "text": data, "cache_control": {"type": "ephemeral"}},
            ],
            "messages": [{"role": turn.role, "content": turn.text} for turn in turns],
        }
        try:
            response = self._client.post(
                URL,
                json=body,
                headers={"x-api-key": self._api_key, "anthropic-version": VERSION},
            )
        except httpx2.HTTPError:
            # Without the cause: it may quote the key.
            raise AiError("unavailable") from None
        if response.status_code != 200:
            raise AiError(_REASONS.get(response.status_code, "unavailable"))
        answer = response.json()
        text = "".join(
            block.get("text", "") for block in answer.get("content", []) if block["type"] == "text"
        ).strip()
        if not text:
            raise AiError("empty")
        usage = answer.get("usage", {})
        return Completion(text, usage.get("input_tokens", 0), usage.get("output_tokens", 0))
