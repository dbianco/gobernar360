"""Who the municipality buys from: records of another dashboard that can be a party to a
contract (`registry.PartyRegistry`), such as the actors of the economic one.

A link to one is a `subjects.Subject`, with a rule of its own. Who a government contracts with
is not a secret, so an **organisation** is named to whoever sees the dashboard that bought from
it, and may be published. A **person** is shown only as far as their registry allows: to members
who may open it, and never outside the municipality. Which one it is comes from the CUIT;
without one, nothing says it is an organisation and it is treated as a person.
"""

import uuid
from collections.abc import Iterable
from typing import Literal

from pydantic import BaseModel

from gobernar360.core.errors import invalid_reference
from gobernar360.dashboards import registry
from gobernar360.dashboards.registry import PartyRecord, PartyRegistry
from gobernar360.platform.access import (
    AccessLevel,
    RequestContext,
    effective_levels,
    enabled_dashboard_keys,
)
from gobernar360.platform.subjects import Subject, SubjectIn

# How the CUIT of a company, a cooperative, an association or the State begins. Those of
# persons begin with 20, 23, 24, 25, 26 or 27.
ORGANISATION_PREFIXES = ("30", "33", "34")


class PartyOut(BaseModel):
    """A party as one reader sees it."""

    # `restricted`: a person the reader may not know. `deleted`: it no longer exists.
    access: Literal["visible", "restricted", "deleted"]
    dashboard_key: str
    kind: str
    # The rest is null unless it is visible.
    ref: str | None = None
    name: str | None = None
    tax_id: str | None = None
    is_organisation: bool | None = None
    # Where it opens, for members who see its dashboard.
    path: str | None = None


def is_organisation(party: PartyRecord) -> bool:
    return len(party.tax_id) == 11 and party.tax_id.startswith(ORGANISATION_PREFIXES)


def _registry_of(dashboard_key: str, kind: str) -> PartyRegistry | None:
    module = registry.get_module(dashboard_key)
    if module is None:
        return None
    return next((entry for entry in module.parties if entry.kind == kind), None)


def records(ctx: RequestContext, wanted: Iterable[Subject]) -> dict[Subject, PartyRecord]:
    """The parties that still exist, whoever is asking. Never shown as they are: `present` says
    who may know each, and `organisations` leaves only those anybody may."""
    by_kind: dict[tuple[str, str], dict[uuid.UUID, Subject]] = {}
    for subject in wanted:
        group = by_kind.setdefault((subject.dashboard_key, subject.kind), {})
        group[uuid.UUID(subject.ref)] = subject
    return {
        group[party.id]: party
        for kind, group in by_kind.items()
        if (source := _registry_of(*kind)) is not None
        for party in source.describe(ctx, list(group))
    }


def _opens(ctx: RequestContext) -> set[str]:
    """The dashboards whose registry the member may open."""
    levels = effective_levels(ctx.db, ctx.membership)
    return {key for key, level in levels.items() if level >= AccessLevel.VIEWER}


def _out(subject: Subject, party: PartyRecord, opens: set[str]) -> PartyOut:
    out = PartyOut(access="restricted", dashboard_key=subject.dashboard_key, kind=subject.kind)
    if subject.dashboard_key not in opens and not is_organisation(party):
        return out
    return out.model_copy(
        update={
            "access": "visible",
            "ref": subject.ref,
            "name": party.label,
            "tax_id": party.tax_id,
            "is_organisation": is_organisation(party),
            "path": party.path if subject.dashboard_key in opens else None,
        }
    )


def search(ctx: RequestContext, words: str, limit: int) -> list[PartyOut]:
    """Parties to choose from, by name or CUIT. Persons only for whoever may open their
    registry. Nobody is offered from a dashboard the municipality does not have."""
    opens = _opens(ctx)
    enabled = enabled_dashboard_keys(ctx.db, ctx.municipality_id)
    return [
        _out(Subject(module.key, source.kind, str(party.id)), party, opens)
        for module in registry.all_modules()
        if module.key in enabled
        for source in module.parties
        for party in source.search(ctx, words, limit, module.key not in opens)
    ][:limit]


def resolve(ctx: RequestContext, payload: SubjectIn, field: str) -> Subject:
    """The party a request body points at, once checked: it exists in the municipality and the
    member may know it. Every failure gets the same answer."""
    error = invalid_reference(f"{field} does not reference an existing record.")
    try:
        ref = str(uuid.UUID(payload.ref))
    except ValueError:
        raise error from None
    subject = Subject(payload.dashboard_key, payload.kind, ref)
    if subject.dashboard_key not in enabled_dashboard_keys(ctx.db, ctx.municipality_id):
        raise error
    if present(ctx, [subject])[subject].access != "visible":
        raise error
    return subject


def present(ctx: RequestContext, wanted: Iterable[Subject]) -> dict[Subject, PartyOut]:
    """The parties as this member may see them."""
    wanted = set(wanted)
    found = records(ctx, wanted)
    opens = _opens(ctx)
    return {
        subject: _out(subject, found[subject], opens)
        if subject in found
        else PartyOut(access="deleted", dashboard_key=subject.dashboard_key, kind=subject.kind)
        for subject in wanted
    }


def organisations(ctx: RequestContext, wanted: Iterable[Subject]) -> dict[Subject, PartyRecord]:
    """Those that can be named to anyone: for open data, the public page and reports. Persons
    are left out."""
    return {
        subject: party for subject, party in records(ctx, wanted).items() if is_organisation(party)
    }
