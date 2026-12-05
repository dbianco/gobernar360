"""Request and response shapes of the purchases dashboard. Amounts travel as decimal strings."""

import uuid
from datetime import date as Date
from datetime import datetime
from datetime import time as Time
from decimal import Decimal
from typing import Annotated, Any, ClassVar, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
)

from gobernar360.platform.api_types import Currency, Money, Name, OrmModel, PatchModel, Year
from gobernar360.platform.parties import PartyOut
from gobernar360.platform.people import check_cuil, strip_cuil
from gobernar360.platform.subjects import SubjectIn, SubjectOut

TenderStatus = Literal[
    "planning", "planned", "active", "cancelled", "unsuccessful", "complete", "withdrawn"
]
Method = Literal["open", "selective", "limited", "direct"]
Category = Literal["goods", "works", "services"]
AwardStatus = Literal["pending", "active", "cancelled", "unsuccessful"]
ContractStatus = Literal["pending", "active", "cancelled", "terminated"]
OfferStatus = Literal["valid", "disqualified", "withdrawn"]


def _text(max_length: int) -> Any:  # pragma: no mutate block
    return Annotated[str, StringConstraints(strip_whitespace=True, max_length=max_length)]


Reference = _text(100)
Note = _text(500)
LongText = _text(5000)
# Up to fifteen digits: open data writes amounts as JSON numbers, which keep no more.
Amount = Annotated[Money, Field(le=Decimal("9999999999999.99"))]
PositiveAmount = Annotated[Amount, Field(gt=0)]
# The hour a call closes: "10:30", without seconds or time zone.
Hour = Annotated[
    Time,
    AfterValidator(lambda value: value.replace(second=0, microsecond=0, tzinfo=None)),
    PlainSerializer(lambda value: value.strftime("%H:%M"), return_type=str, when_used="json"),
]


def _tax_id(value: str) -> str:
    """A CUIT as people type it, or nothing. Its check digit is a CUIL's."""
    digits = strip_cuil(value)
    return "" if digits is None else check_cuil(digits)


BuyerTaxId = Annotated[str, AfterValidator(_tax_id)]


class SettingsIn(BaseModel):
    buyer_name: _text(200) = ""
    # Empty: open data names the buyer without it.
    buyer_tax_id: BuyerTaxId = ""
    closing_alert_days: Annotated[int, Field(ge=0, le=60)]


class SettingsOut(OrmModel):
    buyer_name: str
    buyer_tax_id: str
    closing_alert_days: int


class ProcessFields(BaseModel):
    """What any process says of itself, whatever its method."""

    title: Name
    description: LongText = ""
    reference: Reference = ""
    year: Year
    category: Category
    currency: Currency = "ARS"
    method_details: Reference = ""
    method_rationale: _text(1000) = ""
    rationale: LongText = ""
    internal_notes: LongText = ""
    budget_line: SubjectIn | None = None
    project: SubjectIn | None = None


class TenderIn(ProcessFields):
    method: Method
    value: Amount | None = None
    opens_on: Date | None = None
    closes_on: Date | None = None
    closes_at: Hour | None = None


class TenderPatch(PatchModel):
    """The number stays. Links that are not sent stay too: whoever cannot see the budget edits
    the rest."""

    model_config = ConfigDict(extra="forbid")
    nullable: ClassVar[frozenset[str]] = frozenset(
        {"value", "opens_on", "closes_on", "closes_at", "budget_line", "project"}
    )

    title: Name | None = None
    description: LongText | None = None
    reference: Reference | None = None
    year: Year | None = None
    method: Method | None = None
    method_details: Reference | None = None
    method_rationale: _text(1000) | None = None
    category: Category | None = None
    currency: Currency | None = None
    value: Amount | None = None
    rationale: LongText | None = None
    opens_on: Date | None = None
    closes_on: Date | None = None
    closes_at: Hour | None = None
    internal_notes: LongText | None = None
    budget_line: SubjectIn | None = None
    project: SubjectIn | None = None
    # Why, for the history.
    reason: Note = ""


class DirectPurchaseIn(ProcessFields):
    """A direct purchase already made: one form for the process and its award."""

    date: Date
    supplier: SubjectIn
    value: Amount


class MoveIn(BaseModel):
    """A change of state, and since when."""

    status: TenderStatus
    date: Date
    reason: Note = ""


class OfferIn(BaseModel):
    tenderer: SubjectIn
    received_on: Date
    amount: Amount | None = None
    status: OfferStatus = "valid"
    notes: Note = ""


class OfferPatch(PatchModel):
    """Who made it stays: another tenderer's is another offer."""

    model_config = ConfigDict(extra="forbid")
    nullable: ClassVar[frozenset[str]] = frozenset({"amount"})

    received_on: Date | None = None
    amount: Amount | None = None
    status: OfferStatus | None = None
    notes: Note | None = None


class AwardIn(BaseModel):
    supplier: SubjectIn
    date: Date
    value: Amount
    description: Note = ""
    status: Literal["pending", "active"] = "active"
    # Whether nothing else is to be awarded: the process is complete.
    completes: bool = False


class AwardPatch(PatchModel):
    model_config = ConfigDict(extra="forbid")

    date: Date | None = None
    value: Amount | None = None
    description: Note | None = None
    reason: Note = ""


class AwardMoveIn(BaseModel):
    status: Literal["active", "cancelled", "unsuccessful"]
    date: Date
    reason: Note = ""


class ContractIn(BaseModel):
    """In force from the start when it says when it was signed."""

    reference: Reference = ""
    description: Note = ""
    signed_on: Date | None = None
    starts_on: Date | None = None
    ends_on: Date | None = None
    value: Amount


class ContractPatch(PatchModel):
    model_config = ConfigDict(extra="forbid")
    nullable: ClassVar[frozenset[str]] = frozenset({"signed_on", "starts_on", "ends_on"})

    reference: Reference | None = None
    description: Note | None = None
    signed_on: Date | None = None
    starts_on: Date | None = None
    ends_on: Date | None = None
    value: Amount | None = None
    reason: Note = ""


class ContractMoveIn(BaseModel):
    status: Literal["active", "cancelled", "terminated"]
    date: Date
    reason: Note = ""


class PaymentIn(BaseModel):
    date: Date
    amount: PositiveAmount
    reference: Reference = ""


class PaymentPatch(PatchModel):
    model_config = ConfigDict(extra="forbid")

    date: Date | None = None
    amount: PositiveAmount | None = None
    reference: Reference | None = None


class MilestoneIn(BaseModel):
    title: Name
    due_on: Date
    met_on: Date | None = None


class MilestonePatch(PatchModel):
    model_config = ConfigDict(extra="forbid")
    nullable: ClassVar[frozenset[str]] = frozenset({"met_on"})

    title: Name | None = None
    due_on: Date | None = None
    met_on: Date | None = None


class PaymentOut(OrmModel):
    id: uuid.UUID
    date: Date
    amount: Money
    reference: str


class MilestoneOut(OrmModel):
    id: uuid.UUID
    title: str
    due_on: Date
    met_on: Date | None
    overdue: bool


class ContractOut(BaseModel):
    id: uuid.UUID
    reference: str
    description: str
    status: ContractStatus
    signed_on: Date | None
    starts_on: Date | None
    ends_on: Date | None
    ended_on: Date | None
    value: Money
    paid: Money
    payments: list[PaymentOut]
    milestones: list[MilestoneOut]


class AwardOut(BaseModel):
    id: uuid.UUID
    supplier: PartyOut
    description: str
    status: AwardStatus
    date: Date
    ended_on: Date | None
    value: Money
    contracts: list[ContractOut]


class OfferOut(BaseModel):
    id: uuid.UUID
    tenderer: PartyOut
    received_on: Date
    amount: Money | None
    status: OfferStatus
    # Null for whoever only reads.
    notes: str | None


class TenderRow(BaseModel):
    """A process in a list."""

    id: uuid.UUID
    number: int
    year: int
    reference: str
    title: str
    status: TenderStatus
    method: Method
    method_details: str
    category: Category
    currency: str
    value: Money | None
    closes_on: Date | None
    closes_at: Hour | None
    # Receives offers today.
    receiving: bool
    # What was awarded, by awards in force; null until there is one.
    awarded: Money | None
    suppliers: list[PartyOut]


class TenderDetail(TenderRow):
    # Its identifier in open data.
    ocid: str
    description: str
    method_rationale: str
    rationale: str
    opens_on: Date | None
    budget_line: SubjectOut | None
    project: SubjectOut | None
    # The states it can move to now.
    moves: list[TenderStatus]
    # Since when it is in its state.
    status_since: Date
    # Null for whoever only reads.
    internal_notes: str | None
    # Null while they are reserved for this reader.
    offers: list[OfferOut] | None
    awards: list[AwardOut]


class ChangeOut(BaseModel):
    field: str
    before: str | None
    after: str | None


class EventOut(BaseModel):
    id: uuid.UUID
    happened_at: datetime
    author: str
    target: str
    action: str
    label: str
    party: PartyOut | None
    status: str | None
    date: Date | None
    reason: str
    changes: list[ChangeOut]


class ClosingOut(BaseModel):
    """A call that receives offers."""

    id: uuid.UUID
    number: int
    title: str
    method: Method
    closes_on: Date | None
    closes_at: Hour | None


class GroupOut(BaseModel):
    """Awards in force together: by method, by category."""

    key: str
    awards: int
    awarded: Money
    share: float | None


class SupplierGroupOut(BaseModel):
    supplier: PartyOut
    awards: int
    awarded: Money
    share: float | None


class SummaryOut(BaseModel):
    year: int
    # Every year with a process or an award, the latest first.
    years: list[int]
    currency: str
    # The currencies something was awarded in that year; amounts are never added across them.
    currencies: list[str]
    # Processes of the year by state.
    statuses: dict[TenderStatus, int]
    closing: list[ClosingOut]
    awarded: Money
    awards: int
    contracted: Money
    paid: Money
    overdue_milestones: int
    by_method: list[GroupOut]
    by_category: list[GroupOut]
    by_supplier: list[SupplierGroupOut]
