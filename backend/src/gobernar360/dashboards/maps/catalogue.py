"""The layers the maps dashboard offers, and the only properties kept of each.

Layers are public, but some carry personal data (producers' names, businesses' contact data).
Every layer lists what is kept; `keep` drops the rest on arrival, so it never reaches the
browser or our database. Spanish titles and labels are what people read.

Property names come from the IDECOR answers saved under `docs/idecor/samples` where there is
one (health and schools); for the others they are those named in the design, and the ones
marked "unverified" in `source_note` could not be checked against a real answer.
"""

from dataclasses import dataclass, field
from typing import Any, Literal

MAX_PROPERTY = 300


@dataclass(frozen=True)
class PropertyRule:
    """A property kept: what people read, and which source properties feed it (the first
    with a value wins)."""

    label: str
    sources: tuple[str, ...]


@dataclass(frozen=True)
class Layer:
    key: str
    idecor_name: str
    title: str
    group: str
    kind: Literal["point", "line", "polygon"]
    properties: dict[str, PropertyRule] = field(default_factory=dict)
    source_note: str = ""
    # Imported by `import-idecor` into `geo_reference_features`, with no expiry.
    reference: bool = False


def _rules(**rules: tuple[str, tuple[str, ...]] | tuple[str, str]) -> dict[str, PropertyRule]:
    return {
        name: PropertyRule(label, (sources,) if isinstance(sources, str) else sources)
        for name, (label, sources) in rules.items()
    }


_VERIFIED_NOTE = "IDECOR; the properties checked against the answer for Noetinger"
_UNVERIFIED_NOTE = "IDECOR; the properties are those of the design (unverified against an answer)"

LAYERS: tuple[Layer, ...] = (
    Layer(
        "tierra_vacante",
        "prom_baldiom_manzana_2022",
        "Tierra urbana vacante 2022",
        "Urbanismo",
        "polygon",
        _rules(
            vacant_share=("Tierra vacante (%)", "prom_baldiom_2022"),
            built_parcels=("Parcelas edificadas", "parcelas_edificadas"),
            vacant_parcels=("Parcelas baldías", "parcelas_baldias"),
            parcels=("Parcelas", "n_parcelas"),
        ),
        "IDECOR, Tierra Urbana Vacante 2022. " + _UNVERIFIED_NOTE,
    ),
    Layer(
        "ocupacion_suelo",
        "perc_edif_2022",
        "Factor de ocupación por manzana 2022",
        "Urbanismo",
        "polygon",
        _rules(
            occupation=("Factor de ocupación (%)", "perc_edif_2022"),
            built_parcels=("Parcelas edificadas", "parcelas_edificadas"),
            parcels=("Parcelas", "n_parcelas"),
        ),
        "IDECOR, Ocupación del Suelo Urbano 2022. " + _UNVERIFIED_NOTE,
    ),
    Layer(
        "subdivisiones",
        "expedientes",
        "Loteos en trámite",
        "Urbanismo",
        "polygon",
        _rules(
            file_number=("Expediente", "nro_expediente"),
            developer=("Desarrollista", "desarrollista"),
            stage=("Etapa vigente", "etapa_vigente"),
            lots=("Cantidad de lotes", "cant_lotes"),
            entered=("Ingreso", "ingreso"),
        ),
        "IDECOR, Parcelario: Expedientes en MEUL. The owner's name (razon_social) is dropped. "
        + _UNVERIFIED_NOTE,
    ),
    Layer(
        "rutas_provinciales",
        "red_vial_provincial",
        "Red vial provincial",
        "Vialidad",
        "line",
        _rules(
            name=("Nombre", "fna"),
            surface=("Superficie", "rst"),
            category=("Categoría", "hct"),
        ),
        "IDECOR, Vialidad: Red Provincial. " + _UNVERIFIED_NOTE,
    ),
    Layer(
        "rutas_regionales",
        "regionales",
        "Red vial regional",
        "Vialidad",
        "line",
        _rules(
            name=("Nombre", "fna"),
            surface=("Superficie", "rst"),
            category=("Categoría", "hct"),
        ),
        "IDECOR, Vialidad: Regionales. " + _UNVERIFIED_NOTE,
    ),
    Layer(
        "cursos_agua",
        "cursos_agua",
        "Cursos de agua",
        "Agua",
        "line",
        _rules(name=("Nombre", "nombre")),
        "IDECOR, Hidrografía: Cursos de Agua. " + _UNVERIFIED_NOTE,
    ),
    Layer(
        "consorcios_canaleros",
        "consorcios_canaleros",
        "Consorcios canaleros",
        "Agua",
        "polygon",
        _rules(name=("Nombre", "nombre")),
        "IDECOR, Hidrografía: Consorcios Canaleros. " + _UNVERIFIED_NOTE,
    ),
    Layer(
        "unidades_gestion_hidrica",
        "unidades_gestion_hidrica",
        "Unidades de gestión hídrica",
        "Agua",
        "polygon",
        _rules(name=("Nombre", "nombre")),
        "IDECOR, Hidrografía: Unidades de Gestión Hídrica. " + _UNVERIFIED_NOTE,
    ),
    Layer(
        "cuartel_bomberos",
        "cuarteles_bbvv",
        "Cuartel de bomberos voluntarios",
        "Emergencias",
        "point",
        _rules(name=("Nombre", "nombre"), phone=("Teléfono", "telefono")),
        "IDECOR, Bomberos Voluntarios: Cuarteles. Only the station's name and phone are kept. "
        + _UNVERIFIED_NOTE,
    ),
    Layer(
        "zonas_riesgo_incendio",
        "zonas_riesgo_cuarteles",
        "Zonas de riesgo de incendio",
        "Emergencias",
        "polygon",
        _rules(risk=("Riesgo", "riesgo"), name=("Cuartel", "nombre")),
        "IDECOR, Bomberos Voluntarios: Zonificación de Riesgo de Incendio. " + _UNVERIFIED_NOTE,
    ),
    Layer(
        "area_quemada_2025",
        "area_quemada_2025",
        "Áreas quemadas 2025",
        "Ambiente",
        "polygon",
        _rules(date=("Fecha", "fecha"), area=("Superficie (ha)", "superficie")),
        "IDECOR, Áreas Afectadas por Incendios 2025. Empty for Noetinger. " + _UNVERIFIED_NOTE,
    ),
    Layer(
        "area_quemada_2026",
        "area_quemada_2026",
        "Áreas quemadas 2026",
        "Ambiente",
        "polygon",
        _rules(date=("Fecha", "fecha"), area=("Superficie (ha)", "superficie")),
        "IDECOR, Áreas Afectadas por Incendios 2026. Empty for Noetinger. " + _UNVERIFIED_NOTE,
    ),
    Layer(
        "recetas_fitosanitarias",
        "recetas_fitosanitarias_2025",
        "Recetas fitosanitarias 2025/2026",
        "Ambiente",
        "polygon",
        _rules(
            status=("Estado", "estado"),
            application=("Tipo de aplicación", "tipo_aplicacion"),
            crop=("Cultivo", "cultivo"),
            treatment=("Tratamiento", "tratamiento"),
            possible=("Posible aplicación", "posible_aplicacion"),
            area=("Superficie de la unidad de uso", "sup_unidad_de_uso"),
        ),
        "IDECOR, Recetas Fitosanitarias campaña 2025/2026. The producer (razon_social), the "
        "prescription number and contact data are dropped. " + _UNVERIFIED_NOTE,
    ),
    Layer(
        "health",
        "Centros_Salud",
        "Centros de salud",
        "Salud y educación",
        "point",
        _rules(
            type=("Tipo", ("categoria", "tipo")),
            address=("Domicilio", "domicilio"),
            sector=("Dependencia", "dependencia"),
        ),
        "IDECOR, Centros de Salud. " + _VERIFIED_NOTE,
        reference=True,
    ),
    Layer(
        "schools",
        "establecimientos_educativos",
        "Establecimientos educativos",
        "Salud y educación",
        "point",
        _rules(
            level=("Nivel", "nivel"),
            address=("Domicilio", "est_domicilio"),
            sector=("Sector", "est_sector"),
        ),
        "IDECOR, Establecimientos Educativos. " + _VERIFIED_NOTE,
        reference=True,
    ),
)

_BY_KEY = {layer.key: layer for layer in LAYERS}


def find(key: str) -> Layer | None:
    return _BY_KEY.get(key)


def keep(layer: Layer, raw: dict[str, Any]) -> dict[str, str]:
    """What is kept of one feature's properties: only those the layer lists, as text of at
    most 300 characters, and none that is empty."""
    kept: dict[str, str] = {}
    for name, rule in layer.properties.items():
        for source in rule.sources:
            value = raw.get(source)
            text = "" if value is None else str(value).strip()
            if text:
                kept[name] = text[:MAX_PROPERTY]
                break
    return kept
