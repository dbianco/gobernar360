"""The classifications a municipality can start from, to change afterwards as it needs.

They follow the shape of the national Manual de Clasificaciones Presupuestarias (purpose and
function, object of expense, source of funding). Only the first levels have entries: the
codes and names below them, the areas, the programmes and the sources are each
municipality's, and a file brings them. Written from general knowledge of the manual: check them
against its current edition (docs/superpowers/specs/2026-12-04-budget-dashboard-design.md).
"""

from gobernar360.dashboards.budget.models import (
    ADMINISTRATIVE,
    EXPENSE,
    FUNCTIONAL,
    RESOURCE,
    Category,
    Classification,
)
from gobernar360.platform.access import RequestContext
from gobernar360.platform.tenant_crud import create_entity

PURPOSES = (
    ("1", "Administración gubernamental", "01"),
    ("2", "Servicios de defensa y seguridad", "03"),
    # Health, education, housing and social protection are different functions for COFOG,
    # so the purposes that hold several have none: it goes on their functions.
    ("3", "Servicios sociales", None),
    ("4", "Servicios económicos", None),
    ("5", "Deuda pública", "01"),
)
OBJECTS = (
    ("1", "Gastos en personal"),
    ("2", "Bienes de consumo"),
    ("3", "Servicios no personales"),
    ("4", "Bienes de uso"),
    ("5", "Transferencias"),
    ("6", "Activos financieros"),
    ("7", "Servicio de la deuda y disminución de otros pasivos"),
    ("8", "Otros gastos"),
    ("9", "Gastos figurativos"),
)
# Name, concept, level, what it applies to, entries (code, name, COFOG division).
MODEL = (
    ("Área", ADMINISTRATIVE, 1, EXPENSE, ()),
    ("Programa", "programme", 1, EXPENSE, ()),
    ("Finalidad", FUNCTIONAL, 1, EXPENSE, PURPOSES),
    ("Función", FUNCTIONAL, 2, EXPENSE, ()),
    (
        "Objeto del gasto",
        "object",
        1,
        EXPENSE,
        tuple((code, name, None) for code, name in OBJECTS),
    ),
    ("Fuente de financiamiento", "funding", 1, "both", ()),
    ("Rubro de recursos", "revenue", 1, RESOURCE, ()),
)


def create_model(ctx: RequestContext) -> None:
    for position, (name, concept, level, applies_to, entries) in enumerate(MODEL):
        fields = {"name": name, "concept": concept, "level": level, "applies_to": applies_to}
        classification = create_entity(ctx, Classification(**fields, position=position), fields)
        for code, entry, cofog in entries:
            values = {"code": code, "name": entry, "cofog": cofog}
            create_entity(
                ctx,
                Category(classification_id=classification.id, **values),
                values | {"classification_id": str(classification.id)},
            )
