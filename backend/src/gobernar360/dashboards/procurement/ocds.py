"""A process as open contracting data: a release of OCDS 1.1.5 (`docs/standards/schemas`).

The dashboard already speaks the standard's language, so this only arranges what it has. A
release is always what anybody may read, whoever downloads it:

- never an internal note, nor the paper of a payment;
- the offers, and even how many there are, only once there is an award in force;
- a proposed award, not until it is one;
- a person who sells to the municipality, without a name or a CUIT: only organisations have
  them (`platform.parties`).

Nothing here depends on today's date, so the same process always gives the same release, with
the same identifier.
"""

import hashlib
import json
import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from gobernar360.core.config import get_settings
from gobernar360.dashboards.procurement.models import (
    ACTIVE,
    BUDGET_LINE,
    PLANNING,
    PROJECT,
    WITHDRAWN,
    Award,
    Contract,
    ContractMilestone,
    Event,
    Offer,
    Payment,
    Tender,
)
from gobernar360.dashboards.registry import PartyRecord, SubjectRecord
from gobernar360.platform.clock import LOCAL_TIMEZONE
from gobernar360.platform.subjects import Subject
from gobernar360.platform.texts import text

VERSION = "1.1"
# The register of Argentine tax numbers, as org-id.guide calls it.
TAX_ID_SCHEME = "AR-CUIT"
END_OF_DAY = time(23, 59, 59)
# The letters that stand for the digits of an id: see `open_id`.
_LETTERS = str.maketrans("0123456789", "ghijklmnop")


def ocid(municipality: str, number: int) -> str:
    """The process's identifier, for good: who publishes, the municipality and its number."""
    return f"{get_settings().ocds_prefix}-{municipality}-{number}"


def open_id(value: uuid.UUID) -> str:
    """An id of ours for others to use. Without digits: a run of them could be the document
    number of somebody, and nothing published may have one."""
    return value.hex.translate(_LETTERS)


@dataclass(frozen=True)
class Buyer:
    name: str
    # Digits only, or empty.
    tax_id: str
    # Identifies it when it has no tax number.
    slug: str


@dataclass(frozen=True)
class Process:
    """A process with everything its release is made of."""

    tender: Tender
    awards: Sequence[Award] = ()
    offers: Sequence[Offer] = ()
    contracts: Mapping[uuid.UUID, Sequence[Contract]] = field(default_factory=dict)
    payments: Mapping[uuid.UUID, Sequence[Payment]] = field(default_factory=dict)
    milestones: Mapping[uuid.UUID, Sequence[ContractMilestone]] = field(default_factory=dict)
    # The corrections made since the call.
    amendments: Sequence[Event] = ()
    # Those of its parties that are organisations: the rest are not named.
    organisations: Mapping[Subject, PartyRecord] = field(default_factory=dict)
    # What its links point at, by role; only those whoever asked may tell.
    links: Mapping[str, SubjectRecord] = field(default_factory=dict)


def _moment(day: date, at: time = time.min) -> str:
    return datetime.combine(day, at, LOCAL_TIMEZONE).isoformat()


def _period(start: date | None, end: date | None, at: time | None = None) -> dict[str, Any]:
    return _some(
        startDate=start and _moment(start),
        endDate=end and _moment(end, at or END_OF_DAY),
    )


def _value(amount: Decimal | None, currency: str) -> dict[str, Any]:
    return {} if amount is None else {"amount": float(amount), "currency": currency}


def _some(**fields: Any) -> dict[str, Any]:
    """Only the fields that say something: the standard asks not to publish empty ones."""
    return {name: value for name, value in fields.items() if value not in (None, "", [], {})}


class _Parties:
    """The organisations of a release: each once, with all that it does in it."""

    def __init__(self, organisations: Mapping[Subject, PartyRecord]) -> None:
        self.organisations = organisations
        self.entries: dict[Any, dict[str, Any]] = {}

    def buyer(self, buyer: Buyer, *roles: str) -> dict[str, str]:
        return self._add("buyer", buyer.name, buyer.tax_id, buyer.slug, roles)

    def party(self, subject: Subject, role: str) -> dict[str, str]:
        known = self.organisations.get(subject)
        if known is None:
            # Numbered, so two persons of the same process are told apart and the same one in
            # two processes is not.
            number = sum(isinstance(key, Subject) for key in self.entries) + 1
            name = text("procurement.ocds.person")
            return self._add(subject, name, "", f"person-{number}", (role,))
        return self._add(subject, known.label, known.tax_id, "", (role,))

    def _add(
        self, key: Any, name: str, tax_id: str, otherwise: str, roles: Sequence[str]
    ) -> dict[str, str]:
        if key not in self.entries:
            entry = {"id": otherwise, "name": name, "roles": []}
            if tax_id:
                entry["id"] = f"{TAX_ID_SCHEME}-{tax_id}"
                entry["identifier"] = {"scheme": TAX_ID_SCHEME, "id": tax_id, "legalName": name}
            self.entries[key] = entry
        entry = self.entries[key]
        entry["roles"] += [role for role in roles if role not in entry["roles"]]
        return {"id": entry["id"], "name": entry["name"]}


def _planning(process: Process) -> dict[str, Any]:
    line, project = process.links.get(BUDGET_LINE), process.links.get(PROJECT)
    return _some(
        rationale=process.tender.rationale,
        budget=_some(
            id=line and (line.reference or open_id(line.id)),
            description=line and line.label,
            project=project and project.label,
            projectID=project and (project.reference or open_id(project.id)),
        ),
    )


def _amendment(event: Event) -> dict[str, Any]:
    """That something was corrected after the call, and what. The reason is internal."""
    names = (text(f"procurement.ocds.fields.{change['field']}") for change in event.changes)
    return {
        "id": open_id(event.id),
        "date": event.happened_at.astimezone(LOCAL_TIMEZONE).isoformat(timespec="seconds"),
        "description": text("procurement.ocds.amendment", fields=", ".join(names)),
    }


def _tender(process: Process, buyer: Buyer, parties: _Parties) -> dict[str, Any]:
    tender = process.tender
    tenderers = []
    if any(award.status == ACTIVE for award in process.awards):
        tenderers = [
            parties.party(offer.subject, "tenderer")
            for offer in process.offers
            if offer.status != WITHDRAWN
        ]
    return _some(
        id=str(tender.number),
        title=tender.title,
        description=tender.description,
        status=tender.status,
        procuringEntity=parties.buyer(buyer, "buyer", "procuringEntity"),
        value=_value(tender.value, tender.currency),
        procurementMethod=tender.method,
        procurementMethodDetails=tender.method_details,
        procurementMethodRationale=tender.method_rationale,
        mainProcurementCategory=tender.category,
        tenderPeriod=_period(tender.opens_on, tender.closes_on, tender.closes_at),
        numberOfTenderers=len(tenderers) or None,
        tenderers=tenderers,
        amendments=[_amendment(event) for event in process.amendments],
    )


def _award(award: Award, currency: str, parties: _Parties) -> dict[str, Any]:
    return _some(
        id=open_id(award.id),
        description=award.description,
        status=award.status,
        date=_moment(award.date),
        value=_value(award.value, currency),
        suppliers=[parties.party(award.subject, "supplier")],
    )


def _milestone(milestone: ContractMilestone) -> dict[str, Any]:
    return _some(
        id=open_id(milestone.id),
        title=milestone.title,
        type="delivery",
        dueDate=_moment(milestone.due_on, END_OF_DAY),
        dateMet=milestone.met_on and _moment(milestone.met_on),
        status="met" if milestone.met_on else "scheduled",
    )


def _contract(
    contract: Contract, award: Award, process: Process, buyer: Buyer, parties: _Parties
) -> dict[str, Any]:
    currency = process.tender.currency
    transactions = [
        {
            "id": open_id(payment.id),
            "date": _moment(payment.date),
            "value": _value(payment.amount, currency),
            "payer": parties.buyer(buyer, "payer"),
            "payee": parties.party(award.subject, "payee"),
        }
        for payment in process.payments.get(contract.id, ())
    ]
    return _some(
        id=open_id(contract.id),
        awardID=open_id(award.id),
        title=contract.reference,
        description=contract.description,
        status=contract.status,
        period=_period(contract.starts_on, contract.ends_on),
        value=_value(contract.value, currency),
        dateSigned=contract.signed_on and _moment(contract.signed_on),
        implementation=_some(
            transactions=transactions,
            milestones=[
                _milestone(milestone) for milestone in process.milestones.get(contract.id, ())
            ],
        ),
    )


def _sections(process: Process, buyer: Buyer) -> dict[str, Any]:
    tender = process.tender
    parties = _Parties(process.organisations)
    if tender.status == WITHDRAWN:
        # The standard's word for it: nothing else is said about this process.
        sections = {"tender": {"id": str(tender.number), "status": tender.status}}
        return sections | {"buyer": parties.buyer(buyer, "buyer"), "parties": _listed(parties)}
    awards = [award for award in process.awards if award.took_effect]
    sections = _some(
        buyer=parties.buyer(buyer, "buyer", "procuringEntity"),
        planning=_planning(process),
        tender=_tender(process, buyer, parties),
        awards=[_award(award, tender.currency, parties) for award in awards],
        contracts=[
            _contract(contract, award, process, buyer, parties)
            for award in awards
            for contract in process.contracts.get(award.id, ())
        ],
    )
    return sections | {"parties": _listed(parties)}


def _listed(parties: _Parties) -> list[dict[str, Any]]:
    return list(parties.entries.values())


def _tags(status: str, sections: dict[str, Any]) -> list[str]:
    """What the release tells of the process so far."""
    if status == PLANNING:
        return ["planning"]
    contracts = sections.get("contracts", [])
    return [
        tag
        for tag, told in (
            ("planning", "planning" in sections),
            ("tender", True),
            ("award", "awards" in sections),
            ("contract", bool(contracts)),
            ("implementation", any("implementation" in contract for contract in contracts)),
        )
        if told
    ]


def release(process: Process, buyer: Buyer) -> dict[str, Any]:
    """The process as it stands, whole, in one release."""
    identifier = ocid(buyer.slug, process.tender.number)
    sections = _sections(process, buyer)
    content = {
        "ocid": identifier,
        "date": process.tender.updated_at.astimezone(LOCAL_TIMEZONE).isoformat(timespec="seconds"),
        "tag": _tags(process.tender.status, sections),
        "initiationType": "tender",
        "language": "es",
        **sections,
    }
    # Two releases with the same id must say the same, so the id is what they say.
    digest = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
    return {"id": f"{identifier}-{digest[:16].translate(_LETTERS)}", **content}


def package(releases: Collection[dict[str, Any]], buyer: Buyer, uri: str) -> dict[str, Any]:
    """A release package. There must be some release: the standard has no empty one."""
    return {
        "uri": uri,
        "version": VERSION,
        "publishedDate": max(release["date"] for release in releases),
        "publisher": _some(
            name=buyer.name, scheme=buyer.tax_id and TAX_ID_SCHEME, uid=buyer.tax_id
        ),
        "releases": list(releases),
    }
