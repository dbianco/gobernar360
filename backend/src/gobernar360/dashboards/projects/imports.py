"""The file of projects this dashboard loads, with their milestones.

A project is as many rows as milestones it has: the first one says what the project is, and the
others, with the same name, only bring a milestone. Projects and milestones are found by name, so
loading the file again corrects what changed. An empty cell never changes anything.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select, true
from sqlalchemy.orm import undefer

from gobernar360.core.errors import ApiError
from gobernar360.dashboards.projects import publishing
from gobernar360.dashboards.projects.access import KEY
from gobernar360.dashboards.projects.models import (
    Axis,
    Department,
    Milestone,
    Objective,
    Owner,
    Program,
    Project,
    Term,
)
from gobernar360.dashboards.projects.schemas import MilestoneIn, ProjectIn
from gobernar360.platform.access import AccessLevel, RequestContext, effective_level
from gobernar360.platform.geo.geojson import POINT, location_geometry
from gobernar360.platform.imports.catalogue import Catalogue
from gobernar360.platform.imports.contract import (
    CREATED,
    REJECTED,
    SKIPPED,
    UPDATED,
    ControlTotal,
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
    read_date,
    read_integer,
)
from gobernar360.platform.imports.writer import Writer
from gobernar360.platform.texts import text

STATUS_WORDS = {
    "not_started": ("sin iniciar", "no iniciado", "pendiente", "a iniciar"),
    # Whether it is late is worked out from its dates, never loaded.
    "in_progress": (
        "en implementacion",
        "en ejecucion",
        "en curso",
        "en marcha",
        "iniciado",
        "retrasado",
    ),
    "finished": ("finalizado", "terminado", "completado", "ejecutado"),
}
ZERO = Decimal(0)


def _label(key: str, **params: object) -> str:
    return text(f"imports.projects.{key}", **params)


def _text(cell: Cell) -> str | None:
    return cell_text(cell).strip() or None


def _coordinate(cell: Cell) -> float | None:
    """Degrees, with a dot or a comma: -32,806."""
    written = cell_text(cell).strip().replace(",", ".")
    if not written:
        return None
    try:
        return float(written)
    except ValueError:
        raise Problem("not_a_number", value=cell_text(cell)) from None


# The fields of a project that are read from a single cell, and how.
READERS: dict[str, Callable[[Cell], Any]] = {
    "description": _text,
    "priority": lambda cell: (_text(cell) or "").upper() or None,
    "year": read_integer,
    "start_date": read_date,
    "end_date": read_date,
    "planned_budget": read_amount,
    "executed_budget": read_amount,
    "status": lambda cell: read_choice(cell, STATUS_WORDS),
    "manual_progress": read_integer,
}
FIELDS = (
    ImportField("name", _label("fields.name"), required=True, aliases=("nombre", "obra")),
    ImportField("axis", _label("fields.axis"), required=True, aliases=("eje estrategico",)),
    ImportField("objective", _label("fields.objective"), aliases=("objetivo estrategico",)),
    ImportField(
        "department", _label("fields.department"), required=True, aliases=("area", "secretaria")
    ),
    ImportField("owner", _label("fields.owner"), aliases=("a cargo", "encargado", "referente")),
    ImportField("program", _label("fields.program"), aliases=("plan",)),
    ImportField("priority", _label("fields.priority")),
    ImportField("year", _label("fields.year")),
    ImportField("start_date", _label("fields.start_date"), aliases=("fecha de inicio", "inicia")),
    ImportField(
        "end_date",
        _label("fields.end_date"),
        aliases=("fecha de fin", "fecha de finalizacion", "termina", "finaliza"),
    ),
    ImportField(
        "planned_budget", _label("fields.planned_budget"), aliases=("presupuesto", "monto")
    ),
    ImportField("executed_budget", _label("fields.executed_budget"), aliases=("ejecutado",)),
    ImportField("status", _label("fields.status"), aliases=("situacion",)),
    ImportField(
        "manual_progress", _label("fields.manual_progress"), aliases=("% de avance", "avance %")
    ),
    ImportField("description", _label("fields.description"), aliases=("detalle",)),
    ImportField("latitude", _label("fields.latitude"), aliases=("lat",)),
    ImportField("longitude", _label("fields.longitude"), aliases=("lon", "long", "lng")),
    ImportField("milestone", _label("fields.milestone"), aliases=("nombre del hito",)),
    ImportField(
        "milestone_due",
        _label("fields.milestone_due"),
        aliases=("fecha comprometida", "vencimiento del hito"),
    ),
    ImportField("milestone_done", _label("fields.milestone_done"), aliases=("hito completado",)),
)


def _terms(ctx: RequestContext) -> list[Term]:
    return list(ctx.db.scalars(select(Term).order_by(Term.start_year.desc(), Term.name, Term.id)))


def _options(ctx: RequestContext, today: date) -> list[ImportOption]:
    terms = _terms(ctx)
    return [
        ImportOption(
            "term",
            _label("options.term"),
            "choice",
            str(terms[0].id) if terms else "",
            tuple((str(term.id), term.name) for term in terms) or (("", _label("options.none")),),
        ),
        ImportOption(
            "priority",
            _label("options.priority"),
            "choice",
            "B",
            tuple((value, value) for value in ("A+", "A", "B", "C")),
            hint=_label("options.priority_hint"),
        ),
    ]


@dataclass
class _Lists:
    """What a row names: each list and the field of the project it fills."""

    axes: Catalogue[Axis]
    objectives: Catalogue[Objective]
    departments: Catalogue[Department]
    owners: Catalogue[Owner]
    programs: Catalogue[Program]

    def all(self) -> tuple[Catalogue[Any], ...]:
        return (self.axes, self.objectives, self.departments, self.owners, self.programs)


def _lists(ctx: RequestContext, term: Term) -> _Lists:
    # Their entries are the administrator's when typed, and so they are in a file.
    may_create = effective_level(ctx.db, ctx.membership, KEY) >= AccessLevel.ADMIN

    def catalogue(
        key: str, model: type, make: Callable[..., Any], of: Any = None, **how: Any
    ) -> Catalogue[Any]:
        rows = ctx.db.scalars(select(model).where(true() if of is None else of))
        return Catalogue(_label(f"lists.{key}"), rows, make if may_create else None, **how)

    return _Lists(
        axes=catalogue(
            "axes",
            Axis,
            lambda name, _: Axis(id=new_id(), term_id=term.id, name=name),
            Axis.term_id == term.id,
        ),
        objectives=catalogue(
            "objectives",
            Objective,
            lambda name, axis: Objective(id=new_id(), axis_id=axis, name=name, description=""),
            scope=lambda objective: objective.axis_id,
        ),
        departments=catalogue(
            "departments", Department, lambda name, _: Department(id=new_id(), name=name)
        ),
        owners=catalogue(
            "owners",
            Owner,
            lambda name, _: Owner(id=new_id(), full_name=name),
            name=lambda owner: owner.full_name,
        ),
        programs=catalogue("programs", Program, lambda name, _: Program(id=new_id(), name=name)),
    )


@dataclass
class _Known:
    """A project that is loaded or that the file brings, and its milestones by name."""

    project: Project
    line: int | None = None
    milestones: dict[str, Milestone] = field(default_factory=dict)
    milestone_lines: dict[str, int] = field(default_factory=dict)


@dataclass
class _Plan:
    projects: list[Project] = field(default_factory=list)
    milestones: list[Milestone] = field(default_factory=list)
    updates: list[tuple[Any, dict[str, Any]]] = field(default_factory=list)


def _named(
    row: SourceRow, lists: _Lists, project: Project | None, problems: list[Problem]
) -> dict[str, uuid.UUID]:
    """The ids of what the row names."""
    ids: dict[str, uuid.UUID] = {}

    def find(key: str, catalogue: Catalogue[Any], scope: uuid.UUID | None = None) -> None:
        try:
            entry = catalogue.find(row.cells.get(key), key, scope)
        except Problem as problem:
            problems.append(problem)
        else:
            if entry is not None:
                ids[f"{key}_id"] = entry.id

    find("axis", lists.axes)
    axis = ids.get("axis_id", project.axis_id if project else None)
    # An objective is of an axis: without knowing which one there is nothing to look in.
    if axis is not None:
        find("objective", lists.objectives, axis)
    find("department", lists.departments)
    find("owner", lists.owners)
    find("program", lists.programs)
    return ids


def _location(row: SourceRow, problems: list[Problem]) -> dict[str, Any] | None:
    latitude = read_cell(row, "latitude", _coordinate, problems)
    longitude = read_cell(row, "longitude", _coordinate, problems)
    if latitude is None and longitude is None:
        return None
    try:
        return location_geometry(
            {"type": POINT, "coordinates": [longitude, latitude]}, Project.location_kinds
        )
    except ApiError:
        problems.append(Problem("not_a_place", "latitude"))
        return None


def _check_project(
    row: SourceRow, term: Term, lists: _Lists, known: Project | None, options: Options
) -> tuple[dict[str, Any], list[Problem]]:
    """What the row says of the project, by the rules of one that is typed."""
    problems: list[Problem] = []
    given = _named(row, lists, known, problems)
    given |= {
        key: value
        for key, reader in READERS.items()
        if (value := read_cell(row, key, reader, problems)) is not None
    }
    location = _location(row, problems)
    if problems:
        return {}, problems
    if known is None:
        given.setdefault("priority", options["priority"])
        start = given.get("start_date")
        given.setdefault("year", start.year if start else term.start_year)
        current = {"term_id": term.id, "name": cell_text(row.cells["name"]).strip()}
    else:
        current = {
            name: getattr(known, name)
            for name in ProjectIn.model_fields
            if name not in ("sdgs", "budget_line")
        }
        if "axis_id" in given and given["axis_id"] != known.axis_id:
            # Its objective was of the other axis.
            given.setdefault("objective_id", None)
    renamed = {f"{key}_id": key for key in ("axis", "objective", "department", "owner", "program")}
    data, problems = validate(ProjectIn, current | given, renamed)
    if data is None:
        return {}, problems
    if not term.start_year <= data.year <= term.end_year:
        problems.append(Problem("year_outside_term", "year", value=data.year, term=term.name))
    if data.start_date and data.end_date and data.end_date < data.start_date:
        problems.append(Problem("ends_before_starting", "end_date"))
    wanted = {name: getattr(data, name) for name in (*given, *({"name"} if not known else ()))}
    if location is not None:
        wanted["location"] = location
    return wanted, problems


def _check_milestone(
    row: SourceRow, known: _Known | None
) -> tuple[str, dict[str, Any], list[Problem]]:
    """The milestone of the row, by name, and what it says of it."""
    problems: list[Problem] = []
    name = cell_text(row.cells.get("milestone")).strip()
    due = read_cell(row, "milestone_due", read_date, problems)
    done = read_cell(row, "milestone_done", read_date, problems)
    if not name:
        if due or done:
            problems.append(Problem("required", "milestone"))
        return "", {}, problems
    key = normalized(name)
    stored = known.milestones.get(key) if known else None
    if known and key in known.milestone_lines:
        problems.append(Problem("repeated_in_file", "milestone", line=known.milestone_lines[key]))
    given = {
        name: value
        for name, value in (("due_date", due), ("completed_on", done))
        if value is not None
    }
    base = (
        {"name": stored.name, "due_date": stored.due_date, "completed_on": stored.completed_on}
        if stored
        else {"name": name}
    )
    _, invalid = validate(
        MilestoneIn, base | given, {"name": "milestone", "due_date": "milestone_due"}
    )
    return key, given if stored else base | given, [*problems, *invalid]


def _changed(entity: Any, wanted: dict[str, Any]) -> dict[str, Any]:
    return {name: value for name, value in wanted.items() if getattr(entity, name) != value}


def _check(ctx: RequestContext, rows: list[SourceRow], options: Options, today: date) -> ImportPlan:
    term = next((term for term in _terms(ctx) if str(term.id) == options["term"]), None)
    if term is None:
        return ImportPlan(
            [
                RowResult(row.line, REJECTED, cell_text(row.cells["name"]), [Problem("no_term")])
                for row in rows
            ],
            lambda writer: None,
        )
    lists = _lists(ctx, term)
    projects: dict[str, _Known] = {}
    repeated: set[str] = set()
    for project in ctx.db.scalars(
        select(Project).where(Project.term_id == term.id).options(undefer(Project.location))
    ):
        key = normalized(project.name)
        if key in projects:
            repeated.add(key)
        projects[key] = _Known(
            project,
            milestones={normalized(milestone.name): milestone for milestone in project.milestones},
        )
    rejected: dict[str, int] = {}
    plan = _Plan()
    results = [
        _check_row(row, term, lists, projects, repeated, rejected, plan, options) for row in rows
    ]

    def write(writer: Writer) -> None:
        for catalogue in lists.all():
            writer.create(catalogue.created)
        writer.create(plan.projects)
        writer.create(plan.milestones)
        writer.update(plan.updates)

    return ImportPlan(
        results,
        write,
        totals=[
            ControlTotal(
                _label("totals.planned"),
                sum((project.planned_budget for project in plan.projects), start=ZERO),
                "ARS",
            )
        ]
        if plan.projects
        else [],
        notes=[note for catalogue in lists.all() for note in catalogue.notes()],
        records=len(plan.projects)
        + len(plan.milestones)
        + len(plan.updates)
        + sum(len(catalogue.created) for catalogue in lists.all()),
    )


def _check_row(
    row: SourceRow,
    term: Term,
    lists: _Lists,
    projects: dict[str, _Known],
    repeated: set[str],
    rejected: dict[str, int],
    plan: _Plan,
    options: Options,
) -> RowResult:
    name = cell_text(row.cells["name"]).strip()
    milestone_name = cell_text(row.cells.get("milestone")).strip()
    label = " · ".join(filter(None, (name, milestone_name)))
    key = normalized(name)
    known = projects.get(key)
    if not name:
        return RowResult(row.line, REJECTED, label, [Problem("required", "name")])
    if key in repeated:
        problem = Problem("repeated_name", "name", value=name, catalogue=_label("lists.projects"))
        return RowResult(row.line, REJECTED, label, [problem])
    if key in rejected:
        return RowResult(
            row.line, REJECTED, label, [Problem("project_rejected", "name", line=rejected[key])]
        )

    wanted: dict[str, Any] = {}
    problems: list[Problem] = []
    # Only its first row says what the project is.
    is_first = known is None or known.line is None
    if is_first:
        wanted, problems = _check_project(row, term, lists, known and known.project, options)
    elif not milestone_name:
        problems = [Problem("repeated_in_file", "name", line=known.line)]
    milestone_key, milestone, invalid = _check_milestone(row, known)
    problems += invalid
    for catalogue in lists.all():
        catalogue.settle(accepted=not problems)
    if problems:
        if is_first:
            rejected[key] = row.line
        return RowResult(row.line, REJECTED, label, problems)

    actions = set()
    if known is None:
        defaults = {
            "description": "",
            "status": "not_started",
            "planned_budget": ZERO,
            "executed_budget": ZERO,
        }
        project = Project(id=new_id(), term_id=term.id, **(defaults | wanted))
        plan.projects.append(project)
        known = projects[key] = _Known(project)
        actions.add(CREATED)
    elif changes := _changed(known.project, wanted):
        plan.updates.append((known.project, changes))
        actions.add(UPDATED)
    if is_first:
        known.line = row.line
    if milestone_key:
        known.milestone_lines[milestone_key] = row.line
        stored = known.milestones.get(milestone_key)
        if stored is None:
            plan.milestones.append(Milestone(id=new_id(), project_id=known.project.id, **milestone))
            actions.add(CREATED)
        elif changes := _changed(stored, milestone):
            plan.updates.append((stored, changes))
            actions.add(UPDATED)
    action = next((action for action in (CREATED, UPDATED) if action in actions), SKIPPED)
    return RowResult(row.line, action, label)


def _examples(ctx: RequestContext) -> list[dict[str, Any]]:
    first = {
        "name": "Plaza del barrio Norte",
        "axis": "Ciudad con calidad de vida",
        "department": "Obras Públicas",
        "owner": "Juan Sosa",
        "priority": "A",
        "start_date": "01/03/2027",
        "end_date": "30/11/2027",
        "planned_budget": 25000000,
        "status": "sin iniciar",
        "latitude": "-32,8065",
        "longitude": "-62,3108",
        "milestone": "Proyecto ejecutivo",
        "milestone_due": "15/04/2027",
    }
    return [
        first,
        {
            "name": first["name"],
            "milestone": "Juegos colocados",
            "milestone_due": "30/09/2027",
        },
    ]


PROJECTS = ImportableEntity(
    kind="projects",
    name=_label("name"),
    description=_label("description"),
    options=_options,
    fields=lambda ctx: list(FIELDS),
    check=_check,
    examples=_examples,
    changed=lambda ctx, loaded: publishing.refresh(ctx),
)
