"""Request and response shapes of the budget dashboard.

Amounts travel as decimal strings ("1234567.89"): they are never floats, in or out. The
import checks each row with these same shapes, so a file obeys what a form does.
"""

import uuid
from datetime import date as Date
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
    model_validator,
)

from gobernar360.platform.api_types import Name, OrmModel, PatchModel, Year

# Only as JSON: inside the API an amount stays a decimal.
_as_text = PlainSerializer(lambda value: f"{value:.2f}", return_type=str, when_used="json")
# Approved amounts: not negative.
Money = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=2), _as_text]
# Movements and modifications: a release or a cut is negative.
SignedMoney = Annotated[Decimal, Field(max_digits=18, decimal_places=2), _as_text]

Kind = Literal["expense", "resource"]
Concept = Literal[
    "administrative",
    "programme",
    "functional",
    "object",
    "economic",
    "funding",
    "revenue",
    "other",
]
AppliesTo = Literal["expense", "resource", "both"]
Cofog = Literal["01", "02", "03", "04", "05", "06", "07", "08", "09", "10"]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
OptionalCode = Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)]
Reference = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
# Why something was corrected, for the line's history.
Reason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
Level = Annotated[int, Field(ge=1, le=9)]
MonthNumber = Annotated[int, Field(ge=1, le=12)]


class ClassificationIn(BaseModel):
    name: Name
    concept: Concept
    level: Level = 1
    applies_to: AppliesTo = "both"


class ClassificationPatch(PatchModel):
    name: Name | None = None
    concept: Concept | None = None
    level: Level | None = None
    applies_to: AppliesTo | None = None


class ClassificationOut(OrmModel):
    id: uuid.UUID
    name: str
    concept: Concept
    level: int
    applies_to: AppliesTo


class CategoryIn(BaseModel):
    classification_id: uuid.UUID
    code: OptionalCode = ""
    name: Name
    description: Description = ""
    cofog: Cofog | None = None


class CategoryPatch(PatchModel):
    """An entry stays in its classification: the lines that have it depend on that."""

    nullable = frozenset({"cofog"})

    code: OptionalCode | None = None
    name: Name | None = None
    description: Description | None = None
    cofog: Cofog | None = None


class CategoryOut(OrmModel):
    id: uuid.UUID
    classification_id: uuid.UUID
    code: str
    name: str
    description: str
    cofog: Cofog | None


class BudgetIn(BaseModel):
    year: Year
    currency: Currency = "ARS"
    ordinance: Reference = ""


class BudgetPatch(PatchModel):
    """The year stays: modifications and months belong to it."""

    currency: Currency | None = None
    ordinance: Reference | None = None


class BudgetOut(OrmModel):
    id: uuid.UUID
    year: int
    currency: str
    ordinance: str


class LineFields(BaseModel):
    """What a line is, whether typed in a form or read from a file."""

    kind: Kind
    code: Code
    name: Name
    approved: Money


class LineIn(LineFields):
    budget_id: uuid.UUID
    # At most one entry of each classification.
    category_ids: list[uuid.UUID] = []


class LinePatch(PatchModel):
    """A line stays in its budget and of its kind."""

    code: Code | None = None
    name: Name | None = None
    approved: Money | None = None
    category_ids: list[uuid.UUID] | None = None
    reason: Reason = ""


class CategoryRef(BaseModel):
    id: uuid.UUID
    classification_id: uuid.UUID
    code: str
    name: str


class FiguresOut(BaseModel):
    """Where an amount of the budget stands up to a month.

    For resources, `approved` is what was expected for the year, and `executed` what came in.
    """

    approved: Money
    modifications: SignedMoney
    # Approved plus modifications.
    current: SignedMoney
    # Committed, or collected.
    executed: SignedMoney
    # Only expenses are paid: null for resources.
    paid: SignedMoney | None
    # What is left to commit, or to collect.
    available: SignedMoney
    # Against the current amount; null when there is none.
    executed_ratio: float | None
    paid_ratio: float | None


class LineOut(BaseModel):
    id: uuid.UUID
    budget_id: uuid.UUID
    year: int
    currency: str
    kind: Kind
    code: str
    name: str
    categories: list[CategoryRef]
    figures: FiguresOut


class ModificationIn(BaseModel):
    date: Date
    amount: SignedMoney
    reference: Reference = ""

    @model_validator(mode="after")
    def changes_something(self) -> Self:
        if self.amount == 0:
            raise ValueError("amount must not be zero")
        return self


class ModificationOut(OrmModel):
    id: uuid.UUID
    date: Date
    amount: SignedMoney
    reference: str


class ExpenseAmounts(BaseModel):
    """What an expense moved in a month. Null: nothing was loaded."""

    committed: SignedMoney | None = None
    paid: SignedMoney | None = None


class ResourceAmounts(BaseModel):
    estimated: SignedMoney | None = None
    collected: SignedMoney | None = None


class MonthIn(ExpenseAmounts, ResourceAmounts):
    """The movements of one month of a line. A phase left out is not touched; null clears it."""


class AmountsIn(BaseModel):
    """Corrections to a line's amounts. Only what is sent changes."""

    model_config = ConfigDict(extra="forbid")

    approved: Money | None = None
    # By the month's number.
    months: dict[MonthNumber, MonthIn] = {}
    reason: Reason = ""


class MonthOut(ExpenseAmounts, ResourceAmounts):
    month: int


class LineDetail(LineOut):
    modifications: list[ModificationOut]
    # The twelve months of the year.
    months: list[MonthOut]


class ChangeOut(BaseModel):
    """One value before and after, as text. See `history.Change`."""

    field: str
    detail: str
    before: str | None
    after: str | None


class LineEventOut(OrmModel):
    id: uuid.UUID
    happened_at: datetime
    author: str
    source: Literal["manual", "import", "undo"]
    file_name: str
    reason: str
    created: bool
    changes: list[ChangeOut]


class GroupOut(BaseModel):
    """The lines of one entry of a classification, together. Null id: the lines without one."""

    id: uuid.UUID | None
    code: str
    name: str
    lines: int
    figures: FiguresOut


class MonthTotals(BaseModel):
    """Everything the budget moved in a month."""

    month: int
    committed: SignedMoney
    paid: SignedMoney
    # Null in every month when the municipality loads no monthly estimate.
    estimated: SignedMoney | None
    collected: SignedMoney


class SummaryOut(BaseModel):
    budget: BudgetOut
    # The figures are up to the end of this month.
    month: int
    # The last month with something committed, paid or collected; null when there is none.
    last_loaded_month: int | None
    expenses: FiguresOut
    resources: FiguresOut
    # Lines that committed more than they have.
    exceeded_lines: int
    months: list[MonthTotals]
    # Expenses by area, the largest first; empty when the municipality has no areas.
    by_area: list[GroupOut]
