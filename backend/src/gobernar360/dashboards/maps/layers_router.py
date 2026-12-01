"""The layers of the maps dashboard: their states, asking for one, and what each has in view.

Reading a state or the features never fetches anything: only `POST .../load` does, once
`layers.request` has marked the layer loading and that has been committed.
"""

import uuid
from collections.abc import Callable, Iterator
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from gobernar360.core.config import get_settings
from gobernar360.core.errors import map_area_unknown, not_found
from gobernar360.dashboards.maps import catalogue, layers
from gobernar360.dashboards.maps.access import Viewer
from gobernar360.dashboards.maps.catalogue import Layer
from gobernar360.dashboards.maps.models import MapLayer, MapLayerFeature
from gobernar360.platform import municipality_settings
from gobernar360.platform.clock import Now
from gobernar360.platform.geo import backgrounds, idecor
from gobernar360.platform.geo.background_router import BackgroundOut
from gobernar360.platform.geo.features import parse_area
from gobernar360.platform.geo.models import ReferenceFeature
from gobernar360.platform.geo.reference_router import MAX_FEATURES, features_in

router = APIRouter(tags=["maps"])

Status = Literal["not_loaded", "loading", "ready", "failed"]
ErrorCode = Literal["source_unavailable", "too_large", "area_unknown", "unknown"]

# Where the answers of `IDECOR_MODE=fake` are: those asked for the maps, then health and schools.
_BACKEND = Path(__file__).resolve().parents[4]
_SAMPLES = (
    _BACKEND / "tests" / "maps" / "samples",
    _BACKEND.parent / "docs" / "idecor" / "samples",
)
_SAMPLES_PREFIX = "noetinger"


class _SavedSource:
    """IDECOR without the network: the saved answers for Noetinger."""

    def __init__(self) -> None:
        self._directories = [idecor.Directory(path, _SAMPLES_PREFIX) for path in _SAMPLES]

    def radius(self, key: str) -> idecor.Answer:
        return self._directories[-1].radius(key)

    def facilities(self, layer: str, box: idecor.Box) -> idecor.Answer:
        return self.layer(layer, box)

    def layer(self, name: str, box: idecor.Box) -> idecor.Answer:
        try:
            return self._directories[0].layer(name, box)
        except idecor.IdecorError:
            return self._directories[-1].layer(name, box)


def get_idecor_source() -> idecor.Source:
    """Where layers are read from; tests put a fake behind this."""
    return _SavedSource() if get_settings().idecor_mode == "fake" else idecor.Wfs()


Source = Annotated[idecor.Source, Depends(get_idecor_source)]


def after_commit() -> Iterator[list[Callable[[], None]]]:
    """Jobs to run once the request's transaction has committed.

    FastAPI's background tasks run before the dependencies that yield are closed, so before
    `get_db` commits and a job would not see what the request flushed. This dependency has to
    come before the one that opens the transaction in a route's parameters: they are closed
    in reverse order. A request that fails runs nothing.
    """
    jobs: list[Callable[[], None]] = []
    yield jobs
    for job in jobs:
        job()


AfterCommit = Annotated[list[Callable[[], None]], Depends(after_commit)]


class LayerStateOut(BaseModel):
    key: str
    title: str
    group: str
    kind: str
    status: Status
    # The copy is past its expiry, or the last fetch failed and what is kept is older.
    stale: bool
    fetched_at: datetime | None
    # Why the last fetch failed; the texts are the web app's.
    error_code: ErrorCode | None
    feature_count: int


class FeatureOut(BaseModel):
    id: str
    properties: dict[str, str]
    geometry: dict[str, Any]


class FeaturesOut(BaseModel):
    features: list[FeatureOut]
    # There are more inside the area than can be sent.
    truncated: bool


def error_code(stored: str) -> ErrorCode:
    """A stable code for the failure `layers.fetch` stored. Its text is English for whoever
    reads the database and never goes to the browser.

    A fetch fails only because the area is unknown, the copy is too large, or IDECOR did not
    give a usable answer (whatever its message); a failure with no message is `unknown`.
    """
    if not stored:
        return "unknown"
    if stored == map_area_unknown().message:
        return "area_unknown"
    if stored.startswith("The layer takes ") and "stored layers" in stored:
        return "too_large"
    return "source_unavailable"


def _stale(row: MapLayer, status: Status, now: datetime) -> bool:
    if row.fetched_at is None:
        return False
    return status == layers.FAILED or row.expires_at is None or row.expires_at <= now


def _error_code(row: MapLayer, stuck: bool) -> ErrorCode | None:
    # A layer left loading may still hold the reason of an earlier failure: not this one's.
    if stuck:
        return "unknown"
    return error_code(row.error) if row.status == layers.FAILED else None


def _state(layer: Layer, row: MapLayer | None, now: datetime) -> LayerStateOut:
    shown: dict[str, Any] = {
        "key": layer.key,
        "title": layer.title,
        "group": layer.group,
        "kind": layer.kind,
    }
    if row is None:
        return LayerStateOut(
            **shown,
            status="not_loaded",
            stale=False,
            fetched_at=None,
            error_code=None,
            feature_count=0,
        )
    # A layer left loading is shown failed, without writing: reading stays side-effect free.
    stuck = layers.stuck(row, now)
    status = layers.FAILED if stuck else row.status
    return LayerStateOut(
        **shown,
        status=status,
        stale=_stale(row, status, now),
        fetched_at=row.fetched_at,
        error_code=_error_code(row, stuck),
        feature_count=row.feature_count,
    )


def _imported(db: Session) -> dict[str, tuple[int, datetime]]:
    """What the import brought for health and schools: how many, and when."""
    rows = db.execute(
        select(
            ReferenceFeature.layer, func.count(), func.max(ReferenceFeature.imported_at)
        ).group_by(ReferenceFeature.layer)
    )
    return {layer: (count, imported_at) for layer, count, imported_at in rows}


def _imported_state(layer: Layer, found: tuple[int, datetime] | None) -> LayerStateOut:
    # Imported by `import-idecor` with no expiry: there is a copy or there is not.
    shown = {"key": layer.key, "title": layer.title, "group": layer.group, "kind": layer.kind}
    if found is None:
        return LayerStateOut(
            **shown,
            status="not_loaded",
            stale=False,
            fetched_at=None,
            error_code=None,
            feature_count=0,
        )
    count, imported_at = found
    return LayerStateOut(
        **shown,
        status="ready",
        stale=False,
        fetched_at=imported_at,
        error_code=None,
        feature_count=count,
    )


def _known(key: str) -> Layer:
    layer = catalogue.find(key)
    if layer is None:
        raise not_found("The layer does not exist.")
    return layer


@router.get("/layers")
def list_layers(ctx: Viewer, now: Now) -> list[LayerStateOut]:
    """Every layer of the catalogue and where its copy stands."""
    rows = {row.layer: row for row in ctx.db.scalars(select(MapLayer))}
    imported = _imported(ctx.db)
    return [
        _imported_state(layer, imported.get(layer.key))
        if layer.reference
        else _state(layer, rows.get(layer.key), now)
        for layer in catalogue.LAYERS
    ]


@router.post("/layers/{key}/load", status_code=202)
def load_layer(
    key: str, later: AfterCommit, ctx: Viewer, now: Now, source: Source, response: Response
) -> LayerStateOut:
    """Ask for a layer: a fresh copy is used, otherwise it is fetched after answering.

    The answer says `loading` (202) while a fetch is under way; the page asks for the states
    again until it is not.
    """
    layer = _known(key)
    if layer.reference:
        response.status_code = 200
        return _imported_state(layer, _imported(ctx.db).get(layer.key))
    requested = layers.request(ctx, layer, now)
    if requested.started:
        later.append(partial(layers.fetch, ctx.municipality_id, layer, source, now))
    if requested.layer.status != layers.LOADING:
        response.status_code = 200
    return _state(layer, requested.layer, now)


@router.get("/layers/{key}/features")
def layer_features(key: str, ctx: Viewer, bbox: str) -> FeaturesOut:
    """What a layer has inside the visible area (`bbox`: west,south,east,north), at most
    1000 features."""
    layer = _known(key)
    area = parse_area(bbox)
    if layer.reference:
        found = features_in(ctx.db, layer.key, area)
        return FeaturesOut(
            features=[
                FeatureOut(
                    id=str(feature.id),
                    properties={"name": feature.name, **feature.properties},
                    geometry=feature.geometry,
                )
                for feature in found.features
            ],
            truncated=found.truncated,
        )
    rows = ctx.db.execute(
        select(MapLayerFeature.id, MapLayerFeature.properties, MapLayerFeature.geometry)
        .where(
            MapLayerFeature.layer == layer.key,
            func.ST_Intersects(MapLayerFeature.geometry, area.envelope()),
        )
        .order_by(MapLayerFeature.source_id, MapLayerFeature.id)
        .limit(MAX_FEATURES + 1)
    )
    found = [
        FeatureOut(id=str(id_), properties=properties, geometry=geometry)
        for id_, properties, geometry in rows
    ]
    return FeaturesOut(features=found[:MAX_FEATURES], truncated=len(found) > MAX_FEATURES)


def usable_backgrounds(db: Session, municipality_id: uuid.UUID) -> list[backgrounds.Background]:
    """The backgrounds the municipality can use: those that need no key, those whose provider
    it has a key for, and its satellite image when it has one."""
    row = municipality_settings.find(db, municipality_id)
    has_key = bool(row and row.map_api_key)
    return [
        background
        for background in backgrounds.offered(row.conae_layer if row else None)
        if has_key or not background.provider
    ]


@router.get("/backgrounds")
def list_backgrounds(ctx: Viewer) -> list[BackgroundOut]:
    """The backgrounds the municipality can use (see `usable_backgrounds`)."""
    return [
        BackgroundOut.model_validate(background)
        for background in usable_backgrounds(ctx.db, ctx.municipality_id)
    ]
