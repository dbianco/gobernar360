"""Files of people, for the dashboards that keep their own data about the registry's.

A row is a person of the registry, found by document or by CUIL: whoever is there already, in
whatever dashboard, is used and never loaded twice. What the file says and the registry does not
have is added; what each says otherwise is a conflict, which somebody decides.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import select

from gobernar360.platform.access import RequestContext
from gobernar360.platform.imports.contract import (
    ASK,
    CREATED,
    KEEP,
    REJECTED,
    REPLACE,
    SKIPPED,
    UPDATED,
    Conflict,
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
from gobernar360.platform.imports.reader import cell_text, normalized
from gobernar360.platform.imports.validation import validate
from gobernar360.platform.imports.values import read_cell, read_date
from gobernar360.platform.imports.writer import Writer
from gobernar360.platform.models import Person
from gobernar360.platform.people import CUIL_DNI, PersonIn
from gobernar360.platform.texts import text

FIELDS = (
    "last_name",
    "first_name",
    "dni",
    "cuil",
    "birth_date",
    "phone",
    "email",
    "address",
    "neighborhood",
)
REQUIRED = ("last_name", "first_name")
ALIASES = {
    "last_name": ("apellidos",),
    "first_name": ("nombres",),
    "dni": ("documento", "nro documento", "numero de documento", "nro de documento", "n documento"),
    "cuil": ("cuit", "cuit cuil", "cuil cuit"),
    "birth_date": ("nacimiento", "fecha nacimiento", "fecha nac", "f nac"),
    "phone": ("celular", "tel", "telefono celular", "contacto"),
    "email": ("correo", "mail", "e mail", "correo electronico"),
    "address": ("direccion", "calle y numero"),
    "neighborhood": ("zona", "sector"),
}


def _label(key: str, **params: object) -> str:
    return text(f"imports.people.{key}", **params)


@dataclass(frozen=True)
class OwnField:
    """Something a dashboard keeps about a person and the registry does not."""

    key: str
    label: str
    reader: Callable[[Any], Any]
    # How a value reads, for whoever decides between two.
    show: Callable[[Any], str] = str
    aliases: tuple[str, ...] = ()
    # Its value while nobody gave one.
    empty: Any = ""
    example: str = ""


@dataclass
class _Row:
    """A row that can be loaded: the person it is about and what it changes."""

    person: Person
    is_new: bool
    link: Any | None
    changes: dict[str, Any] = field(default_factory=dict)
    own: dict[str, Any] = field(default_factory=dict)
    conflicts: list[Conflict] = field(default_factory=list)


def _shown(value: Any) -> str:
    return value.strftime("%d/%m/%Y") if isinstance(value, date) else str(value)


def _same(one: Any, other: Any) -> bool:
    if isinstance(one, str) and isinstance(other, str):
        return normalized(one) == normalized(other)
    return one == other


class _Registry:
    """The registry as it will be with the rows read so far."""

    def __init__(self, ctx: RequestContext, link_model: type) -> None:
        self.links = {link.person_id: link for link in ctx.db.scalars(select(link_model))}
        self.by_dni: dict[str, Person] = {}
        self.by_cuil: dict[str, Person] = {}
        # Of this dashboard and without a document: known only by their name and birth.
        self.by_name: dict[tuple[str, str], list[Person]] = {}
        for person in ctx.db.scalars(select(Person)):
            self.add(person, known_here=person.id in self.links)
        # Where the file already said who somebody is.
        self.lines: dict[Any, int] = {}

    def add(self, person: Person, known_here: bool) -> None:
        if person.dni:
            self.by_dni[person.dni] = person
        if person.cuil:
            self.by_cuil[person.cuil] = person
        if known_here and not (person.dni or person.cuil):
            self.by_name.setdefault(_name_key(person), []).append(person)

    def find(self, data: PersonIn) -> Person | None:
        if data.dni and data.dni in self.by_dni:
            return self.by_dni[data.dni]
        if data.cuil and data.cuil in self.by_cuil:
            return self.by_cuil[data.cuil]
        if not (data.dni or data.cuil):
            for person in self.by_name.get(_name_key(data), []):
                if person.birth_date == data.birth_date:
                    return person
        return None


def _name_key(person: Person | PersonIn) -> tuple[str, str]:
    return normalized(person.last_name), normalized(person.first_name)


def _check_documents(data: PersonIn, person: Person | None, registry: _Registry) -> list[Problem]:
    """The rules `people.create_person` and `update_person` apply, for the row's person."""
    dni = data.dni or (person.dni if person else None)
    if data.cuil is None:
        return []
    if dni is not None and data.cuil[CUIL_DNI] != dni.zfill(8):
        return [Problem("cuil_of_other_document", "cuil", value=data.cuil)]
    holder = registry.by_cuil.get(data.cuil)
    if holder is not None and holder is not person:
        return [Problem("cuil_taken", "cuil", value=data.cuil)]
    return []


def _compare(
    row: _Row,
    values: dict[str, Any],
    target: Any,
    changes: dict[str, Any],
    replace: bool,
    empties: dict[str, Any],
    show: dict[str, Callable[[Any], str]],
) -> None:
    """What the file adds to a record, and what it says otherwise."""
    for key, given in values.items():
        current = getattr(target, key)
        if _same(current, given):
            continue
        if current in (None, empties.get(key, "")):
            changes[key] = given
            continue
        row.conflicts.append(
            Conflict(key, show.get(key, _shown)(current), show.get(key, _shown)(given))
        )
        if replace:
            changes[key] = given


def _read(
    source: SourceRow, own: tuple[OwnField, ...]
) -> tuple[PersonIn | None, dict[str, Any], list[Problem]]:
    problems: list[Problem] = []
    values: dict[str, Any] = {
        key: cell_text(source.cells[key]).strip()
        for key in FIELDS
        if source.cells.get(key) is not None and key != "birth_date"
    }
    birth_date = read_cell(source, "birth_date", read_date, problems)
    if birth_date is not None:
        values["birth_date"] = birth_date
    given = {
        item.key: value
        for item in own
        if (value := read_cell(source, item.key, item.reader, problems)) is not None
    }
    data, invalid = validate(PersonIn, values)
    return data, given, [*problems, *invalid]


def _check(
    ctx: RequestContext,
    rows: list[SourceRow],
    options: Options,
    link_model: type,
    own: tuple[OwnField, ...],
) -> ImportPlan:
    registry = _Registry(ctx, link_model)
    own_empties = {item.key: item.empty for item in own}
    shows = {item.key: item.show for item in own}
    results: list[RowResult] = []
    new_people: list[Person] = []
    new_links: list[Any] = []
    updates: list[tuple[Any, dict[str, Any]]] = []
    reused = without_document = 0

    for source in rows:
        label = ", ".join(
            filter(None, (cell_text(source.cells.get(key)) for key in ("last_name", "first_name")))
        )
        data, given, problems = _read(source, own)
        person = registry.find(data) if data and not problems else None
        if data and not problems:
            problems = _check_documents(data, person, registry)
            keys = [key for key in (data.dni, data.cuil) if key]
            if person is not None:
                keys.append(person.id)
            earlier = next((registry.lines[key] for key in keys if key in registry.lines), None)
            if earlier is not None:
                problems = [Problem("repeated_in_file", line=earlier)]
        if problems or data is None:
            results.append(RowResult(source.line, REJECTED, label, problems))
            continue

        values = {key: getattr(data, key) for key in FIELDS if getattr(data, key) not in (None, "")}
        if person is None:
            person = Person(id=new_id(), **data.model_dump())
            row = _Row(person, True, None, own=given)
            registry.add(person, known_here=True)
            without_document += not (data.dni or data.cuil)
        else:
            row = _Row(person, False, registry.links.get(person.id))
            decision = source.decision or options["conflicts"]
            _compare(row, values, person, row.changes, decision == REPLACE, {}, shows)
            if row.link is not None:
                _compare(row, given, row.link, row.own, decision == REPLACE, own_empties, shows)
            else:
                row.own = given
            if row.conflicts and decision == ASK:
                results.append(
                    RowResult(source.line, REJECTED, label, [Problem("conflict")], row.conflicts)
                )
                continue
        for key in (person.dni, person.cuil, data.dni, data.cuil, person.id):
            if key:
                registry.lines[key] = source.line

        if row.is_new:
            new_people.append(person)
        elif row.changes:
            updates.append((person, row.changes))
        if row.link is None:
            new_links.append(
                link_model(id=new_id(), person_id=person.id, **(own_empties | row.own))
            )
            reused += not row.is_new
            action = CREATED
        else:
            if row.own:
                updates.append((row.link, row.own))
            action = UPDATED if row.changes or row.own else SKIPPED
        results.append(RowResult(source.line, action, label, conflicts=row.conflicts))

    def write(writer: Writer) -> None:
        writer.create(new_people)
        writer.update(updates)
        writer.create(new_links)

    notes = []
    if reused:
        notes.append(_label("notes.reused", count=reused))
    if without_document:
        notes.append(_label("notes.without_document", count=without_document))
    return ImportPlan(
        results,
        write,
        notes=notes,
        records=len(new_people) + len(updates) + len(new_links),
    )


def people_entity(
    link_model: type, description: str, own: tuple[OwnField, ...] = ()
) -> ImportableEntity:
    """The file of people of a dashboard, whose `link_model` says who it incorporated."""
    fields = [
        *(
            ImportField(key, _label(f"fields.{key}"), key in REQUIRED, ALIASES[key])
            for key in FIELDS
        ),
        *(ImportField(item.key, item.label, aliases=item.aliases) for item in own),
    ]

    def options(ctx: RequestContext, today: date) -> list[ImportOption]:
        return [
            ImportOption(
                "conflicts",
                _label("options.conflicts"),
                "choice",
                ASK,
                tuple((value, _label(f"options.{value}")) for value in (ASK, KEEP, REPLACE)),
                hint=_label("options.conflicts_hint"),
            )
        ]

    def examples(ctx: RequestContext) -> list[dict[str, Any]]:
        return [
            {
                "last_name": "Gómez",
                "first_name": "María",
                "dni": "30123456",
                "birth_date": "15/03/1983",
                "phone": "3472 555555",
                "address": "San Martín 120",
                "neighborhood": "Centro",
                **{item.key: item.example for item in own},
            },
            {"last_name": "Pérez", "first_name": "Juan", "cuil": "20-28765432-7"},
        ]

    return ImportableEntity(
        kind="people",
        name=_label("name"),
        description=description,
        options=options,
        fields=lambda ctx: fields,
        check=lambda ctx, rows, options, today: _check(ctx, rows, options, link_model, own),
        examples=examples,
        personal=True,
    )
