"""Residents who signed in with CiDi at a municipality's public page (task 22).

A resident is not a member: they have no account, no membership and no grant, and their session is
another table and another cookie, so that a staff route does not even know them. They reach only
what is under `/api/resident/{slug}/`, whose routes all ask for a `Resident`.

A person is a fingerprint of their CUIL, different in each municipality (`cidi.sign_in`), and the
CUIL is not kept. It is what a feature stores to have one answer for each person, with a unique
index on it. The name CiDi gives of somebody whose identity it verified is in the session, and goes
with it: a feature that puts it somewhere else says so to the person (their complaints do).
"""

import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Cookie, Depends, Response
from sqlalchemy import DateTime, SmallInteger, String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from gobernar360.core.config import get_settings
from gobernar360.core.db import (
    Base,
    TenantMixin,
    created_at_column,
    not_exported,
    platform_session,
    public_session,
    tenant_session,
    uuid_pk,
)
from gobernar360.core.errors import not_authenticated, not_found, resident_level_needed
from gobernar360.core.security import hash_token, new_token
from gobernar360.platform import municipality_settings
from gobernar360.platform.access import RequestContext, system_context
from gobernar360.platform.cidi import sign_in
from gobernar360.platform.cidi.ports import CONFIRMED, VERIFIED, Identity
from gobernar360.platform.models import PublicSite

COOKIE = "g360_resident"
# They may be at somebody else's computer, and signing in again is one button.
SESSION_LIFETIME = timedelta(hours=2)


class ResidentSession(TenantMixin, Base):
    __tablename__ = "resident_sessions"
    __table_args__ = (not_exported("it lets somebody in for two hours, and nothing else"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    # Only the SHA-256 of the cookie token is stored.
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    # Who they are in this municipality, and only in it.
    person: Mapped[str] = mapped_column(String(64), nullable=False)
    level: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    # Empty unless CiDi verified who they are.
    full_name: Mapped[str] = mapped_column(
        String(200), nullable=False, default="", server_default=""
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = created_at_column()


@dataclass(frozen=True)
class Door:
    """A public page where residents can sign in."""

    municipality_id: uuid.UUID
    slug: str
    name: str


def _open(db: Session, condition) -> Door | None:
    """The municipality must have a public page and let residents in, and this is asked every time:
    turning either off, or suspending it, shuts out who was already in."""
    if not sign_in.is_available():
        return None
    with public_session() as public:
        site = public.scalar(select(PublicSite).where(condition))
        door = None if site is None else Door(site.municipality_id, site.slug, site.name)
    if door is None:
        return None
    settings = municipality_settings.find(db, door.municipality_id)
    lets_in = settings is not None and settings.cidi_enabled and settings.cidi_residents_enabled
    return door if lets_in else None


def door_of(db: Session, municipality_id: uuid.UUID) -> Door | None:
    return _open(db, PublicSite.municipality_id == municipality_id)


def find_door(db: Session, slug: str) -> Door:
    door = _open(db, PublicSite.slug == slug)
    if door is None:
        raise not_found()
    return door


def _cookie_path(slug: str) -> str:
    """Each municipality has its own, and no other part of the platform receives it."""
    return f"/api/resident/{slug}"


def start_session(door: Door, who: Identity, response: Response) -> None:
    token, token_hash = new_token()
    now = datetime.now(UTC)
    with tenant_session(door.municipality_id) as db:
        purge_sessions(db, now)
        db.add(
            ResidentSession(
                municipality_id=door.municipality_id,
                token_hash=token_hash,
                person=sign_in.of_resident(who.cuil, door.municipality_id),
                level=who.level,
                full_name=who.full_name[:200] if who.level >= VERIFIED else "",
                expires_at=now + SESSION_LIFETIME,
            )
        )
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=get_settings().cookie_secure,
        path=_cookie_path(door.slug),
    )


def purge_sessions(db: Session, now: datetime) -> int:
    """Delete those that are over, with the names in them. `db` is of one municipality."""
    return db.execute(delete(ResidentSession).where(ResidentSession.expires_at < now)).rowcount


def end_session(resident: "ResidentContext", response: Response) -> None:
    resident.ctx.db.delete(resident.session)
    response.delete_cookie(COOKIE, path=_cookie_path(resident.slug))


@dataclass(frozen=True)
class ResidentContext:
    """A resident at the municipality in the address. `ctx` is scoped to it and of no user."""

    ctx: RequestContext
    slug: str
    name: str
    session: ResidentSession

    @property
    def person(self) -> str:
        return self.session.person

    @property
    def level(self) -> int:
        return self.session.level

    @property
    def full_name(self) -> str:
        return self.session.full_name


def resident(level: int) -> Callable[..., Iterator[ResidentContext]]:
    """Dependency factory: somebody signed in with CiDi, with at least this level. To be used with
    `scope="function"`, as `public_door.visitor_of` is. The level is the one CiDi said, kept on the
    server."""

    def dependency(
        slug: str, token: Annotated[str | None, Cookie(alias=COOKIE)] = None
    ) -> Iterator[ResidentContext]:
        with platform_session() as db:
            door = find_door(db, slug)
        with tenant_session(door.municipality_id) as db:
            session = token and db.scalar(
                select(ResidentSession).where(
                    ResidentSession.token_hash == hash_token(token),
                    ResidentSession.expires_at > datetime.now(UTC),
                )
            )
            if not session:
                raise not_authenticated()
            if session.level < level:
                raise resident_level_needed()
            ctx = system_context(db, door.municipality_id)
            yield ResidentContext(ctx, door.slug, door.name, session)

    return dependency


# Whose email CiDi confirmed, and whose identity it verified.
Resident = Annotated[ResidentContext, Depends(resident(CONFIRMED), scope="function")]
VerifiedResident = Annotated[ResidentContext, Depends(resident(VERIFIED), scope="function")]
