"""How the municipality classifies its budget: its classifications and their entries.

Reading needs viewer access; changing them needs dashboard admin.
"""

import uuid
from contextlib import contextmanager

from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from gobernar360.core.errors import conflict
from gobernar360.dashboards.budget import presets
from gobernar360.dashboards.budget.access import KEY, Admin, Viewer
from gobernar360.dashboards.budget.models import Category, Classification
from gobernar360.dashboards.budget.schemas import (
    CategoryIn,
    CategoryOut,
    CategoryPatch,
    ClassificationIn,
    ClassificationOut,
    ClassificationPatch,
)
from gobernar360.platform import publication
from gobernar360.platform.tenant_crud import (
    create_entity,
    delete_entity,
    get_or_404,
    resolve,
    update_entity,
)

router = APIRouter()


@contextmanager
def _unique(message: str):
    """Answer a repeated name, code or concept with a clear conflict."""
    try:
        yield
    except IntegrityError as error:
        # The request's transaction is rolled back, which also drops the audit entry.
        raise conflict(message) from error


SAME_CLASSIFICATION = "Another classification has that name, or that concept and level."
SAME_CATEGORY = "The classification already has an entry with that code or name."


def all_classifications(ctx: Viewer) -> list[Classification]:
    return list(
        ctx.db.scalars(
            select(Classification).order_by(Classification.position, Classification.name)
        )
    )


@router.get("/classifications")
def list_classifications(ctx: Viewer) -> list[ClassificationOut]:
    return all_classifications(ctx)


@router.post("/classifications", status_code=201)
def create_classification(payload: ClassificationIn, ctx: Admin) -> ClassificationOut:
    last = ctx.db.scalar(select(func.max(Classification.position)))
    position = 0 if last is None else last + 1
    fields = payload.model_dump()
    with _unique(SAME_CLASSIFICATION):
        return create_entity(ctx, Classification(**fields, position=position), fields)


@router.post("/classifications/model", status_code=201)
def start_from_the_model(ctx: Admin) -> list[ClassificationOut]:
    """Create the usual classifications, when the municipality has none yet."""
    if all_classifications(ctx):
        raise conflict("The municipality already has classifications.")
    presets.create_model(ctx)
    return all_classifications(ctx)


@router.patch("/classifications/{classification_id}")
def update_classification(
    classification_id: uuid.UUID, payload: ClassificationPatch, ctx: Admin
) -> ClassificationOut:
    classification = get_or_404(ctx, Classification, classification_id)
    with _unique(SAME_CLASSIFICATION):
        update_entity(ctx, classification, payload.model_dump(exclude_unset=True))
    # Which classification the areas are in may have changed, and with it what is published.
    publication.refresh_content(ctx, KEY)
    return classification


@router.delete("/classifications/{classification_id}", status_code=204)
def delete_classification(classification_id: uuid.UUID, ctx: Admin) -> None:
    delete_entity(ctx, get_or_404(ctx, Classification, classification_id))


@router.get("/categories")
def list_categories(ctx: Viewer, classification_id: uuid.UUID | None = None) -> list[CategoryOut]:
    query = select(Category).order_by(Category.code, Category.name)
    if classification_id is not None:
        query = query.where(Category.classification_id == classification_id)
    return ctx.db.scalars(query).all()


@router.post("/categories", status_code=201)
def create_category(payload: CategoryIn, ctx: Admin) -> CategoryOut:
    resolve(ctx, Classification, payload.classification_id, "classification_id")
    with _unique(SAME_CATEGORY):
        return create_entity(ctx, Category(**payload.model_dump()), payload.model_dump())


@router.patch("/categories/{category_id}")
def update_category(category_id: uuid.UUID, payload: CategoryPatch, ctx: Admin) -> CategoryOut:
    category = get_or_404(ctx, Category, category_id)
    with _unique(SAME_CATEGORY):
        update_entity(ctx, category, payload.model_dump(exclude_unset=True))
    # A published area shows its name and its description.
    publication.refresh_content(ctx, KEY)
    return category


@router.delete("/categories/{category_id}", status_code=204)
def delete_category(category_id: uuid.UUID, ctx: Admin) -> None:
    delete_entity(ctx, get_or_404(ctx, Category, category_id))
    publication.refresh_content(ctx, KEY)
