"""The stages of an import: read the file, choose its columns, check it, apply it, undo it."""

import hashlib
import json
import uuid
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from gobernar360.core.errors import (
    forbidden,
    import_finished,
    import_not_ready,
    import_outdated,
    import_running,
    not_found,
    validation_error,
)
from gobernar360.dashboards import registry
from gobernar360.platform.access import AccessLevel, RequestContext, effective_level
from gobernar360.platform.audit import apply_audit_fields, record_change
from gobernar360.platform.imports import jobs, writer
from gobernar360.platform.imports.contract import (
    ACTIONS,
    CREATED,
    REJECTED,
    UPDATED,
    ImportableEntity,
    ImportPlan,
    Loaded,
    Options,
    SourceRow,
)
from gobernar360.platform.imports.models import (
    APPLIED,
    DRAFT,
    UNDONE,
    DataImport,
    DataImportChange,
    ImportTemplate,
)
from gobernar360.platform.imports.reader import (
    Sheet,
    cell_text,
    header_row,
    normalized,
    read_file,
)

# Told how many records are written, of how many.
Progress = Callable[[int, int], None]


def entity_of(dashboard_key: str, kind: str) -> ImportableEntity:
    module = registry.get_module(dashboard_key)
    for entity in module.importable if module else ():
        if entity.kind == kind:
            return entity
    raise not_found("That dashboard loads no such file.")


def require_level(ctx: RequestContext, dashboard_key: str, entity: ImportableEntity) -> None:
    level = effective_level(ctx.db, ctx.membership, dashboard_key)
    if level < AccessLevel[entity.min_level.upper()]:
        raise forbidden()


def load(ctx: RequestContext, import_id: uuid.UUID) -> tuple[DataImport, ImportableEntity]:
    """An import the member may handle. Locked, so that two people never apply it at once."""
    # Asked before waiting for the lock, which the job keeps until it ends.
    if jobs.is_running(ctx.db, import_id):
        raise import_running()
    return load_locked(ctx, import_id)


def load_locked(ctx: RequestContext, import_id: uuid.UUID) -> tuple[DataImport, ImportableEntity]:
    record = ctx.db.scalar(select(DataImport).where(DataImport.id == import_id).with_for_update())
    if record is None:
        raise not_found()
    entity = entity_of(record.dashboard_key, record.kind)
    require_level(ctx, record.dashboard_key, entity)
    return record, entity


def require_draft(record: DataImport) -> None:
    if record.status != DRAFT:
        raise import_finished()


# Reading the file and choosing its columns


def _known_headers(ctx: RequestContext, entity: ImportableEntity) -> dict[str, str]:
    """The field each usual header stands for. The fields' own names go before the others."""
    fields = entity.fields(ctx)
    known: dict[str, str] = {}
    for field in fields:
        known.setdefault(normalized(field.label), field.key)
    for field in fields:
        for header in field.aliases:
            known.setdefault(normalized(header), field.key)
    return known


def headers_of(sheet: Sheet, row: int) -> list[str]:
    return [cell_text(cell) for cell in sheet.rows[row - 1]] if row <= len(sheet.rows) else []


def _suggested_columns(
    ctx: RequestContext, dashboard_key: str, entity: ImportableEntity, headers: list[str]
) -> dict[str, int]:
    """The columns of the latest template whose headers are all in the file, or those whose
    header is a usual one."""
    position = {}
    for index, header in enumerate(headers):
        position.setdefault(normalized(header), index)
    templates = ctx.db.scalars(
        select(ImportTemplate)
        .where(
            ImportTemplate.dashboard_key == dashboard_key,
            ImportTemplate.kind == entity.kind,
        )
        .order_by(ImportTemplate.updated_at.desc())
    )
    valid = {field.key for field in entity.fields(ctx)}
    for template in templates:
        remembered = {key: header for key, header in template.headers.items() if key in valid}
        if remembered and all(normalized(header) in position for header in remembered.values()):
            return {key: position[normalized(header)] for key, header in remembered.items()}
    columns: dict[str, int] = {}
    for header, index in position.items():
        field_key = _known_headers(ctx, entity).get(header)
        if header and field_key and field_key not in columns:
            columns[field_key] = index
    return columns


def _first_settings(
    ctx: RequestContext, dashboard_key: str, entity: ImportableEntity, sheet: Sheet, today: date
) -> dict[str, Any]:
    """How to read a file nobody has looked at yet."""
    row = header_row(sheet, set(_known_headers(ctx, entity)))
    return {
        "sheet": 0,
        "header_row": row,
        "columns": _suggested_columns(ctx, dashboard_key, entity, headers_of(sheet, row)),
        "options": {option.key: option.default for option in entity.options(ctx, today)},
        "decisions": {},
    }


def upload(
    ctx: RequestContext,
    dashboard_key: str,
    entity: ImportableEntity,
    file_name: str,
    content: bytes,
    today: date,
) -> DataImport:
    """Keep the file and guess where its header and its columns are."""
    sheets = read_file(file_name, content)
    record = DataImport(
        id=uuid.uuid4(),
        municipality_id=ctx.municipality_id,
        dashboard_key=dashboard_key,
        kind=entity.kind,
        file_name=file_name,
        status=DRAFT,
        content=content,
    )
    record.settings = _first_settings(ctx, dashboard_key, entity, sheets[0], today)
    apply_audit_fields(ctx, record, creating=True)
    ctx.db.add(record)
    ctx.db.flush()
    record_change(ctx, "create", record, {"file_name": file_name, "kind": entity.kind})
    check(ctx, record, entity, today)
    return record


def sheets_of(record: DataImport) -> list[Sheet]:
    """The sheets of its file, read once per request."""
    sheets = getattr(record, "_sheets", None)
    if sheets is None:
        sheets = record._sheets = read_file(record.file_name, record.content)
    return sheets


def better_kind(
    ctx: RequestContext, record: DataImport, entity: ImportableEntity
) -> ImportableEntity | None:
    """The kind of file it looks like, when it was given as another one of the dashboard: the
    one whose required columns are all there and that knows more of its headers."""
    sheet = sheets_of(record)[record.settings["sheet"]]

    def known_columns(other: ImportableEntity) -> dict[str, int]:
        row = header_row(sheet, set(_known_headers(ctx, other)))
        return _suggested_columns(ctx, record.dashboard_key, other, headers_of(sheet, row))

    best, most = None, len(known_columns(entity))
    level = effective_level(ctx.db, ctx.membership, record.dashboard_key)
    for other in registry.get_module(record.dashboard_key).importable:
        if other.kind == entity.kind or level < AccessLevel[other.min_level.upper()]:
            continue
        columns = known_columns(other)
        required = {field.key for field in other.fields(ctx) if field.required}
        if required <= columns.keys() and len(columns) > most:
            best, most = other, len(columns)
    return best


def read_as(ctx: RequestContext, record: DataImport, entity: ImportableEntity, today: date) -> None:
    """Take a file that was given as one kind as another, from the start."""
    require_draft(record)
    record.kind = entity.kind
    record.settings = _first_settings(
        ctx, record.dashboard_key, entity, sheets_of(record)[0], today
    )
    apply_audit_fields(ctx, record, creating=False)
    check(ctx, record, entity, today)
    record_change(ctx, "update", record, {"kind": entity.kind})


def _checked_options(
    ctx: RequestContext, entity: ImportableEntity, sent: Options, today: date
) -> Options:
    """The options of the file: known ones with a value they can have."""
    options: Options = {}
    for option in entity.options(ctx, today):
        value = sent.get(option.key, option.default)
        valid = {
            "choice": value in {key for key, _ in option.choices},
            "integer": isinstance(value, int) and not isinstance(value, bool),
            "switch": isinstance(value, bool),
        }[option.kind]
        if not valid:
            raise validation_error(f"{option.key} has a value it cannot have.")
        options[option.key] = value
    return options


def choose(
    ctx: RequestContext,
    record: DataImport,
    entity: ImportableEntity,
    settings: dict[str, Any],
    today: date,
) -> None:
    """Say which sheet, header, columns and options to read the file with, and check it."""
    require_draft(record)
    sheets = sheets_of(record)
    sheet, row = settings["sheet"], settings["header_row"]
    if sheet < len(sheets) and row is None:
        row = header_row(sheets[sheet], set(_known_headers(ctx, entity)))
    if sheet >= len(sheets) or row > len(sheets[sheet].rows):
        raise validation_error("The file has no such sheet or row.")
    moved = (sheet, row) != (record.settings["sheet"], record.settings["header_row"])
    headers = headers_of(sheets[sheet], row)
    columns = settings["columns"]
    if moved and columns is None:
        columns = _suggested_columns(ctx, record.dashboard_key, entity, headers)
    columns = record.settings["columns"] if columns is None else columns
    valid = {field.key for field in entity.fields(ctx)}
    if set(columns) - valid or any(index >= len(headers) for index in columns.values()):
        raise validation_error("columns has a field or a column that does not exist.")
    if len(set(columns.values())) < len(columns):
        raise validation_error("Each column can be used once.")
    record.settings = {
        "sheet": sheet,
        "header_row": row,
        "columns": columns,
        "options": _checked_options(ctx, entity, settings["options"], today),
        # They are about rows: those of another sheet are others.
        "decisions": {} if moved else record.settings.get("decisions", {}),
    }
    apply_audit_fields(ctx, record, creating=False)
    check(ctx, record, entity, today)


def decide(
    ctx: RequestContext,
    record: DataImport,
    entity: ImportableEntity,
    line: int,
    decision: str | None,
    today: date,
) -> None:
    """Say what to do with the conflicts of one row, whatever was said for the whole file."""
    require_draft(record)
    if not any(row["line"] == line and row.get("conflicts") for row in record.rows or []):
        raise validation_error("That row has nothing to decide.")
    decisions = {**record.settings.get("decisions", {}), str(line): decision}
    record.settings = record.settings | {
        "decisions": {line: chosen for line, chosen in decisions.items() if chosen}
    }
    apply_audit_fields(ctx, record, creating=False)
    check(ctx, record, entity, today)


# Checking it


def _source_rows(record: DataImport) -> list[SourceRow]:
    """The rows under the header that have something in a chosen column."""
    settings = record.settings
    decisions = settings.get("decisions", {})
    rows = []
    sheet = sheets_of(record)[settings["sheet"]]
    for line, cells in enumerate(sheet.rows, start=1):
        if line <= settings["header_row"]:
            continue
        chosen = {
            key: cells[index] if index < len(cells) else None
            for key, index in settings["columns"].items()
        }
        if any(cell is not None for cell in chosen.values()):
            rows.append(SourceRow(line, chosen, decisions.get(str(line))))
    return rows


def missing_fields(ctx: RequestContext, record: DataImport, entity: ImportableEntity) -> list[str]:
    """The required fields that have no column yet."""
    columns = record.settings["columns"]
    return [
        field.label for field in entity.fields(ctx) if field.required and field.key not in columns
    ]


def _plan(
    ctx: RequestContext, record: DataImport, entity: ImportableEntity, today: date
) -> ImportPlan:
    return entity.check(ctx, _source_rows(record), record.settings["options"], today)


def _digest(plan: ImportPlan) -> str:
    """Identifies what applying the plan would do, to notice when that changed."""
    outcome = [
        [
            row.line,
            row.action,
            row.label,
            *([item.field_key, item.current, item.given] for item in row.conflicts),
        ]
        for row in plan.results
    ]
    totals = [[total.label, str(total.amount)] for total in plan.totals]
    return hashlib.sha256(json.dumps([outcome, totals, plan.notes]).encode()).hexdigest()


def check(ctx: RequestContext, record: DataImport, entity: ImportableEntity, today: date) -> None:
    """Work out what applying the file would do and keep it. Writes none of its rows."""
    record.preview = record.rows = None
    if not missing_fields(ctx, record, entity):
        settings = record.settings
        plan = _plan(ctx, record, entity, today)
        counts = Counter(row.action for row in plan.results)
        record.preview = {
            "counts": {action: counts[action] for action in ACTIONS},
            "totals": [
                {
                    "label": total.label,
                    "amount": f"{total.amount:.2f}",
                    "currency": total.currency,
                }
                for total in plan.totals
            ],
            "notes": plan.notes,
            "conflicts": sum(bool(row.conflicts) for row in plan.results),
            "digest": _digest(plan),
            # The file goes once it is applied; its rejected rows can still be downloaded.
            "headers": headers_of(sheets_of(record)[settings["sheet"]], settings["header_row"]),
        }
        record.rows = _rows_kept(ctx, record, entity, plan)
    ctx.db.flush()


def _rows_kept(
    ctx: RequestContext, record: DataImport, entity: ImportableEntity, plan: ImportPlan
) -> list[dict[str, Any]]:
    labels = {field.key: field.label for field in entity.fields(ctx)}
    decisions = record.settings.get("decisions", {})
    sheet = sheets_of(record)[record.settings["sheet"]]
    kept = []
    for row in plan.results:
        entry = {
            "line": row.line,
            "action": row.action,
            "label": row.label,
            "problems": [
                {
                    "field": labels.get(problem.field_key) if problem.field_key else None,
                    "message": problem.message,
                }
                for problem in row.problems
            ],
        }
        if row.conflicts:
            entry["decision"] = decisions.get(str(row.line))
            entry["conflicts"] = [
                {
                    "field": labels[conflict.field_key],
                    "current": conflict.current,
                    "given": conflict.given,
                }
                for conflict in row.conflicts
            ]
        if row.action == REJECTED:
            entry["cells"] = [cell_text(cell) for cell in sheet.rows[row.line - 1]]
        kept.append(entry)
    return kept


# Applying and undoing it


def _one_at_a_time(ctx: RequestContext, dashboard_key: str) -> None:
    """Until this transaction ends, no other import of the dashboard writes: two files with
    the same new record would both create it."""
    ctx.db.execute(
        select(
            func.pg_advisory_xact_lock(
                func.hashtextextended(f"imports:{ctx.municipality_id}:{dashboard_key}", 0)
            )
        )
    )


def _now() -> datetime:
    return datetime.now(UTC)


def _tell(ctx: RequestContext, record: DataImport, entity: ImportableEntity, undone: bool) -> None:
    """Let the dashboard follow what was just written, in the same transaction."""
    if entity.changed is None:
        return
    changes = ctx.db.scalars(
        select(DataImportChange)
        .where(DataImportChange.import_id == record.id)
        .order_by(DataImportChange.position)
    ).all()
    entity.changed(ctx, Loaded(record.file_name, undone, changes))


def require_ready(record: DataImport) -> int:
    """A draft that can be applied; how many of its rows will be."""
    require_draft(record)
    counts = (record.preview or {}).get("counts", {})
    to_write = counts.get(CREATED, 0) + counts.get(UPDATED, 0)
    if to_write == 0:
        raise import_not_ready()
    return to_write


def apply(
    ctx: RequestContext,
    record: DataImport,
    entity: ImportableEntity,
    today: date,
    advance: Progress = lambda done, total: None,
) -> None:
    """Write every accepted row, or none: it is all one transaction.

    The file is checked again first. If anything changed since it was shown, the new check is
    what has to be looked at, so nothing is written.
    """
    to_write = require_ready(record)
    _one_at_a_time(ctx, record.dashboard_key)
    plan = _plan(ctx, record, entity, today)
    if _digest(plan) != record.preview["digest"]:
        raise import_outdated()
    counts, total = record.preview["counts"], plan.records or to_write
    try:
        plan.write(writer.Writer(ctx, record, lambda done: advance(done, total)))
    except IntegrityError as error:
        # Somebody typed one of its records while it was being written.
        raise import_outdated() from error
    record.status = APPLIED
    record.applied_at = _now()
    record.content = None
    if entity.personal:
        record.rows = [
            {key: value for key, value in row.items() if key not in ("conflicts", "decision")}
            | {"label": ""}
            for row in record.rows
        ]
    apply_audit_fields(ctx, record, creating=False)
    ctx.db.flush()
    record_change(ctx, "update", record, {"status": APPLIED, "counts": counts})
    _tell(ctx, record, entity, undone=False)


def require_applied(record: DataImport) -> int:
    """An import that can be undone; how many of its rows will be."""
    if record.status != APPLIED:
        raise import_finished()
    return record.preview["counts"][CREATED] + record.preview["counts"][UPDATED]


def count_changes(ctx: RequestContext, record: DataImport) -> int:
    return ctx.db.scalar(
        select(func.count())
        .select_from(DataImportChange)
        .where(DataImportChange.import_id == record.id)
    )


def undo(
    ctx: RequestContext,
    record: DataImport,
    entity: ImportableEntity,
    advance: Progress = lambda done, total: None,
) -> None:
    require_applied(record)
    _one_at_a_time(ctx, record.dashboard_key)
    total = count_changes(ctx, record)
    writer.undo(ctx, record, lambda done: advance(done, total))
    record.status = UNDONE
    record.undone_at = _now()
    apply_audit_fields(ctx, record, creating=False)
    ctx.db.flush()
    record_change(ctx, "update", record, {"status": UNDONE})
    _tell(ctx, record, entity, undone=True)


# Remembering its columns


def remember_columns(ctx: RequestContext, record: DataImport, name: str) -> ImportTemplate:
    """Keep the file's columns under a name, replacing the template that already has it."""
    require_draft(record)
    headers = headers_of(sheets_of(record)[record.settings["sheet"]], record.settings["header_row"])
    chosen = {
        key: headers[index] for key, index in record.settings["columns"].items() if headers[index]
    }
    if not chosen:
        raise validation_error("There are no columns with a header to remember.")
    template = ctx.db.scalar(
        select(ImportTemplate).where(
            ImportTemplate.dashboard_key == record.dashboard_key,
            ImportTemplate.kind == record.kind,
            ImportTemplate.name == name,
        )
    )
    creating = template is None
    if template is None:
        template = ImportTemplate(
            id=uuid.uuid4(),
            municipality_id=ctx.municipality_id,
            dashboard_key=record.dashboard_key,
            kind=record.kind,
            name=name,
        )
        ctx.db.add(template)
    template.headers = chosen
    apply_audit_fields(ctx, template, creating=creating)
    ctx.db.flush()
    record_change(
        ctx, "create" if creating else "update", template, {"name": name, "headers": chosen}
    )
    return template
