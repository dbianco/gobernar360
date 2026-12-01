"""Purging stored layers that expired long ago."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from gobernar360.cli import app
from gobernar360.dashboards.maps import purge
from gobernar360.dashboards.maps.models import MapLayer, MapLayerFeature
from tests.factories import admin_session, make_municipality
from tests.maps.test_layers import _stored

NOW = datetime(2026, 11, 27, 12, tzinfo=UTC)


def _expired(municipality, key: str, days: float, status: str = "ready") -> None:
    """A stored layer whose copy expired `days` days before NOW."""
    _stored(municipality, key, 10, NOW, status)
    with admin_session() as session, session.begin():
        row = session.scalar(
            select(MapLayer).where(
                MapLayer.municipality_id == municipality.id, MapLayer.layer == key
            )
        )
        row.expires_at = NOW - timedelta(days=days)


def _kept(municipality) -> set[str]:
    with admin_session() as session:
        return set(
            session.scalars(
                select(MapLayer.layer).where(MapLayer.municipality_id == municipality.id)
            )
        )


def test_purge_deletes_only_layers_expired_over_30_days():
    municipality, other = make_municipality(), make_municipality("Saira")
    _expired(municipality, "subdivisiones", 31)
    _expired(municipality, "rutas", 30)
    _expired(municipality, "hidrografia", 1)
    _expired(other, "subdivisiones", 100, status="failed")
    _stored(municipality, "manzanas", 10, NOW)
    with admin_session() as session, session.begin():
        # A layer still loading for the first time has no expiry at all.
        session.add(
            MapLayer(
                municipality_id=municipality.id,
                layer="parcelas",
                status="loading",
                last_used_at=NOW,
            )
        )

    with admin_session() as session, session.begin():
        deleted = purge.run(session, NOW)

    assert deleted == 2
    assert _kept(municipality) == {"rutas", "hidrografia", "manzanas", "parcelas"}
    assert _kept(other) == set()
    with admin_session() as session:
        stored = set(
            session.execute(select(MapLayerFeature.municipality_id, MapLayerFeature.layer))
        )
    assert (municipality.id, "subdivisiones") not in stored
    assert (other.id, "subdivisiones") not in stored
    assert (municipality.id, "rutas") in stored


def test_purge_with_nothing_to_delete():
    with admin_session() as session, session.begin():
        assert purge.run(session, NOW) == 0


def test_purge_command_reports_what_it_deleted():
    from typer.testing import CliRunner

    municipality = make_municipality()
    _expired(municipality, "subdivisiones", 400)

    result = CliRunner().invoke(app, ["purge-map-layers"])

    assert result.exit_code == 0, result.output
    assert "Stored map layers deleted: 1." in result.output
    assert _kept(municipality) == set()
