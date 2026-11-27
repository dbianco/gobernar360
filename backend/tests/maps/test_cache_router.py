"""The space stored layers take: reading it, deleting layers and setting the limit."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from gobernar360.dashboards.maps import catalogue
from gobernar360.dashboards.maps.models import MapLayer, MapLayerFeature
from gobernar360.platform.audit import AuditLog
from gobernar360.platform.models import MunicipalitySettings
from tests.factories import admin_session, login, make_membership, make_municipality, make_user
from tests.maps.test_layers import _stored
from tests.platform.geo.factories import ADMIN, admin_of

CACHE = "/api/dashboards/maps/cache"
NOW = datetime(2026, 11, 27, 12, tzinfo=UTC)


def _counts(municipality) -> tuple[int, int]:
    with admin_session() as session:
        layers = session.scalar(
            select(func.count())
            .select_from(MapLayer)
            .where(MapLayer.municipality_id == municipality.id)
        )
        features = session.scalar(
            select(func.count())
            .select_from(MapLayerFeature)
            .where(MapLayerFeature.municipality_id == municipality.id)
        )
    return layers, features


def _audit(municipality, action="delete") -> list[AuditLog]:
    with admin_session() as session:
        return list(
            session.scalars(
                select(AuditLog).where(
                    AuditLog.municipality_id == municipality.id,
                    AuditLog.entity_type == "map_layers",
                    AuditLog.action == action,
                )
            )
        )


def test_cache_reports_bytes_per_layer_and_total(client):
    municipality = admin_of(None, ADMIN, "maps")
    _stored(municipality, "subdivisiones", 3000, NOW - timedelta(days=2))
    _stored(municipality, "rutas", 1000, NOW - timedelta(days=1), status="failed")
    with admin_session() as session, session.begin():
        session.add(MunicipalitySettings(municipality_id=municipality.id, map_cache_limit_mb=50))
    login(client, ADMIN)

    body = client.get(CACHE).json()

    assert body["total_bytes"] == 4000
    assert body["limit_mb"] == 50
    by_key = {layer["key"]: layer for layer in body["layers"]}
    assert set(by_key) == {"subdivisiones", "rutas"}
    first = by_key["subdivisiones"]
    assert first["title"] == catalogue.find("subdivisiones").title
    assert (first["feature_count"], first["bytes"], first["status"]) == (1, 3000, "ready")
    assert first["fetched_at"].startswith("2026-11-25T12:00")
    assert first["expires_at"].startswith("2026-12-25T12:00")
    assert first["last_used_at"].startswith("2026-11-25T12:00")
    assert by_key["rutas"]["status"] == "failed"
    # The least recently used layer is the first to go, so it comes first.
    assert [layer["key"] for layer in body["layers"]] == ["subdivisiones", "rutas"]


def test_cache_without_a_limit_or_layers(client):
    admin_of(None, ADMIN, "maps")
    login(client, ADMIN)

    assert client.get(CACHE).json() == {"total_bytes": 0, "limit_mb": None, "layers": []}


def test_admin_deletes_one_layer_and_all(client):
    municipality = admin_of(None, ADMIN, "maps")
    for key in ("subdivisiones", "rutas", "hidrografia"):
        _stored(municipality, key, 100, NOW)
    login(client, ADMIN)

    assert client.delete(f"{CACHE}/rutas").status_code == 204
    assert _counts(municipality) == (2, 2)
    assert len(_audit(municipality)) == 1

    assert client.delete(CACHE).status_code == 204
    assert _counts(municipality) == (0, 0)
    assert len(_audit(municipality)) == 3
    assert client.get(CACHE).json()["layers"] == []


def test_deleting_a_layer_that_is_not_stored_is_not_found(client):
    admin_of(None, ADMIN, "maps")
    login(client, ADMIN)

    assert client.delete(f"{CACHE}/rutas").status_code == 404
    assert client.delete(f"{CACHE}/nothing").status_code == 404


def test_viewer_cannot_read_or_delete_cache(client):
    municipality = make_municipality()
    make_membership(make_user("viewer@noetinger.test"), municipality, grants={"maps": "viewer"})
    _stored(municipality, "rutas", 100, NOW)
    login(client, "viewer@noetinger.test")

    assert client.get(CACHE).status_code == 403
    assert client.delete(f"{CACHE}/rutas").status_code == 403
    assert client.delete(CACHE).status_code == 403
    assert _counts(municipality) == (1, 1)


def test_cache_never_lists_other_municipality(client):
    municipality = admin_of(None, ADMIN, "maps")
    other = make_municipality("Saira")
    _stored(other, "rutas", 900, NOW)
    login(client, ADMIN)

    assert client.get(CACHE).json()["total_bytes"] == 0
    assert client.delete(f"{CACHE}/rutas").status_code == 404
    assert client.delete(CACHE).status_code == 204
    assert _counts(other) == (1, 1)
    assert _counts(municipality) == (0, 0)


def test_limit_is_saved_and_cleared_with_null(client):
    admin_of(None, ADMIN, "maps")
    login(client, ADMIN)
    url = "/api/admin/settings/map-layers"

    saved = client.put(url, json={"map_cache_limit_mb": 25})
    assert (saved.status_code, saved.json()["map_cache_limit_mb"]) == (200, 25)
    assert client.get("/api/admin/settings").json()["map_cache_limit_mb"] == 25
    assert client.get(CACHE).json()["limit_mb"] == 25

    cleared = client.put(url, json={"map_cache_limit_mb": None})
    assert cleared.json()["map_cache_limit_mb"] is None

    assert client.put(url, json={"map_cache_limit_mb": 0}).json()["map_cache_limit_mb"] == 0
    assert client.put(url, json={"map_cache_limit_mb": 100000}).status_code == 200


def test_limit_is_validated(client):
    admin_of(None, ADMIN, "maps")
    login(client, ADMIN)
    url = "/api/admin/settings/map-layers"

    for bad in (-1, 100001, 1.5, "10", True):
        assert client.put(url, json={"map_cache_limit_mb": bad}).status_code == 422, bad
    assert client.put(url, json={}).status_code == 422
    assert client.put(url, json={"map_cache_limit_mb": 1, "other": 1}).status_code == 422


def test_limit_is_audited_and_leaves_the_rest_alone(client):
    municipality = admin_of(None, ADMIN, "maps")
    login(client, ADMIN)
    client.put("/api/admin/settings", json={"notification_emails": ["a@b.test"]})

    client.put("/api/admin/settings/map-layers", json={"map_cache_limit_mb": 7})

    settings = client.get("/api/admin/settings").json()
    assert (settings["notification_emails"], settings["map_cache_limit_mb"]) == (["a@b.test"], 7)
    with admin_session() as session:
        entries = session.scalars(
            select(AuditLog).where(
                AuditLog.municipality_id == municipality.id,
                AuditLog.entity_type == "municipality_settings",
            )
        ).all()
    assert {"map_cache_limit_mb": 7} in [entry.changes for entry in entries]
