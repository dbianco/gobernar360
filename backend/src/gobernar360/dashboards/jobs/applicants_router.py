"""Who is looking for a job, and what they applied to. Only for editors and above: viewers get
how many there are, with the offers and in the summary.

The dashboard lists and opens only the people it incorporated. The rest of the registry is reachable
in one way: looking a person up by exact document number or CUIL before adding them, so the
same person is not loaded twice.
"""

import uuid

from fastapi import APIRouter
from sqlalchemy import func, select

from gobernar360.core.errors import (
    already_applied,
    already_registered,
    offer_not_open,
    validation_error,
)
from gobernar360.dashboards.jobs.access import Editor
from gobernar360.dashboards.jobs.models import APPLIED, OPEN, Applicant, Application, Offer
from gobernar360.dashboards.jobs.offers_router import count_applications
from gobernar360.dashboards.jobs.schemas import (
    ApplicantIn,
    ApplicantOut,
    ApplicantPatch,
    ApplicantRow,
    ApplicationIn,
    ApplicationOut,
    ApplicationPatch,
    LookupOut,
)
from gobernar360.platform import people
from gobernar360.platform.access import RequestContext
from gobernar360.platform.clock import Today
from gobernar360.platform.listing import Page, PagingParams, SearchText, every_word, page_of
from gobernar360.platform.models import Person
from gobernar360.platform.tenant_crud import (
    create_entity,
    delete_entity,
    get_or_404,
    resolve,
    update_entity,
)

router = APIRouter()


def _registered(ctx: RequestContext, person: Person) -> Applicant | None:
    return ctx.db.scalar(select(Applicant).where(Applicant.person_id == person.id))


@router.get("/applicants")
def list_applicants(ctx: Editor, paging: PagingParams, q: SearchText = None) -> Page[ApplicantRow]:
    """By name, document or what their profile says."""
    query = (
        select(Applicant)
        .join(Person, Applicant.person_id == Person.id)
        .where(
            *every_word(
                q, Person.first_name, Person.last_name, Applicant.profile, document=Person.dni
            )
        )
        .order_by(func.unaccent(Person.last_name), func.unaccent(Person.first_name), Applicant.id)
    )
    page = page_of(ctx, query, paging)
    counts = count_applications(ctx, Application.applicant_id, [row.id for row in page["items"]])
    return {
        "items": [
            {"id": row.id, "person": row.person, "profile": row.profile}
            | {"applications": counts[row.id]}
            for row in page["items"]
        ],
        "total": page["total"],
    }


@router.get("/applicants/lookup")
def look_up(
    ctx: Editor, dni: people.DocumentQuery = None, cuil: people.DocumentQuery = None
) -> LookupOut:
    """Whether the registry already has a person with this document or this CUIL."""
    person = people.look_up(ctx, dni, cuil)
    registered = _registered(ctx, person) if person else None
    return LookupOut(person=person, registered_id=registered.id if registered else None)


@router.post("/applicants", status_code=201)
def create_applicant(payload: ApplicantIn, ctx: Editor) -> ApplicantOut:
    existing = people.find_same(ctx, payload.person)
    if existing is None:
        person = people.create_person(ctx, payload.person)
    elif _registered(ctx, existing):
        raise already_registered()
    else:
        # Only what was actually sent replaces the registry's data.
        person = people.update_person(ctx, existing, payload.person.model_dump(exclude_unset=True))
    values = {"person_id": person.id, "profile": payload.profile}
    applicant = create_entity(ctx, Applicant(**values), values)
    ctx.db.refresh(applicant)
    return applicant


@router.get("/applicants/{applicant_id}")
def get_applicant(applicant_id: uuid.UUID, ctx: Editor) -> ApplicantOut:
    return get_or_404(ctx, Applicant, applicant_id)


@router.patch("/applicants/{applicant_id}")
def update_applicant(applicant_id: uuid.UUID, payload: ApplicantPatch, ctx: Editor) -> ApplicantOut:
    applicant = get_or_404(ctx, Applicant, applicant_id)
    changes = payload.model_dump(exclude_unset=True)
    people.update_person(ctx, applicant.person, changes.pop("person", {}))
    if changes:
        update_entity(ctx, applicant, changes)
    ctx.db.refresh(applicant)
    return applicant


@router.delete("/applicants/{applicant_id}", status_code=204)
def delete_applicant(applicant_id: uuid.UUID, ctx: Editor) -> None:
    """Take the person out of this dashboard with what they applied to, and out of the registry
    when nobody else uses them."""
    applicant = get_or_404(ctx, Applicant, applicant_id)
    person = applicant.person
    delete_entity(ctx, applicant)
    people.release_person(ctx, person)


def _applications(ctx: RequestContext, condition) -> list[Application]:
    return ctx.db.scalars(
        select(Application)
        .where(condition)
        .order_by(Application.applied_on.desc(), Application.created_at.desc(), Application.id)
    ).all()


@router.get("/offers/{offer_id}/applications")
def applications_of_offer(offer_id: uuid.UUID, ctx: Editor) -> list[ApplicationOut]:
    get_or_404(ctx, Offer, offer_id)
    return _applications(ctx, Application.offer_id == offer_id)


@router.get("/applicants/{applicant_id}/applications")
def applications_of_applicant(applicant_id: uuid.UUID, ctx: Editor) -> list[ApplicationOut]:
    get_or_404(ctx, Applicant, applicant_id)
    return _applications(ctx, Application.applicant_id == applicant_id)


@router.post("/offers/{offer_id}/applications", status_code=201)
def apply(offer_id: uuid.UUID, payload: ApplicationIn, ctx: Editor, today: Today) -> ApplicationOut:
    """Somebody applies to an offer, loaded by an employee. After its last day too: what they
    left on paper is loaded when there is time."""
    offer = get_or_404(ctx, Offer, offer_id)
    applicant = resolve(ctx, Applicant, payload.applicant_id, "applicant_id")
    if offer.state != OPEN:
        raise offer_not_open()
    applied_on = payload.applied_on or today
    if applied_on > today:
        raise validation_error("applied_on is in the future.")
    twice = select(Application.id).where(
        Application.offer_id == offer.id, Application.applicant_id == applicant.id
    )
    if ctx.db.scalar(twice) is not None:
        raise already_applied()
    values = {
        "offer_id": offer.id,
        "applicant_id": applicant.id,
        "applied_on": applied_on,
        "state": APPLIED,
        "state_on": applied_on,
    }
    application = create_entity(ctx, Application(**values), values)
    ctx.db.refresh(application)
    return application


@router.patch("/applications/{application_id}")
def move_application(
    application_id: uuid.UUID, payload: ApplicationPatch, ctx: Editor, today: Today
) -> ApplicationOut:
    """Say how it went. Any state can follow any other: people correct themselves."""
    application = get_or_404(ctx, Application, application_id)
    if payload.state != application.state:
        update_entity(ctx, application, {"state": payload.state, "state_on": today})
    return application


@router.delete("/applications/{application_id}", status_code=204)
def delete_application(application_id: uuid.UUID, ctx: Editor) -> None:
    """For one loaded by mistake. Whoever was not chosen is discarded instead."""
    delete_entity(ctx, get_or_404(ctx, Application, application_id))
