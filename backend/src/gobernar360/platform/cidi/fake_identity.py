"""Signing in with a CiDi of our own: a page where whoever tries the platform says who they are.

It is not what CiDi looks like nor how it works, which is not public. It implements
`ports.IdentityPort`, so that the rest of the platform cannot tell it from a real one. Anybody can
be anybody in it: an installation in production refuses to start with it (`main.check_production`).
"""

import html
import secrets
from collections import OrderedDict
from collections.abc import Mapping
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Query
from fastapi.responses import HTMLResponse, RedirectResponse

from gobernar360.core.config import get_settings
from gobernar360.core.errors import not_found, validation_error
from gobernar360.platform.cidi.ports import LEVELS, Identity, SignInCancelled, SignInRefused
from gobernar360.platform.people import check_cuil, cuil_check_digit, strip_cuil
from gobernar360.platform.texts import text

router = APIRouter(prefix="/cidi-simulado", include_in_schema=False)

# Who has signed in and has not come back yet, the oldest first.
_tickets: OrderedDict[str, Identity] = OrderedDict()
MOST_TICKETS = 1000


def _cuil(kind: str, dni: str) -> str:
    return f"{kind}{dni}{cuil_check_digit(kind + dni)}"


# Nobody's: made up, like the rest of the demo.
PEOPLE = (
    ("Ana Peralta", _cuil("27", "20111222"), 2),
    ("Carla Ríos", _cuil("27", "31222333"), 1),
    ("Leo Sandoval", _cuil("20", "32333444"), 1),
    ("Vecina de Prueba", _cuil("27", "35444555"), 2),
)


class FakeIdentity:
    def sign_in_url(self, return_to: str, state: str) -> str:
        query = urlencode({"return_to": return_to, "state": state})
        return get_settings().app_link(f"/api/cidi-simulado?{query}")

    def identity(self, answer: Mapping[str, str]) -> Identity:
        if answer.get("error"):
            raise SignInCancelled()
        found = _tickets.pop(answer.get("ticket", ""), None)
        if found is None:
            raise SignInRefused("Unknown ticket.")
        return found


def issue(cuil: str, level: int, full_name: str = "") -> str:
    """What the browser takes back once somebody said who they are."""
    ticket = secrets.token_urlsafe(16)
    _tickets[ticket] = Identity(cuil, level, full_name)
    while len(_tickets) > MOST_TICKETS:
        _tickets.popitem(last=False)
    return ticket


def _check(return_to: str) -> None:
    if get_settings().cidi_mode != "fake":
        raise not_found()
    # Not a way of sending people anywhere.
    if not return_to.startswith(get_settings().app_link("/")):
        raise validation_error("return_to is not of this site.")


Param = Annotated[str, Query(max_length=500)]


@router.get("")
def page(return_to: Param, state: Param) -> HTMLResponse:
    """Choose who to be."""
    _check(return_to)
    label = {key: html.escape(text(f"cidi.fake.{key}")) for key in PAGE_TEXTS}
    hidden = "".join(
        f'<input type="hidden" name="{name}" value="{html.escape(value, quote=True)}">'
        for name, value in (("return_to", return_to), ("state", state))
    )
    people = "".join(
        f'<button name="who" value="{cuil}:{level}">{html.escape(name)}'
        f"<small>{cuil} · {label['level']} {level}</small></button>"
        for name, cuil, level in PEOPLE
    )
    options = "".join(f"<option>{level}</option>" for level in LEVELS)
    back = html.escape(f"{return_to}?{urlencode({'state': state, 'error': 'cancelled'})}")
    return HTMLResponse(
        f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width"><title>{label["title"]}</title><style>
body{{font:1.1rem/1.5 system-ui,sans-serif;max-width:30rem;margin:2rem auto;padding:0 1rem;
color:#12304f;background:#fff}} .note{{background:#fff3cd;padding:.8rem;border-radius:.5rem}}
form{{display:grid;gap:.6rem;margin:1.2rem 0}} button,input,select{{font:inherit;padding:.7rem;
border:1px solid #4d6680;border-radius:.5rem;background:#fff;color:inherit;text-align:left}}
button{{cursor:pointer}} small{{display:block;color:#4d6680}} label{{display:grid}}
</style></head><body><h1>{label["title"]}</h1><p class="note">{label["note"]}</p>
<form action="/api/cidi-simulado/entrar">{hidden}{people}</form>
<form action="/api/cidi-simulado/entrar">{hidden}
<label>{label["cuil"]}<input name="cuil" inputmode="numeric" required></label>
<label>{label["name"]}<input name="name" maxlength="200"></label>
<label>{label["level"]}<select name="level">{options}</select></label>
<button>{label["enter"]}</button></form><p><a href="{back}">{label["cancel"]}</a></p>
</body></html>"""
    )


PAGE_TEXTS = ("title", "note", "cuil", "name", "level", "enter", "cancel")


@router.get("/entrar")
def enter(
    return_to: Param,
    state: Param,
    who: Param = "",
    cuil: Param = "",
    name: Param = "",
    level: int = 1,
) -> RedirectResponse:
    _check(return_to)
    if who:
        cuil, _, chosen = who.partition(":")
        level = int(chosen) if chosen.isdigit() else 0
        name = next((known for known, its, _ in PEOPLE if its == cuil), "")
    try:
        cuil = check_cuil(strip_cuil(cuil) or "")
    except ValueError as error:
        raise validation_error("cuil is not valid.") from error
    if level not in LEVELS:
        raise validation_error("level is not one of CiDi's.")
    query = urlencode({"state": state, "ticket": issue(cuil, level, name.strip())})
    return RedirectResponse(f"{return_to}?{query}", status_code=302)
