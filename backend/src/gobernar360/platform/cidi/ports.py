"""What the platform needs from CiDi, in its own words.

CiDi's technical interface is not public (docs/cidi/README.md): nothing here is the
Province's. An adapter maps this to whatever its documents say, when they arrive; a fake
implements exactly this for tests and local use.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

# What CiDi knows of whoever has an account: their email, that they are who they say, or that
# they can sign (docs/cidi/reference.md, section 2).
CONFIRMED, VERIFIED, AUTHENTICATED = LEVELS = (1, 2, 3)


@dataclass(frozen=True)
class Communication:
    # 11 digits, no separators: the CiDi user name.
    recipient_cuil: str
    # Short; plain text.
    subject: str
    # Plain text.
    body: str
    # Ours, so that a retry never sends twice.
    reference: str


@dataclass(frozen=True)
class Receipt:
    # Whatever CiDi returns to find the message again.
    external_id: str
    accepted_at: datetime


class CidiError(Exception): ...


class RecipientUnknown(CidiError):
    """There is no CiDi account for that CUIL."""


class Unavailable(CidiError):
    """Try again later."""


@dataclass(frozen=True)
class Identity:
    """Who signed in. CiDi may say more of them: what is not here is not kept."""

    # 11 digits, no separators.
    cuil: str
    level: int
    # As CiDi has it. Empty when it does not say.
    full_name: str = ""


class SignInCancelled(CidiError):
    """The person came back without signing in."""


class SignInRefused(CidiError):
    """What the browser came back with does not say who signed in."""


class IdentityPort(Protocol):
    """Signing in with a CiDi account. All that is assumed is that the browser leaves for an
    address and comes back to ours with something that, once checked, says who it is."""

    def sign_in_url(self, return_to: str, state: str) -> str:
        """Where to send the browser. It must come back to `return_to` with the same `state`."""

    def identity(self, answer: Mapping[str, str]) -> Identity:
        """Who signed in, from the parameters the browser came back with. Works once."""


class CommunicationsPort(Protocol):
    def send(self, communication: Communication) -> Receipt: ...
