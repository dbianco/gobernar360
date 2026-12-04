"""The public facilities of the municipality's maps, as their official source publishes them."""

from datetime import date
from functools import partial

from sqlalchemy import func, select

from gobernar360.platform.access import RequestContext
from gobernar360.platform.geo.models import HEALTH, SCHOOLS, ReferenceFeature
from gobernar360.platform.geo.types import PRECISION
from gobernar360.platform.open_data.contract import (
    NUMBER,
    STRING,
    DatasetColumn,
    DatasetContent,
    DatasetDefinition,
)
from gobernar360.platform.open_data.vocabulary import EVENTUAL

SOURCE = "IDECOR, Infraestructura de Datos Espaciales de la Provincia de Córdoba"


def _query(
    layer: str, properties: tuple[str, ...], ctx: RequestContext, today: date
) -> DatasetContent:
    point = ReferenceFeature.location
    rows = ctx.db.execute(
        select(
            ReferenceFeature.name,
            ReferenceFeature.properties,
            func.ST_Y(point),
            func.ST_X(point),
            ReferenceFeature.imported_at,
        )
        .where(ReferenceFeature.layer == layer)
        .order_by(ReferenceFeature.name, ReferenceFeature.source_id)
    ).all()
    return DatasetContent(
        rows=[
            (
                name,
                *(kept.get(key) for key in properties),
                round(latitude, PRECISION),
                round(longitude, PRECISION),
            )
            for name, kept, latitude, longitude, _ in rows
        ],
        modified=max((imported_at for *_, imported_at in rows), default=None),
    )


def _official(name: str, description: str) -> DatasetColumn:
    return DatasetColumn(name, STRING, description, official=True)


ADDRESS = _official("domicilio", "Domicilio, como lo escribe la fuente.")
SECTOR = _official("sector", "De quién depende: estatal, privado, municipal...")
PLACE = (
    DatasetColumn("latitud", NUMBER, "Latitud en WGS 84.", units="Grados", count=False),
    DatasetColumn("longitud", NUMBER, "Longitud en WGS 84.", units="Grados", count=False),
)

HEALTH_DATASET = DatasetDefinition(
    key="establecimientos-de-salud",
    title="Establecimientos de salud",
    description="Hospitales y centros de salud dentro del radio urbano, con su ubicación, según "
    "la fuente oficial de la Provincia.",
    themes=("HEAL",),
    periodicity=EVENTUAL,
    keywords=("salud", "hospitales", "centros de salud", "equipamiento"),
    source=SOURCE,
    external=True,
    columns=(
        _official("nombre", "Nombre del establecimiento."),
        _official("tipo", "Qué atención da."),
        ADDRESS,
        SECTOR,
        *PLACE,
    ),
    query=partial(_query, HEALTH, ("type", "address", "sector")),
)

SCHOOLS_DATASET = DatasetDefinition(
    key="establecimientos-educativos",
    title="Establecimientos educativos",
    description="Escuelas, jardines e institutos dentro del radio urbano, con su ubicación, según "
    "la fuente oficial de la Provincia.",
    themes=("EDUC",),
    periodicity=EVENTUAL,
    keywords=("educación", "escuelas", "equipamiento"),
    source=SOURCE,
    external=True,
    columns=(
        _official("nombre", "Nombre del establecimiento."),
        _official("nivel", "Modalidad y nivel que dicta."),
        ADDRESS,
        SECTOR,
        *PLACE,
    ),
    query=partial(_query, SCHOOLS, ("level", "address", "sector")),
)
