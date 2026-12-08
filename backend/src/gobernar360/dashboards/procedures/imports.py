"""The file of procedures this dashboard loads, with what each one asks for.

A procedure is as many rows as requirements it has: the first one says what it is, and the others,
with the same name, only bring a requirement. Both are found by name, so loading the file again
corrects what changed. An empty cell never changes anything.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import select

from gobernar360.dashboards.procedures.access import KEY
from gobernar360.dashboards.procedures.models import (
    Area,
    Procedure,
    ProcedureRequirement,
    Requirement,
)
from gobernar360.dashboards.procedures.schemas import LinkIn, ProcedureIn, RequirementIn
from gobernar360.platform.access import AccessLevel, RequestContext, effective_level
from gobernar360.platform.imports.catalogue import Catalogue
from gobernar360.platform.imports.contract import (
    CREATED,
    REJECTED,
    SKIPPED,
    UPDATED,
    ImportableEntity,
    ImportField,
    ImportOption,
    ImportPlan,
    Options,
    Problem,
    RowResult,
    SourceRow,
    new_id,
)
from gobernar360.platform.imports.reader import Cell, cell_text, normalized
from gobernar360.platform.imports.validation import validate
from gobernar360.platform.imports.values import (
    read_amount,
    read_cell,
    read_choice,
    read_integer,
    read_yes_no,
)
from gobernar360.platform.imports.writer import Writer
from gobernar360.platform.texts import text

IN_PERSON = "in_person"
AUDIENCE_WORDS = {
    "people": ("personas", "vecinos", "particulares", "ciudadanos"),
    "organizations": ("organizaciones", "empresas", "comercios", "instituciones"),
    "both": ("ambos", "todos", "personas y organizaciones"),
}
CHANNEL_WORDS = {
    IN_PERSON: ("presencial", "en persona", "mostrador"),
    "online": ("en linea", "online", "digital", "web", "virtual"),
    "both": ("ambos", "presencial y en linea", "mixto"),
}
FORMAT_WORDS = {"paper": ("papel", "impreso", "original"), "digital": ("digital", "pdf", "foto")}


def _label(key: str, **params: object) -> str:
    return text(f"imports.procedures.{key}", **params)


def _text(cell: Cell) -> str | None:
    return cell_text(cell).strip() or None


READERS: dict[str, Callable[[Cell], Any]] = {
    "description": _text,
    "audience": lambda cell: read_choice(cell, AUDIENCE_WORDS),
    "channel": lambda cell: read_choice(cell, CHANNEL_WORDS),
    "url": _text,
    "cidi_level": read_integer,
    "cost": read_amount,
    "duration_days": read_integer,
    "annual_volume": read_integer,
    "is_active": read_yes_no,
}
LINK_READERS: dict[str, Callable[[Cell], Any]] = {
    "mandatory": read_yes_no,
    "format": lambda cell: read_choice(cell, FORMAT_WORDS),
    "note": _text,
}
FIELDS = (
    ImportField("name", _label("fields.name"), required=True, aliases=("nombre", "servicio")),
    ImportField(
        "area", _label("fields.area"), required=True, aliases=("area", "dependencia", "oficina")
    ),
    ImportField("description", _label("fields.description"), aliases=("detalle",)),
    ImportField("audience", _label("fields.audience"), aliases=("destinatarios",)),
    ImportField("channel", _label("fields.channel"), aliases=("modalidad", "canal")),
    ImportField("url", _label("fields.url"), aliases=("link", "enlace", "web", "url")),
    ImportField("cidi_level", _label("fields.cidi_level"), aliases=("cidi",)),
    ImportField("cost", _label("fields.cost"), aliases=("arancel", "tasa", "precio")),
    ImportField(
        "duration_days", _label("fields.duration_days"), aliases=("duracion", "plazo", "demora")
    ),
    ImportField(
        "annual_volume", _label("fields.annual_volume"), aliases=("cantidad anual", "volumen")
    ),
    ImportField("is_active", _label("fields.is_active"), aliases=("activo",)),
    ImportField("requirement", _label("fields.requirement"), aliases=("requisitos", "documento")),
    ImportField("mandatory", _label("fields.mandatory"), aliases=("es obligatorio",)),
    ImportField("format", _label("fields.format"), aliases=("soporte",)),
    ImportField("note", _label("fields.note"), aliases=("observaciones", "observacion")),
)


def _options(ctx: RequestContext, today: date) -> list[ImportOption]:
    return []


@dataclass
class _Known:
    """A procedure that is loaded or that the file brings, and what it asks for."""

    procedure: Procedure
    line: int | None = None
    links: dict[Any, ProcedureRequirement] = field(default_factory=dict)
    link_lines: dict[Any, int] = field(default_factory=dict)


@dataclass
class _Plan:
    procedures: list[Procedure] = field(default_factory=list)
    links: list[ProcedureRequirement] = field(default_factory=list)
    updates: list[tuple[Any, dict[str, Any]]] = field(default_factory=list)


def _changed(entity: Any, wanted: dict[str, Any]) -> dict[str, Any]:
    return {name: value for name, value in wanted.items() if getattr(entity, name) != value}


def _check_procedure(
    row: SourceRow, areas: Catalogue[Area], known: Procedure | None
) -> tuple[dict[str, Any], list[Problem]]:
    """What the row says of the procedure, by the rules of one that is typed."""
    problems: list[Problem] = []
    given = {
        key: value
        for key, reader in READERS.items()
        if (value := read_cell(row, key, reader, problems)) is not None
    }
    try:
        area = areas.find(row.cells.get("area"), "area")
    except Problem as problem:
        problems.append(problem)
        area = None
    if area is not None:
        given["area_id"] = area.id
    if problems:
        return {}, problems
    if "cost" in given:
        # Free is having no cost: a file says one or the other with a single number.
        given["is_free"] = given["cost"] == 0
        given["cost"] = given["cost"] or None
    if known is None:
        current: dict[str, Any] = {"name": cell_text(row.cells["name"]).strip()}
    else:
        current = {name: getattr(known, name) for name in ProcedureIn.model_fields}
        if given.get("channel") == IN_PERSON:
            # Nobody signs in to a procedure that stops being online.
            given.setdefault("cidi_level", None)
    data, problems = validate(ProcedureIn, current | given, {"area_id": "area"})
    if data is None:
        return {}, problems
    if data.channel == IN_PERSON and data.cidi_level is not None:
        return {}, [Problem("cidi_in_person", "cidi_level")]
    if known is None:
        return data.model_dump(), []
    return {name: getattr(data, name) for name in given}, []


def _check_link(
    row: SourceRow, requirements: Catalogue[Requirement], known: _Known | None
) -> tuple[Requirement | None, dict[str, Any], list[Problem]]:
    """What the row asks for, and how."""
    problems: list[Problem] = []
    given = {
        key: value
        for key, reader in LINK_READERS.items()
        if (value := read_cell(row, key, reader, problems)) is not None
    }
    try:
        requirement = requirements.find(row.cells.get("requirement"), "requirement")
    except Problem as problem:
        return None, {}, [*problems, problem]
    if requirement is None:
        if given and not problems:
            problems.append(Problem("required", "requirement"))
        return None, {}, problems
    _, invalid = validate(RequirementIn, {"name": requirement.name}, {"name": "requirement"})
    if known and requirement.id in known.link_lines:
        line = known.link_lines[requirement.id]
        invalid.append(Problem("repeated_in_file", "requirement", line=line))
    data, wrong = validate(LinkIn, {"requirement_id": requirement.id, **given})
    problems += [*invalid, *wrong]
    if data is None or problems:
        return None, {}, problems
    is_asked = known is not None and requirement.id in known.links
    return requirement, given if is_asked else data.model_dump(), []


def _check_row(
    row: SourceRow,
    areas: Catalogue[Area],
    requirements: Catalogue[Requirement],
    procedures: dict[str, _Known],
    repeated: set[str],
    rejected: dict[str, int],
    plan: _Plan,
) -> RowResult:
    name = cell_text(row.cells["name"]).strip()
    asked = cell_text(row.cells.get("requirement")).strip()
    label = " · ".join(filter(None, (name, asked)))
    key = normalized(name)
    known = procedures.get(key)
    if not name:
        return RowResult(row.line, REJECTED, label, [Problem("required", "name")])
    if key in repeated:
        problem = Problem("repeated_name", "name", value=name, catalogue=_label("lists.procedures"))
        return RowResult(row.line, REJECTED, label, [problem])
    if key in rejected:
        return RowResult(
            row.line, REJECTED, label, [Problem("procedure_rejected", "name", line=rejected[key])]
        )

    wanted: dict[str, Any] = {}
    problems: list[Problem] = []
    # Only its first row says what the procedure is.
    is_first = known is None or known.line is None
    if is_first:
        wanted, problems = _check_procedure(row, areas, known and known.procedure)
    elif not asked:
        problems = [Problem("repeated_in_file", "name", line=known.line)]
    requirement, link, invalid = _check_link(row, requirements, known)
    problems += invalid
    for catalogue in (areas, requirements):
        catalogue.settle(accepted=not problems)
    if problems:
        if is_first:
            rejected[key] = row.line
        return RowResult(row.line, REJECTED, label, problems)

    actions = set()
    if known is None:
        procedure = Procedure(id=new_id(), **wanted)
        plan.procedures.append(procedure)
        known = procedures[key] = _Known(procedure)
        actions.add(CREATED)
    elif changes := _changed(known.procedure, wanted):
        plan.updates.append((known.procedure, changes))
        actions.add(UPDATED)
    if is_first:
        known.line = row.line
    if requirement is not None:
        known.link_lines[requirement.id] = row.line
        stored = known.links.get(requirement.id)
        if stored is None:
            plan.links.append(
                ProcedureRequirement(id=new_id(), procedure_id=known.procedure.id, **link)
            )
            actions.add(CREATED)
        elif changes := _changed(stored, link):
            plan.updates.append((stored, changes))
            actions.add(UPDATED)
    action = next((action for action in (CREATED, UPDATED) if action in actions), SKIPPED)
    return RowResult(row.line, action, label)


def _check(ctx: RequestContext, rows: list[SourceRow], options: Options, today: date) -> ImportPlan:
    # The areas are the administrator's when typed, and so they are in a file; the list of
    # requirements is anybody's who loads data.
    may_create = effective_level(ctx.db, ctx.membership, KEY) >= AccessLevel.ADMIN
    areas = Catalogue(
        _label("lists.areas"),
        ctx.db.scalars(select(Area)),
        (lambda name, _: Area(id=new_id(), name=name)) if may_create else None,
    )
    requirements = Catalogue(
        _label("lists.requirements"),
        ctx.db.scalars(select(Requirement)),
        lambda name, _: Requirement(id=new_id(), name=name, description=""),
    )
    procedures: dict[str, _Known] = {}
    repeated: set[str] = set()
    by_id: dict[Any, _Known] = {}
    for procedure in ctx.db.scalars(select(Procedure)):
        key = normalized(procedure.name)
        if key in procedures:
            repeated.add(key)
        procedures[key] = by_id[procedure.id] = _Known(procedure)
    for link in ctx.db.scalars(select(ProcedureRequirement)):
        by_id[link.procedure_id].links[link.requirement_id] = link
    rejected: dict[str, int] = {}
    plan = _Plan()
    results = [
        _check_row(row, areas, requirements, procedures, repeated, rejected, plan) for row in rows
    ]

    def write(writer: Writer) -> None:
        writer.create(areas.created)
        writer.create(requirements.created)
        writer.create(plan.procedures)
        writer.create(plan.links)
        writer.update(plan.updates)

    return ImportPlan(
        results,
        write,
        notes=[*areas.notes(), *requirements.notes()],
        records=len(areas.created)
        + len(requirements.created)
        + len(plan.procedures)
        + len(plan.links)
        + len(plan.updates),
    )


def _examples(ctx: RequestContext) -> list[dict[str, Any]]:
    return [
        {
            "name": "Permiso de poda",
            "area": "Obras Privadas",
            "audience": "personas",
            "channel": "presencial",
            "cost": 2500,
            "duration_days": 10,
            "annual_volume": 80,
            "requirement": "DNI",
            "mandatory": "sí",
            "format": "papel",
        },
        {
            "name": "Permiso de poda",
            "requirement": "Foto del árbol",
            "mandatory": "no",
            "format": "digital",
        },
    ]


PROCEDURES = ImportableEntity(
    kind="procedures",
    name=_label("name"),
    description=_label("description"),
    options=_options,
    fields=lambda ctx: list(FIELDS),
    check=_check,
    examples=_examples,
)
