"""What was signed for each award, and its delivery: what was paid and what was received."""

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter

from gobernar360.core.errors import in_use, process_state
from gobernar360.dashboards.procurement import history
from gobernar360.dashboards.procurement.access import Editor
from gobernar360.dashboards.procurement.history import Change
from gobernar360.dashboards.procurement.models import (
    ACTIVE,
    CANCELLED,
    CONTRACT,
    CREATED,
    DELETED,
    MILESTONE,
    MOVED,
    PAYMENT,
    PENDING,
    TERMINATED,
    UPDATED,
    Award,
    Contract,
    ContractMilestone,
    Payment,
    Tender,
)
from gobernar360.dashboards.procurement.processes import changed, deliveries_of, locked, reread
from gobernar360.dashboards.procurement.rules import (
    CONTRACT_MOVES,
    check_contract,
    check_move,
    check_not_future,
    check_order,
)
from gobernar360.dashboards.procurement.schemas import (
    ContractIn,
    ContractMoveIn,
    ContractPatch,
    MilestoneIn,
    MilestonePatch,
    PaymentIn,
    PaymentPatch,
    TenderDetail,
)
from gobernar360.platform.access import RequestContext
from gobernar360.platform.clock import Now, Today
from gobernar360.platform.tenant_crud import (
    create_entity,
    delete_entity,
    get_or_404,
    update_entity,
)

router = APIRouter()


def _check_signature(award: Award, contract: Contract, today: date) -> None:
    check_not_future("signed_on", contract.signed_on, today)
    check_order("the award", award.date, "signed_on", contract.signed_on)
    check_contract(contract)


@router.post("/awards/{award_id}/contracts", status_code=201)
def create_contract(
    award_id: uuid.UUID, payload: ContractIn, ctx: Editor, today: Today, now: Now
) -> TenderDetail:
    award = get_or_404(ctx, Award, award_id)
    tender = locked(ctx, award.tender_id)
    award = reread(ctx, award)
    if award.status != ACTIVE:
        raise process_state("The award is not in force.")
    status = ACTIVE if payload.signed_on else PENDING
    contract = Contract(award_id=award.id, status=status, **payload.model_dump())
    _check_signature(award, contract, today)
    create_entity(ctx, contract, payload.model_dump(mode="json"))
    history.record(
        ctx,
        tender.id,
        CONTRACT,
        CREATED,
        contract.id,
        label=contract.reference,
        status=status,
        day=contract.signed_on,
        changes=[Change("value", None, history.plain(contract.value))],
    )
    return changed(ctx, tender, now)


def _contract(ctx: RequestContext, contract_id: uuid.UUID) -> tuple[Contract, Tender]:
    contract = get_or_404(ctx, Contract, contract_id)
    tender = locked(ctx, contract.award.tender_id)
    return reread(ctx, contract), tender


@router.patch("/contracts/{contract_id}")
def update_contract(
    contract_id: uuid.UUID, payload: ContractPatch, ctx: Editor, today: Today, now: Now
) -> TenderDetail:
    """Correct a contract. Saying when it was signed puts it in force."""
    contract, tender = _contract(ctx, contract_id)
    if contract.status == CANCELLED:
        raise process_state("The contract was cancelled.")
    fields = payload.model_dump(exclude_unset=True, exclude={"reason"})
    if contract.status == PENDING and fields.get("signed_on"):
        fields["status"] = ACTIVE
    changes = history.compared(contract, fields)
    for name, value in fields.items():
        setattr(contract, name, value)
    _check_signature(contract.award, contract, today)
    for payment in deliveries_of(ctx, [contract])[0][contract.id]:
        check_order("signed_on", contract.signed_on, "a payment", payment.date)
    update_entity(ctx, contract, {}, payload.model_dump(mode="json", exclude_unset=True))
    if changes:
        history.record(
            ctx,
            tender.id,
            CONTRACT,
            UPDATED,
            contract.id,
            label=contract.reference,
            reason=payload.reason,
            changes=changes,
        )
    return changed(ctx, tender, now)


@router.delete("/contracts/{contract_id}")
def delete_contract(contract_id: uuid.UUID, ctx: Editor, now: Now) -> TenderDetail:
    """Take out a contract loaded by mistake: one with payments or deliveries was not."""
    contract, tender = _contract(ctx, contract_id)
    history.record(
        ctx,
        tender.id,
        CONTRACT,
        DELETED,
        contract.id,
        label=contract.reference,
        changes=[Change("value", history.plain(contract.value), None)],
    )
    delete_entity(ctx, contract)
    return changed(ctx, tender, now)


@router.post("/contracts/{contract_id}/moves")
def move_contract(
    contract_id: uuid.UUID, payload: ContractMoveIn, ctx: Editor, today: Today, now: Now
) -> TenderDetail:
    """Put a contract in force, cancel it before it is, or end it: finished or rescinded."""
    contract, tender = _contract(ctx, contract_id)
    check_move(CONTRACT_MOVES, contract.status, payload.status)
    check_not_future("date", payload.date, today)
    fields: dict[str, Any] = {"status": payload.status}
    if payload.status == ACTIVE:
        fields |= {"signed_on": contract.signed_on or payload.date, "ended_on": None}
        check_order("the award", contract.award.date, "date", payload.date)
    else:
        check_order("signed_on", contract.signed_on, "date", payload.date)
        fields["ended_on"] = payload.date
    if payload.status == CANCELLED and any(deliveries_of(ctx, [contract])[1].values()):
        raise in_use("The contract has deliveries.")
    update_entity(ctx, contract, fields, payload.model_dump(mode="json"))
    history.record(
        ctx,
        tender.id,
        CONTRACT,
        MOVED,
        contract.id,
        label=contract.reference,
        status=payload.status,
        day=payload.date,
        reason=payload.reason,
    )
    return changed(ctx, tender, now)


# Payments


def _check_payment(contract: Contract, day: date, today: date) -> None:
    if contract.status not in (ACTIVE, TERMINATED):
        raise process_state("Only a signed contract is paid.")
    check_not_future("date", day, today)
    check_order("signed_on", contract.signed_on, "date", day)


def _told(payment: Payment) -> list[tuple[str, str | None]]:
    return [(name, history.plain(getattr(payment, name))) for name in ("date", "amount")]


@router.post("/contracts/{contract_id}/payments", status_code=201)
def create_payment(
    contract_id: uuid.UUID, payload: PaymentIn, ctx: Editor, today: Today, now: Now
) -> TenderDetail:
    contract, tender = _contract(ctx, contract_id)
    _check_payment(contract, payload.date, today)
    payment = Payment(contract_id=contract.id, **payload.model_dump())
    create_entity(ctx, payment, payload.model_dump(mode="json"))
    history.record(
        ctx,
        tender.id,
        PAYMENT,
        CREATED,
        payment.id,
        label=payment.reference,
        changes=[Change(name, None, value) for name, value in _told(payment)],
    )
    return changed(ctx, tender, now)


@router.patch("/payments/{payment_id}")
def update_payment(
    payment_id: uuid.UUID, payload: PaymentPatch, ctx: Editor, today: Today, now: Now
) -> TenderDetail:
    payment = get_or_404(ctx, Payment, payment_id)
    contract, tender = _contract(ctx, payment.contract_id)
    payment = reread(ctx, payment)
    fields = payload.model_dump(exclude_unset=True)
    _check_payment(contract, fields.get("date", payment.date), today)
    changes = history.compared(payment, fields)
    update_entity(ctx, payment, fields, payload.model_dump(mode="json", exclude_unset=True))
    if changes:
        history.record(
            ctx,
            tender.id,
            PAYMENT,
            UPDATED,
            payment.id,
            label=payment.reference,
            changes=changes,
        )
    return changed(ctx, tender, now)


@router.delete("/payments/{payment_id}")
def delete_payment(payment_id: uuid.UUID, ctx: Editor, now: Now) -> TenderDetail:
    payment = get_or_404(ctx, Payment, payment_id)
    _, tender = _contract(ctx, payment.contract_id)
    payment = reread(ctx, payment)
    history.record(
        ctx,
        tender.id,
        PAYMENT,
        DELETED,
        payment.id,
        label=payment.reference,
        changes=[Change(name, value, None) for name, value in _told(payment)],
    )
    delete_entity(ctx, payment)
    return changed(ctx, tender, now)


# Deliveries


def _check_milestone(contract: Contract, met_on: date | None, today: date) -> None:
    if contract.status == CANCELLED:
        raise process_state("The contract was cancelled.")
    check_not_future("met_on", met_on, today)


@router.post("/contracts/{contract_id}/milestones", status_code=201)
def create_milestone(
    contract_id: uuid.UUID, payload: MilestoneIn, ctx: Editor, today: Today, now: Now
) -> TenderDetail:
    contract, tender = _contract(ctx, contract_id)
    _check_milestone(contract, payload.met_on, today)
    milestone = ContractMilestone(contract_id=contract.id, **payload.model_dump())
    create_entity(ctx, milestone, payload.model_dump(mode="json"))
    history.record(
        ctx,
        tender.id,
        MILESTONE,
        CREATED,
        milestone.id,
        label=milestone.title,
        changes=[
            Change(name, None, value)
            for name in ("due_on", "met_on")
            if (value := history.plain(getattr(milestone, name))) is not None
        ],
    )
    return changed(ctx, tender, now)


@router.patch("/milestones/{milestone_id}")
def update_milestone(
    milestone_id: uuid.UUID, payload: MilestonePatch, ctx: Editor, today: Today, now: Now
) -> TenderDetail:
    milestone = get_or_404(ctx, ContractMilestone, milestone_id)
    contract, tender = _contract(ctx, milestone.contract_id)
    milestone = reread(ctx, milestone)
    fields = payload.model_dump(exclude_unset=True)
    _check_milestone(contract, fields.get("met_on"), today)
    changes = history.compared(milestone, fields)
    update_entity(ctx, milestone, fields, payload.model_dump(mode="json", exclude_unset=True))
    if changes:
        history.record(
            ctx,
            tender.id,
            MILESTONE,
            UPDATED,
            milestone.id,
            label=milestone.title,
            changes=changes,
        )
    return changed(ctx, tender, now)


@router.delete("/milestones/{milestone_id}")
def delete_milestone(milestone_id: uuid.UUID, ctx: Editor, now: Now) -> TenderDetail:
    milestone = get_or_404(ctx, ContractMilestone, milestone_id)
    _, tender = _contract(ctx, milestone.contract_id)
    milestone = reread(ctx, milestone)
    history.record(ctx, tender.id, MILESTONE, DELETED, milestone.id, label=milestone.title)
    delete_entity(ctx, milestone)
    return changed(ctx, tender, now)
