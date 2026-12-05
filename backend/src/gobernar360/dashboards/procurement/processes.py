"""A process whole: how it is loaded to be written, numbered and shown to each reader."""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from gobernar360.core.errors import not_found
from gobernar360.dashboards.procurement import history, ocds
from gobernar360.dashboards.procurement.access import KEY, sees_reserved
from gobernar360.dashboards.procurement.models import (
    ACTIVE,
    BUDGET_LINE,
    PROJECT,
    Award,
    Contract,
    ContractMilestone,
    Offer,
    Payment,
    Settings,
    Tender,
)
from gobernar360.dashboards.procurement.rules import TENDER_MOVES, is_overdue, is_receiving
from gobernar360.dashboards.procurement.schemas import (
    AwardOut,
    ContractOut,
    MilestoneOut,
    OfferOut,
    PaymentOut,
    TenderDetail,
    TenderRow,
)
from gobernar360.platform import parties, publication, subjects
from gobernar360.platform.access import RequestContext
from gobernar360.platform.audit import apply_audit_fields
from gobernar360.platform.models import Municipality
from gobernar360.platform.parties import PartyOut
from gobernar360.platform.subjects import Subject

ZERO = Decimal("0.00")


def settings_of(ctx: RequestContext) -> Settings:
    """The municipality's settings; what they are by default while nobody chose any."""
    return ctx.db.scalar(select(Settings)) or Settings(
        last_number=0, buyer_name="", buyer_tax_id="", closing_alert_days=3
    )


def next_number(ctx: RequestContext) -> int:
    """The number of a new process. The row stays locked until the request ends, so two people
    at once get two numbers."""
    first = insert(Settings).values(municipality_id=ctx.municipality_id, last_number=1)
    return ctx.db.scalar(
        first.on_conflict_do_update(
            index_elements=[Settings.municipality_id],
            set_={"last_number": Settings.last_number + 1},
        ).returning(Settings.last_number)
    )


def locked(ctx: RequestContext, tender_id: uuid.UUID) -> Tender:
    """A process about to be written, in any of its parts: one writer at a time, so what each
    change needs of the rest is still true when it is written."""
    tender = ctx.db.scalar(select(Tender).where(Tender.id == tender_id).with_for_update(of=Tender))
    if tender is None:
        raise not_found()
    return tender


def reread[T](ctx: RequestContext, entity: T) -> T:
    """A part of a process as it is once the process is locked: somebody may have just changed
    it, or taken it out."""
    found = ctx.db.get(type(entity), entity.id, populate_existing=True)
    if found is None:
        raise not_found()
    return found


def changed(ctx: RequestContext, tender: Tender, now: datetime) -> TenderDetail:
    """End of every write: the process says when it last changed, which is the date of its open
    data, and what is published of it follows."""
    apply_audit_fields(ctx, tender, creating=False)
    ctx.db.flush()
    publication.refresh_content(ctx, KEY)
    return detail_out(ctx, tender, now)


def awards_of(ctx: RequestContext, tender_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[Award]]:
    found = defaultdict(list)
    for award in ctx.db.scalars(
        select(Award)
        .where(Award.tender_id.in_(tender_ids))
        .order_by(Award.date, Award.created_at, Award.id)
    ):
        found[award.tender_id].append(award)
    return found


def offers_of(ctx: RequestContext, tender_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[Offer]]:
    """The best first; those without a single price, last."""
    found = defaultdict(list)
    for offer in ctx.db.scalars(
        select(Offer)
        .where(Offer.tender_id.in_(tender_ids))
        .order_by(Offer.amount.asc().nulls_last(), Offer.received_on, Offer.created_at, Offer.id)
    ):
        found[offer.tender_id].append(offer)
    return found


def in_force(awards: Sequence[Award]) -> list[Award]:
    return [award for award in awards if award.status == ACTIVE]


def offers_are_known(awards: Sequence[Award]) -> bool:
    """Offers compete until there is an award: from then on they are for everybody. An award
    that was cancelled does not count: there may be offers again."""
    return bool(in_force(awards))


def _row(
    tender: Tender,
    awards: Sequence[Award],
    shown: dict[Subject, PartyOut],
    now: datetime,
) -> TenderRow:
    active = in_force(awards)
    suppliers = list(dict.fromkeys(award.subject for award in active))
    return TenderRow(
        id=tender.id,
        number=tender.number,
        year=tender.year,
        reference=tender.reference,
        title=tender.title,
        status=tender.status,
        method=tender.method,
        method_details=tender.method_details,
        category=tender.category,
        currency=tender.currency,
        value=tender.value,
        closes_on=tender.closes_on,
        closes_at=tender.closes_at,
        receiving=is_receiving(tender, now),
        awarded=sum((award.value for award in active), ZERO) if active else None,
        suppliers=[shown[supplier] for supplier in suppliers],
    )


def rows_out(ctx: RequestContext, tenders: Sequence[Tender], now: datetime) -> list[TenderRow]:
    awards = awards_of(ctx, [tender.id for tender in tenders])
    shown = parties.present(
        ctx, (award.subject for group in awards.values() for award in in_force(group))
    )
    return [_row(tender, awards[tender.id], shown, now) for tender in tenders]


def contracts_of(ctx: RequestContext, awards: Sequence[Award]) -> dict[uuid.UUID, list[Contract]]:
    found = defaultdict(list)
    for contract in ctx.db.scalars(
        select(Contract)
        .where(Contract.award_id.in_([award.id for award in awards]))
        .order_by(Contract.signed_on.asc().nulls_last(), Contract.created_at, Contract.id)
    ):
        found[contract.award_id].append(contract)
    return found


def deliveries_of(
    ctx: RequestContext, contracts: Sequence[Contract]
) -> tuple[dict[uuid.UUID, list[Payment]], dict[uuid.UUID, list[ContractMilestone]]]:
    ids = [contract.id for contract in contracts]
    payments, milestones = defaultdict(list), defaultdict(list)
    for payment in ctx.db.scalars(
        select(Payment)
        .where(Payment.contract_id.in_(ids))
        .order_by(Payment.date, Payment.created_at, Payment.id)
    ):
        payments[payment.contract_id].append(payment)
    for milestone in ctx.db.scalars(
        select(ContractMilestone)
        .where(ContractMilestone.contract_id.in_(ids))
        .order_by(ContractMilestone.due_on, ContractMilestone.created_at, ContractMilestone.id)
    ):
        milestones[milestone.contract_id].append(milestone)
    return payments, milestones


def _contract_out(
    contract: Contract, payments: list[Payment], milestones: list[ContractMilestone], now: datetime
) -> ContractOut:
    return ContractOut(
        id=contract.id,
        reference=contract.reference,
        description=contract.description,
        status=contract.status,
        signed_on=contract.signed_on,
        starts_on=contract.starts_on,
        ends_on=contract.ends_on,
        ended_on=contract.ended_on,
        value=contract.value,
        paid=sum((payment.amount for payment in payments), ZERO),
        payments=[PaymentOut.model_validate(payment) for payment in payments],
        milestones=[
            MilestoneOut(
                id=milestone.id,
                title=milestone.title,
                due_on=milestone.due_on,
                met_on=milestone.met_on,
                overdue=is_overdue(milestone, contract, now.date()),
            )
            for milestone in milestones
        ],
    )


def detail_out(ctx: RequestContext, tender: Tender, now: datetime) -> TenderDetail:
    """The process as this member may see it: see `access.sees_reserved`."""
    reserved = sees_reserved(ctx)
    awards = awards_of(ctx, [tender.id])[tender.id]
    # A proposal says who is going to win before anybody decided it.
    visible = [award for award in awards if reserved or award.took_effect]
    known = reserved or offers_are_known(awards)
    offers = offers_of(ctx, [tender.id])[tender.id] if known else None
    contracts = contracts_of(ctx, visible)
    payments, milestones = deliveries_of(
        ctx, [contract for group in contracts.values() for contract in group]
    )
    shown = parties.present(ctx, (entry.subject for entry in [*visible, *(offers or [])]))
    links = {link.role: link.subject for link in tender.links}
    linked = subjects.present(ctx, links.values())
    municipality = ctx.db.get(Municipality, ctx.municipality_id)
    return TenderDetail(
        **_row(tender, visible, shown, now).model_dump(),
        ocid=ocds.ocid(municipality.slug, tender.number),
        description=tender.description,
        method_rationale=tender.method_rationale,
        rationale=tender.rationale,
        opens_on=tender.opens_on,
        budget_line=linked.get(links.get(BUDGET_LINE)),
        project=linked.get(links.get(PROJECT)),
        moves=list(TENDER_MOVES[tender.status]),
        status_since=history.last_state(ctx, tender).date,
        internal_notes=tender.internal_notes if reserved else None,
        offers=None
        if offers is None
        else [
            OfferOut(
                id=offer.id,
                tenderer=shown[offer.subject],
                received_on=offer.received_on,
                amount=offer.amount,
                status=offer.status,
                notes=offer.notes if reserved else None,
            )
            for offer in offers
        ],
        awards=[
            AwardOut(
                id=award.id,
                supplier=shown[award.subject],
                description=award.description,
                status=award.status,
                date=award.date,
                ended_on=award.ended_on,
                value=award.value,
                contracts=[
                    _contract_out(contract, payments[contract.id], milestones[contract.id], now)
                    for contract in contracts[award.id]
                ],
            )
            for award in visible
        ],
    )
