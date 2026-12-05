"""Builders for budget-dashboard test data, written through the owner connection."""

from datetime import date
from decimal import Decimal

from gobernar360.dashboards.budget.models import (
    Amount,
    Budget,
    Category,
    Classification,
    Line,
    LineCategory,
    Modification,
)
from gobernar360.platform.clock import get_today
from gobernar360.platform.models import Municipality
from tests.factories import admin_session, login, make_membership, make_municipality, make_user

BASE = "/api/dashboards/budget"
EMAIL = "ana@noetinger.test"
TODAY = date(2026, 10, 20)


def budget_member(
    level: str | None = "editor",
    email: str = EMAIL,
    municipality: Municipality | None = None,
    municipality_name: str = "Noetinger",
) -> Municipality:
    """Create a user with that level on the budget dashboard; return their municipality."""
    municipality = municipality or make_municipality(municipality_name)
    grants = {"budget": level} if level else {}
    make_membership(make_user(email), municipality, grants=grants, enable=["budget"])
    return municipality


def signed_in(client, level: str | None = "editor", today: date = TODAY) -> Municipality:
    """A member of a new municipality, signed in on a fixed day."""
    municipality = budget_member(level)
    login(client, EMAIL)
    pin_today(client, today)
    return municipality


def pin_today(client, today: date = TODAY) -> None:
    client.app.dependency_overrides[get_today] = lambda: today


def _add(entity):
    with admin_session() as session, session.begin():
        session.add(entity)
    return entity


def make_budget(municipality, year=2026, **fields) -> Budget:
    return _add(Budget(municipality_id=municipality.id, year=year, **fields))


def make_classification(
    municipality, name="Área", concept="administrative", level=1, applies_to="expense", position=0
) -> Classification:
    return _add(
        Classification(
            municipality_id=municipality.id,
            name=name,
            concept=concept,
            level=level,
            applies_to=applies_to,
            position=position,
        )
    )


def make_category(classification, name="Obras Públicas", code="01", **fields) -> Category:
    return _add(
        Category(
            municipality_id=classification.municipality_id,
            classification_id=classification.id,
            name=name,
            code=code,
            **fields,
        )
    )


def make_line(
    budget, code="1.01", name="Pavimento", approved="1000.00", kind="expense", categories=()
) -> Line:
    line = _add(
        Line(
            municipality_id=budget.municipality_id,
            budget_id=budget.id,
            kind=kind,
            code=code,
            name=name,
            approved=Decimal(approved),
        )
    )
    for category in categories:
        _add(
            LineCategory(
                municipality_id=budget.municipality_id,
                line_id=line.id,
                classification_id=category.classification_id,
                category_id=category.id,
            )
        )
    return line


def make_amount(line, month, phase, amount) -> Amount:
    return _add(
        Amount(
            municipality_id=line.municipality_id,
            line_id=line.id,
            month=month,
            phase=phase,
            amount=Decimal(amount),
        )
    )


def execute(line, month, committed=None, paid=None, estimated=None, collected=None) -> None:
    """What a line moved in a month."""
    for phase, amount in (
        ("committed", committed),
        ("paid", paid),
        ("estimated", estimated),
        ("collected", collected),
    ):
        if amount is not None:
            make_amount(line, month, phase, amount)


def make_modification(line, day, amount, reference="") -> Modification:
    return _add(
        Modification(
            municipality_id=line.municipality_id,
            line_id=line.id,
            date=day,
            amount=Decimal(amount),
            reference=reference,
        )
    )


def areas_of(municipality, *names) -> list[Category]:
    """The areas of a municipality, coded 01, 02... in the order given."""
    classification = make_classification(municipality)
    return [
        make_category(classification, name, f"{number:02d}")
        for number, name in enumerate(names, start=1)
    ]
