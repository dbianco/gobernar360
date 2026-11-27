"""Fetching public layers on first use, keeping them 30 days, and the space they take."""

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import undefer

from gobernar360.core.db import get_engine, tenant_session
from gobernar360.core.errors import ApiError
from gobernar360.dashboards.maps import catalogue, layers
from gobernar360.dashboards.maps.models import MapLayer, MapLayerFeature
from gobernar360.platform.access import system_context
from gobernar360.platform.geo.idecor import Directory, IdecorError
from gobernar360.platform.geo.models import Zone
from gobernar360.platform.models import MunicipalitySettings
from tests.factories import admin_session, make_municipality
from tests.maps.fakes import DOCS_SAMPLES, SAMPLES, FakeSource
from tests.platform.geo.factories import make_zone, square

NOW = datetime(2026, 11, 27, 12, tzinfo=UTC)
SUBDIVISIONS = catalogue.find("subdivisiones")
ROADS = catalogue.find("rutas_provinciales")
KB = 1024
MB = layers.MEGABYTE
# Noetinger and the land around it, in degrees.
WEST, SOUTH, EAST, NORTH = -62.5, -32.5, -62.1, -32.2


def _municipality(name: str = "Noetinger"):
    municipality = make_municipality(name)
    make_zone(municipality, "Radio urbano", square(0, 0, 10, 4))
    return municipality


def _request(municipality, layer=SUBDIVISIONS, now=NOW) -> layers.Requested:
    with tenant_session(municipality.id) as db:
        return layers.request(system_context(db, municipality.id), layer, now)


def _load(municipality, layer=SUBDIVISIONS, source=None, now=NOW) -> FakeSource:
    source = source or FakeSource()
    assert _request(municipality, layer, now).started
    layers.fetch(municipality.id, layer, source, now)
    return source


def _row(municipality, key="subdivisiones") -> MapLayer | None:
    with admin_session() as session:
        return session.scalar(
            select(MapLayer).where(
                MapLayer.municipality_id == municipality.id, MapLayer.layer == key
            )
        )


def _features(municipality, key="subdivisiones") -> list[MapLayerFeature]:
    with admin_session() as session:
        return list(
            session.scalars(
                select(MapLayerFeature)
                .where(
                    MapLayerFeature.municipality_id == municipality.id,
                    MapLayerFeature.layer == key,
                )
                .options(undefer(MapLayerFeature.geometry))
                .order_by(MapLayerFeature.source_id)
            )
        )


def _size(municipality, key="subdivisiones") -> int:
    with admin_session() as session:
        return session.scalar(
            select(
                func.sum(
                    func.pg_column_size(MapLayerFeature.properties)
                    + func.pg_column_size(MapLayerFeature.geometry)
                )
            ).where(
                MapLayerFeature.municipality_id == municipality.id, MapLayerFeature.layer == key
            )
        )


def _positions(geometry) -> list[list[float]]:
    def walk(part):
        if isinstance(part[0], int | float):
            yield part
        else:
            for inner in part:
                yield from walk(inner)

    return list(walk(geometry["coordinates"]))


def _limit(municipality, megabytes: int | None) -> None:
    with admin_session() as session, session.begin():
        session.add(
            MunicipalitySettings(municipality_id=municipality.id, map_cache_limit_mb=megabytes)
        )


def _stored(municipality, key: str, size: int, used: datetime, status: str = "ready") -> None:
    """A layer stored earlier, with one feature, said to take `size` bytes."""
    with admin_session() as session, session.begin():
        session.add(
            MapLayer(
                municipality_id=municipality.id,
                layer=key,
                status=status,
                fetched_at=used,
                expires_at=used + layers.TTL,
                last_used_at=used,
                feature_count=1,
                bytes=size,
            )
        )
        session.add(
            MapLayerFeature(
                municipality_id=municipality.id,
                layer=key,
                source_id="1",
                properties={},
                geometry={"type": "Point", "coordinates": [-62.3, -32.36]},
            )
        )


def _make_room(municipality, incoming: int, replacing: str | None = None) -> None:
    with tenant_session(municipality.id) as db:
        layers.make_room(system_context(db, municipality.id), incoming, replacing)


def _kept(municipality) -> list[str]:
    with admin_session() as session:
        return list(
            session.scalars(
                select(MapLayer.layer)
                .where(MapLayer.municipality_id == municipality.id)
                .order_by(MapLayer.layer)
            )
        )


def _feature_layers(municipality) -> list[str]:
    with admin_session() as session:
        return list(
            session.scalars(
                select(MapLayerFeature.layer)
                .where(MapLayerFeature.municipality_id == municipality.id)
                .distinct()
                .order_by(MapLayerFeature.layer)
            )
        )


# Loading


def test_first_request_loads_and_stores_allowed_properties_only():
    municipality = _municipality()

    requested = _request(municipality)

    assert requested.started
    assert (requested.layer.status, requested.layer.last_used_at) == ("loading", NOW)
    assert _row(municipality).status == "loading"
    assert _features(municipality) == []

    source = FakeSource()
    layers.fetch(municipality.id, SUBDIVISIONS, source, NOW)

    assert [name for name, _ in source.asked] == ["expedientes"]
    row = _row(municipality)
    assert (row.status, row.error, row.feature_count) == ("ready", "", 1)
    assert (row.fetched_at, row.expires_at) == (NOW, NOW + timedelta(days=30))
    assert layers.TTL == timedelta(days=30)
    assert row.bytes == _size(municipality) > 0
    [feature] = _features(municipality)
    assert feature.source_id == "expedientes.440"
    assert feature.properties == {
        "file_number": "5694-000467/2025",
        "developer": "GRANJA 2",
        "stage": "Factibilidad",
        "lots": "30",
        "entered": "2025-09-04Z",
    }
    # In degrees, around Noetinger, from metres.
    assert feature.geometry["type"] == "MultiPolygon"
    for longitude, latitude in _positions(feature.geometry):
        assert WEST < longitude < EAST and SOUTH < latitude < NORTH


def test_state_is_the_stored_row_or_none():
    municipality = _municipality()
    with tenant_session(municipality.id) as db:
        assert layers.state(system_context(db, municipality.id), SUBDIVISIONS) is None

    _load(municipality)

    with tenant_session(municipality.id) as db:
        row = layers.state(system_context(db, municipality.id), SUBDIVISIONS)
        assert (row.layer, row.status) == ("subdivisiones", "ready")
        assert layers.state(system_context(db, municipality.id), ROADS) is None


def test_fresh_layer_is_not_fetched_again_and_last_used_moves():
    municipality = _municipality()
    _load(municipality)

    later = NOW + timedelta(days=29, hours=23)
    requested = _request(municipality, now=later)

    assert not requested.started
    assert (requested.layer.status, requested.layer.last_used_at) == ("ready", later)
    row = _row(municipality)
    assert (row.status, row.last_used_at, row.fetched_at) == ("ready", later, NOW)


def test_expired_layer_is_fetched_again():
    municipality = _municipality()
    _load(municipality)

    expiry = NOW + layers.TTL
    requested = _request(municipality, now=expiry)
    assert requested.started
    assert requested.layer.status == "loading"
    layers.fetch(municipality.id, SUBDIVISIONS, FakeSource(), expiry)

    row = _row(municipality)
    assert (row.status, row.fetched_at, row.expires_at) == ("ready", expiry, expiry + layers.TTL)
    # The new copy replaces the old one: never twice the same feature.
    assert [f.source_id for f in _features(municipality)] == ["expedientes.440"]
    assert row.feature_count == 1


def test_a_refetch_replaces_every_old_feature():
    municipality = _municipality()
    _load(municipality, ROADS)
    assert len(_features(municipality, ROADS.key)) == 2

    later = NOW + layers.TTL
    [first, _] = FakeSource().layer(ROADS.idecor_name, (0, 0, 1, 1)).features
    _load(municipality, ROADS, FakeSource({ROADS.idecor_name: [first]}), later)

    assert [f.source_id for f in _features(municipality, ROADS.key)] == [first["id"]]
    assert _row(municipality, ROADS.key).bytes == _size(municipality, ROADS.key)


def test_failed_fetch_keeps_the_old_copy_and_says_why():
    municipality = _municipality()
    _load(municipality)
    before = _row(municipality)

    later = NOW + layers.TTL + timedelta(days=1)
    _load(municipality, source=FakeSource(failure="IDECOR did not answer"), now=later)

    row = _row(municipality)
    assert (row.status, row.error) == ("failed", "IDECOR did not answer")
    assert (row.fetched_at, row.expires_at) == (NOW, NOW + layers.TTL)
    assert (row.feature_count, row.bytes) == (before.feature_count, before.bytes)
    assert [f.source_id for f in _features(municipality)] == ["expedientes.440"]

    # Asked again, it tries again, and a good answer clears the reason.
    _load(municipality, now=later + timedelta(minutes=1))
    row = _row(municipality)
    assert (row.status, row.error) == ("ready", "")


def test_failed_first_fetch_is_failed_not_ready():
    municipality = _municipality()

    _load(municipality, source=FakeSource(failure="the answer is not JSON"))

    row = _row(municipality)
    assert (row.status, row.error) == ("failed", "the answer is not JSON")
    assert (row.fetched_at, row.expires_at, row.feature_count, row.bytes) == (None, None, 0, 0)
    assert _features(municipality) == []


def test_an_unreadable_geometry_fails_the_fetch_and_keeps_the_old_copy():
    municipality = _municipality()
    _load(municipality)

    # A corner with one number.
    broken = {"type": "Polygon", "coordinates": [[[-62.3]]]}
    source = FakeSource({"expedientes": [{"id": "x", "geometry": broken}]}, srid=4326)
    _load(municipality, source=source, now=NOW + layers.TTL)

    row = _row(municipality)
    assert (row.status, row.error) == (
        "failed",
        "expedientes: IDECOR sent a geometry PostGIS cannot read.",
    )
    assert [f.source_id for f in _features(municipality)] == ["expedientes.440"]


def test_features_without_geometry_or_of_another_kind_are_skipped():
    municipality = _municipality()
    polygon = square(0, 0)
    features = [
        "not a feature",
        {"id": "a", "properties": {"nro_expediente": "1"}, "geometry": None},
        {"id": "b", "properties": {"nro_expediente": "2"}, "geometry": {"type": "Point"}},
        {
            "id": "c",
            "properties": {"nro_expediente": "3"},
            "geometry": {"type": "Point", "coordinates": [-62.3, -32.36]},
        },
        {
            "id": "d",
            "properties": {"nro_expediente": "4"},
            "geometry": {"type": "Polygon", "coordinates": [[[-62.3, "south"]]]},
        },
        {
            "id": "e",
            "properties": {"nro_expediente": "5"},
            "geometry": {"type": "Polygon", "coordinates": [[[-62.3, float("inf")]]]},
        },
        {"id": "f", "properties": {"nro_expediente": "6"}, "geometry": "Polygon"},
        {"id": "g", "properties": {"nro_expediente": "7"}, "geometry": polygon},
        {
            "id": "h",
            "properties": None,
            "geometry": {"type": "MultiPolygon", "coordinates": [polygon["coordinates"]]},
        },
        # Without an identifier of its own, it is known by its place in the answer.
        {"properties": {"id": 12, "nro_expediente": "9"}, "geometry": polygon},
        {"properties": {"nro_expediente": "10"}, "geometry": polygon},
    ]

    _load(municipality, source=FakeSource({"expedientes": features}, srid=4326))

    stored = _features(municipality)
    assert [(f.source_id, f.properties) for f in stored] == [
        ("10", {"file_number": "10"}),
        ("12", {"file_number": "9"}),
        ("g", {"file_number": "7"}),
        ("h", {}),
    ]
    assert stored[2].geometry == polygon
    assert _row(municipality).feature_count == 4


def test_a_layer_with_nothing_in_the_area_is_ready_and_empty():
    municipality = _municipality()
    fires = catalogue.find("area_quemada_2025")

    _load(municipality, fires)

    row = _row(municipality, fires.key)
    assert (row.status, row.feature_count, row.bytes) == ("ready", 0, 0)


def test_lines_and_points_are_kept_as_their_kind():
    municipality = _municipality()
    station = catalogue.find("cuartel_bomberos")

    _load(municipality, ROADS)
    _load(municipality, station)

    assert {f.geometry["type"] for f in _features(municipality, ROADS.key)} == {"MultiLineString"}
    [found] = _features(municipality, station.key)
    assert found.geometry["type"] == "MultiPoint"
    assert found.properties == {"name": "NOETINGER", "phone": "03472-470346"}


# One fetch at a time


def test_two_requests_start_one_fetch():
    municipality = _municipality()

    with ThreadPoolExecutor(1) as pool:
        with tenant_session(municipality.id) as db:
            first = layers.request(system_context(db, municipality.id), SUBDIVISIONS, NOW)
            second = pool.submit(_request, municipality, SUBDIVISIONS, NOW)
            # The second waits for the first one's transaction.
            with pytest.raises(TimeoutError):
                second.result(timeout=0.5)
        second = second.result(timeout=10)

    assert first.started and not second.started
    assert second.layer.status == "loading"
    source = FakeSource()
    layers.fetch(municipality.id, SUBDIVISIONS, source, NOW)
    layers.fetch(municipality.id, SUBDIVISIONS, source, NOW)
    assert len(source.asked) == 1
    assert len(_features(municipality)) == 1


def test_no_connection_is_held_while_idecor_answers():
    municipality = _municipality()
    assert _request(municipality).started
    held: list[int] = []

    class Watching(FakeSource):
        def layer(self, name, box):
            held.append(get_engine().pool.checkedout())
            return super().layer(name, box)

    layers.fetch(municipality.id, SUBDIVISIONS, Watching(), NOW)

    assert held == [0]
    assert _row(municipality).status == "ready"


def test_the_fetch_that_finishes_second_discards_its_answer():
    municipality = _municipality()
    assert _request(municipality).started
    meanwhile = FakeSource()

    class Slow(FakeSource):
        def layer(self, name, box):
            # Another fetch stores the layer while IDECOR answers this one.
            layers.fetch(municipality.id, SUBDIVISIONS, meanwhile, NOW)
            return super().layer(name, box)

    slow = Slow({"expedientes": []})
    layers.fetch(municipality.id, SUBDIVISIONS, slow, NOW)

    assert len(meanwhile.asked) == len(slow.asked) == 1
    assert (_row(municipality).status, _row(municipality).feature_count) == ("ready", 1)
    assert [f.source_id for f in _features(municipality)] == ["expedientes.440"]


def test_an_answer_for_a_layer_marked_again_meanwhile_is_discarded():
    municipality = _municipality()
    assert _request(municipality).started
    later = NOW + layers.LOADING_TIMEOUT + timedelta(seconds=1)

    class Slow(FakeSource):
        def layer(self, name, box):
            # So slow that a request takes the layer as left by a fetch that died.
            assert _request(municipality, now=later).started
            return super().layer(name, box)

    layers.fetch(municipality.id, SUBDIVISIONS, Slow(failure="late"), NOW)

    row = _row(municipality)
    assert (row.status, row.error, row.last_used_at) == ("loading", "", later)
    assert _features(municipality) == []
    # The fetch the second request started stores its answer.
    layers.fetch(municipality.id, SUBDIVISIONS, FakeSource(), later)
    assert _row(municipality).status == "ready"


def test_an_answer_is_stored_when_the_mark_did_not_change():
    municipality = _municipality()
    assert _request(municipality).started

    class Slow(FakeSource):
        def layer(self, name, box):
            # Another member asks meanwhile: the layer is being loaded, the mark stays.
            assert not _request(municipality, now=NOW + timedelta(minutes=1)).started
            return super().layer(name, box)

    layers.fetch(municipality.id, SUBDIVISIONS, Slow(), NOW)

    row = _row(municipality)
    assert (row.status, row.last_used_at, row.feature_count) == ("ready", NOW, 1)


def test_a_fetch_of_a_layer_nobody_asked_for_does_nothing():
    municipality = _municipality()
    source = FakeSource()

    layers.fetch(municipality.id, SUBDIVISIONS, source, NOW)

    assert source.asked == []
    assert _row(municipality) is None


def test_a_loading_layer_left_by_a_fetch_that_died_can_start_again():
    municipality = _municipality()
    assert _request(municipality).started
    assert layers.LOADING_TIMEOUT == timedelta(minutes=10)

    waiting = _request(municipality, now=NOW + layers.LOADING_TIMEOUT)
    assert not waiting.started
    assert waiting.layer.last_used_at == NOW

    later = NOW + layers.LOADING_TIMEOUT + timedelta(seconds=1)
    again = _request(municipality, now=later)
    assert again.started
    assert (again.layer.status, again.layer.last_used_at) == ("loading", later)


def test_a_fetch_that_breaks_unexpectedly_fails_keeps_the_old_copy_and_is_logged(caplog):
    municipality = _municipality()
    _load(municipality)
    before = _row(municipality)
    later = NOW + layers.TTL + timedelta(days=1)
    assert _request(municipality, now=later).started

    class Broken(FakeSource):
        def layer(self, name, box):
            raise RuntimeError("the connection to the database was dropped")

    with caplog.at_level(logging.ERROR, logger="gobernar360.dashboards.maps.layers"):
        layers.fetch(municipality.id, SUBDIVISIONS, Broken(), later)

    row = _row(municipality)
    assert (row.status, row.error, row.last_used_at) == ("failed", "", later)
    assert (row.fetched_at, row.expires_at) == (NOW, NOW + layers.TTL)
    assert (row.feature_count, row.bytes) == (before.feature_count, before.bytes)
    assert [f.source_id for f in _features(municipality)] == ["expedientes.440"]
    [record] = caplog.records
    assert record.getMessage() == (
        f"Fetching the map layer subdivisiones of municipality {municipality.id} failed."
    )
    assert record.exc_info[0] is RuntimeError


def test_a_fetch_that_breaks_while_storing_fails_and_rolls_the_store_back(monkeypatch):
    municipality = _municipality()
    _load(municipality)
    later = NOW + layers.TTL + timedelta(days=1)
    assert _request(municipality, now=later).started

    def run_out_of_memory(*args, **kwargs):
        raise MemoryError

    monkeypatch.setattr(layers, "make_room", run_out_of_memory)
    layers.fetch(municipality.id, SUBDIVISIONS, FakeSource({"expedientes": []}), later)

    row = _row(municipality)
    assert (row.status, row.error, row.feature_count) == ("failed", "", 1)
    assert [f.source_id for f in _features(municipality)] == ["expedientes.440"]


def test_a_broken_fetch_leaves_a_layer_marked_again_meanwhile_alone():
    municipality = _municipality()
    assert _request(municipality).started
    later = NOW + layers.LOADING_TIMEOUT + timedelta(seconds=1)

    class Broken(FakeSource):
        def layer(self, name, box):
            # A request takes the layer as left by a fetch that died, then this one breaks.
            assert _request(municipality, now=later).started
            raise RuntimeError("statement timeout")

    layers.fetch(municipality.id, SUBDIVISIONS, Broken(), NOW)

    row = _row(municipality)
    assert (row.status, row.error, row.last_used_at) == ("loading", "", later)


def test_a_fetch_touches_only_its_municipality():
    noetinger, saira = _municipality(), _municipality("Saira")
    _load(saira)

    _load(noetinger, source=FakeSource(failure="down"))

    assert (_row(saira).status, len(_features(saira))) == ("ready", 1)
    assert (_row(noetinger).status, _features(noetinger)) == ("failed", [])


# The area asked for


def _area(municipality):
    with tenant_session(municipality.id) as db:
        return layers.area_box(system_context(db, municipality.id))


def test_area_is_the_radius_widened_or_the_zones_or_an_error():
    municipality = make_municipality()

    with pytest.raises(ApiError) as raised:
        _area(municipality)
    assert (raised.value.status_code, raised.value.code, raised.value.message) == (
        409,
        "map_area_unknown",
        "The municipality has neither its urban radius nor zones: there is no area to ask for.",
    )

    make_zone(municipality, "Centro", square(0, 0, 2, 2))
    make_zone(municipality, "Norte", square(4, 6, 2, 2))
    retired = make_zone(municipality, "Lejos", square(50, 50))
    with admin_session() as session, session.begin():
        session.get(Zone, retired.id).retired_at = NOW
    # The envelope of the zones in use, 10 % larger.
    assert _area(municipality) == pytest.approx((-62.003, -32.004, -61.937, -31.916))

    make_zone(municipality, "RADIO URBANO", square(1, 1, 10, 4))
    assert _area(municipality) == pytest.approx((-61.995, -31.992, -61.885, -31.948))


def test_the_fetch_asks_for_the_area():
    municipality = _municipality()

    source = _load(municipality)

    [(_, box)] = source.asked
    assert box == pytest.approx((-62.005, -32.002, -61.895, -31.958))


def test_a_request_without_an_area_is_refused_and_stores_nothing():
    municipality = make_municipality()

    with pytest.raises(ApiError) as raised:
        _request(municipality)

    assert raised.value.code == "map_area_unknown"
    assert _row(municipality) is None


def test_a_fetch_whose_area_went_away_fails_and_says_why():
    municipality = _municipality()
    assert _request(municipality).started
    with admin_session() as session, session.begin():
        session.scalars(select(Zone)).one().retired_at = NOW

    layers.fetch(municipality.id, SUBDIVISIONS, FakeSource(), NOW)

    row = _row(municipality)
    assert (row.status, row.error) == (
        "failed",
        "The municipality has neither its urban radius nor zones: there is no area to ask for.",
    )


# Space


def test_limit_evicts_least_recently_used():
    municipality = _municipality()
    _limit(municipality, 1)
    _stored(municipality, "tierra_vacante", 600 * KB, NOW - timedelta(days=3))
    _stored(municipality, "cursos_agua", 300 * KB, NOW - timedelta(days=1))
    _stored(municipality, "ocupacion_suelo", 100 * KB, NOW - timedelta(days=2))

    _make_room(municipality, 300 * KB)
    assert _kept(municipality) == ["cursos_agua", "ocupacion_suelo"]
    assert _feature_layers(municipality) == ["cursos_agua", "ocupacion_suelo"]

    # What fits exactly evicts nothing.
    _make_room(municipality, MB - 400 * KB)
    assert _kept(municipality) == ["cursos_agua", "ocupacion_suelo"]

    _make_room(municipality, MB - 400 * KB + 1)
    assert _kept(municipality) == ["cursos_agua"]
    assert _feature_layers(municipality) == ["cursos_agua"]


def test_the_layer_being_replaced_does_not_count_and_is_not_evicted():
    municipality = _municipality()
    _limit(municipality, 1)
    _stored(municipality, "cursos_agua", 900 * KB, NOW - timedelta(days=3))
    _stored(municipality, "tierra_vacante", 100 * KB, NOW - timedelta(days=1))

    _make_room(municipality, 900 * KB, replacing="cursos_agua")

    assert _kept(municipality) == ["cursos_agua", "tierra_vacante"]


def test_without_a_limit_nothing_is_evicted():
    municipality = _municipality()
    _stored(municipality, "cursos_agua", 900 * MB, NOW - timedelta(days=3))

    _make_room(municipality, 900 * MB)
    _limit(municipality, None)
    _make_room(municipality, 900 * MB)

    assert _kept(municipality) == ["cursos_agua"]


def test_layer_above_the_limit_is_refused_and_nothing_is_deleted():
    municipality = _municipality()
    _limit(municipality, 1)
    _stored(municipality, "tierra_vacante", 600 * KB, NOW - timedelta(days=3))
    _stored(municipality, "cursos_agua", 300 * KB, NOW - timedelta(days=1))

    with pytest.raises(ApiError) as raised:
        _make_room(municipality, MB + 1)

    assert (raised.value.status_code, raised.value.code, raised.value.message) == (
        409,
        "map_layer_too_large",
        "The layer takes 1.0 MB, more than the 1 MB the municipality allows for stored layers.",
    )
    assert _kept(municipality) == ["cursos_agua", "tierra_vacante"]

    # As large as the limit, it fits once everything else is gone.
    _make_room(municipality, MB)
    assert _kept(municipality) == []


def test_a_fetch_too_large_is_failed_and_keeps_everything():
    municipality = _municipality()
    _load(municipality)
    _stored(municipality, "cursos_agua", 300 * KB, NOW - timedelta(days=1))
    _limit(municipality, 0)

    _load(municipality, now=NOW + layers.TTL)

    row = _row(municipality)
    assert row.status == "failed"
    assert row.error == (
        "The layer takes 0.0 MB, more than the 0 MB the municipality allows for stored layers."
    )
    assert _kept(municipality) == ["cursos_agua", "subdivisiones"]
    assert [f.source_id for f in _features(municipality)] == ["expedientes.440"]


def test_a_fetch_evicts_to_make_room():
    municipality = _municipality()
    _limit(municipality, 1)
    _stored(municipality, "cursos_agua", MB, NOW - timedelta(days=1))

    _load(municipality)

    assert _kept(municipality) == ["subdivisiones"]
    assert _row(municipality).status == "ready"


def test_limit_zero_refuses_everything():
    municipality = _municipality()
    _limit(municipality, 0)

    for size in (0, 1):
        with pytest.raises(ApiError) as raised:
            _make_room(municipality, size)
        assert raised.value.code == "map_layer_too_large"

    # Even a layer with nothing in the area.
    fires = catalogue.find("area_quemada_2025")
    _load(municipality, fires)
    assert _row(municipality, fires.key).status == "failed"


# Personal data

INVENTED = {
    "razon_social": "Agro Inventada SA",
    "correo": "alguien@example.com",
    "email": "otra@example.com",
    "telefono_contacto": "0351-4000000",
    "celular": "351 555 0000",
    "nroreceta": 77,
    "cuit": "20-12345678-6",
}
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"(?<![\d/-])0\d{2,4}[- ]\d{6,8}(?![\d/-])|(?<!\d)\d{3} \d{3} \d{4}(?!\d)")
PERSONAL_KEYS = ("razon_social", "nroreceta", "nro_cuenta", "cuit", "correo", "email", "celular")


def _sample(layer: catalogue.Layer):
    """The saved answer of a layer; one of another town when Noetinger's is empty."""
    for directory, prefix in ((SAMPLES, "noetinger"), (DOCS_SAMPLES, "noetinger")):
        try:
            answer = Directory(directory, prefix).layer(layer.idecor_name, (0, 0, 1, 1))
        except IdecorError:
            continue
        if answer.features:
            return answer
    return Directory(SAMPLES, "elsewhere").layer(layer.idecor_name, (0, 0, 1, 1))


def test_samples_keep_no_personal_data():
    files = [*SAMPLES.glob("*.json"), *DOCS_SAMPLES.glob("*.geojson"), *DOCS_SAMPLES.glob("*.json")]
    assert len(files) >= 20
    for file in files:
        for feature in json.loads(file.read_text())["features"]:
            properties = feature["properties"]
            assert not [k for k in properties if k.startswith(PERSONAL_KEYS)], file.name
            for key, value in properties.items():
                assert not EMAIL.search(str(value)), (file.name, key)
                # The fire station's own phone is published on purpose.
                if not (file.name.startswith("noetinger_cuarteles_bbvv") and key == "telefono"):
                    assert not PHONE.search(str(value)), (file.name, key)


@pytest.mark.parametrize("layer", catalogue.LAYERS, ids=lambda layer: layer.key)
def test_stored_properties_never_contain_personal_fields(layer):
    municipality = _municipality()
    answer = _sample(layer)
    features = [
        {**feature, "properties": {**feature["properties"], **INVENTED}}
        for feature in answer.features
    ]

    _load(municipality, layer, FakeSource({layer.idecor_name: features}, srid=answer.srid))

    stored = _features(municipality, layer.key)
    assert len(stored) == len(features) > 0
    for feature in stored:
        assert set(feature.properties) <= set(layer.properties)
        assert feature.properties
        for name, value in feature.properties.items():
            assert value not in INVENTED.values()
            assert not EMAIL.search(value)
            if (layer.key, name) != ("cuartel_bomberos", "phone"):
                assert not PHONE.search(value), (name, value)
