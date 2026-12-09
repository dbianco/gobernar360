"""What the cabinet tells the weekly digest."""

from datetime import date

from gobernar360.core.db import tenant_session
from gobernar360.dashboards.cabinet.digest import get_digest
from gobernar360.platform.access import system_context
from tests.cabinet.factories import cabinet_member, held, pin_today

WEEK = (date(2026, 3, 2), date(2026, 3, 8))


def told(municipality) -> list[str]:
    with tenant_session(municipality.id) as db:
        return get_digest(system_context(db, municipality.id), *WEEK)


def test_it_counts_what_was_done_what_is_late_and_what_is_due_next(client):
    pin_today(client)
    municipality, ana = cabinet_member(client)
    taken = held(
        client,
        ana,
        date(2026, 3, 1),
        date(2026, 3, 8),
        date(2026, 3, 9),
        date(2026, 3, 15),
        date(2026, 3, 16),
    )
    assert told(municipality) == [
        "Compromisos vencidos: 2.",
        "Compromisos que vencen esta semana: 2.",
    ]
    done = client.post(
        f"/api/commitments/{taken[0]['id']}/state",
        json={"state": "done", "completed_on": "2026-03-04"},
    )
    assert done.status_code == 200
    assert told(municipality) == [
        "Compromisos cumplidos: 1.",
        "Compromisos vencidos: 1.",
        "Compromisos que vencen esta semana: 2.",
    ]


def test_with_no_commitments_it_says_nothing(client):
    municipality, _ = cabinet_member(client)
    assert told(municipality) == []
