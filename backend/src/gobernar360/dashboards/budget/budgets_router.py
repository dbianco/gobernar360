"""Budgets and their lines, with the modifications and the monthly execution of each.

Reading needs viewer access and loading needs editor access; deleting a whole budget needs
dashboard admin. Whatever is published follows every change.
"""

import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Path, Query
from pydantic import BaseModel
from sqlalchemy import Select, delete, select
from sqlalchemy.exc import IntegrityError

from gobernar360.core.errors import conflict, invalid_reference, validation_error
from gobernar360.dashboards.budget.access import KEY, Admin, Editor, Viewer
from gobernar360.dashboards.budget.figures import (
    DECEMBER,
    LineTotals,
    by_month,
    figures_out,
    line_totals,
)
from gobernar360.dashboards.budget.models import (
    ESTIMATED,
    PHASES,
    Amount,
    Budget,
    Category,
    Line,
    LineCategory,
    Modification,
)
from gobernar360.dashboards.budget.schemas import (
    BudgetIn,
    BudgetOut,
    BudgetPatch,
    CategoryRef,
    Kind,
    LineDetail,
    LineIn,
    LineOut,
    LinePatch,
    ModificationIn,
    ModificationOut,
    MonthIn,
    MonthOut,
)
from gobernar360.platform import publication
from gobernar360.platform.access import RequestContext
from gobernar360.platform.audit import apply_audit_fields, record_change
from gobernar360.platform.clock import Today
from gobernar360.platform.listing import (
    Page,
    PagingParams,
    SearchText,
    every_word,
    page_of,
)
from gobernar360.platform.tenant_crud import (
    create_entity,
    delete_entity,
    get_or_404,
    resolve,
    update_entity,
)

router = APIRouter()


def _update(
    ctx: RequestContext, entity: Any, changes: dict[str, Any], sent: BaseModel | dict[str, Any]
) -> None:
    """Like `update_entity`, with the trace as it was sent: amounts as text, never as floats."""
    for name, value in changes.items():
        setattr(entity, name, value)
    apply_audit_fields(ctx, entity, creating=False)
    ctx.db.flush()
    if isinstance(sent, BaseModel):
        sent = sent.model_dump(mode="json", exclude_unset=True)
    record_change(ctx, "update", entity, sent)


# Budgets


@router.get("/budgets")
def list_budgets(ctx: Viewer) -> list[BudgetOut]:
    return ctx.db.scalars(select(Budget).order_by(Budget.year.desc())).all()


@router.post("/budgets", status_code=201)
def create_budget(payload: BudgetIn, ctx: Editor) -> BudgetOut:
    try:
        return create_entity(ctx, Budget(**payload.model_dump()), payload.model_dump())
    except IntegrityError as error:
        raise conflict("There is already a budget for that year.") from error


@router.patch("/budgets/{budget_id}")
def update_budget(budget_id: uuid.UUID, payload: BudgetPatch, ctx: Editor) -> BudgetOut:
    budget = get_or_404(ctx, Budget, budget_id)
    update_entity(ctx, budget, payload.model_dump(exclude_unset=True))
    publication.refresh_content(ctx, KEY)
    return budget


@router.delete("/budgets/{budget_id}", status_code=204)
def delete_budget(budget_id: uuid.UUID, ctx: Admin) -> None:
    """Delete a year whole: its lines, modifications and execution."""
    budget = get_or_404(ctx, Budget, budget_id)
    lines = select(Line.id).where(Line.budget_id == budget.id)
    for model in (Amount, Modification):
        ctx.db.execute(delete(model).where(model.line_id.in_(lines)))
    ctx.db.execute(delete(Line).where(Line.budget_id == budget.id))
    delete_entity(ctx, budget)
    publication.refresh_content(ctx, KEY)


# Lines


def _categories(line: Line) -> list[CategoryRef]:
    links = sorted(
        line.categories,
        key=lambda link: (link.category.classification.position, link.category.classification.name),
    )
    return [
        CategoryRef(
            id=link.category_id,
            classification_id=link.classification_id,
            code=link.category.code,
            name=link.category.name,
        )
        for link in links
    ]


def line_out(line: Line, totals: LineTotals) -> LineOut:
    return LineOut(
        id=line.id,
        budget_id=line.budget_id,
        year=line.budget.year,
        currency=line.budget.currency,
        kind=line.kind,
        code=line.code,
        name=line.name,
        categories=_categories(line),
        figures=figures_out(totals, line.kind),
    )


def query_lines(
    budget_id: uuid.UUID,
    kind: str | None = None,
    category_id: uuid.UUID | None = None,
    q: str | None = None,
) -> Select[Any]:
    """The lines of a budget that match: expenses first, by code."""
    query = (
        select(Line)
        .where(Line.budget_id == budget_id, *every_word(q, Line.code, Line.name))
        .order_by(Line.kind, Line.code)
    )
    if kind is not None:
        query = query.where(Line.kind == kind)
    if category_id is not None:
        query = query.where(
            Line.id.in_(select(LineCategory.line_id).where(LineCategory.category_id == category_id))
        )
    return query


@router.get("/budgets/{budget_id}/lines")
def list_lines(
    budget_id: uuid.UUID,
    ctx: Viewer,
    paging: PagingParams,
    kind: Kind | None = None,
    category_id: uuid.UUID | None = None,
    q: SearchText = None,
    through: Annotated[int, Query(ge=1, le=DECEMBER)] = DECEMBER,
) -> Page[LineOut]:
    """The lines with their figures up to the end of a month."""
    budget = get_or_404(ctx, Budget, budget_id)
    page = page_of(ctx, query_lines(budget_id, kind, category_id, q), paging)
    totals = line_totals(ctx, budget, through, [line.id for line in page["items"]])
    return Page(
        items=[line_out(line, totals[line.id]) for line in page["items"]], total=page["total"]
    )


def check_categories(
    ctx: RequestContext, kind: str, category_ids: list[uuid.UUID]
) -> list[Category]:
    """The entries a line is given: existing ones, of different classifications that apply."""
    categories = [resolve(ctx, Category, entry, "category_ids") for entry in category_ids]
    if len({entry.classification_id for entry in categories}) < len(categories):
        raise validation_error("A line has at most one entry of each classification.")
    if any(entry.classification.applies_to not in (kind, "both") for entry in categories):
        raise invalid_reference("category_ids has a classification that is not for this kind.")
    return categories


def set_categories(ctx: RequestContext, line: Line, categories: list[Category]) -> None:
    wanted = {entry.classification_id: entry for entry in categories}
    for link in list(line.categories):
        entry = wanted.pop(link.classification_id, None)
        if entry is None:
            line.categories.remove(link)
        elif entry.id != link.category_id:
            link.category_id = entry.id
            link.category = entry
    for entry in wanted.values():
        line.categories.append(
            LineCategory(
                municipality_id=ctx.municipality_id,
                classification_id=entry.classification_id,
                category_id=entry.id,
                category=entry,
            )
        )


SAME_LINE = "The budget already has a line with that code."


@router.post("/lines", status_code=201)
def create_line(payload: LineIn, ctx: Editor) -> LineOut:
    budget = resolve(ctx, Budget, payload.budget_id, "budget_id")
    categories = check_categories(ctx, payload.kind, payload.category_ids)
    line = Line(**payload.model_dump(exclude={"category_ids"}))
    set_categories(ctx, line, categories)
    try:
        create_entity(ctx, line, payload.model_dump(mode="json"))
    except IntegrityError as error:
        raise conflict(SAME_LINE) from error
    publication.refresh_content(ctx, KEY)
    return line_out(line, line_totals(ctx, budget, DECEMBER, [line.id])[line.id])


def _detail(ctx: RequestContext, line: Line) -> LineDetail:
    totals = line_totals(ctx, line.budget, DECEMBER, [line.id])[line.id]
    modifications = ctx.db.scalars(
        select(Modification)
        .where(Modification.line_id == line.id)
        .order_by(Modification.date, Modification.created_at, Modification.id)
    )
    return LineDetail(
        **line_out(line, totals).model_dump(exclude={"figures"}),
        figures=figures_out(totals, line.kind),
        modifications=[ModificationOut.model_validate(row) for row in modifications],
        months=[
            MonthOut(month=month, **phases)
            for month, phases in by_month(ctx, line.budget, [line.id]).items()
        ],
    )


@router.get("/lines/{line_id}")
def get_line(line_id: uuid.UUID, ctx: Viewer) -> LineDetail:
    return _detail(ctx, get_or_404(ctx, Line, line_id))


@router.patch("/lines/{line_id}")
def update_line(line_id: uuid.UUID, payload: LinePatch, ctx: Editor) -> LineDetail:
    line = get_or_404(ctx, Line, line_id)
    changes = payload.model_dump(exclude_unset=True, exclude={"category_ids"})
    if payload.category_ids is not None:
        set_categories(ctx, line, check_categories(ctx, line.kind, payload.category_ids))
    try:
        _update(ctx, line, changes, payload)
    except IntegrityError as error:
        raise conflict(SAME_LINE) from error
    publication.refresh_content(ctx, KEY)
    return _detail(ctx, line)


@router.delete("/lines/{line_id}", status_code=204)
def delete_line(line_id: uuid.UUID, ctx: Editor) -> None:
    """Delete a line that has neither modifications nor execution."""
    delete_entity(ctx, get_or_404(ctx, Line, line_id))
    publication.refresh_content(ctx, KEY)


# Modifications


def _check_in_year(line: Line, day: date) -> None:
    if day.year != line.budget.year:
        raise validation_error("date must be within the budget's year.")


@router.post("/lines/{line_id}/modifications", status_code=201)
def create_modification(line_id: uuid.UUID, payload: ModificationIn, ctx: Editor) -> LineDetail:
    line = get_or_404(ctx, Line, line_id)
    _check_in_year(line, payload.date)
    modification = Modification(line_id=line.id, **payload.model_dump())
    create_entity(ctx, modification, payload.model_dump(mode="json") | {"line_id": str(line.id)})
    publication.refresh_content(ctx, KEY)
    return _detail(ctx, line)


@router.put("/modifications/{modification_id}")
def update_modification(
    modification_id: uuid.UUID, payload: ModificationIn, ctx: Editor
) -> LineDetail:
    modification = get_or_404(ctx, Modification, modification_id)
    line = get_or_404(ctx, Line, modification.line_id)
    _check_in_year(line, payload.date)
    _update(ctx, modification, payload.model_dump(), payload)
    publication.refresh_content(ctx, KEY)
    return _detail(ctx, line)


@router.delete("/modifications/{modification_id}", status_code=204)
def delete_modification(modification_id: uuid.UUID, ctx: Editor) -> None:
    delete_entity(ctx, get_or_404(ctx, Modification, modification_id))
    publication.refresh_content(ctx, KEY)


# Monthly execution


def is_future(year: int, month: int, phase: str, today: date) -> bool:
    """Whether the month cannot have anything in that phase yet: nothing is executed before
    it starts. What is expected of a month can be said beforehand."""
    return phase != ESTIMATED and (year, month) > (today.year, today.month)


@router.put("/lines/{line_id}/months/{month}")
def set_month(
    line_id: uuid.UUID,
    month: Annotated[int, Path(ge=1, le=DECEMBER)],
    payload: MonthIn,
    ctx: Editor,
    today: Today,
) -> LineDetail:
    """Write what a line moved in a month. It replaces what the month had in those phases."""
    line = get_or_404(ctx, Line, line_id)
    sent = payload.model_dump(exclude_unset=True)
    for phase, amount in sent.items():
        if phase not in PHASES[line.kind]:
            raise validation_error(f"{phase} is not a phase of this kind of line.")
        if amount is not None and is_future(line.budget.year, month, phase, today):
            raise validation_error("A month that has not started has no execution.")
    stored = {
        row.phase: row
        for row in ctx.db.scalars(
            select(Amount).where(Amount.line_id == line.id, Amount.month == month)
        )
    }
    for phase, amount in sent.items():
        row = stored.get(phase)
        if amount is None:
            if row is not None:
                delete_entity(ctx, row)
        elif row is None:
            fields = {"line_id": line.id, "month": month, "phase": phase}
            trace = fields | {"line_id": str(line.id), "amount": f"{amount:.2f}"}
            create_entity(ctx, Amount(**fields, amount=amount), trace)
        elif row.amount != amount:
            _update(ctx, row, {"amount": amount}, {"amount": f"{amount:.2f}"})
    publication.refresh_content(ctx, KEY)
    return _detail(ctx, line)
