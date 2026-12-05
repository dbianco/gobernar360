"""What was bought: the awards in force, added up. An award counts in the year of its date and
only in its own currency: amounts of two currencies are never added."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy import Select, and_, or_, select

from gobernar360.dashboards.procurement.models import ACTIVE, OPEN, Award, Tender
from gobernar360.platform.access import RequestContext

ZERO = Decimal("0.00")
# Indicators are in pesos.
PESOS = "ARS"


def _awards_on(day: date) -> Select:
    """The awards that were in force at the end of a day."""
    return (
        select(Award)
        .where(
            Award.date <= day,
            or_(
                Award.status == ACTIVE,
                and_(Award.took_effect, Award.ended_on > day),
            ),
        )
        .join(Tender, Award.tender_id == Tender.id)
        .order_by(Award.date, Award.created_at, Award.id)
    )


def awards_between(ctx: RequestContext, first: date, last: date) -> list[Award]:
    """Those made between two days, both included, and in force at the end of the last one."""
    return list(ctx.db.scalars(_awards_on(last).where(Award.date >= first)))


def awarded(awards: Sequence[Award]) -> Decimal:
    return sum((award.value for award in awards), ZERO)


def share(part: Decimal, whole: Decimal) -> float | None:
    return round(float(part / whole), 4) if whole > 0 else None


def in_currency(awards: Sequence[Award], currency: str) -> list[Award]:
    return [award for award in awards if award.tender.currency == currency]


def open_share(awards: Sequence[Award]) -> float | None:
    """How much of what was awarded went through an open call: anybody could offer."""
    called = [award for award in awards if award.tender.method == OPEN]
    return share(awarded(called), awarded(awards))
