"""Saved views: a member keeps maps for themselves or shares them with whoever has the
dashboard.

A view that somebody else keeps private is answered exactly as one that does not exist.
"""

import uuid

from fastapi import APIRouter, Response
from sqlalchemy import func, or_, select

from gobernar360.core.errors import forbidden, map_views_limit, not_found, validation_error
from gobernar360.dashboards.maps import catalogue
from gobernar360.dashboards.maps.access import KEY, Viewer
from gobernar360.dashboards.maps.layers_router import usable_backgrounds
from gobernar360.dashboards.maps.models import MapView
from gobernar360.dashboards.maps.schemas import (
    Skipped,
    ViewIn,
    ViewOut,
    ViewPatch,
    ViewState,
    ViewSummary,
)
from gobernar360.platform import tenant_crud
from gobernar360.platform.access import AccessLevel, RequestContext, effective_level
from gobernar360.platform.geo.models import Zone
from gobernar360.platform.models import User

router = APIRouter(prefix="/views", tags=["maps"])

MAX_VIEWS_PER_MEMBER = 200


def _me(ctx: RequestContext) -> uuid.UUID:
    assert ctx.user is not None  # A dashboard route always has a member.
    return ctx.user.id


def _owner_names(ctx: RequestContext, views: list[MapView]) -> dict[uuid.UUID, str]:
    ids = {view.owner_id for view in views}
    if not ids:
        return {}
    return dict(ctx.db.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all())


def _summary(ctx: RequestContext, view: MapView, names: dict[uuid.UUID, str]) -> dict:
    return {
        "id": view.id,
        "name": view.name,
        "shared": view.shared,
        "owner_id": view.owner_id,
        "owner_name": names.get(view.owner_id, ""),
        "mine": view.owner_id == _me(ctx),
        "created_at": view.created_at,
        "updated_at": view.updated_at,
    }


def _seen(ctx: RequestContext, view_id: uuid.UUID) -> MapView:
    """The view, if it is the member's or shared. Anything else is 404, with no detail."""
    view = ctx.db.get(MapView, view_id)
    if view is None or not (view.shared or view.owner_id == _me(ctx)):
        raise not_found()
    return view


def _checked(ctx: RequestContext, state: ViewState) -> None:
    """The state names only what exists and the municipality can use."""
    for zone_id in state.zone_ids:
        tenant_crud.resolve(ctx, Zone, zone_id, "zone_ids")
    if any(catalogue.find(key) is None for key in state.layers):
        raise validation_error("layers names a layer that does not exist.")
    if state.background is not None and state.background not in {
        background.key for background in usable_backgrounds(ctx.db, ctx.municipality_id)
    }:
        raise validation_error("background is not one the municipality can use.")


@router.get("")
def list_views(ctx: Viewer) -> list[ViewSummary]:
    """The member's own views and the shared ones, newest first."""
    views = list(
        ctx.db.scalars(
            select(MapView)
            .where(or_(MapView.owner_id == _me(ctx), MapView.shared))
            .order_by(MapView.created_at.desc(), MapView.id)
        )
    )
    names = _owner_names(ctx, views)
    return [ViewSummary(**_summary(ctx, view, names)) for view in views]


@router.post("", status_code=201)
def create_view(body: ViewIn, ctx: Viewer) -> ViewOut:
    _checked(ctx, body.state)
    owned = ctx.db.scalar(select(func.count()).where(MapView.owner_id == _me(ctx)))
    if owned >= MAX_VIEWS_PER_MEMBER:
        raise map_views_limit(MAX_VIEWS_PER_MEMBER)
    state = body.state.model_dump(mode="json")
    view = MapView(owner_id=_me(ctx), name=body.name, shared=body.shared, state=state)
    tenant_crud.create_entity(
        ctx,
        view,
        {"name": body.name, "shared": body.shared, "state": state, "owner_id": view.owner_id},
    )
    return ViewOut(
        **_summary(ctx, view, _owner_names(ctx, [view])), state=body.state, skipped=Skipped()
    )


@router.get("/{view_id}")
def open_view(view_id: uuid.UUID, ctx: Viewer) -> ViewOut:
    """The view with what no longer exists left out and counted in `skipped`."""
    view = _seen(ctx, view_id)
    stored = ViewState.model_validate(view.state)
    in_use = set(
        ctx.db.scalars(
            select(Zone.id).where(Zone.id.in_(stored.zone_ids), Zone.retired_at.is_(None))
        )
    )
    zone_ids = [zone_id for zone_id in stored.zone_ids if zone_id in in_use]
    layers = [key for key in stored.layers if catalogue.find(key) is not None]
    usable = {background.key for background in usable_backgrounds(ctx.db, ctx.municipality_id)}
    background_gone = stored.background is not None and stored.background not in usable
    state = stored.model_copy(
        update={
            "zone_ids": zone_ids,
            "layers": layers,
            "background": None if background_gone else stored.background,
        }
    )
    skipped = Skipped(
        zones=len(stored.zone_ids) - len(zone_ids),
        layers=len(stored.layers) - len(layers),
        background=background_gone,
    )
    return ViewOut(**_summary(ctx, view, _owner_names(ctx, [view])), state=state, skipped=skipped)


@router.patch("/{view_id}")
def update_view(view_id: uuid.UUID, body: ViewPatch, ctx: Viewer) -> ViewSummary:
    """Rename or share: only whoever saved the view."""
    view = _seen(ctx, view_id)
    if view.owner_id != _me(ctx):
        raise forbidden()
    tenant_crud.update_entity(ctx, view, body.model_dump(exclude_none=True))
    return ViewSummary(**_summary(ctx, view, _owner_names(ctx, [view])))


@router.delete("/{view_id}", status_code=204)
def delete_view(view_id: uuid.UUID, ctx: Viewer) -> Response:
    """The owner deletes theirs; an administrator of the dashboard also deletes a shared one."""
    view = _seen(ctx, view_id)
    if view.owner_id != _me(ctx):
        assert ctx.membership is not None
        if effective_level(ctx.db, ctx.membership, KEY) < AccessLevel.ADMIN:
            raise forbidden()
    tenant_crud.delete_entity(ctx, view)
    return Response(status_code=204)
