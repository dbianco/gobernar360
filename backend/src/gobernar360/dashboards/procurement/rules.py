"""How a purchase moves: the states of a process, an award and a contract, with the codes of
OCDS, and what each change needs."""

from datetime import date, datetime

from gobernar360.core.errors import process_state, validation_error
from gobernar360.dashboards.procurement.models import (
    ACTIVE,
    CANCELLED,
    COMPLETE,
    DIRECT,
    PENDING,
    PLANNED,
    PLANNING,
    TERMINATED,
    UNSUCCESSFUL,
    WITHDRAWN,
    Contract,
    ContractMilestone,
    Tender,
)

# A finished process can be opened again: a void award, an error. One withdrawn was loaded by
# mistake and does not come back.
TENDER_MOVES = {
    PLANNING: (PLANNED, ACTIVE, CANCELLED, WITHDRAWN),
    PLANNED: (PLANNING, ACTIVE, CANCELLED, WITHDRAWN),
    ACTIVE: (COMPLETE, UNSUCCESSFUL, CANCELLED, WITHDRAWN),
    COMPLETE: (ACTIVE,),
    UNSUCCESSFUL: (ACTIVE,),
    CANCELLED: (ACTIVE,),
    WITHDRAWN: (),
}
AWARD_MOVES = {
    PENDING: (ACTIVE, CANCELLED, UNSUCCESSFUL),
    ACTIVE: (CANCELLED,),
    CANCELLED: (),
    UNSUCCESSFUL: (),
}
CONTRACT_MOVES = {
    PENDING: (ACTIVE, CANCELLED),
    ACTIVE: (TERMINATED,),
    CANCELLED: (),
    TERMINATED: (ACTIVE,),
}
# Those whose call, if they had one, is in nobody's interest any more.
FINISHED = (CANCELLED, UNSUCCESSFUL, COMPLETE, WITHDRAWN)
# Before the call: nothing has been said to anybody yet.
NOT_CALLED = (PLANNING, PLANNED)


def check_move(moves: dict[str, tuple[str, ...]], before: str, after: str) -> None:
    if after not in moves[before]:
        raise process_state(f"It cannot go from {before} to {after}.")


def check_not_future(field: str, day: date | None, today: date) -> None:
    if day is not None and day > today:
        raise validation_error(f"{field} cannot be in the future.")


def check_order(earlier: str, first: date | None, later: str, second: date | None) -> None:
    if first is not None and second is not None and second < first:
        raise validation_error(f"{later} must not be before {earlier}.")


def check_call(tender: Tender) -> None:
    """What a call needs to be made: everybody must know until when there is time. A direct
    purchase is not offered to anybody."""
    if tender.method != DIRECT and tender.closes_on is None:
        raise validation_error("closes_on is needed to call for offers.")


def check_dates(tender: Tender) -> None:
    check_order("opens_on", tender.opens_on, "closes_on", tender.closes_on)
    if tender.closes_at is not None and tender.closes_on is None:
        raise validation_error("closes_at needs closes_on.")
    if tender.status == ACTIVE:
        check_call(tender)


def is_receiving(tender: Tender, now: datetime) -> bool:
    """Whether offers can still be handed in. Without an hour, until the end of the day."""
    if tender.status != ACTIVE or tender.closes_on is None:
        return False
    today = now.date()
    if tender.opens_on is not None and today < tender.opens_on:
        return False
    if today == tender.closes_on and tender.closes_at is not None:
        return now.time() < tender.closes_at
    return today <= tender.closes_on


def check_contract(contract: Contract) -> None:
    check_order("starts_on", contract.starts_on, "ends_on", contract.ends_on)
    if contract.signed_on is None and contract.status in (ACTIVE, TERMINATED):
        raise validation_error("A contract in force needs signed_on.")


def is_overdue(milestone: ContractMilestone, contract: Contract, today: date) -> bool:
    """Whether a delivery is late: only of a contract in force."""
    return contract.status == ACTIVE and milestone.met_on is None and milestone.due_on < today
