"""People and records that field work is about."""

from tests.complaints.factories import (
    at,
    make_area,
    make_complaint,
    make_person,
    make_type,
    make_zone,
)
from tests.factories import make_membership, make_municipality, make_user
from tests.projects.factories import make_axis, make_department, make_project, make_term


def field_team():
    """Noetinger with Ana (edits projects and complaints), Leo (views projects), Zoe (a member
    without dashboards) and Max (edits complaints only)."""
    municipality = make_municipality()
    found = {"municipality": municipality}
    for name, grants in (
        ("ana", {"projects": "editor", "complaints": "editor"}),
        ("leo", {"projects": "viewer"}),
        ("zoe", {}),
        ("max", {"complaints": "editor"}),
    ):
        found[name] = make_user(f"{name}@noetinger.test")
        make_membership(found[name], municipality, grants=grants, enable=["projects", "complaints"])
    return found


def a_project(municipality, name="Pavimentación"):
    term = make_term(municipality)
    return make_project(
        municipality, term, make_axis(municipality, term), make_department(municipality), name=name
    )


def a_complaint(municipality, number=7):
    kind = make_type(municipality, make_area(municipality), name="Luminaria apagada")
    return make_complaint(
        municipality,
        kind,
        make_zone(municipality),
        at(2),
        address="Calle Falsa 123",
        person=make_person(municipality, "Zulema", "Quiroga"),
        number=number,
    )


def project_subject(project) -> dict:
    return {"dashboard_key": "projects", "kind": "project", "ref": str(project.id)}


def complaint_subject(complaint) -> dict:
    return {"dashboard_key": "complaints", "kind": "complaint", "ref": str(complaint.id)}
