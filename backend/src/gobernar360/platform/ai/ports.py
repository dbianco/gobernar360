"""What the assistant needs from a language model, in its own words.

Nothing here knows a provider: an adapter maps it to one, and a fake implements exactly this
for tests and local use.
"""

from dataclasses import dataclass
from typing import Literal, Protocol

Reason = Literal["unavailable", "rejected", "limit", "empty"]


@dataclass(frozen=True)
class Turn:
    role: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True)
class Completion:
    text: str
    input_tokens: int
    output_tokens: int


class AiError(Exception):
    """The provider did not answer. It carries only why, never what the provider said: that
    may quote the key or the data."""

    def __init__(self, reason: Reason) -> None:
        super().__init__(reason)
        self.reason: Reason = reason


class AiPort(Protocol):
    def complete(
        self, *, system: str, data: str, turns: list[Turn], model: str, max_tokens: int
    ) -> Completion:
        """`system` is the fixed rules and the municipality's priorities; `data` is what the
        answer may rest on. Both are the same for every question of a day, so the adapter
        asks the provider to keep them."""
        ...
