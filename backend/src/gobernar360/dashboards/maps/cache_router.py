"""The space stored layers take, and deleting them (administrators of the dashboard)."""

from datetime import datetime

from fastapi import APIRouter, Response
from pydantic import BaseModel
from sqlalchemy import delete, select

from gobernar360.core.errors import not_found
from gobernar360.dashboards.maps import catalogue
from gobernar360.dashboards.maps.access import Admin
from gobernar360.dashboards.maps.models import MapLayer, MapLayerFeature
from gobernar360.platform import municipality_settings
from gobernar360.platform.access import RequestContext
from gobernar360.platform.audit import record_change

router = APIRouter(prefix="/cache", tags=["maps"])


class CachedLayerOut(BaseModel):
    key: str
    title: str
    feature_count: int
    bytes: int
    fetched_at: datetime | None
    expires_at: datetime | None
    last_used_at: datetime | None
    status: str


class CacheOut(BaseModel):
    total_bytes: int
    # Null: the platform's default applies.
    limit_mb: int | None
    layers: list[CachedLayerOut]


def _stored(ctx: RequestContext) -> list[MapLayer]:
    # Least recently used first: the order in which space is made when a layer comes in.
    return list(
        ctx.db.scalars(
            select(MapLayer).order_by(MapLayer.last_used_at.asc().nulls_first(), MapLayer.layer)
        )
    )


def _remove(ctx: RequestContext, row: MapLayer) -> None:
    record_change(ctx, "delete", row, {"layer": row.layer})
    # A fetch under way finds the row gone and discards its answer.
    ctx.db.execute(delete(MapLayerFeature).where(MapLayerFeature.layer == row.layer))
    ctx.db.delete(row)


@router.get("")
def read_cache(ctx: Admin) -> CacheOut:
    """What each stored layer takes and the total, against the municipality's limit."""
    rows = _stored(ctx)
    settings = municipality_settings.find(ctx.db, ctx.municipality_id)
    layers = []
    for row in rows:
        layer = catalogue.find(row.layer)
        layers.append(
            CachedLayerOut(
                key=row.layer,
                title=layer.title if layer else row.layer,
                feature_count=row.feature_count,
                bytes=row.bytes,
                fetched_at=row.fetched_at,
                expires_at=row.expires_at,
                last_used_at=row.last_used_at,
                status=row.status,
            )
        )
    return CacheOut(
        total_bytes=sum(row.bytes for row in rows),
        limit_mb=settings.map_cache_limit_mb if settings else None,
        layers=layers,
    )


@router.delete("/{key}", status_code=204)
def delete_layer(key: str, ctx: Admin) -> Response:
    """Delete one stored layer; it is fetched again when somebody asks for it."""
    row = ctx.db.scalar(select(MapLayer).where(MapLayer.layer == key))
    if row is None:
        raise not_found("The layer is not stored.")
    _remove(ctx, row)
    ctx.db.flush()
    return Response(status_code=204)


@router.delete("", status_code=204)
def delete_all(ctx: Admin) -> Response:
    """Delete every stored layer of the municipality."""
    for row in _stored(ctx):
        _remove(ctx, row)
    ctx.db.flush()
    return Response(status_code=204)
