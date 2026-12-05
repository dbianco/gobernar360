"""The files the budget loads: the lines of a year and their monthly execution.

The columns of the first come from the municipality's own classifications, two for each (code
and name): no file of any classifier needs a change here. Both files are read line by line of
the budget and matched by its code, so loading one again corrects what changed and leaves the
rest as it was. An empty cell never changes anything.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import raiseload

from gobernar360.core.errors import validation_error
from gobernar360.dashboards.budget import history
from gobernar360.dashboards.budget.access import KEY
from gobernar360.dashboards.budget.budgets_router import is_future
from gobernar360.dashboards.budget.classifications_router import all_classifications
from gobernar360.dashboards.budget.figures import DECEMBER, ZERO, budget_of
from gobernar360.dashboards.budget.models import (
    ADMINISTRATIVE,
    ALL_PHASES,
    EXPENSE,
    LINE_KINDS,
    PHASES,
    RESOURCE,
    Amount,
    Budget,
    Category,
    Classification,
    Line,
    LineCategory,
)
from gobernar360.dashboards.budget.schemas import BudgetIn, CategoryIn, LineFields, SignedMoney
from gobernar360.platform import publication
from gobernar360.platform.access import AccessLevel, RequestContext, effective_level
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
    Loaded,
    Options,
    Problem,
    RowResult,
    SourceRow,
    new_id,
)
from gobernar360.platform.imports.reader import Cell, cell_text, normalized
from gobernar360.platform.imports.validation import validate
from gobernar360.platform.imports.values import read_amount, read_month
from gobernar360.platform.imports.writer import Writer
from gobernar360.platform.texts import month_name, text

# How files say what a line is.
KIND_WORDS = {
    EXPENSE: ("gasto", "gastos", "egreso", "egresos", "erogacion", "erogaciones", "expense", "g"),
    RESOURCE: ("recurso", "recursos", "ingreso", "ingresos", "resource", "r"),
}
# What municipalities call their areas.
AREA_WORDS = ("area", "jurisdiccion", "secretaria", "dependencia", "unidad ejecutora")
CODE_ALIASES = ("partida", "codigo de partida", "imputacion", "cuenta", "cod", "codigo")
NAME_ALIASES = ("denominacion", "descripcion", "nombre", "nombre de partida", "concepto", "detalle")
APPROVED_ALIASES = (
    "presupuestado",
    "presupuesto",
    "credito original",
    "presupuesto original",
    "importe aprobado",
    "monto aprobado",
    "importe",
    "credito aprobado",
    "calculo de recursos",
)
PHASE_ALIASES = {
    "committed": ("compromiso", "monto comprometido", "importe comprometido"),
    "paid": ("pago", "pagos", "monto pagado", "importe pagado"),
    "estimated": ("estimacion", "monto estimado", "importe estimado"),
    "collected": ("percibido", "recaudacion", "monto recaudado", "importe recaudado", "ingresado"),
}
# How many of the entries to be created are named in the preview.
NAMED = 8


def _label(key: str, **params: object) -> str:
    return text(f"imports.budget.{key}", **params)


def _kind_option(default: str = EXPENSE) -> ImportOption:
    return ImportOption(
        "line_kind",
        _label("options.line_kind"),
        "choice",
        default,
        choices=tuple((kind, _label(f"kinds.{kind}")) for kind in LINE_KINDS),
        hint=_label("options.line_kind_hint"),
    )


def _read_kind(cell: Cell, otherwise: str) -> str:
    """What the row says it is, or what was said of the whole file."""
    if cell is None:
        return otherwise
    word = normalized(cell_text(cell))
    for kind, words in KIND_WORDS.items():
        if word in words:
            return kind
    raise Problem("not_a_kind", value=cell_text(cell))


def _read(row: SourceRow, key: str, reader: Any, problems: list[Problem], *args: Any) -> Any:
    """A field's value; a problem with it is added to the row's."""
    try:
        return reader(row.cells.get(key), *args)
    except Problem as problem:
        problem.field_key = key
        problems.append(problem)
        return None


def _some(names: list[str], separator: str = ", ") -> str:
    """The first names of a list, and a mark when there are more."""
    return separator.join(names[:NAMED]) + ("…" if len(names) > NAMED else "")


def _line_label(code: str, name: str) -> str:
    return " · ".join(part for part in (code, name) if part)


def _stored_lines(ctx: RequestContext, budget: Budget | None) -> dict[tuple[str, str], Line]:
    if budget is None:
        return {}
    lines = ctx.db.scalars(
        select(Line).options(raiseload(Line.budget)).where(Line.budget_id == budget.id)
    )
    return {(line.kind, line.code): line for line in lines}


# The lines of a year


def _column(classification: Classification, part: str) -> str:
    return f"{part}:{classification.id}"


def _line_fields(ctx: RequestContext) -> list[ImportField]:
    fields = [
        ImportField("code", _label("fields.code"), required=True, aliases=CODE_ALIASES),
        ImportField("name", _label("fields.name"), required=True, aliases=NAME_ALIASES),
        ImportField("approved", _label("fields.approved"), required=True, aliases=APPROVED_ALIASES),
        ImportField("kind", _label("fields.kind"), aliases=("tipo", "tipo de partida")),
    ]
    for classification in all_classifications(ctx):
        name = classification.name
        others = AREA_WORDS if classification.concept == ADMINISTRATIVE else ()
        fields.append(
            ImportField(
                _column(classification, "code"),
                _label("fields.category_code", classification=name),
                aliases=tuple(
                    f"{prefix} {word}"
                    for word in (name, *others)
                    for prefix in ("cod", "codigo", "codigo de", "codigo del", "codigo de la")
                ),
            )
        )
        fields.append(
            ImportField(
                _column(classification, "name"),
                _label("fields.category_name", classification=name),
                aliases=(
                    name,
                    *others,
                    *(f"nombre {word}" for word in (name, *others)),
                    *(f"nombre de {word}" for word in (name, *others)),
                ),
            )
        )
    return fields


def _can_create_entries(ctx: RequestContext) -> bool:
    """Entries are the administrator's when typed, and so they are in a file."""
    return effective_level(ctx.db, ctx.membership, KEY) >= AccessLevel.ADMIN


def _line_options(ctx: RequestContext, today: date) -> list[ImportOption]:
    options = [
        ImportOption(
            "year",
            _label("options.year"),
            "integer",
            today.year,
            hint=_label("options.year_hint"),
        ),
        _kind_option(),
    ]
    if _can_create_entries(ctx):
        options.append(
            ImportOption(
                "create_entries",
                _label("options.create_entries"),
                "switch",
                True,
                hint=_label("options.create_entries_hint"),
            )
        )
    return options


class _Entries:
    """The entries of the classifications, and those the file brings, found as people write
    them: by code, or by name without minding case or accents."""

    def __init__(self, ctx: RequestContext, classifications: list[Classification]) -> None:
        self.created: list[Category] = []
        self._classifications = {entry.id: entry for entry in classifications}
        self._by_code: dict[tuple[uuid.UUID, str], Category] = {}
        self._by_name: dict[tuple[uuid.UUID, str], list[Category]] = defaultdict(list)
        for entry in ctx.db.scalars(select(Category)):
            self._index(entry)

    def _index(self, entry: Category) -> None:
        if entry.code:
            self._by_code[entry.classification_id, entry.code] = entry
        self._by_name[entry.classification_id, normalized(entry.name)].append(entry)

    def find(self, classification: Classification, code: str, name: str) -> Category | None:
        if code:
            return self._by_code.get((classification.id, code))
        same = self._by_name[classification.id, normalized(name)]
        if len(same) > 1:
            raise Problem("repeated_entry", _column(classification, "name"), value=name)
        return same[0] if same else None

    def create(self, classification: Classification, code: str, name: str) -> Category:
        values = {"classification_id": classification.id, "code": code, "name": name or code}
        checked, problems = validate(
            CategoryIn,
            values,
            {"code": _column(classification, "code"), "name": _column(classification, "name")},
        )
        if checked is None:
            raise problems[0]
        entry = Category(
            id=new_id(),
            classification_id=classification.id,
            code=checked.code,
            name=checked.name,
            description="",
        )
        self.created.append(entry)
        self._index(entry)
        return entry

    def notes(self) -> list[str]:
        """What will be added to each classification."""
        names: dict[uuid.UUID, list[str]] = defaultdict(list)
        for entry in self.created:
            names[entry.classification_id].append(entry.name)
        return [
            _label(
                "notes.new_entries" if len(created) <= NAMED else "notes.many_new_entries",
                classification=self._classifications[classification_id].name,
                count=len(created),
                names=", ".join(created[:NAMED]),
                more=len(created) - NAMED,
            )
            for classification_id, created in names.items()
        ]


def _row_entries(
    row: SourceRow,
    kind: str,
    classifications: list[Classification],
    entries: _Entries,
    may_create: bool,
    problems: list[Problem],
) -> dict[uuid.UUID, Category]:
    """The entry the row gives for each classification."""
    found: dict[uuid.UUID, Category] = {}
    wanted: list[tuple[Classification, str, str]] = []
    for classification in classifications:
        code = cell_text(row.cells.get(_column(classification, "code")))
        name = cell_text(row.cells.get(_column(classification, "name")))
        if not code and not name:
            continue
        part = "code" if code else "name"
        if classification.applies_to not in (kind, "both"):
            problems.append(
                Problem(
                    "entry_of_other_kind",
                    _column(classification, part),
                    classification=classification.name,
                    kind=_label(f"kinds.{kind}").lower(),
                )
            )
            continue
        try:
            entry = entries.find(classification, code, name)
        except Problem as problem:
            problems.append(problem)
            continue
        if entry is not None:
            found[classification.id] = entry
        elif may_create:
            wanted.append((classification, code, name))
        else:
            problems.append(
                Problem(
                    "unknown_entry",
                    _column(classification, part),
                    value=code or name,
                    classification=classification.name,
                )
            )
    # Only an accepted row brings entries with it.
    if not problems:
        for classification, code, name in wanted:
            try:
                found[classification.id] = entries.create(classification, code, name)
            except Problem as problem:
                problems.append(problem)
    return found


@dataclass
class _LinesToWrite:
    budget: Budget | None = None
    lines: list[Line] = field(default_factory=list)
    links: list[LineCategory] = field(default_factory=list)
    updates: list[tuple[Any, dict[str, Any]]] = field(default_factory=list)
    # "1.01: «Before» → «After»". The same code for something else is the sign of a wrong file.
    renamed: list[str] = field(default_factory=list)


def _budget_for(ctx: RequestContext, year: int) -> tuple[Budget | None, Budget | None]:
    """The budget of the year, and the one to create when there is none."""
    stored = budget_of(ctx, year)
    if stored is not None:
        return stored, None
    checked, _ = validate(BudgetIn, {"year": year})
    if checked is None:
        raise validation_error("year is not valid.")
    return None, Budget(
        id=new_id(), year=checked.year, currency=checked.currency, ordinance=checked.ordinance
    )


def _check_lines(
    ctx: RequestContext, rows: list[SourceRow], options: Options, today: date
) -> ImportPlan:
    stored_budget, new_budget = _budget_for(ctx, options["year"])
    budget = stored_budget or new_budget
    stored = _stored_lines(ctx, stored_budget)
    classifications = all_classifications(ctx)
    entries = _Entries(ctx, classifications)
    may_create = options.get("create_entries", False)
    writes = _LinesToWrite(budget=new_budget)
    results: list[RowResult] = []
    seen: dict[tuple[str, str], int] = {}
    accepted: dict[str, Decimal] = defaultdict(lambda: ZERO)
    rejected: dict[str, Decimal] = defaultdict(lambda: ZERO)

    for row in rows:
        problems: list[Problem] = []
        code = cell_text(row.cells.get("code"))
        name = " ".join(cell_text(row.cells.get("name")).split())
        kind = _read(row, "kind", _read_kind, problems, options["line_kind"])
        approved = _read(row, "approved", read_amount, problems)
        # A problem already told is not told again as a missing value.
        told = {problem.field_key for problem in problems}
        values = {"kind": kind, "code": code, "name": name, "approved": approved}
        line, more = validate(LineFields, values)
        problems += [problem for problem in more if problem.field_key not in told]
        key = (kind, code)
        if line is not None and key in seen:
            problems.append(Problem("repeated_line", "code", line=seen[key]))
        given = (
            {}
            if problems
            else _row_entries(row, kind, classifications, entries, may_create, problems)
        )
        if problems:
            if approved is not None and kind is not None:
                rejected[kind] += approved
            results.append(RowResult(row.line, REJECTED, _line_label(code, name), problems))
            continue
        seen[key] = row.line
        accepted[kind] += line.approved
        action = _write_line(stored.get(key), line, given, budget, writes)
        results.append(RowResult(row.line, action, _line_label(line.code, line.name)))

    def write(writer: Writer) -> None:
        if writes.budget is not None:
            writer.create([writes.budget])
        writer.create(entries.created)
        writer.create(writes.lines)
        writer.create(writes.links)
        writer.update(writes.updates)

    notes = entries.notes()
    if new_budget is not None:
        notes.insert(0, _label("notes.new_budget", year=options["year"]))
    elif missing := len(stored.keys() - seen.keys()):
        # Lines are never deleted by a file: it may hold a part of the budget.
        notes.append(_label("notes.lines_not_in_file", count=missing, year=options["year"]))
    if writes.renamed:
        notes.append(
            _label("notes.renamed", count=len(writes.renamed), names=_some(writes.renamed, "; "))
        )
    return ImportPlan(results, write, _line_totals(budget, accepted, rejected), notes)


def _write_line(
    stored: Line | None,
    line: LineFields,
    given: dict[uuid.UUID, Category],
    budget: Budget,
    writes: _LinesToWrite,
) -> str:
    """Add to what has to be written, and say what becomes of the row."""
    if stored is None:
        new = Line(id=new_id(), budget_id=budget.id, **line.model_dump())
        writes.lines.append(new)
        writes.links += [_link(new.id, entry) for entry in given.values()]
        return CREATED
    changes = {
        name: value
        for name, value in (("name", line.name), ("approved", line.approved))
        if getattr(stored, name) != value
    }
    if changes:
        writes.updates.append((stored, changes))
    if "name" in changes:
        writes.renamed.append(f"{line.code}: «{stored.name}» → «{line.name}»")
    links = {link.classification_id: link for link in stored.categories}
    moved = False
    for classification_id, entry in given.items():
        link = links.get(classification_id)
        if link is None:
            writes.links.append(_link(stored.id, entry))
        elif link.category_id != entry.id:
            writes.updates.append((link, {"category_id": entry.id}))
        else:
            continue
        moved = True
    return UPDATED if changes or moved else SKIPPED


def _link(line_id: uuid.UUID, entry: Category) -> LineCategory:
    return LineCategory(
        id=new_id(),
        line_id=line_id,
        classification_id=entry.classification_id,
        category_id=entry.id,
    )


def _line_totals(
    budget: Budget, accepted: dict[str, Decimal], rejected: dict[str, Decimal]
) -> list[ControlTotal]:
    """The sums to compare with the ordinance's."""
    totals = []
    for kind in LINE_KINDS:
        if kind in accepted:
            totals.append(ControlTotal(_label(f"totals.{kind}"), accepted[kind], budget.currency))
        if kind in rejected:
            totals.append(
                ControlTotal(_label(f"totals.{kind}_rejected"), rejected[kind], budget.currency)
            )
    return totals


def _line_examples(ctx: RequestContext) -> list[dict[str, Any]]:
    """Two made-up lines, with an entry in each of the municipality's classifications."""
    rows = [
        {"code": "1.01.01", "name": _label("example.expense"), "approved": 1500000.5},
        {"code": "1.01", "name": _label("example.resource"), "approved": 2000000},
    ]
    for row, kind in zip(rows, LINE_KINDS, strict=True):
        row["kind"] = _label(f"example.{kind}_kind")
        for classification in all_classifications(ctx):
            if classification.applies_to in (kind, "both"):
                entry = ctx.db.scalar(
                    select(Category)
                    .where(Category.classification_id == classification.id)
                    .order_by(Category.code, Category.name)
                    .limit(1)
                )
                row[_column(classification, "code")] = entry.code if entry else "01"
                row[_column(classification, "name")] = (
                    entry.name if entry else _label("example.entry", name=classification.name)
                )
    return rows


# Monthly execution


def _execution_fields(ctx: RequestContext) -> list[ImportField]:
    return [
        ImportField("code", _label("fields.code"), required=True, aliases=CODE_ALIASES),
        ImportField("month", _label("fields.month"), aliases=("mes", "periodo", "fecha")),
        *(
            ImportField(phase, _label(f"phases.{phase}"), aliases=PHASE_ALIASES[phase])
            for phase in ALL_PHASES
        ),
        ImportField("kind", _label("fields.kind"), aliases=("tipo", "tipo de partida")),
    ]


def _execution_options(ctx: RequestContext, today: date) -> list[ImportOption]:
    years = ctx.db.scalars(select(Budget.year).order_by(Budget.year.desc())).all()
    default = today.year if today.year in years else (years[0] if years else None)
    return [
        ImportOption(
            "year",
            _label("options.budget"),
            "choice",
            "" if default is None else str(default),
            choices=tuple((str(year), str(year)) for year in years)
            or (("", _label("options.no_budget")),),
        ),
        ImportOption(
            "month",
            _label("options.month"),
            "choice",
            "",
            choices=(
                ("", _label("options.month_column")),
                *((str(month), month_name(month).capitalize()) for month in range(1, DECEMBER + 1)),
            ),
            hint=_label("options.month_hint"),
        ),
        ImportOption(
            "amounts",
            _label("options.amounts"),
            "choice",
            "month",
            choices=(
                ("month", _label("options.amounts_month")),
                ("to_date", _label("options.amounts_to_date")),
            ),
            hint=_label("options.amounts_hint"),
        ),
        _kind_option(),
    ]


class _MovementFields(BaseModel):
    """An amount of a month, checked as a typed one is."""

    amount: SignedMoney


@dataclass
class _Movement:
    """What a row says a line moved in a month, before it is compared with what there is."""

    row: SourceRow
    line: Line
    month: int
    amounts: dict[str, Decimal]


def _check_execution(
    ctx: RequestContext, rows: list[SourceRow], options: Options, today: date
) -> ImportPlan:
    budget = budget_of(ctx, int(options["year"])) if options["year"] else None
    if budget is None:
        # Nothing to execute yet: the file is kept, so it can still be seen what it is.
        return ImportPlan(
            [
                RowResult(
                    row.line, REJECTED, cell_text(row.cells.get("code")), [Problem("no_budget")]
                )
                for row in rows
            ],
            write=lambda writer: None,
            notes=[_label("notes.no_budget")],
        )
    return _Execution(ctx, budget, options, today).plan(rows)


class _Execution:
    """Checks a file of monthly movements against a budget."""

    def __init__(self, ctx: RequestContext, budget: Budget, options: Options, today: date) -> None:
        self.budget, self.options, self.today = budget, options, today
        self.to_date = options["amounts"] == "to_date"
        self.lines = _stored_lines(ctx, budget)
        self.stored: dict[tuple[uuid.UUID, str], dict[int, Amount]] = defaultdict(dict)
        for amount in ctx.db.scalars(
            select(Amount).join(Line, Amount.line_id == Line.id).where(Line.budget_id == budget.id)
        ):
            self.stored[amount.line_id, amount.phase][amount.month] = amount
        # What each month has, with the file's rows as they are read.
        self.known = {
            key: {month: row.amount for month, row in months.items()}
            for key, months in self.stored.items()
        }
        # The months the file brings.
        self.in_file: dict[tuple[uuid.UUID, str], set[int]] = defaultdict(set)
        self.new: list[Amount] = []
        self.updates: list[tuple[Any, dict[str, Any]]] = []
        # Rows whose amount to date stays whole in their month: nothing before it is loaded.
        self.undivided = 0
        # Codes of the file that are no line of the budget, in the order they appear.
        self.unknown: dict[tuple[str, str], None] = {}

    def plan(self, rows: list[SourceRow]) -> ImportPlan:
        results: dict[int, RowResult] = {}
        movements: list[_Movement] = []
        seen: dict[tuple[uuid.UUID, int], int] = {}
        for row in rows:
            problems: list[Problem] = []
            movement = self._movement(row, seen, problems)
            label = self._label(row, movement)
            if movement is None:
                results[row.line] = RowResult(row.line, REJECTED, label, problems)
            else:
                movements.append(movement)
                for phase in movement.amounts:
                    self.in_file[movement.line.id, phase].add(movement.month)
                results[row.line] = RowResult(row.line, SKIPPED, label)
        totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
        # Amounts to date become the month's by subtracting the months before, so those go first.
        for movement in sorted(movements, key=lambda each: (each.month, each.row.line)):
            result = results[movement.row.line]
            result.problems = self._later_months(movement)
            if result.problems:
                result.action = REJECTED
                continue
            if self.to_date and movement.month > 1 and not self._has_earlier_months(movement):
                self.undivided += 1
            result.action, moved = self._write(movement)
            for phase, amount in moved.items():
                totals[phase] += amount

        def write(writer: Writer) -> None:
            writer.create(self.new)
            writer.update(self.updates)

        return ImportPlan(
            list(results.values()),
            write,
            [
                ControlTotal(
                    _label("totals.phase", phase=_label(f"phases.{phase}").lower()),
                    totals[phase],
                    self.budget.currency,
                )
                for phase in ALL_PHASES
                if phase in totals
            ],
            self._notes(sum(result.action == UPDATED for result in results.values())),
        )

    def _notes(self, replaced: int) -> list[str]:
        """What is easy to miss in a long file: lines it should have found, and loaded amounts
        it is about to replace."""
        notes = []
        if self.unknown:
            codes = [code for _, code in self.unknown]
            notes.append(
                _label(
                    "notes.unknown_lines",
                    count=len(codes),
                    codes=_some(codes),
                    year=self.budget.year,
                )
            )
        if replaced:
            notes.append(_label("notes.replaced", count=replaced))
        if self.undivided:
            notes.append(_label("notes.undivided", count=self.undivided))
        return notes

    def _has_earlier_months(self, movement: _Movement) -> bool:
        return any(
            month < movement.month
            for phase in movement.amounts
            for month in self.known.get((movement.line.id, phase), {})
        )

    def _label(self, row: SourceRow, movement: _Movement | None) -> str:
        if movement is None:
            return cell_text(row.cells.get("code"))
        name = _line_label(movement.line.code, movement.line.name)
        return f"{name}, {month_name(movement.month)}"

    def _month(self, row: SourceRow, problems: list[Problem]) -> int | None:
        if self.options["month"]:
            month = int(self.options["month"])
            # A column with the month must not say another one.
            said = _read(row, "month", read_month, problems, self.budget.year)
            if said is not None and said != month:
                problems.append(
                    Problem(
                        "other_month",
                        "month",
                        value=month_name(said),
                        month=month_name(month),
                    )
                )
            return month
        month = _read(row, "month", read_month, problems, self.budget.year)
        if month is None and not problems:
            problems.append(Problem("required", "month"))
        return month

    def _movement(
        self, row: SourceRow, seen: dict[tuple[uuid.UUID, int], int], problems: list[Problem]
    ) -> _Movement | None:
        code = cell_text(row.cells.get("code"))
        kind = _read(row, "kind", _read_kind, problems, self.options["line_kind"])
        month = self._month(row, problems)
        line = None
        if not code:
            problems.append(Problem("required", "code"))
        elif kind is not None:
            line = self.lines.get((kind, code))
            if line is None:
                self.unknown[kind, code] = None
                problems.append(
                    Problem(
                        "unknown_line",
                        "code",
                        value=code,
                        kind=_label(f"kinds.{kind}").lower(),
                        year=self.budget.year,
                    )
                )
        amounts = self._amounts(row, kind, month, problems)
        if line is not None and month is not None and (line.id, month) in seen:
            problems.append(Problem("repeated_line", "code", line=seen[line.id, month]))
        if problems:
            return None
        seen[line.id, month] = row.line
        return _Movement(row, line, month, amounts)

    def _amounts(
        self, row: SourceRow, kind: str | None, month: int | None, problems: list[Problem]
    ) -> dict[str, Decimal]:
        amounts = {}
        for phase in ALL_PHASES:
            amount = _read(row, phase, read_amount, problems)
            if amount is None:
                continue
            if kind is not None and phase not in PHASES[kind]:
                # Files with a column for every phase fill the others' with zeros.
                if amount != 0:
                    problems.append(
                        Problem("phase_of_other_kind", phase, kind=_label(f"kinds.{kind}").lower())
                    )
                continue
            if month is not None and is_future(self.budget.year, month, phase, self.today):
                problems.append(Problem("future_month", phase, month=month_name(month)))
                continue
            checked, more = validate(_MovementFields, {"amount": amount}, {"amount": phase})
            problems += more
            if checked is not None:
                amounts[phase] = checked.amount
        return amounts

    def _month_amount(self, movement: _Movement, phase: str) -> Decimal:
        """What the line moved in the month itself."""
        amount = movement.amounts[phase]
        if not self.to_date:
            return amount
        months = self.known.get((movement.line.id, phase), {})
        before = (value for month, value in months.items() if month < movement.month)
        return amount - sum(before, ZERO)

    def _later_months(self, movement: _Movement) -> list[Problem]:
        """With amounts to date, correcting a month would silently change what the year adds up
        to in the months after it that the file does not bring."""
        if not self.to_date:
            return []
        problems = []
        for phase in movement.amounts:
            key = (movement.line.id, phase)
            months = self.known.get(key, {})
            later = {month for month in months if month > movement.month} - self.in_file[key]
            if later and months.get(movement.month) != self._month_amount(movement, phase):
                problems.append(Problem("later_months_loaded", phase, month=month_name(max(later))))
        return problems

    def _write(self, movement: _Movement) -> tuple[str, dict[str, Decimal]]:
        """Add to what has to be written; say what becomes of the row and what it moved."""
        actions: set[str] = set()
        moved: dict[str, Decimal] = {}
        for phase in movement.amounts:
            key = (movement.line.id, phase)
            amount = moved[phase] = self._month_amount(movement, phase)
            self.known.setdefault(key, {})[movement.month] = amount
            stored = self.stored.get(key, {}).get(movement.month)
            if stored is None:
                self.new.append(
                    Amount(
                        id=new_id(),
                        line_id=movement.line.id,
                        month=movement.month,
                        phase=phase,
                        amount=amount,
                    )
                )
                actions.add(CREATED)
            elif stored.amount != amount:
                self.updates.append((stored, {"amount": amount}))
                actions.add(UPDATED)
        action = next((each for each in (UPDATED, CREATED) if each in actions), SKIPPED)
        return action, moved


def _execution_examples(ctx: RequestContext) -> list[dict[str, Any]]:
    """A month of one line of each kind: the budget's own first ones, when there are any."""
    rows = []
    for kind in LINE_KINDS:
        code = ctx.db.scalar(
            select(Line.code)
            .join(Budget, Line.budget_id == Budget.id)
            .where(Line.kind == kind)
            .order_by(Budget.year.desc(), Line.code)
            .limit(1)
        )
        first, second = PHASES[kind]
        rows.append(
            {
                "code": code or "1.01",
                "month": month_name(1).capitalize(),
                first: 125000,
                second: 98500.75,
                "kind": _label(f"example.{kind}_kind"),
            }
        )
    return rows


def _changed(ctx: RequestContext, loaded: Loaded) -> None:
    history.record_import(ctx, loaded)
    publication.refresh_content(ctx, KEY)


IMPORTABLE = (
    ImportableEntity(
        kind="lines",
        name=_label("lines.name"),
        description=_label("lines.description"),
        options=_line_options,
        fields=_line_fields,
        check=_check_lines,
        examples=_line_examples,
        changed=_changed,
    ),
    ImportableEntity(
        kind="execution",
        name=_label("execution.name"),
        description=_label("execution.description"),
        options=_execution_options,
        fields=_execution_fields,
        check=_check_execution,
        examples=_execution_examples,
        changed=_changed,
    ),
)
