"""The files this dashboard loads: its people, with how they work."""

from gobernar360.dashboards.economic.models import EconomicPerson
from gobernar360.platform.imports.contract import Problem
from gobernar360.platform.imports.reader import Cell, cell_text
from gobernar360.platform.imports.values import read_choice
from gobernar360.platform.people_import import OwnField, people_entity
from gobernar360.platform.texts import text

UNKNOWN = "unknown"
# How files say it; the first word is the one people are shown.
STATUS_WORDS = {
    "employed": ("ocupado", "ocupada", "empleado", "empleada", "en relacion de dependencia"),
    "self_employed": ("cuentapropista", "por cuenta propia", "autonomo", "monotributista"),
    "unemployed": ("desocupado", "desocupada", "desempleado", "desempleada"),
    "student": ("estudiante",),
    "retired": ("jubilado", "jubilada", "pensionado", "pensionada"),
    "other": ("otra", "otro", "ama de casa"),
    UNKNOWN: ("sin datos", "no sabe", "desconocido", "desconocida"),
}
MAX_OCCUPATION = 200


def _occupation(cell: Cell) -> str | None:
    value = cell_text(cell).strip()
    if len(value) > MAX_OCCUPATION:
        raise Problem("too_long", limit=MAX_OCCUPATION)
    return value or None


PEOPLE = people_entity(
    EconomicPerson,
    text("imports.people.economic"),
    (
        OwnField(
            "employment_status",
            text("imports.people.fields.employment_status"),
            lambda cell: read_choice(cell, STATUS_WORDS),
            show=lambda value: STATUS_WORDS[value][0],
            aliases=("situacion laboral", "condicion laboral", "ocupacion laboral"),
            empty=UNKNOWN,
            example="ocupado",
        ),
        OwnField(
            "occupation",
            text("imports.people.fields.occupation"),
            _occupation,
            aliases=("oficio", "profesion", "rubro"),
            example="Electricista",
        ),
    ),
)
