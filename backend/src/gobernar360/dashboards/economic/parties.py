"""Actors as somebody to buy from: the suppliers and tenderers of Purchases.

An actor can be a person with a trade, so who may know its name is decided by
`platform.parties`, and not here.
"""

import re
import uuid
from collections.abc import Collection

from sqlalchemy import Select, func, or_, select

from gobernar360.dashboards.economic.models import Actor
from gobernar360.dashboards.registry import PartyRecord, PartyRegistry
from gobernar360.platform.access import RequestContext
from gobernar360.platform.listing import every_word
from gobernar360.platform.parties import ORGANISATION_PREFIXES

ACTOR = "actor"

_ACTORS = select(Actor.id, Actor.name, Actor.cuit)


def _records(ctx: RequestContext, query: Select) -> list[PartyRecord]:
    return [
        PartyRecord(id=actor_id, label=name, path=f"/d/economic/actors/{actor_id}", tax_id=cuit)
        for actor_id, name, cuit in ctx.db.execute(query)
    ]


def _search(
    ctx: RequestContext, words: str, limit: int, organisations_only: bool
) -> list[PartyRecord]:
    """Actors by name or CUIT, typed with or without its dashes."""
    typed = re.sub(r"(?<=\d)-(?=\d)", "", words)
    query = _ACTORS.where(*every_word(typed, Actor.name, Actor.cuit))
    if organisations_only:
        query = query.where(
            or_(*(Actor.cuit.startswith(prefix) for prefix in ORGANISATION_PREFIXES))
        )
    order = (func.unaccent(func.lower(Actor.name)), Actor.id)
    return _records(ctx, query.order_by(*order).limit(limit))


def _describe(ctx: RequestContext, ids: Collection[uuid.UUID]) -> list[PartyRecord]:
    return _records(ctx, _ACTORS.where(Actor.id.in_(ids)))


REGISTRY = PartyRegistry(kind=ACTOR, search=_search, describe=_describe)
