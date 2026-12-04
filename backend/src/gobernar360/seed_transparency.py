"""Demo data of transparencia activa: made-up officials, salaries and ordinances of Noetinger.
Nothing of it is published: that is for whoever tries it to decide."""

import hashlib
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from fpdf import FPDF
from sqlalchemy.orm import Session

from gobernar360.platform.indicators import month_of, shift
from gobernar360.platform.transparency.models import (
    BUDGET,
    TARIFF,
    Official,
    Ordinance,
    OrdinanceFile,
    SalaryScale,
    SalaryScaleItem,
)

# Post, category and basic salary in the oldest scale.
POSTS = (
    ("Intendente", "Autoridad superior", 2_450_000),
    ("Secretario", "Autoridad superior", 1_860_500),
    ("Presidente del Concejo Deliberante", "Autoridad superior", 1_240_000),
    ("Director", "Funcionario", 1_415_250),
    ("Asesor letrado", "Funcionario", 1_180_000),
    ("Coordinador", "Funcionario", 985_400),
)
# How many months ago each scale began, and what it raised the first one to.
SCALES = ((14, Decimal("1")), (8, Decimal("1.18")), (2, Decimal("1.355")))
# Last name, first name, level, post, duties and whom they report to.
OFFICIALS = (
    ("Quiroga", "Mirta Susana", "Departamento Ejecutivo", "Intendente",
     "Conduce el Departamento Ejecutivo.", ""),
    ("Bustamante", "Ezequiel", "Secretaría", "Secretario",
     "Gobierno, personal y relación con las instituciones.", "Intendencia"),
    ("Ferrari", "Lucrecia", "Secretaría", "Secretario",
     "Hacienda, compras y presupuesto.", "Intendencia"),
    ("Oviedo", "Hernán Darío", "Secretaría", "Secretario",
     "Obras, servicios públicos y ambiente.", "Intendencia"),
    ("Villalba", "Noelia", "Dirección", "Director",
     "Salud y atención primaria.", "Secretaría de Gobierno"),
    ("Ceballos", "Tobías", "Dirección", "Director",
     "Cultura, educación y deportes.", "Secretaría de Gobierno"),
    ("Luna", "Graciela Beatriz", "Asesoría", "Asesor letrado",
     "Asesoramiento legal.", "Intendencia"),
)  # fmt: skip


def _document(title: str) -> bytes:
    """A PDF that says what it is, the same every time."""
    document = FPDF()
    document.set_creation_date(datetime(2026, 1, 1, tzinfo=UTC))
    document.add_page()
    document.set_font("helvetica", size=16)
    document.cell(text=title)
    document.ln(12)
    document.set_font("helvetica", size=11)
    document.multi_cell(0, text="Documento de ejemplo de la demostración de gobernar360.")
    return bytes(document.output())


def seed_transparency(db: Session, municipality_id: uuid.UUID, today: date) -> None:
    for months_ago, factor in SCALES:
        scale = SalaryScale(
            municipality_id=municipality_id, month=date(*shift(month_of(today), -months_ago), 1)
        )
        db.add(scale)
        db.flush()
        db.add_all(
            SalaryScaleItem(
                municipality_id=municipality_id,
                scale_id=scale.id,
                position=position,
                post=post,
                category=category,
                basic_salary=round(Decimal(salary) * factor, 2),
            )
            for position, (post, category, salary) in enumerate(POSTS)
        )
    categories = {post: category for post, category, _ in POSTS}
    db.add_all(
        Official(
            municipality_id=municipality_id,
            position=position,
            last_name=last_name,
            first_name=first_name,
            level=level,
            post=post,
            category=categories[post],
            duties=duties,
            reports_to=reports_to,
            start_date=date(2023, 12, 10),
            end_date=date(2027, 12, 9) if post == "Intendente" else None,
        )
        for position, (last_name, first_name, level, post, duties, reports_to) in enumerate(
            OFFICIALS
        )
    )
    # The budget of both years, and the tariff ordinance of this one still missing.
    for kind, year, name in (
        (BUDGET, today.year - 1, "Ordenanza presupuestaria"),
        (BUDGET, today.year, "Ordenanza presupuestaria"),
        (TARIFF, today.year - 1, "Ordenanza tarifaria"),
    ):
        body = _document(f"{name} {year}")
        ordinance = Ordinance(
            municipality_id=municipality_id,
            kind=kind,
            year=year,
            number=f"{1100 + (year - 2000) * 3 + (kind == TARIFF)}/{year - 1}",
            approved_on=date(year - 1, 12, 12),
            file_sha512=hashlib.sha512(body).hexdigest(),
            file_bytes=len(body),
        )
        db.add(ordinance)
        db.flush()
        db.add(OrdinanceFile(ordinance_id=ordinance.id, municipality_id=municipality_id, body=body))
