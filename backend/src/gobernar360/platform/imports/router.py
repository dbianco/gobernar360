"""Files loaded into the dashboards that declare something importable.

A member needs, on the dashboard of the file, the level the kind of file asks for; every
route checks it. Everything read or written is the active municipality's.
"""

import io
import uuid
from collections.abc import Callable
from datetime import date, datetime
from functools import partial
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select

from gobernar360.core.errors import forbidden, import_file_invalid, not_found
from gobernar360.dashboards import registry
from gobernar360.platform.access import AccessLevel, Context, RequestContext, effective_level
from gobernar360.platform.api_types import OrmModel
from gobernar360.platform.clock import Today
from gobernar360.platform.csv_export import csv_response, safe_text
from gobernar360.platform.imports import jobs, service
from gobernar360.platform.imports.contract import REJECTED, ImportableEntity
from gobernar360.platform.imports.models import DataImport, ImportTemplate
from gobernar360.platform.imports.reader import MAX_BYTES, cell_text
from gobernar360.platform.jobs import AfterCommit
from gobernar360.platform.listing import Page, PagingParams
from gobernar360.platform.models import User
from gobernar360.platform.tenant_crud import delete_entity, get_or_404
from gobernar360.platform.texts import text

router = APIRouter(prefix="/imports", tags=["imports"])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
SAMPLE_ROWS = 3
FileName = Annotated[str, Query(min_length=1, max_length=200)]
Action = Literal["created", "updated", "skipped", "rejected"]
TemplateName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class FieldOut(BaseModel):
    key: str
    label: str
    required: bool


class ChoiceOut(BaseModel):
    value: str
    label: str


class OptionOut(BaseModel):
    key: str
    label: str
    kind: str
    hint: str
    choices: list[ChoiceOut]


class TemplateOut(OrmModel):
    id: uuid.UUID
    name: str


class KindOut(BaseModel):
    """A kind of file the member may load."""

    kind: str
    name: str
    description: str
    fields: list[FieldOut]
    templates: list[TemplateOut]


class ColumnOut(BaseModel):
    index: int
    header: str
    # What its first rows have, to recognise it.
    sample: list[str]


class SettingsOut(BaseModel):
    sheet: int
    header_row: int
    columns: dict[str, int]
    options: dict[str, Any]


class SettingsIn(BaseModel):
    sheet: Annotated[int, Field(ge=0)] = 0
    # Null: find it, when another sheet was chosen.
    header_row: Annotated[int, Field(ge=1)] | None
    # Null: suggest them again, when the header moved.
    columns: dict[str, Annotated[int, Field(ge=0)]] | None = None
    options: dict[str, Any] = {}


class DecisionIn(BaseModel):
    # What the file says, or what is loaded. Null: what was chosen for the whole file.
    decision: Literal["keep", "replace"] | None


class JobOut(OrmModel):
    """How far a large file got."""

    step: Literal["apply", "undo"]
    state: Literal["running", "done", "failed"]
    done: int
    total: int
    error: str | None


class TotalOut(BaseModel):
    label: str
    amount: str
    currency: str


class PreviewOut(BaseModel):
    counts: dict[str, int]
    totals: list[TotalOut]
    notes: list[str]
    # Rows that say something else than what is loaded.
    conflicts: int = 0


class ImportOut(BaseModel):
    id: uuid.UUID
    dashboard_key: str
    kind: str
    kind_name: str
    file_name: str
    status: str
    created_at: datetime
    applied_at: datetime | None
    undone_at: datetime | None
    author: str | None
    preview: PreviewOut | None
    # Only while it is being loaded or undone, or when that failed.
    job: JobOut | None


class KindRef(BaseModel):
    kind: str
    name: str


class DraftOut(ImportOut):
    """A file still being loaded, with what is needed to choose its columns."""

    sheets: list[str]
    columns: list[ColumnOut]
    fields: list[FieldOut]
    options: list[OptionOut]
    settings: SettingsOut
    # Required fields without a column: there is no preview until there are none.
    missing: list[str]
    # The kind of file it looks like, when that is not the one it was given as.
    better_kind: KindRef | None


class ProblemOut(BaseModel):
    field: str | None
    message: str


class ConflictOut(BaseModel):
    field: str
    current: str
    given: str


class RowOut(BaseModel):
    line: int
    action: str
    label: str
    problems: list[ProblemOut]
    conflicts: list[ConflictOut] = []
    decision: str | None = None


class KindIn(BaseModel):
    kind: str


class TemplateIn(BaseModel):
    name: TemplateName


def _fields(ctx: RequestContext, entity: ImportableEntity) -> list[FieldOut]:
    return [
        FieldOut(key=field.key, label=field.label, required=field.required)
        for field in entity.fields(ctx)
    ]


def _author(ctx: RequestContext, record: DataImport) -> str | None:
    author = ctx.db.get(User, record.created_by) if record.created_by else None
    return author.full_name if author else None


def _import_out(
    ctx: RequestContext, record: DataImport, entity: ImportableEntity, author: str | None
) -> ImportOut:
    job = jobs.find(ctx.db, record.id)
    return ImportOut(
        id=record.id,
        dashboard_key=record.dashboard_key,
        kind=record.kind,
        kind_name=entity.name,
        file_name=record.file_name,
        status=record.status,
        created_at=record.created_at,
        applied_at=record.applied_at,
        undone_at=record.undone_at,
        author=author,
        preview=None if record.preview is None else PreviewOut(**record.preview),
        job=job if job is not None and job.state != jobs.DONE else None,
    )


def _draft_out(
    ctx: RequestContext, record: DataImport, entity: ImportableEntity, today: Today
) -> DraftOut:
    settings = SettingsOut(**record.settings)
    sheets = service.sheets_of(record)
    sheet = sheets[settings.sheet]
    better = service.better_kind(ctx, record, entity)
    below = sheet.rows[settings.header_row : settings.header_row + SAMPLE_ROWS]
    return DraftOut(
        **_import_out(ctx, record, entity, _author(ctx, record)).model_dump(),
        sheets=[each.name for each in sheets],
        columns=[
            ColumnOut(
                index=index,
                header=header or text("imports.column", letter=get_column_letter(index + 1)),
                sample=[cell_text(row[index]) for row in below if index < len(row)],
            )
            for index, header in enumerate(service.headers_of(sheet, settings.header_row))
        ],
        fields=_fields(ctx, entity),
        options=[
            OptionOut(
                key=option.key,
                label=option.label,
                kind=option.kind,
                hint=option.hint,
                choices=[ChoiceOut(value=value, label=label) for value, label in option.choices],
            )
            for option in entity.options(ctx, today)
        ],
        settings=settings,
        missing=service.missing_fields(ctx, record, entity),
        better_kind=KindRef(kind=better.kind, name=better.name) if better else None,
    )


@router.get("/dashboards/{dashboard_key}/kinds")
def list_kinds(ctx: Context, dashboard_key: str) -> list[KindOut]:
    """The files the member may load into a dashboard; none for whoever only reads it."""
    level = effective_level(ctx.db, ctx.membership, dashboard_key)
    module = registry.get_module(dashboard_key)
    templates = ctx.db.scalars(
        select(ImportTemplate)
        .where(ImportTemplate.dashboard_key == dashboard_key)
        .order_by(ImportTemplate.name)
    ).all()
    return [
        KindOut(
            kind=entity.kind,
            name=entity.name,
            description=entity.description,
            fields=_fields(ctx, entity),
            templates=[row for row in templates if row.kind == entity.kind],
        )
        for entity in (module.importable if module else ())
        if level >= AccessLevel[entity.min_level.upper()]
    ]


def _kind(ctx: RequestContext, dashboard_key: str, kind: str) -> ImportableEntity:
    # Without access to the dashboard, a kind that exists answers like one that does not.
    if effective_level(ctx.db, ctx.membership, dashboard_key) < AccessLevel.VIEWER:
        raise not_found("That dashboard loads no such file.")
    entity = service.entity_of(dashboard_key, kind)
    service.require_level(ctx, dashboard_key, entity)
    return entity


@router.get("/dashboards/{dashboard_key}/kinds/{kind}/template.xlsx")
def download_template(ctx: Context, dashboard_key: str, kind: str) -> Response:
    """An example of the file, with the municipality's own columns."""
    entity = _kind(ctx, dashboard_key, kind)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = entity.name[:31]
    fields = entity.fields(ctx)
    for column, field in enumerate(fields, start=1):
        header = sheet.cell(1, column, field.label)
        header.font = Font(bold=True)
        sheet.column_dimensions[get_column_letter(column)].width = max(14, len(field.label) + 2)
    for number, example in enumerate(entity.examples(ctx), start=2):
        for column, field in enumerate(fields, start=1):
            value = example.get(field.key)
            cell = sheet.cell(number, column, value)
            if isinstance(value, str):
                # Codes stay as they are typed: 01 is not 1.
                cell.number_format = "@"
    sheet.freeze_panes = "A2"
    buffer = io.BytesIO()
    workbook.save(buffer)
    return Response(
        buffer.getvalue(),
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="{dashboard_key}-{kind}.xlsx"'},
    )


async def read_upload(request: Request, ctx: Context, dashboard_key: str, kind: str) -> bytes:
    """The file, as the request's body. Whoever may not load it is refused before a byte is
    read, and a file that is too large as soon as it is."""
    _kind(ctx, dashboard_key, kind)
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BYTES:
            raise import_file_invalid("too_large", limit=MAX_BYTES // 1024 // 1024)
    return bytes(body)


@router.post(
    "/dashboards/{dashboard_key}/kinds/{kind}",
    status_code=201,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/octet-stream": {"schema": {"format": "binary"}}},
        }
    },
)
def upload_file(
    ctx: Context,
    today: Today,
    dashboard_key: str,
    kind: str,
    file_name: FileName,
    content: Annotated[bytes, Depends(read_upload)],
) -> DraftOut:
    """Start an import: the file is kept apart and checked; nothing of it is loaded yet."""
    entity = _kind(ctx, dashboard_key, kind)
    record = service.upload(ctx, dashboard_key, entity, file_name, content, today)
    return _draft_out(ctx, record, entity, today)


@router.get("/dashboards/{dashboard_key}")
def list_imports(ctx: Context, dashboard_key: str, paging: PagingParams) -> Page[ImportOut]:
    """What was loaded into a dashboard, the latest first, and drafts nobody finished."""
    level = effective_level(ctx.db, ctx.membership, dashboard_key)
    if level < AccessLevel.EDITOR:
        raise forbidden()
    module = registry.get_module(dashboard_key)
    entities = {entity.kind: entity for entity in module.importable}
    query = select(DataImport, User.full_name).where(
        DataImport.dashboard_key == dashboard_key, DataImport.kind.in_(entities)
    )
    rows = ctx.db.execute(
        query.outerjoin(User, DataImport.created_by == User.id)
        .order_by(DataImport.created_at.desc(), DataImport.id)
        .limit(paging.limit)
        .offset(paging.offset)
    )
    total = ctx.db.scalar(
        select(func.count())
        .select_from(DataImport)
        .where(DataImport.dashboard_key == dashboard_key, DataImport.kind.in_(entities))
    )
    return Page(
        items=[_import_out(ctx, record, entities[record.kind], author) for record, author in rows],
        total=total,
    )


@router.get("/{import_id}")
def get_import(ctx: Context, today: Today, import_id: uuid.UUID) -> DraftOut:
    """A file still being loaded."""
    record, entity = service.load(ctx, import_id)
    service.require_draft(record)
    return _draft_out(ctx, record, entity, today)


@router.put("/{import_id}")
def choose_settings(
    ctx: Context, today: Today, import_id: uuid.UUID, payload: SettingsIn
) -> DraftOut:
    """Choose the sheet, the header, the columns and the options, and check the file again."""
    record, entity = service.load(ctx, import_id)
    service.choose(ctx, record, entity, payload.model_dump(), today)
    return _draft_out(ctx, record, entity, today)


@router.put("/{import_id}/kind")
def change_kind(ctx: Context, today: Today, import_id: uuid.UUID, payload: KindIn) -> DraftOut:
    """Read the file as another kind: it was given in the wrong place."""
    record, _ = service.load(ctx, import_id)
    entity = _kind(ctx, record.dashboard_key, payload.kind)
    service.read_as(ctx, record, entity, today)
    return _draft_out(ctx, record, entity, today)


@router.delete("/{import_id}", status_code=204)
def abandon(ctx: Context, import_id: uuid.UUID) -> None:
    """Forget a file that was not applied."""
    record, _ = service.load(ctx, import_id)
    service.require_draft(record)
    delete_entity(ctx, record)


@router.get("/{import_id}/rows")
def list_rows(
    ctx: Context,
    import_id: uuid.UUID,
    paging: PagingParams,
    action: Action | None = None,
    conflicts: bool = False,
) -> Page[RowOut]:
    """What applying the file does, or did, with each row; `conflicts` leaves only those that
    say something else than what is loaded."""
    record, _ = service.load(ctx, import_id)
    rows = [
        row
        for row in record.rows or []
        if (action is None or row["action"] == action) and (not conflicts or row.get("conflicts"))
    ]
    return Page(items=rows[paging.offset : paging.offset + paging.limit], total=len(rows))


@router.put("/{import_id}/rows/{line}/decision")
def decide_row(
    ctx: Context, today: Today, import_id: uuid.UUID, line: int, payload: DecisionIn
) -> DraftOut:
    """Choose what one row does with what it says otherwise, and check the file again."""
    record, entity = service.load(ctx, import_id)
    service.decide(ctx, record, entity, line, payload.decision, today)
    return _draft_out(ctx, record, entity, today)


@router.get("/{import_id}/progress")
def get_progress(ctx: Context, import_id: uuid.UUID) -> JobOut:
    """How far loading or undoing a large file got. It never waits for it."""
    record = get_or_404(ctx, DataImport, import_id)
    entity = service.entity_of(record.dashboard_key, record.kind)
    service.require_level(ctx, record.dashboard_key, entity)
    job = jobs.find(ctx.db, import_id)
    if job is None:
        raise not_found()
    return job


@router.get("/{import_id}/rejected.csv")
def download_rejected(ctx: Context, import_id: uuid.UUID) -> Response:
    """The rejected rows as they were in the file, with why: to correct and load again."""
    record, _ = service.load(ctx, import_id)
    rejected = [row for row in record.rows or [] if row["action"] == REJECTED]
    headers = (record.preview or {}).get("headers", [])
    width = max([len(headers), *(len(row["cells"]) for row in rejected)], default=0)

    def reasons(row: dict[str, Any]) -> str:
        return "; ".join(
            f"{problem['field']}: {problem['message']}" if problem["field"] else problem["message"]
            for problem in row["problems"]
        )

    return csv_response(
        f"filas-rechazadas-{record.id}.csv",
        [*headers, *[""] * (width - len(headers)), text("imports.line"), text("imports.reason")],
        (
            [
                *(safe_text(cell) for cell in row["cells"]),
                *[""] * (width - len(row["cells"])),
                row["line"],
                safe_text(reasons(row)),
            ]
            for row in rejected
        ),
    )


def _leave_working(
    work: list[Callable[[], None]],
    ctx: RequestContext,
    record: DataImport,
    step: str,
    total: int,
    today: date,
) -> None:
    jobs.start(ctx, record, step, total)
    work.append(partial(jobs.run, ctx.municipality_id, ctx.user.id, record.id, step, today))


@router.post("/{import_id}/apply")
def apply(work: AfterCommit, ctx: Context, today: Today, import_id: uuid.UUID) -> ImportOut:
    """Load the accepted rows, all of them or none. A large file answers at once, with a `job`
    to follow."""
    record, entity = service.load(ctx, import_id)
    rows = service.require_ready(record)
    if rows > jobs.LARGE:
        _leave_working(work, ctx, record, jobs.APPLY, rows, today)
    else:
        service.apply(ctx, record, entity, today)
    return _import_out(ctx, record, entity, _author(ctx, record))


@router.post("/{import_id}/undo")
def undo(work: AfterCommit, ctx: Context, today: Today, import_id: uuid.UUID) -> ImportOut:
    """Take back everything the import loaded, if nobody changed it since. As when applying,
    a large one is left working."""
    record, entity = service.load(ctx, import_id)
    rows = service.require_applied(record)
    if rows > jobs.LARGE:
        _leave_working(work, ctx, record, jobs.UNDO, rows, today)
    else:
        service.undo(ctx, record, entity)
    return _import_out(ctx, record, entity, _author(ctx, record))


@router.post("/{import_id}/template", status_code=201)
def remember_columns(ctx: Context, import_id: uuid.UUID, payload: TemplateIn) -> TemplateOut:
    """Remember the file's columns: the next one with the same headers comes with them set."""
    record, _ = service.load(ctx, import_id)
    return service.remember_columns(ctx, record, payload.name)


@router.delete("/templates/{template_id}", status_code=204)
def forget_columns(ctx: Context, template_id: uuid.UUID) -> None:
    template = get_or_404(ctx, ImportTemplate, template_id)
    entity = service.entity_of(template.dashboard_key, template.kind)
    service.require_level(ctx, template.dashboard_key, entity)
    delete_entity(ctx, template)
