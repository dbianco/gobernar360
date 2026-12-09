"""The file of projects and milestones."""

import json
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from gobernar360.dashboards.projects.models import Axis, Department, Milestone, Owner, Project
from tests.factories import admin_session, login
from tests.imports.helpers import API, apply, choose, problems, rows, sample, upload
from tests.projects.factories import (
    make_axis,
    make_department,
    make_objective,
    make_owner,
    make_project,
    make_term,
    projects_member,
)

EMAIL = "ana@noetinger.test"


def _enter(client, level="editor"):
    municipality = projects_member(level)
    login(client, EMAIL)
    return municipality


def _plan(municipality):
    term = make_term(municipality)
    return (
        term,
        make_axis(municipality, term, "Ciudad con calidad de vida"),
        make_department(municipality),
    )


def _upload(client, content, **options):
    draft = upload(client, "projects", content, dashboard="projects")
    return choose(client, draft, options=options) if options else draft


def _projects() -> dict[str, Project]:
    with admin_session() as session:
        return {project.name: project for project in session.scalars(select(Project))}


def test_the_sample_file_gives_what_it_says(client):
    municipality = _enter(client)
    _, axis, department = _plan(municipality)
    owner = make_owner(municipality, "Juan Sosa")
    expected = json.loads(sample("projects.expected.json"))

    draft = _upload(client, sample("projects.csv"))

    assert draft["preview"]["counts"] == expected["counts"]
    found = problems(client, draft)
    assert sorted(found) == expected["rejected_lines"]
    assert found[5] == [
        (
            "Eje",
            "«Eje que no existe» no está en Ejes. "
            "Solo quien administra el tablero puede agregarlo.",
        )
    ]
    assert found[6] == [("Proyecto", "El proyecto no se puede cargar: mirá la fila 5.")]
    assert found[7] == [("Año", "1999 no está dentro de Gestión 2023-2027.")]
    assert {field for field, _ in found[8]} == {"Estado", "Latitud"}
    assert draft["preview"]["totals"] == [
        {
            "label": "Presupuesto planificado de los proyectos nuevos",
            "amount": "33000000.50",
            "currency": "ARS",
        }
    ]

    apply(client, draft)

    projects = _projects()
    assert projects.keys() == {"Plaza del barrio Norte", "Ciclovía de la costanera"}
    plaza = projects["Plaza del barrio Norte"]
    assert (plaza.axis_id, plaza.department_id, plaza.owner_id) == (
        axis.id,
        department.id,
        owner.id,
    )
    assert (plaza.priority, plaza.year, plaza.status) == ("A", 2026, "in_progress")
    assert (plaza.start_date, plaza.end_date) == (date(2026, 3, 1), date(2026, 11, 30))
    assert (plaza.planned_budget, plaza.executed_budget) == (
        Decimal("25000000.50"),
        Decimal("1200000.00"),
    )
    assert [
        (milestone.name, milestone.due_date, milestone.completed_on)
        for milestone in plaza.milestones
    ] == [
        ("Proyecto ejecutivo", date(2026, 4, 15), date(2026, 4, 10)),
        ("Juegos colocados", date(2026, 9, 30), None),
    ]
    # What the file did not say: the priority chosen for it, and the rest as when typed.
    cycleway = projects["Ciclovía de la costanera"]
    assert (cycleway.priority, cycleway.manual_progress, cycleway.status) == (
        "B",
        15,
        "not_started",
    )
    response = client.get(f"/api/dashboards/projects/geo/projects/{plaza.id}/location")
    assert response.json()["location"] == {
        "type": "Point",
        "coordinates": [-62.3108, -32.8065],
    }


def test_loading_it_again_corrects_what_changed_and_can_be_undone(client):
    municipality = _enter(client)
    term, axis, department = _plan(municipality)
    other = make_axis(municipality, term, "Ciudad segura")
    make_project(
        municipality,
        term,
        axis,
        department,
        name="Pavimentación",
        objective_id=make_objective(municipality, axis).id,
        milestones=[(date(2026, 5, 1), None)],
        planned_budget=Decimal("100.00"),
        description="Como estaba",
    )
    header = (
        "Proyecto;Eje;Dependencia;Presupuesto;Latitud;Longitud;Hito;Fecha del hito;"
        "Hito cumplido el\n"
    )
    same = header + "PAVIMENTACION;;;100;;;hito 1;01/05/2026;\n"
    assert _upload(client, same)["preview"]["counts"]["skipped"] == 1
    changed = (
        header + "Pavimentación;ciudad segura;;250,75;-32.8;-62.3;Hito 1;;20/05/2026\n"
        "Pavimentación;;;;;;Hito 2;01/08/2026;\n"
    )

    draft = _upload(client, changed)
    assert [row["action"] for row in rows(client, draft)] == ["updated", "created"]
    apply(client, draft)

    project = _projects()["Pavimentación"]
    # Its objective was of the other axis.
    assert (project.axis_id, project.objective_id) == (other.id, None)
    assert (project.planned_budget, project.description) == (Decimal("250.75"), "Como estaba")
    assert [milestone.completed_on for milestone in project.milestones] == [
        date(2026, 5, 20),
        None,
    ]

    assert client.post(f"{API}/{draft['id']}/undo").status_code == 200
    project = _projects()["Pavimentación"]
    assert (project.axis_id, project.planned_budget) == (axis.id, Decimal("100.00"))
    assert [milestone.completed_on for milestone in project.milestones] == [None]
    with admin_session() as session:
        assert session.scalar(select(Project)).location is None


def test_an_administrator_adds_what_the_file_names(client):
    municipality = _enter(client, "admin")
    make_term(municipality)
    file = (
        "Proyecto;Eje;Objetivo;Dependencia;Responsable;Prioridad\n"
        "Uno;Salud;Más atención;Salud;Eva Luna;A\n"
        "Dos;salud;mas atencion;SALUD;eva luna;B\n"
        "Tres;Deporte;;Deportes;;Z\n"
    )

    draft = _upload(client, file)

    assert draft["preview"]["notes"] == [
        "Ejes: se agregan 1 (Salud).",
        "Objetivos: se agregan 1 (Más atención).",
        "Dependencias: se agregan 1 (Salud).",
        "Responsables: se agregan 1 (Eva Luna).",
    ]
    apply(client, draft)
    with admin_session() as session:
        # Nothing of the row that was rejected.
        assert session.scalars(select(Axis.name)).all() == ["Salud"]
        assert session.scalars(select(Department.name)).all() == ["Salud"]
        assert session.scalars(select(Owner.full_name)).all() == ["Eva Luna"]
    assert {project.priority for project in _projects().values()} == {"A", "B"}


def test_what_cannot_be_told_apart_is_rejected(client):
    municipality = _enter(client)
    term, axis, department = _plan(municipality)
    for _ in range(2):
        make_project(municipality, term, axis, department, name="Repetido")
    make_department(municipality, "obras publicas")
    file = (
        "Proyecto;Eje;Dependencia;Hito;Fecha del hito;Inicio;Fin\n"
        "Repetido;Ciudad con calidad de vida;Obras Públicas;;;;\n"
        "Nuevo;Ciudad con calidad de vida;Obras Públicas;;;;\n"
        ";Ciudad con calidad de vida;;;;;\n"
    )

    found = problems(client, _upload(client, file))

    assert found == {
        2: [("Proyecto", "Hay más de una entrada llamada «Repetido» en los proyectos.")],
        3: [("Dependencia", "Hay más de una entrada llamada «Obras Públicas» en Dependencias.")],
        4: [("Proyecto", "Falta el dato.")],
    }


def test_the_rules_of_a_project_and_of_a_milestone(client):
    municipality = _enter(client)
    _plan(municipality)
    make_department(municipality, "Salud")
    base = "Ciudad con calidad de vida;Salud"
    file = (
        "Proyecto;Eje;Dependencia;Inicio;Fin;Avance;Latitud;Longitud;Hito;Fecha del hito;"
        "Hito cumplido el\n"
        f"A;{base};10/05/2026;01/02/2026;;;;;;\n"
        f"B;{base};;;140;;;;;\n"
        f"C;{base};;;;-32,8;;;;\n"
        f"D;{base};;;;norte;;;;\n"
        f"E;{base};;;;;;Sin fecha;;\n"
        f"F;{base};;;;;;;01/05/2026;\n"
        f"G;{base};;;;;;Uno;01/05/2026;\n"
        "G;;;;;;;;uno;02/05/2026;\n"
        "G;;;;;;;;;;\n"
        "H;;;;;;;;;;\n"
    )

    found = problems(client, _upload(client, file))

    assert found == {
        2: [("Fin", "Termina antes de empezar.")],
        3: [("Avance", "«140» no es válido.")],
        4: [("Latitud", "La latitud y la longitud tienen que ir las dos y ser de un lugar.")],
        5: [("Latitud", "«norte» no es un número.")],
        6: [("Fecha del hito", "Falta el dato.")],
        7: [("Hito", "Falta el dato.")],
        9: [("Hito", "Ya está en la fila 8 del archivo.")],
        10: [("Proyecto", "Ya está en la fila 8 del archivo.")],
        11: [("Eje", "Falta el dato."), ("Dependencia", "Falta el dato.")],
    }


def test_it_needs_a_term_and_goes_to_the_one_chosen(client):
    municipality = _enter(client, "admin")
    file = "Proyecto;Eje;Dependencia\nUno;Salud;Salud\n"
    draft = _upload(client, file)
    assert problems(client, draft) == {
        2: [(None, "Todavía no hay una gestión: creala en los parámetros del tablero.")]
    }
    old = make_term(municipality, "Vieja", 2019, 2023)
    make_term(municipality, "Nueva", 2023, 2027)

    draft = _upload(client, file, term=str(old.id))
    apply(client, draft)

    project = _projects()["Uno"]
    assert (project.term_id, project.year) == (old.id, 2019)


def test_the_template_can_be_loaded_as_it_is(client):
    municipality = _enter(client, "admin")
    make_term(municipality, "Nueva", 2027, 2031)
    template = client.get(f"{API}/dashboards/projects/kinds/projects/template.xlsx").content

    draft = upload(client, "projects", template, name="ejemplo.xlsx", dashboard="projects")

    assert draft["missing"] == []
    assert draft["preview"]["counts"]["created"] == 2
    apply(client, draft)
    with admin_session() as session:
        assert len(session.scalars(select(Milestone)).all()) == 2
