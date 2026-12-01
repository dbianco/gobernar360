from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from gobernar360.core.db import tenant_session
from gobernar360.dashboards.maps.models import MapLayer, MapLayerFeature, MapView
from gobernar360.platform.models import MunicipalitySettings
from tests.factories import admin_session, make_municipality, make_user

POINT = {"type": "Point", "coordinates": [-62.3, -32.4]}


def _rows(municipality, owner):
    return [
        MapLayer(
            municipality_id=municipality.id,
            layer="health",
            status="ready",
            fetched_at=datetime.now(UTC),
            feature_count=1,
            bytes=10,
        ),
        MapLayerFeature(
            municipality_id=municipality.id,
            layer="health",
            source_id="1",
            properties={"name": "Clinic"},
            geometry=POINT,
        ),
        MapView(
            municipality_id=municipality.id,
            owner_id=owner.id,
            name="My view",
            state={"layers": ["health"]},
            shared=False,
        ),
    ]


def test_tables_are_isolated_between_municipalities():
    first = make_municipality("Noetinger")
    second = make_municipality("Saira")
    owner = make_user()
    with admin_session() as session, session.begin():
        session.add_all(_rows(first, owner))
        session.add_all(_rows(second, owner))

    for municipality in (first, second):
        with tenant_session(municipality.id) as session:
            for model in (MapLayer, MapLayerFeature, MapView):
                rows = session.scalars(select(model)).all()
                assert [row.municipality_id for row in rows] == [municipality.id]
            feature = session.scalars(select(MapLayerFeature)).one()
            assert feature.geometry == POINT
            assert feature.properties == {"name": "Clinic"}


def test_a_layer_is_stored_once_per_municipality():
    municipality = make_municipality()
    with admin_session() as session, session.begin():
        session.add(MapLayer(municipality_id=municipality.id, layer="health", status="loading"))
    with pytest.raises(IntegrityError):
        with admin_session() as session, session.begin():
            session.add(MapLayer(municipality_id=municipality.id, layer="health", status="failed"))


def test_limit_cannot_be_negative():
    municipality = make_municipality()
    with admin_session() as session, session.begin():
        session.add(MunicipalitySettings(municipality_id=municipality.id, map_cache_limit_mb=0))
    with pytest.raises(IntegrityError):
        with admin_session() as session, session.begin():
            settings = session.scalars(select(MunicipalitySettings)).one()
            settings.map_cache_limit_mb = -1
