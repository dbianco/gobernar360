"""Keeping what is published as transparencia activa, for whoever manages the open data.

A table is saved whole: one change, one version for the public. Whether it is shown is decided
in the open-data catalogue, dataset by dataset; nothing here shows one. The names of the
officials go out only if the administrators of the municipality decide it.
"""

import hashlib
import json
from collections.abc import Iterable, Iterator
from datetime import date, datetime
from decimal import Decimal
from typing import IO, Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import delete, select

from gobernar360.core.errors import (
    dataset_unchanged,
    document_too_large,
    not_a_pdf,
    not_found,
    ordinance_needs_document,
    table_changed,
    table_names_someone,
    validation_error,
)
from gobernar360.platform import clock, publication
from gobernar360.platform.access import (
    RequestContext,
    require_municipality_admin,
    require_open_data_manager,
)
from gobernar360.platform.audit import apply_audit_fields, record_change
from gobernar360.platform.clock import Today
from gobernar360.platform.names import PersonFinder
from gobernar360.platform.open_data import catalogue, files, versions
from gobernar360.platform.transparency import datasets, package, template
from gobernar360.platform.transparency.models import (
    MAX_CATEGORY,
    MAX_POST,
    Official,
    Ordinance,
    OrdinanceFile,
    SalaryScale,
    SalaryScaleItem,
    StaffNamesDecision,
)

router = APIRouter(prefix="/transparency", tags=["transparency"])

Manager = Annotated[RequestContext, Depends(require_open_data_manager)]
Admin = Annotated[RequestContext, Depends(require_municipality_admin)]
Kind = Literal["budget", "tariff"]
MAX_ROWS = 500
# A scanned ordinance with its annexes.
MAX_DOCUMENT_BYTES = 25 * 1024 * 1024
FIRST_YEAR = 1990
# Months after which a scale, with salaries that change as often as they do, looks forgotten.
OLD_SCALE_MONTHS = 6


def _line(length: int, least: int = 0) -> Any:
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=least, max_length=length)
    ]


Note = _line(500)


def _month(value: str) -> date:
    return date(int(value[:4]), int(value[5:]), 1)


MonthPath = Annotated[str, Path(pattern=r"^(19|20)\d\d-(0[1-9]|1[0-2])$")]


class ScaleItem(BaseModel):
    post: _line(MAX_POST, 1)
    category: _line(MAX_CATEGORY) = ""
    basic_salary: Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]


class ScaleIn(BaseModel):
    items: Annotated[list[ScaleItem], Field(min_length=1, max_length=MAX_ROWS)]
    # What the table was when it was opened; None for a month that has none.
    base: str | None = None
    note: Note = ""

    @model_validator(mode="after")
    def posts_are_not_repeated(self) -> "ScaleIn":
        keys = [datasets.salary_key(item.post, item.category) for item in self.items]
        if len(set(keys)) != len(keys):
            raise ValueError("a post and category are repeated")
        return self


class ScaleItemOut(BaseModel):
    post: str
    category: str
    basic_salary: float


class ScaleOut(BaseModel):
    # 2026-09.
    month: str
    # As the Province writes it: sept-26.
    label: str
    # The one that rules today; a later one waits for its month.
    in_force: bool
    items: list[ScaleItemOut]
    revision: str


class StaffRow(BaseModel):
    last_name: _line(100, 1)
    first_name: _line(100, 1)
    level: _line(100) = ""
    post: _line(MAX_POST, 1)
    category: _line(MAX_CATEGORY) = ""
    duties: _line(1000) = ""
    reports_to: _line(200) = ""
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def ends_after_it_starts(self) -> "StaffRow":
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date is before start_date")
        return self


class StaffIn(BaseModel):
    rows: Annotated[list[StaffRow], Field(max_length=MAX_ROWS)]
    base: str
    note: Note = ""


class StaffRowOut(StaffRow):
    # Of the scale in force; None when it has no such post and category.
    basic_salary: float | None
    in_office: bool


class DecisionOut(BaseModel):
    publish: bool
    reason: str
    decided_at: datetime
    decided_by: str


class StaffOut(BaseModel):
    rows: list[StaffRowOut]
    revision: str
    publishes_names: bool
    # Only administrators decide.
    can_decide: bool
    decisions: list[DecisionOut]


class NamesIn(BaseModel):
    publish: bool
    reason: Note = ""


class OrdinanceIn(BaseModel):
    number: _line(100) = ""
    approved_on: date | None = None
    # Where it is published. Empty: it keeps the document it has.
    link: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=1000, pattern=r"^(https?://\S+)?$")
    ] = ""
    note: Note = ""


class OrdinanceOut(BaseModel):
    kind: Kind
    year: int
    number: str
    approved_on: date | None
    link: str
    # Of the document attached, if there is one.
    bytes: int | None


class PendingOut(BaseModel):
    """Something that is missing or looks forgotten, for the web app to say it."""

    code: str
    params: dict[str, str | int] = {}


class DatasetStateOut(BaseModel):
    key: str
    title: str
    published: bool
    rows: int
    version: int | None
    pending: list[PendingOut]


class OverviewOut(BaseModel):
    page_enabled: bool
    slug: str
    # Whether the catalogue is presented: without it nothing can be shown.
    ready: bool
    datasets: list[DatasetStateOut]


def _revision(rows: Iterable[BaseModel]) -> str:
    """Tells whether a table is still the one somebody opened."""
    told = [row.model_dump(mode="json") for row in rows]
    return hashlib.sha256(json.dumps(told).encode()).hexdigest()[:32]


def _refuse_names(
    rows: Iterable[tuple[int, dict[str, str]]], finders: Iterable[Any], note: str = ""
) -> None:
    """No text of a table names anybody, whatever is decided about the columns of names."""
    finders = list(finders)
    found = [
        {"row": row, "field": field}
        for row, texts in [*rows, (0, {"note": note})]
        for field, value in texts.items()
        if value and any(finder(value) for finder in finders)
    ]
    if found:
        raise table_names_someone(found)


def _changed(ctx: RequestContext, keys: Iterable[str], changes: dict[str, Any], note: str) -> None:
    """Have the next version of some datasets signed by whoever changed what they are made of."""
    kept = catalogue.datasets_of(ctx)
    for key in keys:
        if key in kept:
            versions.sign(ctx, kept[key], changes, note)


# The salary scale


def _scale_items(entry: datasets.Scale) -> list[ScaleItemOut]:
    return [
        ScaleItemOut(post=item.post, category=item.category, basic_salary=float(item.basic_salary))
        for item in entry.items
    ]


def _scales(ctx: RequestContext, today: date) -> list[ScaleOut]:
    found = datasets.scales_of(ctx)
    ruling = datasets.in_force(found, today)
    return [
        ScaleOut(
            month=f"{entry.scale.month:%Y-%m}",
            label=datasets.month_label(entry.scale.month),
            in_force=bool(ruling) and entry is ruling[0],
            items=_scale_items(entry),
            revision=_revision(_scale_items(entry)),
        )
        for entry in found
    ]


def _scale_of(ctx: RequestContext, month: str) -> datasets.Scale | None:
    first = _month(month)
    return next((s for s in datasets.scales_of(ctx) if s.scale.month == first), None)


@router.get("/salary-scales")
def list_scales(ctx: Manager, today: Today) -> list[ScaleOut]:
    """Every scale, the last month first."""
    return _scales(ctx, today)


class CsvIn(BaseModel):
    csv: Annotated[str, Field(max_length=files.MAX_CHARACTERS)]


@router.post("/salary-scales/read")
def read_scale(ctx: Manager, body: CsvIn) -> list[ScaleItem]:
    """A file in the template of the Province, as rows to look at before saving them."""
    return [ScaleItem(**row) for row in template.read_salary_scale(body.csv)]


@router.put("/salary-scales/{month}")
def save_scale(ctx: Manager, today: Today, month: MonthPath, body: ScaleIn) -> list[ScaleOut]:
    """Save the scale of a month: a new one, or a correction of the one it has."""
    officials = datasets.officials_of(ctx)
    texts = [(i, {"post": r.post, "category": r.category}) for i, r in enumerate(body.items, 1)]
    _refuse_names(texts, (PersonFinder(ctx), datasets.names_of(officials)), body.note)
    publication.refresh_datasets(ctx, today)
    entry = _scale_of(ctx, month)
    if (entry and _revision(_scale_items(entry))) != body.base:
        raise table_changed()
    if entry and _revision(_scale_items(entry)) == _revision(
        ScaleItemOut(**item.model_dump()) for item in body.items
    ):
        raise dataset_unchanged()
    if entry is None:
        scale = SalaryScale(municipality_id=ctx.municipality_id, month=_month(month))
        apply_audit_fields(ctx, scale, creating=True)
        ctx.db.add(scale)
    else:
        scale = entry.scale
        apply_audit_fields(ctx, scale, creating=False)
        ctx.db.execute(delete(SalaryScaleItem).where(SalaryScaleItem.scale_id == scale.id))
    ctx.db.flush()
    ctx.db.add_all(
        SalaryScaleItem(
            municipality_id=ctx.municipality_id,
            scale_id=scale.id,
            position=position,
            **item.model_dump(),
        )
        for position, item in enumerate(body.items)
    )
    ctx.db.flush()
    changes = {"month": month, "items": [item.model_dump(mode="json") for item in body.items]}
    record_change(ctx, "update" if entry else "create", scale, changes)
    _changed(ctx, (datasets.SALARY_SCALE, datasets.STAFF), {"salary_scale": month}, body.note)
    publication.refresh_datasets(ctx, today)
    return _scales(ctx, today)


@router.delete("/salary-scales/{month}")
def delete_scale(ctx: Manager, today: Today, month: MonthPath) -> list[ScaleOut]:
    publication.refresh_datasets(ctx, today)
    entry = _scale_of(ctx, month)
    if entry is None:
        raise not_found()
    record_change(ctx, "delete", entry.scale, {"month": month})
    ctx.db.delete(entry.scale)
    ctx.db.flush()
    _changed(ctx, (datasets.SALARY_SCALE, datasets.STAFF), {"salary_scale": None}, "")
    publication.refresh_datasets(ctx, today)
    return _scales(ctx, today)


# The staff list


def _staff_rows(officials: Iterable[Official]) -> list[StaffRow]:
    return [StaffRow.model_validate(official, from_attributes=True) for official in officials]


def _staff_out(ctx: RequestContext, today: date) -> StaffOut:
    officials = datasets.officials_of(ctx)
    paid = datasets.salaries(datasets.scales_of(ctx), today)
    working = {official.id for official in datasets.in_office(officials, today)}
    decisions = datasets.decisions_of(ctx)
    rows = _staff_rows(officials)
    return StaffOut(
        rows=[
            StaffRowOut(
                **row.model_dump(),
                basic_salary=paid.get(datasets.salary_key(row.post, row.category)),
                in_office=official.id in working,
            )
            for row, official in zip(rows, officials, strict=True)
        ],
        revision=_revision(rows),
        publishes_names=datasets.publishes_names(decisions),
        can_decide=ctx.membership.is_admin,
        decisions=[
            DecisionOut(
                publish=decision.publish,
                reason=decision.reason,
                decided_at=decision.decided_at,
                decided_by=decision.decided_by_name,
            )
            for decision in decisions
        ],
    )


@router.get("/staff")
def get_staff(ctx: Manager, today: Today) -> StaffOut:
    return _staff_out(ctx, today)


@router.post("/staff/read")
def read_staff(ctx: Manager, body: CsvIn) -> list[StaffRow]:
    """A file in the template of the Province, as rows to look at before saving them."""
    return [StaffRow(**row) for row in template.read_staff(body.csv)]


@router.put("/staff")
def save_staff(ctx: Manager, today: Today, body: StaffIn) -> StaffOut:
    """Save the whole list."""
    named = datasets.names_of(Official(**row.model_dump()) for row in body.rows)
    texts = [
        (
            index,
            row.model_dump(include={"level", "post", "category", "duties", "reports_to"}),
        )
        for index, row in enumerate(body.rows, start=1)
    ]
    _refuse_names(texts, (PersonFinder(ctx), named), body.note)
    publication.refresh_datasets(ctx, today)
    before = _staff_rows(datasets.officials_of(ctx))
    if _revision(before) != body.base:
        raise table_changed()
    if before == body.rows:
        raise dataset_unchanged()
    ctx.db.execute(delete(Official).where(Official.municipality_id == ctx.municipality_id))
    ctx.db.add_all(
        Official(municipality_id=ctx.municipality_id, position=position, **row.model_dump())
        for position, row in enumerate(body.rows)
    )
    ctx.db.flush()
    _record_staff(ctx, before, body.rows)
    _changed(ctx, (datasets.STAFF,), {"officials": len(body.rows)}, body.note)
    publication.refresh_datasets(ctx, today)
    return _staff_out(ctx, today)


def _record_staff(ctx: RequestContext, before: list[StaffRow], after: list[StaffRow]) -> None:
    """In the audit log, which only the municipality reads: who came, changed or left."""
    old = {(row.last_name, row.first_name): row for row in before}
    new = {(row.last_name, row.first_name): row for row in after}
    changes = {
        "added": [", ".join(name) for name in new if name not in old],
        "changed": [", ".join(name) for name in new if name in old and new[name] != old[name]],
        "removed": [", ".join(name) for name in old if name not in new],
        "officials": len(after),
    }
    # The list is saved whole, so it is known by the municipality and not by a row.
    record_change(ctx, "update", Official(id=ctx.municipality_id), changes)


@router.put("/staff/names")
def decide_names(ctx: Admin, today: Today, body: NamesIn) -> StaffOut:
    """Decide to publish the names of the officials, or to stop. It is kept with who decided it
    and when, and what is public changes at once."""
    publication.refresh_datasets(ctx, today)
    before = datasets.decisions_of(ctx)
    if body.publish == datasets.publishes_names(before):
        raise dataset_unchanged()
    decision = StaffNamesDecision(
        municipality_id=ctx.municipality_id,
        number=len(before) + 1,
        publish=body.publish,
        reason=body.reason,
        decided_at=clock.get_now(),
        decided_by=ctx.user.id,
        decided_by_name=ctx.user.full_name,
    )
    ctx.db.add(decision)
    ctx.db.flush()
    record_change(ctx, "create", decision, body.model_dump())
    _changed(ctx, (datasets.STAFF,), {"publishes_names": body.publish}, "")
    publication.refresh_datasets(ctx, today)
    return _staff_out(ctx, today)


# The ordinances


def _ordinances(ctx: RequestContext) -> list[OrdinanceOut]:
    return [
        OrdinanceOut(
            kind=kind,
            year=ordinance.year,
            number=ordinance.number,
            approved_on=ordinance.approved_on,
            link=ordinance.link,
            bytes=ordinance.file_bytes,
        )
        for kind in datasets.ORDINANCES
        for ordinance in datasets.ordinances_of(ctx, kind)
    ]


def _ordinance(ctx: RequestContext, kind: str, year: int) -> Ordinance | None:
    return ctx.db.scalar(select(Ordinance).where(Ordinance.kind == kind, Ordinance.year == year))


def _check_ordinance(
    ctx: RequestContext, today: date, year: int, number: str, approved_on: date | None, note: str
) -> None:
    if not FIRST_YEAR <= year <= today.year + 1:
        raise validation_error(f"year is from {FIRST_YEAR} to the next one.")
    if approved_on and approved_on > today:
        raise validation_error("approved_on cannot be in the future.")
    _refuse_names([(0, {"number": number})], [PersonFinder(ctx)], note)


def _save_ordinance(
    ctx: RequestContext,
    today: date,
    kind: str,
    year: int,
    fields: dict[str, Any],
    note: str,
    document: bytes | None = None,
) -> list[OrdinanceOut]:
    publication.refresh_datasets(ctx, today)
    ordinance = _ordinance(ctx, kind, year)
    creating = ordinance is None
    if ordinance is None:
        ordinance = Ordinance(municipality_id=ctx.municipality_id, kind=kind, year=year)
    if not fields["link"] and document is None and ordinance.file_sha512 is None:
        raise ordinance_needs_document()
    if document is not None:
        digest = hashlib.sha512(document).hexdigest()
        fields |= {"file_sha512": digest, "file_bytes": len(document)}
    elif fields["link"]:
        fields |= {"file_sha512": None, "file_bytes": None}
    if all(getattr(ordinance, name) == value for name, value in fields.items()):
        raise dataset_unchanged()
    for name, value in fields.items():
        setattr(ordinance, name, value)
    apply_audit_fields(ctx, ordinance, creating=creating)
    ctx.db.add(ordinance)
    ctx.db.flush()
    if "file_sha512" in fields:
        ctx.db.execute(delete(OrdinanceFile).where(OrdinanceFile.ordinance_id == ordinance.id))
    if document is not None:
        ctx.db.add(
            OrdinanceFile(
                ordinance_id=ordinance.id, municipality_id=ctx.municipality_id, body=document
            )
        )
    ctx.db.flush()
    told = {name: value.isoformat() if isinstance(value, date) else value
            for name, value in fields.items()}  # fmt: skip
    changes = {"kind": kind, "year": year, **told}
    record_change(ctx, "create" if creating else "update", ordinance, changes)
    _changed(ctx, (datasets.ORDINANCES[kind],), {"year": year}, note)
    publication.refresh_datasets(ctx, today)
    return _ordinances(ctx)


@router.get("/ordinances")
def list_ordinances(ctx: Manager) -> list[OrdinanceOut]:
    """Of each kind, the last year first."""
    return _ordinances(ctx)


@router.put("/ordinances/{kind}/{year}")
def save_ordinance(
    ctx: Manager, today: Today, kind: Kind, year: int, body: OrdinanceIn
) -> list[OrdinanceOut]:
    """The ordinance of a year with the link to where it is published, or new details of one
    whose document is here. A link takes the place of the document."""
    _check_ordinance(ctx, today, year, body.number, body.approved_on, body.note)
    fields = body.model_dump(include={"number", "approved_on", "link"})
    return _save_ordinance(ctx, today, kind, year, fields, body.note)


async def read_document(request: Request, ctx: Manager) -> bytes:
    """The PDF in the body, read only as far as the largest one accepted. Declaring the context
    here has whoever may not attach one refused before a single byte is read."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_DOCUMENT_BYTES:
            raise document_too_large(MAX_DOCUMENT_BYTES)
    if not body.startswith(b"%PDF-"):
        raise not_a_pdf()
    return bytes(body)


@router.put(
    "/ordinances/{kind}/{year}/file",
    openapi_extra={"requestBody": {"required": True, "content": {"application/pdf": {}}}},
)
def attach_ordinance(
    ctx: Manager,
    today: Today,
    kind: Kind,
    year: int,
    document: Annotated[bytes, Depends(read_document)],
    number: Annotated[str, Query(max_length=100)] = "",
    approved_on: date | None = None,
    note: Annotated[str, Query(max_length=500)] = "",
) -> list[OrdinanceOut]:
    """The ordinance of a year with its document, which takes the place of the one it had."""
    number, note = number.strip(), note.strip()
    _check_ordinance(ctx, today, year, number, approved_on, note)
    fields = {"number": number, "approved_on": approved_on, "link": ""}
    return _save_ordinance(ctx, today, kind, year, fields, note, document)


@router.get("/ordinances/{kind}/{year}/file")
def download_ordinance(ctx: Manager, kind: Kind, year: int) -> Response:
    """The document, published or not."""
    ordinance = _ordinance(ctx, kind, year)
    if ordinance is None or ordinance.file_sha512 is None:
        raise not_found()
    name = f"{datasets.ORDINANCES[kind]}-{year}.pdf"
    return Response(
        ctx.db.get(OrdinanceFile, ordinance.id).body,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{name}"'},
    )


@router.delete("/ordinances/{kind}/{year}")
def delete_ordinance(ctx: Manager, today: Today, kind: Kind, year: int) -> list[OrdinanceOut]:
    publication.refresh_datasets(ctx, today)
    ordinance = _ordinance(ctx, kind, year)
    if ordinance is None:
        raise not_found()
    record_change(ctx, "delete", ordinance, {"kind": kind, "year": year})
    ctx.db.delete(ordinance)
    ctx.db.flush()
    _changed(ctx, (datasets.ORDINANCES[kind],), {"year": year}, "")
    publication.refresh_datasets(ctx, today)
    return _ordinances(ctx)


# The four together


def _pending_scale(ctx: RequestContext, today: date) -> Iterator[PendingOut]:
    ruling = datasets.in_force(datasets.scales_of(ctx), today)
    if not ruling:
        yield PendingOut(code="no_scale")
        return
    month = ruling[0].scale.month
    age = (today.year - month.year) * 12 + today.month - month.month
    if age >= OLD_SCALE_MONTHS:
        yield PendingOut(
            code="old_scale", params={"label": datasets.month_label(month), "months": age}
        )


def _pending_staff(ctx: RequestContext, today: date) -> Iterator[PendingOut]:
    officials = datasets.officials_of(ctx)
    current = datasets.in_office(officials, today)
    if not current:
        yield PendingOut(code="no_staff")
        return
    paid = datasets.salaries(datasets.scales_of(ctx), today)
    unpaid = sum(datasets.salary_key(o.post, o.category) not in paid for o in current)
    if unpaid and not datasets.publishes_names(datasets.decisions_of(ctx)):
        yield PendingOut(code="without_salary", params={"count": unpaid})
    ended = sum(o.end_date is not None and o.end_date < today for o in officials)
    if ended:
        yield PendingOut(code="ended", params={"count": ended})


def _pending_ordinance(ctx: RequestContext, today: date, kind: str) -> Iterator[PendingOut]:
    years = {ordinance.year for ordinance in datasets.ordinances_of(ctx, kind)}
    if today.year not in years:
        yield PendingOut(code="missing_year", params={"year": today.year})


@router.get("")
def get_overview(ctx: Manager, today: Today) -> OverviewOut:
    """The four datasets: whether they are shown, and what each one is missing."""
    pending = {
        datasets.SALARY_SCALE: _pending_scale(ctx, today),
        datasets.STAFF: _pending_staff(ctx, today),
    } | {key: _pending_ordinance(ctx, today, kind) for kind, key in datasets.ORDINANCES.items()}
    page = publication.settings_of(ctx)
    offers = {offer.definition.key: offer for offer in catalogue.offered(ctx)}
    found = []
    for key in datasets.KEYS:
        offer = offers[key]
        log = versions.of(ctx, offer.row) if offer.row else []
        found.append(
            DatasetStateOut(
                key=key,
                title=offer.definition.title,
                published=offer.visible,
                rows=len(offer.definition.query(ctx, today).rows),
                version=log[0].number if log else None,
                pending=list(pending[key]),
            )
        )
    return OverviewOut(
        page_enabled=page is not None and page.enabled,
        slug=page.slug if page else "",
        ready=catalogue.settings_of(ctx) is not None,
        datasets=found,
    )


def _chunks(file: IO[bytes]) -> Iterator[bytes]:
    with file:
        while chunk := file.read(64 * 1024):
            yield chunk


@router.get("/package.zip")
def download_package(ctx: Manager) -> StreamingResponse:
    """What is published of the four, to hand over to the Province."""
    name, file = package.make(ctx)
    return StreamingResponse(
        _chunks(file),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
