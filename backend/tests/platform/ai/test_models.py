"""The tables of the assistant: tenant data is isolated and a report is one per scope and day."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from gobernar360.core.db import tenant_session
from gobernar360.platform.ai.models import AiReport
from tests.factories import admin_session, make_municipality, make_user


def _report(municipality, user, scope="projects", day=date(2026, 12, 15)) -> AiReport:
    return AiReport(
        municipality_id=municipality.id,
        scope=scope,
        day=day,
        state="ready",
        context="c",
        prompt_version=1,
        model="m",
        diagnosis="d",
        error="",
        regenerations=0,
        input_tokens=0,
        output_tokens=0,
        requested_by=user.id,
        requested_at=datetime(2026, 12, 15, 8, 0, tzinfo=UTC),
    )


def test_a_municipality_cannot_see_the_reports_of_another():
    noetinger, saira = make_municipality("Noetinger"), make_municipality("Saira")
    user = make_user()
    with admin_session() as session, session.begin():
        session.add_all([_report(noetinger, user), _report(saira, user)])

    with tenant_session(noetinger.id) as db:
        seen = set(db.scalars(select(AiReport.municipality_id)))

    assert seen == {noetinger.id}


def test_one_report_per_scope_and_day():
    municipality, user = make_municipality(), make_user()
    with admin_session() as session, session.begin():
        session.add(_report(municipality, user))

    with pytest.raises(IntegrityError), admin_session() as session, session.begin():
        session.add(_report(municipality, user))

    # Another scope, or another day, is another report.
    with admin_session() as session, session.begin():
        session.add_all(
            [
                _report(municipality, user, "economic"),
                _report(municipality, user, day=date(2026, 12, 16)),
            ]
        )
