import json
import re
from pathlib import Path

import pytest

from gobernar360.dashboards.maps import catalogue

SAMPLES = Path(__file__).resolve().parents[3] / "docs" / "idecor" / "samples"
PERSONAL = ("razon_social", "correo_est", "celular_es", "nroreceta", "email", "mail", "cuit")


def test_every_layer_has_group_title_and_property_labels():
    keys = [layer.key for layer in catalogue.LAYERS]
    assert len(keys) == len(set(keys))
    for layer in catalogue.LAYERS:
        assert layer.title.strip(), layer.key
        assert layer.group.strip(), layer.key
        assert layer.idecor_name, layer.key
        assert layer.kind in ("point", "line", "polygon")
        assert layer.source_note.strip(), layer.key
        for name, rule in layer.properties.items():
            assert rule.label.strip(), (layer.key, name)
            assert rule.sources, (layer.key, name)


def test_the_catalogue_is_the_one_of_the_design():
    assert {layer.key for layer in catalogue.LAYERS} == {
        "tierra_vacante",
        "ocupacion_suelo",
        "subdivisiones",
        "rutas_provinciales",
        "rutas_regionales",
        "cursos_agua",
        "consorcios_canaleros",
        "unidades_gestion_hidrica",
        "cuartel_bomberos",
        "zonas_riesgo_incendio",
        "area_quemada_2025",
        "area_quemada_2026",
        "recetas_fitosanitarias",
        "health",
        "schools",
    }
    reference = {layer.key for layer in catalogue.LAYERS if layer.reference}
    assert reference == {"health", "schools"}


def test_find():
    assert catalogue.find("cursos_agua").idecor_name == "cursos_agua"
    assert catalogue.find("nothing") is None


def test_no_allow_list_names_personal_data():
    for layer in catalogue.LAYERS:
        for rule in layer.properties.values():
            for source in rule.sources:
                assert not any(word in source.lower() for word in PERSONAL), (layer.key, source)
        if layer.key != "cuartel_bomberos":
            assert not any(
                re.search(r"(^|_)(tel\w*|cel\w*|mail|correo\w*|productor\w*|razon)(_|$)", source)
                for rule in layer.properties.values()
                for source in rule.sources
            ), layer.key


def test_keep_drops_everything_not_listed():
    raw = {
        "razon_social": "Agro SA",
        "correo_est": "a@b.com",
        "celular_es": "351",
        "nroreceta": "77",
    }
    prescriptions = {
        "estado": "Vigente",
        "tipo_aplicacion": "Terrestre",
        "cultivo": "Soja",
        "tratamiento": "Barbecho",
        "posible_aplicacion": "Si",
        "sup_unidad_de_uso": 12.5,
    }
    kept = catalogue.keep(catalogue.find("recetas_fitosanitarias"), {**raw, **prescriptions})
    assert set(kept) == {"status", "application", "crop", "treatment", "possible", "area"}
    assert list(kept.values()) == ["Vigente", "Terrestre", "Soja", "Barbecho", "Si", "12.5"]
    for layer in catalogue.LAYERS:
        assert not set(raw) & {s for r in layer.properties.values() for s in r.sources}
        assert not set(catalogue.keep(layer, raw))

    subdivision = catalogue.keep(
        catalogue.find("subdivisiones"),
        {**raw, "nro_expediente": "1", "desarrollista": "X", "cant_lotes": 4},
    )
    assert list(subdivision.values()) == ["1", "X", "4"]


def test_keep_the_fire_station_keeps_name_and_phone_only():
    kept = catalogue.keep(
        catalogue.find("cuartel_bomberos"),
        {"nombre": "Bomberos", "telefono": "03472", "presidente": "Ana", "correo": "a@b"},
    )
    assert list(kept.values()) == ["Bomberos", "03472"]


def test_keep_reads_the_sample_of_each_reference_layer():
    health = json.loads((SAMPLES / "noetinger_Centros_Salud.geojson").read_text())
    kept = catalogue.keep(catalogue.find("health"), health["features"][0]["properties"])
    assert kept
    assert "codigo_sisa" not in {
        s for r in catalogue.find("health").properties.values() for s in r.sources
    }


def test_keep_first_source_with_a_value_wins():
    layer = catalogue.find("health")
    assert list(catalogue.keep(layer, {"categoria": "", "tipo": "CAPS"}).values()) == ["CAPS"]
    assert list(catalogue.keep(layer, {"categoria": "Hospital", "tipo": "CAPS"}).values()) == [
        "Hospital"
    ]


def test_keep_trims_and_drops_empty():
    layer = catalogue.find("cursos_agua")
    name = next(iter(layer.properties))
    source = layer.properties[name].sources[0]
    assert catalogue.keep(layer, {source: "x" * 301})[name] == "x" * 300
    assert catalogue.keep(layer, {source: "x" * 300})[name] == "x" * 300
    for empty in ("", "   ", None):
        assert catalogue.keep(layer, {source: empty}) == {}
    assert catalogue.keep(layer, {source: "  Arroyo  "})[name] == "Arroyo"


@pytest.mark.parametrize("layer", catalogue.LAYERS, ids=lambda layer: layer.key)
def test_property_names_are_plain_identifiers(layer):
    for name in layer.properties:
        assert re.fullmatch(r"[a-z_]+", name)
