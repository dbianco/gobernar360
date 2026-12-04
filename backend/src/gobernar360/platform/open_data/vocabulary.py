"""The closed lists of the national metadata profile (Perfil de Aplicación Nacional de
Metadatos para Datos Abiertos), with the names people are shown.

`tests/platform/test_open_data_profile.py` checks them against the profile's own files, in
docs/standards/schemas/ar-metadata-profile.
"""

from dataclasses import dataclass

THEME_TAXONOMY_URL = "https://datos.gob.ar/superThemeTaxonomy.json"
PROFILE_VERSION = "1.1"

THEMES = {
    "AGRI": "Agroganadería, pesca y forestación",
    "ECON": "Economía y finanzas",
    "EDUC": "Educación, cultura y deportes",
    "ENER": "Energía",
    "ENVI": "Medio ambiente",
    "GOVE": "Gobierno y sector público",
    "HEAL": "Salud",
    "INTR": "Asuntos internacionales",
    "JUST": "Justicia, seguridad y legales",
    "REGI": "Regiones y ciudades",
    "SOCI": "Población y sociedad",
    "TECH": "Ciencia y tecnología",
    "TRAN": "Transporte",
}

MONTHLY = "R/P1M"
EVENTUAL = "eventual"
PERIODICITIES = {
    "R/P10Y": "Cada diez años",
    "R/P4Y": "Cada cuatro años",
    "R/P3Y": "Cada tres años",
    "R/P2Y": "Cada dos años",
    "R/P1Y": "Anualmente",
    "R/P6M": "Cada medio año",
    "R/P4M": "Cuatrimestralmente",
    "R/P3M": "Trimestralmente",
    "R/P2M": "Bimestralmente",
    MONTHLY: "Mensualmente",
    "R/P0.5M": "Cada 15 días",
    "R/P0.33M": "Tres veces por mes",
    "R/P1W": "Semanalmente",
    "R/P0.5W": "Dos veces a la semana",
    "R/P0.33W": "Tres veces a la semana",
    "R/P1D": "Diariamente",
    "R/PT1H": "Cada hora",
    "R/PT1S": "Continuamente actualizado",
    EVENTUAL: "Eventual",
}


@dataclass(frozen=True)
class License:
    name: str
    url: str


# Those opendefinition.org recommends for data. The first is what the national guide for
# provinces and localities recommends; the Province of Córdoba uses ODC-PDDL.
DEFAULT_LICENSE = "CC-BY-4.0"
LICENSES = {
    DEFAULT_LICENSE: License(
        "Creative Commons Attribution 4.0", "https://creativecommons.org/licenses/by/4.0/"
    ),
    "CC-BY-SA-4.0": License(
        "Creative Commons Attribution Share-Alike 4.0",
        "https://creativecommons.org/licenses/by-sa/4.0/",
    ),
    "CC0-1.0": License(
        "Creative Commons CCZero", "https://creativecommons.org/publicdomain/zero/1.0/"
    ),
    "ODC-BY-1.0": License(
        "Open Data Commons Attribution License 1.0", "https://opendatacommons.org/licenses/by/1-0/"
    ),
    "ODC-ODbL-1.0": License(
        "Open Data Commons Open Database License 1.0",
        "https://opendatacommons.org/licenses/odbl/1-0/",
    ),
    "ODC-PDDL-1.0": License(
        "Open Data Commons Public Domain Dedication and Licence 1.0",
        "https://opendatacommons.org/licenses/pddl/1-0/",
    ),
}
