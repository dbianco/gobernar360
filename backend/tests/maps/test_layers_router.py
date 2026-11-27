"""The layers routes: the catalogue with its states, loading on demand, and the features."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from gobernar360.core.config import Settings
from gobernar360.dashboards.maps import catalogue, layers, layers_router
from gobernar360.dashboards.maps.models import MapLayer
from gobernar360.platform.clock import get_now
from gobernar360.platform.geo import backgrounds
from gobernar360.platform.geo.models import ReferenceFeature
from gobernar360.platform.models import MunicipalitySettings
from tests.factories import (
    admin_session,
    login,
    make_membership,
    make_municipality,
    make_user,
)
from tests.maps.fakes import FakeSource
from tests.platform.geo.factories import ADMIN, admin_of, make_zone, point, square

BASE = "/api/dashboards/maps"
NOW = datetime(2026, 11, 27, 12, tzinfo=UTC)
WORLD = "-180,-90,180,90"
SUBDIVISIONS = "subdivisiones"


def _setup(client, source=None, now=NOW, zone=True):
    """An administrator of a municipality with the maps dashboard and an urban radius."""
    municipality = admin_of(None, ADMIN, "maps")
    if zone:
        make_zone(municipality, "Radio urbano", square(0, 0, 10, 4))
    login(client, ADMIN)
    source = source or FakeSource()
    client.app.dependency_overrides[layers_router.get_idecor_source] = lambda: source
    client.app.dependency_overrides[get_now] = lambda: now
    return municipality, source


def _states(client) -> dict[str, dict]:
    response = client.get(f"{BASE}/layers")
    assert response.status_code == 200, response.text
    return {item["key"]: item for item in response.json()}


def _features(client, key=SUBDIVISIONS, bbox=WORLD):
    return client.get(f"{BASE}/layers/{key}/features", params={"bbox": bbox})


def _row(municipality, key=SUBDIVISIONS) -> MapLayer | None:
    with admin_session() as session:
        return session.scalar(
            select(MapLayer).where(
                MapLayer.municipality_id == municipality.id, MapLayer.layer == key
            )
        )


def _facility(municipality, name="Hospital", layer="health", x=0.5, y=0.5):
    with admin_session() as session, session.begin():
        session.add(
            ReferenceFeature(
                municipality_id=municipality.id,
                layer=layer,
                name=name,
                source_id=name,
                location=point(x, y),
                properties={"address": "San Martín 1"},
                source_url="https://idecor.test",
                imported_at=NOW,
            )
        )


# The catalogue and its states


def test_catalogue_is_listed_with_states(client):
    municipality, _ = _setup(client)

    states = _states(client)

    assert list(states) == [layer.key for layer in catalogue.LAYERS]
    assert states[SUBDIVISIONS] == {
        "key": SUBDIVISIONS,
        "title": "Loteos en trámite",
        "group": "Urbanismo",
        "kind": "polygon",
        "status": "not_loaded",
        "stale": False,
        "fetched_at": None,
        "error_code": None,
        "feature_count": 0,
    }
    assert {s["status"] for s in states.values()} == {"not_loaded"}
    assert _row(municipality) is None


def test_load_starts_and_then_features_are_served(client):
    municipality, source = _setup(client)

    response = client.post(f"{BASE}/layers/{SUBDIVISIONS}/load")

    # The test client runs the background job before it returns.
    assert response.status_code == 202
    assert response.json()["status"] == "loading"
    assert [name for name, _ in source.asked] == ["expedientes"]
    state = _states(client)[SUBDIVISIONS]
    assert (state["status"], state["stale"], state["feature_count"]) == ("ready", False, 1)
    assert state["fetched_at"] == NOW.isoformat().replace("+00:00", "Z")
    body = _features(client).json()
    assert body["truncated"] is False
    [feature] = body["features"]
    assert feature["properties"]["developer"] == "GRANJA 2"
    assert feature["geometry"]["type"] == "MultiPolygon"
    assert feature["id"]
    # Reading changes nothing and fetches nothing.
    _states(client)
    _features(client)
    assert len(source.asked) == 1


def test_background_job_sees_the_committed_loading_row(client):
    seen = []

    class Watching(FakeSource):
        def layer(self, name, box):
            seen.append(_row(municipality).status)
            return super().layer(name, box)

    municipality, _ = _setup(client, Watching())
    client.post(f"{BASE}/layers/{SUBDIVISIONS}/load")

    assert seen == ["loading"]
    assert _row(municipality).status == "ready"


def test_load_of_a_fresh_or_loading_layer_does_not_fetch_again(client):
    municipality, source = _setup(client)
    client.post(f"{BASE}/layers/{SUBDIVISIONS}/load")

    again = client.post(f"{BASE}/layers/{SUBDIVISIONS}/load")

    assert again.status_code == 200
    assert again.json()["status"] == "ready"
    assert len(source.asked) == 1
    with admin_session() as session, session.begin():
        row = session.scalar(select(MapLayer))
        row.status, row.last_used_at = "loading", NOW
    still = client.post(f"{BASE}/layers/{SUBDIVISIONS}/load")
    assert (still.status_code, still.json()["status"]) == (202, "loading")
    assert len(source.asked) == 1


def test_unknown_layer_is_404(client):
    _setup(client)

    for call in (
        client.post(f"{BASE}/layers/nothing/load"),
        client.get(f"{BASE}/layers/nothing/features", params={"bbox": WORLD}),
    ):
        assert call.status_code == 404
        assert call.json()["error"]["code"] == "not_found"


def test_load_without_an_area_is_refused(client):
    _, source = _setup(client, zone=False)

    response = client.post(f"{BASE}/layers/{SUBDIVISIONS}/load")

    assert source.asked == []
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "map_area_unknown"


def test_features_with_a_bad_box_are_refused(client):
    _setup(client)

    assert _features(client, bbox="1,2").status_code == 422


def test_stale_copy_is_served_with_stale_true(client):
    municipality, _ = _setup(client)
    client.post(f"{BASE}/layers/{SUBDIVISIONS}/load")
    client.app.dependency_overrides[get_now] = lambda: NOW + timedelta(days=31)

    state = _states(client)[SUBDIVISIONS]

    assert (state["status"], state["stale"]) == ("ready", True)
    assert len(_features(client).json()["features"]) == 1


def test_failed_layer_gives_a_code_never_the_raw_error(client):
    municipality, source = _setup(client, FakeSource(failure="secret internal detail"))

    client.post(f"{BASE}/layers/{SUBDIVISIONS}/load")

    state = _states(client)[SUBDIVISIONS]
    assert (state["status"], state["error_code"]) == ("failed", "source_unavailable")
    assert "error" not in state
    assert "secret" not in str(state)
    # A failed layer is fetched again when asked for, and polling never starts a fetch.
    _states(client)
    assert len(source.asked) == 1
    client.post(f"{BASE}/layers/{SUBDIVISIONS}/load")
    assert len(source.asked) == 2


def test_failed_with_an_old_copy_is_stale(client):
    municipality, _ = _setup(client)
    client.post(f"{BASE}/layers/{SUBDIVISIONS}/load")
    with admin_session() as session, session.begin():
        row = session.scalar(select(MapLayer))
        row.status, row.error = "failed", "down"

    state = _states(client)[SUBDIVISIONS]

    assert (state["status"], state["stale"]) == ("failed", True)
    assert len(_features(client).json()["features"]) == 1


def _left_loading(municipality, marked):
    """The layer stays loading, as a fetch lost with its process leaves it; the reason of an
    earlier failure, if any, stays as `request` leaves it."""
    with admin_session() as session, session.begin():
        row = session.scalar(select(MapLayer).where(MapLayer.municipality_id == municipality.id))
        row.status, row.last_used_at = "loading", marked


def test_a_layer_left_loading_too_long_is_listed_as_failed_and_loads_again(client):
    municipality, source = _setup(client)
    client.post(f"{BASE}/layers/{SUBDIVISIONS}/load")
    _left_loading(municipality, NOW - layers.LOADING_TIMEOUT - timedelta(seconds=1))

    state = _states(client)[SUBDIVISIONS]

    assert (state["status"], state["error_code"], state["stale"]) == ("failed", "unknown", True)
    # Listing it writes nothing.
    assert _row(municipality).status == "loading"
    # Chosen again, it is fetched again.
    again = client.post(f"{BASE}/layers/{SUBDIVISIONS}/load")
    assert (again.status_code, again.json()["status"]) == (202, "loading")
    assert len(source.asked) == 2
    assert _states(client)[SUBDIVISIONS]["status"] == "ready"


def test_a_first_load_left_loading_too_long_is_failed_with_nothing_stale(client):
    municipality, _ = _setup(client, FakeSource(failure="down"))
    client.post(f"{BASE}/layers/{SUBDIVISIONS}/load")
    assert _row(municipality).error == "down"
    _left_loading(municipality, NOW - layers.LOADING_TIMEOUT - timedelta(seconds=1))

    state = _states(client)[SUBDIVISIONS]

    assert (state["status"], state["error_code"], state["stale"]) == ("failed", "unknown", False)


def test_a_layer_loading_for_less_than_the_timeout_is_still_loading(client):
    municipality, _ = _setup(client)
    client.post(f"{BASE}/layers/{SUBDIVISIONS}/load")
    _left_loading(municipality, NOW - layers.LOADING_TIMEOUT)

    state = _states(client)[SUBDIVISIONS]

    assert (state["status"], state["error_code"], state["stale"]) == ("loading", None, False)


@pytest.mark.parametrize(
    ("stored", "code"),
    [
        ("", "unknown"),
        ("IDECOR did not answer for expedientes after 4 attempts: boom", "source_unavailable"),
        ("the answer is not JSON", "source_unavailable"),
        (
            "The municipality has neither its urban radius nor zones: there is no area to ask for.",
            "area_unknown",
        ),
        (
            "The layer takes 3.0 MB, more than the 1 MB the municipality allows for stored layers.",
            "too_large",
        ),
    ],
)
def test_error_code_of_a_stored_failure(stored, code):
    assert layers_router.error_code(stored) == code


def test_error_code_of_real_failures():
    from gobernar360.core.errors import map_area_unknown, map_layer_too_large

    assert layers_router.error_code(str(map_area_unknown())) == "area_unknown"
    assert layers_router.error_code(str(map_layer_too_large(3.0, 1))) == "too_large"


def test_features_are_capped_and_flagged(client):
    many = [
        {
            "type": "Feature",
            "id": f"f{n}",
            "properties": {"nombre": f"Cuartel {n}"},
            "geometry": {"type": "Point", "coordinates": [3600000 + n, 6400000]},
        }
        for n in range(1001)
    ]
    _setup(client, FakeSource(features={"cuarteles_bbvv": many}, srid=22174))
    client.post(f"{BASE}/layers/cuartel_bomberos/load")

    body = _features(client, "cuartel_bomberos").json()

    assert (len(body["features"]), body["truncated"]) == (1000, True)


def test_features_are_those_inside_the_box(client):
    _setup(client)
    client.post(f"{BASE}/layers/{SUBDIVISIONS}/load")

    assert len(_features(client, bbox="-62.5,-32.5,-62.1,-32.2").json()["features"]) == 1
    assert _features(client, bbox="10,10,11,11").json()["features"] == []


# Health and schools


def test_health_and_schools_are_listed_and_served(client):
    municipality, source = _setup(client)
    assert _states(client)["health"]["status"] == "not_loaded"
    _facility(municipality, "Hospital")
    _facility(municipality, "Escuela", layer="schools")

    states = _states(client)

    assert (states["health"]["status"], states["health"]["feature_count"]) == ("ready", 1)
    assert states["health"]["stale"] is False
    assert states["health"]["fetched_at"] == NOW.isoformat().replace("+00:00", "Z")
    assert states["schools"]["feature_count"] == 1
    [feature] = _features(client, "health").json()["features"]
    assert feature["properties"] == {"name": "Hospital", "address": "San Martín 1"}
    assert feature["geometry"]["type"] == "Point"
    [school] = _features(client, "schools").json()["features"]
    assert school["properties"]["name"] == "Escuela"
    assert _features(client, "health", bbox="10,10,11,11").json()["features"] == []
    # They come from the import, not from IDECOR on demand.
    response = client.post(f"{BASE}/layers/health/load")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"
    assert source.asked == []


def test_reference_features_are_capped(client):
    municipality, _ = _setup(client)
    for n in range(1001):
        _facility(municipality, f"H{n:04}")

    body = _features(client, "health").json()

    assert (len(body["features"]), body["truncated"]) == (1000, True)


# Backgrounds


def _settings(municipality, **fields):
    with admin_session() as session, session.begin():
        row = session.scalar(
            select(MunicipalitySettings).where(
                MunicipalitySettings.municipality_id == municipality.id
            )
        )
        if row is None:
            session.add(MunicipalitySettings(municipality_id=municipality.id, **fields))
        else:
            for name, value in fields.items():
                setattr(row, name, value)


def _background_keys(client) -> list[str]:
    response = client.get(f"{BASE}/backgrounds")
    assert response.status_code == 200, response.text
    return [b["key"] for b in response.json()]


def test_backgrounds_offered_are_those_usable_without_or_with_the_key(client):
    municipality, _ = _setup(client)
    free = [b.key for b in backgrounds.BACKGROUNDS if not b.provider]

    assert _background_keys(client) == free

    _settings(municipality, map_api_key="abc")
    every = [b.key for b in backgrounds.BACKGROUNDS]
    # One key per municipality: it serves whichever provider the background in use needs.
    assert _background_keys(client) == every

    _settings(municipality, conae_layer="Localidades:Cordoba_Noetinger_2023")
    keys = _background_keys(client)
    assert keys == [*every, "satellite"]
    [satellite] = [b for b in client.get(f"{BASE}/backgrounds").json() if b["key"] == "satellite"]
    assert "Noetinger_2023" in satellite["url"]
    assert set(satellite) == {
        "key",
        "url",
        "attribution",
        "max_zoom",
        "provider",
        "tile_size",
        "zoom_offset",
        "cors",
    }


def test_satellite_without_key_is_offered_with_its_layer(client):
    municipality, _ = _setup(client)
    _settings(municipality, conae_layer="Localidades:Cordoba_Noetinger_2023")

    keys = _background_keys(client)

    assert "satellite" in keys
    assert "cycle" not in keys


# Access and isolation


def test_requires_grant_on_maps(client):
    municipality = make_municipality()
    make_zone(municipality, "Radio urbano", square(0, 0, 10, 4))
    make_membership(make_user("no@noetinger.test"), municipality, grants={"projects": "viewer"})
    make_membership(make_user("yes@noetinger.test"), municipality, grants={"maps": "viewer"})
    client.app.dependency_overrides[layers_router.get_idecor_source] = lambda: FakeSource()

    login(client, "no@noetinger.test")
    for call in (
        client.get(f"{BASE}/layers"),
        client.get(f"{BASE}/layers/{SUBDIVISIONS}/features", params={"bbox": WORLD}),
        client.get(f"{BASE}/backgrounds"),
        client.post(f"{BASE}/layers/{SUBDIVISIONS}/load"),
    ):
        assert call.status_code == 403
    login(client, "yes@noetinger.test")
    assert client.get(f"{BASE}/layers").status_code == 200
    assert client.get(f"{BASE}/backgrounds").status_code == 200
    assert client.post(f"{BASE}/layers/{SUBDIVISIONS}/load").status_code == 202


def test_layers_of_other_municipality_are_not_seen(client):
    other = make_municipality("Other")
    make_zone(other, "Radio urbano", square(0, 0, 10, 4))
    _facility(other, "Hospital")
    with admin_session() as session, session.begin():
        session.add(
            MapLayer(municipality_id=other.id, layer=SUBDIVISIONS, status="ready", feature_count=9)
        )
    _setup(client)

    states = _states(client)

    assert states[SUBDIVISIONS]["status"] == "not_loaded"
    assert states["health"]["status"] == "not_loaded"
    assert _features(client, "health").json()["features"] == []


# The source


def test_idecor_mode_is_live_by_default_and_fake_reads_the_samples(monkeypatch):
    assert Settings().idecor_mode == "live"
    monkeypatch.setattr(layers_router.get_settings(), "idecor_mode", "fake")

    source = layers_router.get_idecor_source()

    answer = source.layer("expedientes", (0, 0, 1, 1))
    assert len(answer.features) == 1
    assert answer.srid == 22174


def test_live_mode_reads_idecor(monkeypatch):
    from gobernar360.platform.geo import idecor

    monkeypatch.setattr(layers_router.get_settings(), "idecor_mode", "live")

    assert isinstance(layers_router.get_idecor_source(), idecor.Wfs)


def test_fake_mode_answers_every_kind_of_request_from_the_saved_samples(monkeypatch):
    monkeypatch.setattr(layers_router.get_settings(), "idecor_mode", "fake")
    source = layers_router.get_idecor_source()
    box = (0, 0, 1, 1)

    assert source.radius("any").features
    # Health centres are not among the maps' samples: they come from the import's.
    assert source.facilities("Centros_Salud", box).features
    assert source.layer("Centros_Salud", box).features
