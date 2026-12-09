"""How many wrong passwords can be tried.

Counted in the database, so it holds whatever processes there are, and the same for an email that
has no account. A failure is written in a transaction of its own: the request's is undone when it
is refused.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, or_, select

from gobernar360.core.config import get_settings
from gobernar360.core.db import platform_session
from gobernar360.core.errors import rate_limited
from gobernar360.core.security import hash_token
from gobernar360.platform.models import LoginFailure

KEPT_FOR = timedelta(days=1)


def check(email: str, address: str) -> None:
    """Refuse the sign-in, before looking at the password, when too many failed."""
    settings = get_settings()
    window = timedelta(minutes=settings.login_failures_window_minutes)
    now = datetime.now(UTC)
    same_email = LoginFailure.email_hash == hash_token(email)
    same_address = LoginFailure.address_hash == hash_token(address)
    with platform_session() as db:
        by_email, by_address, by_both, oldest = db.execute(
            select(
                func.count().filter(same_email),
                func.count().filter(same_address),
                func.count().filter(same_email, same_address),
                func.min(LoginFailure.created_at),
            ).where(or_(same_email, same_address), LoginFailure.created_at > now - window)
        ).one()
    # The first limit stops whoever guesses; the other, whoever does from many places or with
    # many emails, and is higher so that nobody is locked out by somebody else's attempts.
    if (
        by_both >= settings.login_failures_limit
        or max(by_email, by_address) >= settings.login_failures_total
    ):
        raise rate_limited(int((oldest + window - now).total_seconds()) + 1)


def record_failure(email: str, address: str) -> None:
    with platform_session() as db:
        db.execute(
            delete(LoginFailure).where(LoginFailure.created_at < datetime.now(UTC) - KEPT_FOR)
        )
        db.add(LoginFailure(email_hash=hash_token(email), address_hash=hash_token(address)))


def forget(email: str, address: str) -> None:
    """Whoever finally remembered their password starts again."""
    with platform_session() as db:
        db.execute(
            delete(LoginFailure).where(
                LoginFailure.email_hash == hash_token(email),
                LoginFailure.address_hash == hash_token(address),
            )
        )
