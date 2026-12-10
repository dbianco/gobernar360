"""What field work needs to know of the records it points at: who may know them, who may
edit them and where they are."""

import uuid
from contextlib import contextmanager

from sqlalchemy import select

from gobernar360.core.db import tenant_session
from gobernar360.dashboards.complaints.models import Complaint
from gobernar360.dashboards.projects.models import Project
from gobernar360.platform import subjects
from gobernar360.platform.access import RequestContext
from gobernar360.platform.models import Membership
from gobernar360.platform.subjects import Subject
from tests.complaints.factories import (
    at,
    make_area,
    make_complaint,
    make_person,
    make_type,
    make_zone,
)
from tests.factories import admin_session, login, make_membership, make_municipality, make_user
from tests.projects.factories import (
    make_axis,
    make_department,
    make_project,
    make_term,
)

POINT = {"type": "Point", "coordinates": [-62.3, -31.5]}


@contextmanager
def context(user, municipality):
    with tenant_session(municipality.id) as db:
        membership = db.scalar(select(Membership).where(Membership.user_id == user.id))
        yield RequestContext(user, municipality.id, membership, db)


def locate(model, record_id, geometry):
    with admin_session() as session, session.begin():
        session.get(model, record_id).location = geometry


def a_municipality():
    municipality = make_municipality()
    user = make_user("ana@noetinger.test")
    make_membership(
        user,
        municipality,
        grants={"complaints": "editor", "projects": "viewer"},
        enable=["complaints", "projects"],
    )
    return municipality, user


def a_complaint(municipality, number=7):
    area = make_area(municipality)
    kind = make_type(municipality, area, name="Luminaria apagada")
    person = make_person(municipality, "Zulema", "Quiroga")
    return make_complaint(
        municipality,
        kind,
        make_zone(municipality),
        at(2),
        address="Calle Falsa 123",
        person=person,
        number=number,
    )


def a_project(municipality):
    term = make_term(municipality)
    return make_project(
        municipality, term, make_axis(municipality, term), make_department(municipality)
    )


def test_a_complaint_is_known_by_its_number_and_type_and_nothing_of_its_resident(client):
    municipality, _ = a_municipality()
    a_complaint(municipality)
    login(client, "ana@noetinger.test")

    found = client.get(
        "/api/subjects/search", params={"dashboard_key": "complaints", "kind": "complaint"}
    ).json()

    assert [item["label"] for item in found] == ["Reclamo N.º 7 · Luminaria apagada"]
    assert "Zulema" not in str(found) and "Calle Falsa" not in str(found)


def test_a_viewer_of_complaints_cannot_point_at_them(client):
    municipality = make_municipality()
    make_membership(
        make_user("leo@noetinger.test"),
        municipality,
        grants={"complaints": "viewer"},
        enable=["complaints"],
    )
    login(client, "leo@noetinger.test")

    kinds = client.get("/api/subjects/kinds").json()

    assert all(item["kind"] != "complaint" for item in kinds)


def test_who_may_know_and_who_may_edit(client):
    municipality, user = a_municipality()
    complaint, project = a_complaint(municipality), a_project(municipality)
    with context(user, municipality) as ctx:
        assert subjects.knows(ctx, Subject("complaints", "complaint", str(complaint.id)))
        assert subjects.can_edit(ctx, Subject("complaints", "complaint", str(complaint.id)))
        assert subjects.knows(ctx, Subject("projects", "project", str(project.id)))
        assert not subjects.can_edit(ctx, Subject("projects", "project", str(project.id)))
        assert subjects.knows(ctx, Subject("projects", "month", "2026-03"))
        assert not subjects.knows(ctx, Subject("budget", "month", "2026-03"))
        assert not subjects.knows(ctx, Subject("projects", "nothing", "x"))
        assert not subjects.can_edit(ctx, Subject("budget", "month", "2026-03"))


def test_records_say_where_they_are_when_they_have_a_point(client):
    municipality, user = a_municipality()
    complaint, project = a_complaint(municipality), a_project(municipality)
    a_subject = Subject("complaints", "complaint", str(complaint.id))
    another = Subject("projects", "project", str(project.id))
    locate(Complaint, complaint.id, POINT)
    with context(user, municipality) as ctx:
        # Latitude first, as the phone's maps want it; the project has no place.
        assert subjects.place_of(ctx, [a_subject, another]) == {a_subject: (-31.5, -62.3)}
        locate(
            Project,
            project.id,
            {"type": "LineString", "coordinates": [[-62.0, -31.0], [-62.1, -31.1]]},
        )
    with context(user, municipality) as ctx:
        assert subjects.place_of(ctx, [another]) == {another: (-31.0, -62.0)}


def test_a_place_is_not_given_for_what_the_member_may_not_know(client):
    municipality = make_municipality()
    user = make_user("leo@noetinger.test")
    make_membership(user, municipality, grants={"complaints": "viewer"}, enable=["complaints"])
    complaint = a_complaint(municipality)
    locate(Complaint, complaint.id, POINT)
    with context(user, municipality) as ctx:
        assert subjects.place_of(ctx, [Subject("complaints", "complaint", str(complaint.id))]) == {}


def test_a_complaint_is_found_by_its_number_or_by_its_type(client):
    municipality, _ = a_municipality()
    a_complaint(municipality, number=7)
    login(client, "ana@noetinger.test")
    search = {"dashboard_key": "complaints", "kind": "complaint"}

    by_number = client.get("/api/subjects/search", params=search | {"q": "#7"}).json()
    by_type = client.get("/api/subjects/search", params=search | {"q": "luminaria"}).json()
    other = client.get("/api/subjects/search", params=search | {"q": "8"}).json()

    assert [item["label"] for item in by_number] == [item["label"] for item in by_type]
    assert len(by_number) == 1 and other == []


def test_a_kind_that_cannot_say_where_it_is_has_no_place(client):
    municipality, user = a_municipality()
    budget_like = Subject("projects", "objective", str(uuid.uuid4()))
    with context(user, municipality) as ctx:
        assert subjects.place_of(ctx, [budget_like]) == {}
