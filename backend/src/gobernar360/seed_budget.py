"""Demo budget: last year's, executed whole, and this year's, loaded up to last month.

Every line and amount is made up. The amounts are worked out from each line's own code and
not at random, so the same day always gives the same budget.
"""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from gobernar360.dashboards.budget import presets
from gobernar360.dashboards.budget.models import (
    COLLECTED,
    COMMITTED,
    ESTIMATED,
    EXPENSE,
    PAID,
    RESOURCE,
    Amount,
    Budget,
    Category,
    Classification,
    Line,
    LineCategory,
    Modification,
)

MILLION = 1_000_000
# Code, name, what it does in words for residents.
AREAS = (
    ("01", "Obras Públicas", "Pavimento, cloacas, alumbrado, plazas y edificios municipales."),
    (
        "02",
        "Salud y Medioambiente",
        "El centro de salud, la recolección de residuos y el arbolado.",
    ),
    ("03", "Gobierno y Coordinación", "Cultura, deportes, educación y el registro civil."),
    ("04", "Secretaría de Hacienda", "Cobrar las tasas, pagar y llevar las cuentas."),
    ("05", "Seguridad", "Guardia urbana, cámaras, tránsito y defensa civil."),
    ("06", "Modernización", "Sistemas, trámites en línea y conectividad."),
    ("07", "Concejo Deliberante", "Las ordenanzas y el control del gobierno municipal."),
    ("08", "Tribunal de Cuentas", "El control de las cuentas del municipio."),
)
PROGRAMMES = (
    ("10", "Conducción y administración"),
    ("20", "Infraestructura urbana"),
    ("21", "Servicios públicos"),
    ("30", "Atención primaria de la salud"),
    ("31", "Ambiente"),
    ("40", "Cultura, deporte y educación"),
    ("50", "Prevención y tránsito"),
    ("60", "Gobierno digital"),
)
# Code, name, division of COFOG.
FUNCTIONS = (
    ("1.1", "Legislativa", "01"),
    ("1.3", "Dirección superior ejecutiva", "01"),
    ("1.6", "Administración fiscal", "01"),
    ("1.7", "Control de la gestión pública", "01"),
    ("2.1", "Seguridad interior", "03"),
    ("3.1", "Salud", "07"),
    ("3.4", "Educación y cultura", "09"),
    ("3.7", "Vivienda y urbanismo", "06"),
    ("3.9", "Otros servicios urbanos", "05"),
    ("5.1", "Servicio de la deuda pública", "01"),
)
SOURCES = (
    ("1", "Recursos propios"),
    ("2", "Coparticipación provincial"),
    ("3", "Aportes nacionales y provinciales con destino fijo"),
    ("4", "Crédito"),
)
REVENUES = (
    ("11", "Ingresos de jurisdicción municipal"),
    ("12", "Coparticipación"),
    ("21", "Aportes de capital"),
    ("22", "Uso del crédito"),
)

# Name, area, programme, function, object, source, this year's amount in millions and how much
# of it is committed by the end of the year.
EXPENSES = (
    ("Personal de obras y servicios", "01", "20", "3.7", "1", "2", 620, 0.99),
    ("Materiales para calles y veredas", "01", "20", "3.7", "2", "1", 210, 0.94),
    ("Pavimentación de calles", "01", "20", "3.7", "4", "3", 540, 0.78),
    ("Red cloacal del barrio Norte", "01", "20", "3.9", "4", "3", 480, 0.62),
    ("Mantenimiento del alumbrado público", "01", "21", "3.9", "3", "1", 190, 1.06),
    ("Plazas y espacios verdes", "01", "21", "3.9", "3", "1", 130, 0.9),
    ("Personal del centro de salud", "02", "30", "3.1", "1", "2", 540, 0.98),
    ("Medicamentos e insumos", "02", "30", "3.1", "2", "1", 165, 1.03),
    ("Ambulancia y equipamiento médico", "02", "30", "3.1", "4", "3", 95, 0.55),
    ("Recolección y disposición de residuos", "02", "31", "3.9", "3", "1", 360, 0.97),
    ("Personal de gobierno", "03", "10", "1.3", "1", "2", 310, 0.98),
    ("Fiestas y actividades culturales", "03", "40", "3.4", "3", "1", 88, 0.92),
    ("Subsidios a clubes y bibliotecas", "03", "40", "3.4", "5", "1", 72, 0.85),
    ("Personal de hacienda", "04", "10", "1.6", "1", "2", 205, 0.98),
    ("Servicios bancarios y postales", "04", "10", "1.6", "3", "1", 46, 0.9),
    ("Amortización e intereses de préstamos", "04", "10", "5.1", "7", "1", 120, 1.0),
    ("Personal de la guardia urbana", "05", "50", "2.1", "1", "2", 185, 0.97),
    ("Cámaras y monitoreo", "05", "50", "2.1", "4", "3", 74, 0.7),
    ("Combustible y mantenimiento de móviles", "05", "50", "2.1", "2", "1", 58, 1.18),
    ("Sistemas y licencias", "06", "60", "1.3", "3", "1", 64, 0.88),
    ("Fibra óptica en edificios municipales", "06", "60", "1.3", "4", "4", 52, 0.5),
    ("Dietas y personal del Concejo", "07", "10", "1.1", "1", "2", 96, 0.98),
    ("Funcionamiento del Tribunal de Cuentas", "08", "10", "1.7", "1", "2", 44, 0.97),
)
# Name, source, kind of revenue, amount in millions, how much of it comes in by the end.
RESOURCES = (
    ("Tasa por servicios a la propiedad", "1", "11", 890, 0.91),
    ("Contribución por comercio e industria", "1", "11", 760, 1.04),
    ("Patentes y otros tributos", "1", "11", 410, 0.95),
    ("Coparticipación de impuestos", "2", "12", 2010, 1.02),
    ("Aportes para obras", "3", "21", 622, 0.72),
    ("Préstamo para conectividad", "4", "22", 52, 0.5),
)
# Line, month, amount in millions, act. The cuts pay for the increases.
MODIFICATIONS = (
    ("Mantenimiento del alumbrado público", 4, 18, "Decreto 31"),
    ("Red cloacal del barrio Norte", 4, -18, "Decreto 31"),
    ("Medicamentos e insumos", 7, 12, "Ordenanza 14"),
    ("Ambulancia y equipamiento médico", 7, -12, "Ordenanza 14"),
    ("Pavimentación de calles", 9, 35, "Ordenanza 22"),
)
# What part of the year's commitments falls in each month.
RHYTHM = (6, 7, 8, 8, 8, 9, 9, 8, 9, 9, 9, 10)
# Payments follow commitments by a month or so.
PAID_OF_MONTH, PAID_OF_PREVIOUS = Decimal("0.62"), Decimal("0.33")
# Last year's pesos against this year's.
LAST_YEAR_PRICES = Decimal("0.74")
# A project of the demo's plan, and the line it is charged to.
CHARGED_PROJECT = "Pavimentación de la calle San Martín"
CHARGED_LINE = "Pavimentación de calles"


def _cents(amount: Decimal) -> Decimal:
    return amount.quantize(Decimal("0.01"))


def _monthly(total: Decimal, seed: str) -> list[Decimal]:
    """A year's amount spread over its months, each line out of step with the others."""
    shift = sum(map(ord, seed)) % len(RHYTHM)
    weights = [
        weight + (RHYTHM[(month + shift) % len(RHYTHM)] - 8) for month, weight in enumerate(RHYTHM)
    ]
    return [_cents(total * weight / sum(weights)) for weight in weights]


class _Seeder:
    def __init__(self, db: Session, municipality_id: uuid.UUID) -> None:
        self.db, self.municipality_id = db, municipality_id
        self.classifications: dict[str, Classification] = {}
        self.entries: dict[tuple[str, str], Category] = {}

    def add(self, entity):
        entity.municipality_id = self.municipality_id
        self.db.add(entity)
        self.db.flush()
        return entity

    def catalogue(self) -> None:
        """The usual classifications, with the municipality's own entries."""
        own = {
            "Área": [(code, name, about, None) for code, name, about in AREAS],
            "Programa": [(code, name, "", None) for code, name in PROGRAMMES],
            "Función": [(code, name, "", cofog) for code, name, cofog in FUNCTIONS],
            "Fuente de financiamiento": [(code, name, "", None) for code, name in SOURCES],
            "Rubro de recursos": [(code, name, "", None) for code, name in REVENUES],
        }
        for position, (name, concept, level, applies_to, usual) in enumerate(presets.MODEL):
            classification = self.classifications[name] = self.add(
                Classification(
                    name=name,
                    concept=concept,
                    level=level,
                    applies_to=applies_to,
                    position=position,
                )
            )
            entries = own.get(name) or [(code, entry, "", cofog) for code, entry, cofog in usual]
            for code, entry, description, cofog in entries:
                self.entries[name, code] = self.add(
                    Category(
                        classification_id=classification.id,
                        code=code,
                        name=entry,
                        description=description,
                        cofog=cofog,
                    )
                )

    def line(self, budget: Budget, kind: str, code: str, name: str, approved: Decimal, **entries):
        line = self.add(
            Line(budget_id=budget.id, kind=kind, code=code, name=name, approved=_cents(approved))
        )
        for classification, entry in entries.items():
            category = self.entries[classification.replace("_", " "), entry]
            self.add(
                LineCategory(
                    line_id=line.id,
                    classification_id=category.classification_id,
                    category_id=category.id,
                )
            )
        return line

    def months(self, line: Line, phases: dict[str, list[Decimal]], loaded: dict[str, int]) -> None:
        for phase, amounts in phases.items():
            for month, amount in enumerate(amounts[: loaded[phase]], start=1):
                self.db.add(
                    Amount(
                        municipality_id=self.municipality_id,
                        line_id=line.id,
                        month=month,
                        phase=phase,
                        amount=amount,
                    )
                )
        self.db.flush()

    def budget(self, year: int, prices: Decimal, loaded: int) -> dict[str, Line]:
        """A year's lines, with its first `loaded` months executed."""
        budget = self.add(Budget(year=year, ordinance=f"Ordenanza {year % 100 + 12}/{year - 1}"))
        lines = {}
        counts: dict[str, int] = {}
        for name, area, programme, function, thing, source, millions, share in EXPENSES:
            counts[area] = counts.get(area, 0) + 1
            approved = prices * millions * MILLION
            line = lines[name] = self.line(
                budget,
                EXPENSE,
                f"{area}.{programme}.{counts[area]:02d}",
                name,
                approved,
                Área=area,
                Programa=programme,
                Finalidad=function[0],
                Función=function,
                Objeto_del_gasto=thing,
                Fuente_de_financiamiento=source,
            )
            committed = _monthly(approved * Decimal(str(share)), name)
            previous = [Decimal("0"), *committed]
            paid = [
                _cents(amount * PAID_OF_MONTH + before * PAID_OF_PREVIOUS)
                for amount, before in zip(committed, previous, strict=False)
            ]
            self.months(line, {COMMITTED: committed, PAID: paid}, {COMMITTED: loaded, PAID: loaded})
        for number, (name, source, revenue, millions, share) in enumerate(RESOURCES, start=1):
            approved = prices * millions * MILLION
            line = lines[name] = self.line(
                budget,
                RESOURCE,
                f"{revenue}.{number:02d}",
                name,
                approved,
                Fuente_de_financiamiento=source,
                Rubro_de_recursos=revenue,
            )
            self.months(
                line,
                {
                    ESTIMATED: _monthly(approved, "estimado"),
                    COLLECTED: _monthly(approved * Decimal(str(share)), name),
                },
                # The estimate is for the whole year from the start.
                {ESTIMATED: 12, COLLECTED: loaded},
            )
        for name, month, millions, act in MODIFICATIONS:
            if month <= loaded:
                self.add(
                    Modification(
                        line_id=lines[name].id,
                        date=date(year, month, 15),
                        amount=_cents(prices * millions * MILLION),
                        reference=f"{act}/{year}",
                    )
                )
        return lines


def seed_budget(db: Session, municipality_id: uuid.UUID, today: date) -> Line:
    """Both budgets. Returns this year's line that a project of the demo is charged to."""
    seeder = _Seeder(db, municipality_id)
    seeder.catalogue()
    seeder.budget(today.year - 1, LAST_YEAR_PRICES, 12)
    # This month is still being worked on: nothing of it is loaded.
    lines = seeder.budget(today.year, Decimal("1"), today.month - 1)
    return lines[CHARGED_LINE]
