"""Public layers copied on first use and kept for 30 days, in the space the municipality allows.

A member asks for a layer with `request`, inside the request's transaction: a fresh copy is
only marked as used; otherwise the layer is marked `loading`, and once that is committed the
caller runs `fetch` after answering. `fetch` reads IDECOR for the municipality's area and
replaces the stored copy in one transaction, or keeps the old one and says why it failed.

No connection is held while IDECOR answers: `fetch` reads what it needs in one short
transaction, asks IDECOR with no session open, and stores the answer in another, only if the
layer is still marked as it was (`last_used_at` is the mark). Two advisory locks per
municipality and layer order the requests that mark a layer and the fetches that store one.
"""

import json
import logging
import math
import uuid
from datetime import datetime, timedelta
from typing import Any, NamedTuple

from sqlalchemy import delete, func, insert, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from gobernar360.core.db import tenant_session
from gobernar360.core.errors import ApiError, map_area_unknown, map_layer_too_large
from gobernar360.dashboards.maps.catalogue import Layer, keep
from gobernar360.dashboards.maps.models import MapLayer, MapLayerFeature
from gobernar360.platform import municipality_settings
from gobernar360.platform.access import RequestContext, system_context
from gobernar360.platform.geo import idecor, zones
from gobernar360.platform.geo.idecor import IdecorError
from gobernar360.platform.geo.models import Zone, ZoneVersion
from gobernar360.platform.geo.reference_import import RADIUS_ZONE
from gobernar360.platform.geo.types import PRECISION, SRID

logger = logging.getLogger(__name__)

TTL = timedelta(days=30)
# A layer still loading after this was left by a fetch that died, and may be started again.
LOADING_TIMEOUT = timedelta(minutes=10)
# How much larger than the radius (or the zones) the area asked for is, in all.
MARGIN = 0.10
MEGABYTE = 1024 * 1024
MAX_SOURCE_ID = 100

LOADING, READY, FAILED = "loading", "ready", "failed"
KINDS = {
    "point": ("Point", "MultiPoint"),
    "line": ("LineString", "MultiLineString"),
    "polygon": ("Polygon", "MultiPolygon"),
}

_TO_DEGREES = text(
    "SELECT ST_AsGeoJSON(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(g), :srid), :degrees), "
    ":precision) FROM unnest(CAST(:geometries AS text[])) WITH ORDINALITY AS t(g, n) ORDER BY n"
)


class Requested(NamedTuple):
    layer: MapLayer
    # This request marked the layer loading: the caller must run `fetch` once it commits.
    started: bool


# The area


def _envelope(db: Session, *conditions: Any) -> idecor.Box | None:
    extent = func.ST_Extent(ZoneVersion.boundary)
    query = (
        select(
            func.ST_XMin(extent), func.ST_YMin(extent), func.ST_XMax(extent), func.ST_YMax(extent)
        )
        .select_from(ZoneVersion)
        .join(Zone, Zone.id == ZoneVersion.zone_id)
        .where(Zone.retired_at.is_(None), zones.is_current(), *conditions)
    )
    west, south, east, north = db.execute(query).one()
    return None if west is None else (west, south, east, north)


def area_box(ctx: RequestContext) -> idecor.Box:
    """Where to look: the official urban radius or, without one, the zones in use, with a
    margin (the box is 10 % wider and taller)."""
    box = _envelope(ctx.db, func.lower(Zone.name) == RADIUS_ZONE.lower()) or _envelope(ctx.db)
    if box is None:
        raise map_area_unknown()
    west, south, east, north = box
    across, up = (east - west) * MARGIN / 2, (north - south) * MARGIN / 2
    return west - across, south - up, east + across, north + up


# Asking for a layer


def _lock_key(municipality_id: uuid.UUID, layer: Layer, purpose: str) -> str:
    return f"maps:{purpose}:{municipality_id}:{layer.key}"


def state(ctx: RequestContext, layer: Layer) -> MapLayer | None:
    return ctx.db.scalar(select(MapLayer).where(MapLayer.layer == layer.key))


def _fresh(row: MapLayer, now: datetime) -> bool:
    return row.status == READY and row.expires_at is not None and row.expires_at > now


def _being_loaded(row: MapLayer, now: datetime) -> bool:
    # While loading, `last_used_at` is when it was marked.
    return (
        row.status == LOADING
        and row.last_used_at is not None
        and now - row.last_used_at <= LOADING_TIMEOUT
    )


def stuck(row: MapLayer, now: datetime) -> bool:
    """Loading for longer than a fetch can take: the fetch died with its process, and the
    layer is shown failed until a request starts it again."""
    return row.status == LOADING and not _being_loaded(row, now)


def _settled(ctx: RequestContext, row: MapLayer | None, now: datetime) -> Requested | None:
    """The answer when nothing has to be fetched: a fresh copy, marked as used, or a fetch
    already under way."""
    if row is not None and _fresh(row, now):
        row.last_used_at = now
        ctx.db.flush()
        return Requested(row, False)
    if row is not None and _being_loaded(row, now):
        return Requested(row, False)
    return None


def request(ctx: RequestContext, layer: Layer, now: datetime) -> Requested:
    """A member wants the layer: use the stored copy while fresh, or mark it to be fetched.

    Raises `map_area_unknown` when there is nowhere to look. Flushes only: the caller's
    transaction must commit before `fetch` runs, or it would not see the layer loading.
    """
    if settled := _settled(ctx, state(ctx, layer), now):
        return settled
    area_box(ctx)
    ctx.db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": _lock_key(ctx.municipality_id, layer, "request")},
    )
    # Again, with what another request committed while this one waited.
    row = ctx.db.scalar(
        select(MapLayer)
        .where(MapLayer.layer == layer.key)
        .execution_options(populate_existing=True)
    )
    if settled := _settled(ctx, row, now):
        return settled
    if row is None:
        row = MapLayer(municipality_id=ctx.municipality_id, layer=layer.key, status=LOADING)
        ctx.db.add(row)
    row.status, row.last_used_at = LOADING, now
    ctx.db.flush()
    return Requested(row, True)


# Fetching


def _numbers(coordinates: Any) -> bool:
    if isinstance(coordinates, list):
        return bool(coordinates) and all(_numbers(part) for part in coordinates)
    return (
        isinstance(coordinates, int | float)
        and not isinstance(coordinates, bool)
        and math.isfinite(coordinates)
    )


def _readable(
    layer: Layer, feature: Any, position: int
) -> tuple[str, dict[str, str], dict[str, Any]] | None:
    """Identifier, kept properties and geometry of a feature; None when it has no geometry
    of the layer's kind."""
    if not isinstance(feature, dict):
        return None
    geometry = feature.get("geometry")
    if not isinstance(geometry, dict) or geometry.get("type") not in KINDS[layer.kind]:
        return None
    if not _numbers(geometry.get("coordinates")):
        return None
    properties = feature.get("properties")
    properties = properties if isinstance(properties, dict) else {}
    found = next(
        (value for value in (feature.get("id"), properties.get("id")) if value is not None),
        position,
    )
    return str(found)[:MAX_SOURCE_ID], keep(layer, properties), geometry


def _replace(ctx: RequestContext, layer: Layer, answer: idecor.Answer) -> tuple[int, int]:
    """Put the answer in place of the stored features; how many there are and their size."""
    db = ctx.db
    db.execute(delete(MapLayerFeature).where(MapLayerFeature.layer == layer.key))
    found = [
        readable
        for position, feature in enumerate(answer.features)
        if (readable := _readable(layer, feature, position)) is not None
    ]
    if found:
        try:
            in_degrees = db.scalars(
                _TO_DEGREES,
                {
                    "geometries": [json.dumps(geometry) for _, _, geometry in found],
                    "srid": answer.srid,
                    "degrees": SRID,
                    "precision": PRECISION,
                },
            ).all()
        except DBAPIError as error:
            raise IdecorError(
                f"{layer.idecor_name}: IDECOR sent a geometry PostGIS cannot read."
            ) from error
        db.execute(
            insert(MapLayerFeature),
            [
                {
                    "municipality_id": ctx.municipality_id,
                    "layer": layer.key,
                    "source_id": source_id,
                    "properties": properties,
                    "geometry": json.loads(geometry),
                }
                for (source_id, properties, _), geometry in zip(found, in_degrees, strict=True)
            ],
        )
    size = db.scalar(
        select(
            func.coalesce(
                func.sum(
                    func.pg_column_size(MapLayerFeature.properties)
                    + func.pg_column_size(MapLayerFeature.geometry)
                ),
                0,
            )
        ).where(MapLayerFeature.layer == layer.key)
    )
    return len(found), int(size)


def _fail(row: MapLayer, error: Exception) -> None:
    # The copy stored before, if any, stays as it was.
    row.status, row.error = FAILED, str(error)


def fetch(municipality_id: uuid.UUID, layer: Layer, source: idecor.Source, now: datetime) -> None:
    """Read the layer from IDECOR and store it, for a layer `request` marked loading.

    Runs outside any request. Does nothing when nobody asked for the layer, and discards the
    answer when, meanwhile, another fetch stored the layer or a request marked it again.
    """
    with tenant_session(municipality_id) as db:
        ctx = system_context(db, municipality_id)
        row = state(ctx, layer)
        if row is None or row.status != LOADING:
            return
        mark = row.last_used_at
        try:
            box = area_box(ctx)
        except ApiError as error:
            _fail(row, error)
            return

    try:
        _fetch_and_store(municipality_id, layer, source, now, box, mark)
    except Exception:
        # Anything else (a dropped connection, a statement timeout, an answer too large to
        # hold) would leave the layer loading: it fails, with the reason only in the log.
        logger.exception(
            "Fetching the map layer %s of municipality %s failed.", layer.key, municipality_id
        )
        _give_up(municipality_id, layer, mark)


def _lock_fetch(db: Session, municipality_id: uuid.UUID, layer: Layer) -> None:
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": _lock_key(municipality_id, layer, "fetch")},
    )


def _still_marked(row: MapLayer | None, mark: datetime | None) -> bool:
    return row is not None and row.status == LOADING and row.last_used_at == mark


def _fetch_and_store(
    municipality_id: uuid.UUID,
    layer: Layer,
    source: idecor.Source,
    now: datetime,
    box: idecor.Box,
    mark: datetime | None,
) -> None:
    try:
        answer: idecor.Answer | IdecorError = source.layer(layer.idecor_name, box)
    except IdecorError as error:
        answer = error

    with tenant_session(municipality_id) as db:
        _lock_fetch(db, municipality_id, layer)
        ctx = system_context(db, municipality_id)
        row = state(ctx, layer)
        if not _still_marked(row, mark):
            return
        try:
            if isinstance(answer, IdecorError):
                raise answer
            with db.begin_nested():
                count, size = _replace(ctx, layer, answer)
                make_room(ctx, size, replacing=layer.key)
        except (IdecorError, ApiError) as error:
            _fail(row, error)
            return
        row.status, row.error = READY, ""
        row.fetched_at, row.expires_at = now, now + TTL
        row.feature_count, row.bytes = count, size


def _give_up(municipality_id: uuid.UUID, layer: Layer, mark: datetime | None) -> None:
    """Mark failed, keeping the copy stored before, a layer a fetch could not finish."""
    with tenant_session(municipality_id) as db:
        _lock_fetch(db, municipality_id, layer)
        row = state(system_context(db, municipality_id), layer)
        if _still_marked(row, mark):
            # No message: it may say more than the browser should know, and it is logged.
            row.status, row.error = FAILED, ""


# Space


def make_room(ctx: RequestContext, incoming_bytes: int, replacing: str | None = None) -> None:
    """Delete the layers least recently used until `incoming_bytes` more fit in the limit.

    `replacing` is the layer the incoming copy replaces: it neither counts nor is deleted.
    A layer larger than the limit alone is refused before anything is deleted, and a limit
    of 0 refuses every layer.
    """
    settings = municipality_settings.find(ctx.db, ctx.municipality_id)
    limit_mb = settings.map_cache_limit_mb if settings else None
    if limit_mb is None:
        return
    limit = limit_mb * MEGABYTE
    if limit == 0 or incoming_bytes > limit:
        raise map_layer_too_large(incoming_bytes / MEGABYTE, limit_mb)
    others = ctx.db.scalars(
        select(MapLayer)
        .where(MapLayer.layer != replacing)
        .order_by(MapLayer.last_used_at.asc().nulls_first(), MapLayer.layer)
    ).all()
    total = incoming_bytes + sum(other.bytes for other in others)
    for other in others:
        if total <= limit:
            break
        ctx.db.execute(delete(MapLayerFeature).where(MapLayerFeature.layer == other.layer))
        ctx.db.delete(other)
        total -= other.bytes
    ctx.db.flush()
