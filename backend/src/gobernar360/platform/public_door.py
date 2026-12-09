"""How somebody without an account does something in a municipality, such as complaining.

The public page is read as a role that can read the published copies and nothing else
(`public_router`). What a visitor does has to be written among the municipality's own records,
so a dashboard that lets them (`DashboardModule.public_router`) gets a context here: scoped by
row-level security like a member's, and of nobody.

Such a route is open to the whole world. It answers only what the visitor just sent or what they
prove to know with a code, never a record found by an id, a name or a number, and it limits how
much can be written.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from fastapi import Request
from sqlalchemy import select

from gobernar360.core.db import public_session, tenant_session
from gobernar360.core.errors import not_found
from gobernar360.core.security import hash_token
from gobernar360.platform.access import RequestContext, enabled_dashboard_keys, system_context
from gobernar360.platform.models import PublicSite


@dataclass(frozen=True)
class Visit:
    """Somebody at a municipality's public page."""

    # Without a user: what is written is audited as nobody's.
    ctx: RequestContext
    slug: str
    name: str
    kind: str
    # Of the network address, to count what comes from it. The address itself is not kept.
    address_hash: str


def address_of(request: Request) -> str:
    return hash_token(request.client.host if request.client else "unknown")


def visitor_of(dashboard_key: str) -> Callable[[Request, str], Iterator[Visit]]:
    """The dependency of a dashboard's public routes, besides `limit_rate`. To be used with
    `scope="function"`: what is written is then committed before the answer is sent, and the
    visitor may come back at once with the code they were given.

    A municipality without a public page (none, off or suspended) and one without the dashboard
    answer the same 404 as an address that does not exist.
    """

    def enter(request: Request, slug: str) -> Iterator[Visit]:
        with public_session() as db:
            site = db.scalar(select(PublicSite).where(PublicSite.slug == slug))
            if site is None:
                raise not_found()
            municipality_id, name, kind = site.municipality_id, site.name, site.kind
        with tenant_session(municipality_id) as db:
            if dashboard_key not in enabled_dashboard_keys(db, municipality_id):
                raise not_found()
            yield Visit(system_context(db, municipality_id), slug, name, kind, address_of(request))

    return enter
