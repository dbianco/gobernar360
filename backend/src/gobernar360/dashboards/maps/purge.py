"""Deleting stored layers that nobody has renewed for a long time."""

from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from gobernar360.dashboards.maps.models import MapLayer, MapLayerFeature

# How long after its copy expired a layer is kept before it is deleted.
GRACE = timedelta(days=30)


def run(db: Session, now: datetime) -> int:
    """Delete, in every municipality, the layers expired for more than 30 days; how many.

    Needs a session that sees every municipality (the owner role): row-level security would
    otherwise show none. Layers that never had a copy (no expiry) are left alone.
    """
    keys = db.execute(
        select(MapLayer.municipality_id, MapLayer.layer).where(
            MapLayer.expires_at.is_not(None), MapLayer.expires_at < now - GRACE
        )
    ).all()
    for municipality_id, layer in keys:
        db.execute(
            delete(MapLayerFeature).where(
                MapLayerFeature.municipality_id == municipality_id, MapLayerFeature.layer == layer
            )
        )
        db.execute(
            delete(MapLayer).where(
                MapLayer.municipality_id == municipality_id, MapLayer.layer == layer
            )
        )
    return len(keys)
