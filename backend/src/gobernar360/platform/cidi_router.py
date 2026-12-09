"""Going to CiDi and coming back: members who sign in with their account or link it, and residents
who sign in at a municipality's public page.

`state` works as in `sso_router`: the browser holds it in a cookie, what it comes back with must
be equal, and it works once. Why the browser left, the municipality and the account to link are in
the attempt, kept on the server, and never in what comes back.

Nothing is created here. A member gets in with the CiDi account they linked from *Mi cuenta*,
which takes their password: so an account is never tied to a CUIL its owner did not prove to have.
"""

import hmac
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, Depends, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from gobernar360.core.config import get_settings
from gobernar360.core.errors import cidi_sign_in_unavailable, forbidden
from gobernar360.core.security import hash_token, new_token
from gobernar360.platform import cidi, residents
from gobernar360.platform.access import (
    CIDI,
    PASSWORD,
    SESSION_COOKIE,
    CurrentSession,
    CurrentUser,
    Db,
    get_current_session,
    get_current_user,
    needs_level,
)
from gobernar360.platform.auth_router import check_current_password, start_session
from gobernar360.platform.cidi import sign_in
from gobernar360.platform.cidi.ports import CidiError, Identity, SignInCancelled
from gobernar360.platform.models import LINK, RESIDENT, STAFF, CidiAttempt, Membership, User
from gobernar360.platform.models import Session as SessionRow
from gobernar360.platform.municipality_settings import cidi_staff_municipality_ids
from gobernar360.platform.public_router import limit_rate

logger = logging.getLogger(__name__)

router = APIRouter(tags=["cidi"])

STATE_COOKIE = "g360_cidi"
COOKIE_PATH = "/api/cidi"
CALLBACK_PATH = "/api/cidi/callback"
ATTEMPT_LIFETIME = timedelta(minutes=15)


class Refused(Exception):
    """A sign-in that cannot go on. `code` is what the page explains to the person."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.code = code


def _leave(
    db: Session,
    response: Response,
    purpose: str,
    user_id: uuid.UUID | None = None,
    municipality_id: uuid.UUID | None = None,
    back_to: str = "",
) -> str:
    """Remember why the browser goes to CiDi, and give the address to send it to."""
    port = cidi.identity_port()
    state, state_hash = new_token()
    now = datetime.now(UTC)
    db.execute(delete(CidiAttempt).where(CidiAttempt.expires_at < now))
    db.add(
        CidiAttempt(
            state_hash=state_hash,
            purpose=purpose,
            user_id=user_id,
            municipality_id=municipality_id,
            back_to=back_to,
            expires_at=now + ATTEMPT_LIFETIME,
        )
    )
    response.set_cookie(
        STATE_COOKIE,
        state,
        max_age=int(ATTEMPT_LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=get_settings().cookie_secure,
        path=COOKIE_PATH,
    )
    return port.sign_in_url(get_settings().app_link(CALLBACK_PATH), state)


def _to(path: str) -> RedirectResponse:
    return RedirectResponse(get_settings().app_link(path), status_code=302)


# Members


class StaffOptions(BaseModel):
    enabled: bool


def _offered_to_staff(db: Session) -> bool:
    return sign_in.is_available() and bool(cidi_staff_municipality_ids(db))


@router.get("/auth/cidi")
def staff_options(db: Db) -> StaffOptions:
    """Whether the sign-in page offers CiDi."""
    return StaffOptions(enabled=_offered_to_staff(db))


@router.get("/cidi/staff", dependencies=[Depends(limit_rate)])
def staff_start(db: Db) -> RedirectResponse:
    if not _offered_to_staff(db):
        return _to("/login?cidi_error=disabled")
    response = RedirectResponse("", status_code=302)
    response.headers["location"] = _leave(db, response, STAFF)
    return response


class LinkOut(BaseModel):
    linked: bool
    linked_at: datetime | None
    # Whether one of their municipalities lets them sign in with it.
    available: bool


class LinkIn(BaseModel):
    current_password: str


class LinkStartOut(BaseModel):
    url: str


def _link_out(db: Session, user: User) -> LinkOut:
    ids = set(db.scalars(select(Membership.municipality_id).where(Membership.user_id == user.id)))
    return LinkOut(
        linked=user.cidi_fingerprint is not None,
        linked_at=user.cidi_linked_at,
        available=sign_in.is_available() and bool(ids & cidi_staff_municipality_ids(db)),
    )


@router.get("/auth/cidi/link")
def read_link(db: Db, user: CurrentUser) -> LinkOut:
    return _link_out(db, user)


@router.post("/auth/cidi/link")
def link_start(
    payload: LinkIn, response: Response, db: Db, user: CurrentUser, session_row: CurrentSession
) -> LinkStartOut:
    """Go to CiDi to link the account. It opens this one from then on, so it takes the password,
    as changing the password does."""
    if session_row.auth_method != PASSWORD:
        raise forbidden("Sign in with the password to link a CiDi account.")
    check_current_password(user, payload.current_password)
    if not _link_out(db, user).available:
        raise cidi_sign_in_unavailable()
    return LinkStartOut(url=_leave(db, response, LINK, user_id=user.id))


@router.delete("/auth/cidi/link", status_code=204)
def unlink(db: Db, user: CurrentUser) -> None:
    """Forget the CiDi account, and close what it opened."""
    user.cidi_fingerprint = user.cidi_linked_at = None
    db.execute(
        delete(SessionRow).where(SessionRow.user_id == user.id, SessionRow.auth_method == CIDI)
    )


def _sign_member_in(db: Session, who: Identity) -> RedirectResponse:
    user = db.scalar(select(User).where(User.cidi_fingerprint == sign_in.of_member(who.cuil)))
    if user is None or not user.is_active:
        # Nothing here tells which of the two it is.
        raise Refused("no_account")
    allowed = cidi_staff_municipality_ids(db)
    memberships = [
        membership
        for membership in db.scalars(
            select(Membership).where(Membership.user_id == user.id)
        ).unique()
        if membership.municipality_id in allowed
    ]
    if not memberships:
        raise Refused("not_allowed")
    attempt = SessionRow(auth_method=CIDI, cidi_level=who.level)
    if all(needs_level(membership, attempt) for membership in memberships):
        raise Refused("level")
    response = _to("/")
    start_session(db, user, response, auth_method=CIDI, cidi_level=who.level)
    return response


def _link(db: Session, attempt: CidiAttempt, who: Identity, token: str | None) -> RedirectResponse:
    """Only in the browser where the same person is still signed in."""
    user = get_current_user(db, get_current_session(db, token)) if token else None
    if user is None or user.id != attempt.user_id:
        raise Refused("failed", "The account to link is not the one signed in.")
    fingerprint = sign_in.of_member(who.cuil)
    other = select(User.id).where(User.cidi_fingerprint == fingerprint, User.id != user.id)
    if db.scalar(other) is not None:
        raise Refused("taken")
    db.execute(
        update(User)
        .where(User.id == user.id)
        .values(cidi_fingerprint=fingerprint, cidi_linked_at=datetime.now(UTC))
    )
    return _to("/account?cidi=linked")


# Residents


# Where on the public page somebody may go back to once they signed in, and its address.
BackTo = Literal["", "complaints"]
_PLACES: dict[str, str] = {"": "cidi", "complaints": "reclamos"}


class ResidentDoorOut(BaseModel):
    """Where residents sign in."""

    slug: str
    name: str


@router.get("/cidi/residents/{slug}", dependencies=[Depends(limit_rate)])
def resident_door(slug: str, db: Db) -> ResidentDoorOut:
    """Whether residents can sign in at a public page: 404 when they cannot."""
    door = residents.find_door(db, slug)
    return ResidentDoorOut(slug=door.slug, name=door.name)


@router.get("/cidi/residents/{slug}/start", dependencies=[Depends(limit_rate)])
def resident_start(slug: str, db: Db, back_to: BackTo = "") -> RedirectResponse:
    door = residents.find_door(db, slug)
    response = RedirectResponse("", status_code=302)
    response.headers["location"] = _leave(
        db, response, RESIDENT, municipality_id=door.municipality_id, back_to=back_to
    )
    return response


def _sign_resident_in(door: residents.Door, who: Identity, back_to: str) -> RedirectResponse:
    response = _to(f"/p/{door.slug}/{_PLACES[back_to]}")
    residents.start_session(door, who, response)
    return response


# Back from CiDi

# Where each one explains what went wrong.
_RETURN = {STAFF: "/login?cidi_error={code}", LINK: "/account?cidi={code}"}


def _attempt(db: Session, state: str | None, cookie: str | None) -> CidiAttempt:
    if not state or not cookie or not hmac.compare_digest(state.encode(), cookie.encode()):
        raise Refused("failed", "The state does not match the one this browser started with.")
    # Used up whatever happens next.
    attempt = db.scalar(
        delete(CidiAttempt)
        .where(CidiAttempt.state_hash == hash_token(state))
        .returning(CidiAttempt)
    )
    if attempt is None or attempt.expires_at <= datetime.now(UTC):
        raise Refused("failed", "Unknown or expired attempt.")
    return attempt


def _identify(request: Request) -> Identity:
    try:
        return cidi.identity_port().identity(dict(request.query_params))
    except SignInCancelled as error:
        raise Refused("cancelled") from error
    except CidiError as error:
        raise Refused("failed", str(error)) from error


@router.get("/cidi/callback", dependencies=[Depends(limit_rate)])
def callback(
    request: Request,
    db: Db,
    state: str | None = None,
    cookie: Annotated[str | None, Cookie(alias=STATE_COOKIE)] = None,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> RedirectResponse:
    explains = _RETURN[STAFF]
    try:
        if not sign_in.is_available():
            raise Refused("disabled")
        attempt = _attempt(db, state, cookie)
        if attempt.purpose == RESIDENT:
            door = residents.door_of(db, attempt.municipality_id)
            if door is None:
                # Turned off, or suspended, since they left.
                raise Refused("disabled")
            explains = f"/p/{door.slug}/cidi?error={{code}}"
            response = _sign_resident_in(door, _identify(request), attempt.back_to)
        else:
            explains = _RETURN[attempt.purpose]
            who = _identify(request)
            if attempt.purpose == LINK:
                response = _link(db, attempt, who, token)
            else:
                response = _sign_member_in(db, who)
    except Refused as failure:
        # "failed" points at the connection; the rest are about the person. Never who they are.
        log = logger.warning if failure.code == "failed" else logger.info
        log("CiDi sign-in refused (%s): %s", failure.code, failure)
        response = _to(explains.format(code=failure.code))
    response.delete_cookie(STATE_COOKIE, path=COOKIE_PATH)
    return response
