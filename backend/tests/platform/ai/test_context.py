"""What the model is given: the aggregates of the dashboards a member sees, and nothing else."""

import re
from contextlib import contextmanager
from datetime import date, datetime

from sqlalchemy import select

from gobernar360.core.db import tenant_session
from gobernar360.core.security import normalize_email
from gobernar360.platform.access import RequestContext
from gobernar360.platform.ai import context
from gobernar360.platform.models import DashboardStatus, IndicatorTarget, Membership, User
from tests.communication.factories import make_account, make_post
from tests.complaints import factories as complaints
from tests.economic.factories import make_actor
from tests.factories import admin_session, make_membership, make_municipality, make_user
from tests.jobs.factories import make_applicant
from tests.social.factories import make_household

TODAY = date(2026, 12, 15)


@contextmanager
def _ctx(municipality, email):
    with tenant_session(municipality.id) as db:
        user_id = db.scalar(select(User.id).where(User.email == normalize_email(email)))
        membership = db.scalar(select(Membership).where(Membership.user_id == user_id))
        yield RequestContext(
            user=membership.user,
            municipality_id=municipality.id,
            membership=membership,
            db=db,
        )


def _member(municipality, email, **grants):
    make_membership(make_user(email), municipality, grants=grants)


def test_the_context_has_only_the_dashboards_the_member_can_see():
    municipality = make_municipality()
    _member(municipality, "wide@noetinger.test", economic="viewer", projects="viewer")
    _member(municipality, "narrow@noetinger.test", economic="viewer")
    make_actor(municipality, "Panadería La Espiga")

    with _ctx(municipality, "wide@noetinger.test") as ctx:
        wide = context.build(ctx, TODAY)
    with _ctx(municipality, "narrow@noetinger.test") as ctx:
        narrow = context.build(ctx, TODAY)

    assert wide.dashboards == ["economic", "projects"]
    assert narrow.dashboards == ["economic"]
    assert wide.scope == "economic,projects" and narrow.scope == "economic"
    assert "Proyectos" in wide.text
    assert "Proyectos" not in narrow.text
    # Today's value, of the indicator that counts the actor.
    assert re.search(r"^- Actores económicos: 1\b", narrow.text, re.MULTILINE)


def test_the_scope_is_the_same_for_members_with_the_same_dashboards():
    municipality = make_municipality()
    _member(municipality, "a@noetinger.test", economic="viewer", projects="editor")
    _member(municipality, "b@noetinger.test", projects="viewer", economic="admin")

    with _ctx(municipality, "a@noetinger.test") as ctx:
        first = context.build(ctx, TODAY)
    with _ctx(municipality, "b@noetinger.test") as ctx:
        second = context.build(ctx, TODAY)

    assert first == second


def test_a_member_without_dashboards_has_an_empty_context():
    municipality = make_municipality()
    _member(municipality, "none@noetinger.test")

    with _ctx(municipality, "none@noetinger.test") as ctx:
        built = context.build(ctx, TODAY)

    assert (built.scope, built.dashboards, built.text) == ("", [], "")


def test_the_context_holds_no_personal_data():
    municipality = make_municipality()
    _member(
        municipality,
        "all@noetinger.test",
        economic="admin",
        social="admin",
        complaints="admin",
        jobs="admin",
    )
    make_actor(municipality, "Zulema Quiroga")
    make_household(municipality, "Familia Quiroga")
    make_applicant(municipality, first_name="Zulema", last_name="Quiroga", dni="27123456")
    area = complaints.make_area(municipality)
    complaints.make_complaint(
        municipality,
        complaints.make_type(municipality, area),
        complaints.make_zone(municipality),
        datetime(2026, 12, 1, 9, 0),
        person=complaints.make_person(municipality, "Zulema", "Quiroga", "33123456"),
        address="Calle Secreta 1234",
    )

    with _ctx(municipality, "all@noetinger.test") as ctx:
        built = context.build(ctx, TODAY)

    assert built.text
    for personal in ("Zulema", "Quiroga", "27123456", "33123456", "Secreta"):
        assert personal not in built.text
    # Nor any document number, whatever it was called.
    assert not re.search(r"\b\d{7,8}\b", built.text)


def test_the_context_has_the_indicators_of_communication_but_no_post_text():
    municipality = make_municipality()
    _member(municipality, "com@noetinger.test", communication="admin")
    account = make_account(municipality, label="Cuenta QX2201")
    make_post(
        municipality,
        account,
        published_on=date(2026, 12, 10),
        url="https://example.test/p/qx2202",
        summary="Marcador QX2203",
        reach=1000,
        likes=50,
        metrics_as_of=date(2026, 12, 12),
    )

    with _ctx(municipality, "com@noetinger.test") as ctx:
        built = context.build(ctx, TODAY)

    assert "Publicaciones del mes" in built.text
    for secret in ("QX2201", "qx2202", "QX2203", "example.test"):
        assert secret not in built.text


def test_a_dashboard_without_records_is_still_in_the_scope():
    municipality = make_municipality()
    _member(municipality, "empty@noetinger.test", economic="viewer")

    with _ctx(municipality, "empty@noetinger.test") as ctx:
        built = context.build(ctx, TODAY)

    assert built.scope == "economic" and built.dashboards == ["economic"]
    assert context.NO_RECORDS in built.text


def test_the_context_has_targets_lights_and_indicators_that_combine_dashboards():
    municipality = make_municipality()
    _member(municipality, "all@noetinger.test", economic="viewer", procedures="viewer")
    make_actor(municipality, "Panadería La Espiga")
    with admin_session() as session, session.begin():
        session.add(
            IndicatorTarget(
                municipality_id=municipality.id,
                dashboard_key="economic",
                indicator_key="economic.actors",
                year=TODAY.year,
                value=5,
            )
        )
        session.add(
            DashboardStatus(
                municipality_id=municipality.id,
                dashboard_key="economic",
                year=TODAY.year,
                month=TODAY.month,
                color="green",
            )
        )

    with _ctx(municipality, "all@noetinger.test") as ctx:
        built = context.build(ctx, TODAY)

    assert f"meta {TODAY.year}: 5" in built.text
    assert f"Semáforos (el más reciente primero): {TODAY.year}-12 green" in built.text
    assert "## Indicadores que combinan tableros" in built.text
    assert " por cada " in built.text
    assert "ni subir ni bajar es mejor" in built.text or "mejor si" in built.text
