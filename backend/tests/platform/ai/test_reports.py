"""The report of the day: who generates it, who shares it and what it costs."""

import logging
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from gobernar360.platform.ai import reports
from gobernar360.platform.ai.fake import FakePort
from gobernar360.platform.ai.models import AiMunicipalitySettings, AiReport
from gobernar360.platform.ai.ports import AiError
from gobernar360.platform.ai.provider import get_port
from gobernar360.platform.clock import LOCAL_TIMEZONE
from gobernar360.platform.models import User
from tests.complaints.factories import pin_clock
from tests.factories import (
    admin_session,
    login,
    make_membership,
    make_municipality,
    make_user,
)
from tests.platform.ai.factories import turn_on

NOW = datetime(2026, 12, 15, 9, 0, tzinfo=LOCAL_TIMEZONE)
EMAIL = "ana@noetinger.test"


def _member(client, email=EMAIL, municipality=None, *dashboards, prompt="", **fields):
    municipality = municipality or make_municipality()
    make_membership(
        make_user(email), municipality, grants={key: "viewer" for key in dashboards or ["economic"]}
    )
    turn_on(municipality, prompt, **fields)
    login(client, email)
    pin_clock(client, NOW)
    return municipality


def _error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def _user(email=EMAIL) -> User:
    with admin_session() as session:
        return session.scalar(select(User).where(User.email == email))


def _row(municipality=None) -> AiReport:
    with admin_session() as session:
        stmt = select(AiReport)
        if municipality is not None:
            stmt = stmt.where(AiReport.municipality_id == municipality.id)
        return session.scalars(stmt.order_by(AiReport.created_at)).first()


def _stuck(municipality, user, scope="economic", age=timedelta(minutes=6), state="generating"):
    with admin_session() as session, session.begin():
        session.add(
            AiReport(
                municipality_id=municipality.id,
                scope=scope,
                day=NOW.date(),
                state=state,
                context="c",
                prompt_version=1,
                model="m",
                requested_by=user.id,
                requested_at=(NOW - age).astimezone(UTC),
            )
        )


class Failing:
    def __init__(self, reason="limit"):
        self.reason, self.calls = reason, 0

    def complete(self, **_):
        self.calls += 1
        raise AiError(self.reason)


def test_the_first_request_generates_and_the_next_reads_the_same_report(client, port):
    _member(client)

    started = client.post("/api/assistant/report")
    read = client.get("/api/assistant/report")
    again = client.post("/api/assistant/report")

    assert started.status_code == 200 and started.json()["state"] == "generating"
    assert read.json() | {"generated_at": None} == {
        "state": "ready",
        "day": "2026-12-15",
        "diagnosis": "Respuesta de prueba.",
        "generated_at": None,
        "regenerations_left": 3,
        "regenerations_cap": 3,
        "outdated": False,
        "dashboards": ["economic"],
        "error": "",
    }
    assert read.json()["generated_at"] is not None
    assert again.json()["state"] == "ready"
    assert len(port.calls) == 1
    # What was sent says what it is about, and what it must not do.
    call = port.calls[0]
    assert call["data"].startswith("<data>") and "Producción" in call["data"]
    assert "only" in call["system"]


def test_a_report_is_per_day(client, port):
    _member(client)
    client.post("/api/assistant/report")

    pin_clock(client, NOW + timedelta(days=1))
    next_day = client.get("/api/assistant/report").json()
    client.post("/api/assistant/report")

    assert next_day["state"] == "none" and next_day["day"] == "2026-12-16"
    assert len(port.calls) == 2


def test_two_members_with_the_same_dashboards_share_the_report(client, port):
    municipality = _member(client)
    make_membership(make_user("luis@noetinger.test"), municipality, grants={"economic": "editor"})
    client.post("/api/assistant/report")
    client.post("/api/auth/logout")
    login(client, "luis@noetinger.test")
    pin_clock(client, NOW)

    second = client.get("/api/assistant/report").json()

    assert second["state"] == "ready" and second["diagnosis"] == "Respuesta de prueba."
    assert len(port.calls) == 1


def test_a_member_with_fewer_dashboards_gets_another_report(client, port):
    municipality = _member(client, EMAIL, None, "economic", "projects")
    make_membership(make_user("luis@noetinger.test"), municipality, grants={"economic": "viewer"})
    client.post("/api/assistant/report")
    client.post("/api/auth/logout")
    login(client, "luis@noetinger.test")
    pin_clock(client, NOW)

    mine = client.get("/api/assistant/report").json()
    client.post("/api/assistant/report")

    assert mine["state"] == "none" and mine["dashboards"] == ["economic"]
    assert len(port.calls) == 2
    assert "Proyectos" in port.calls[0]["data"]
    assert "Proyectos" not in port.calls[1]["data"]
    assert client.get("/api/assistant/report").json()["dashboards"] == ["economic"]


def test_regenerating_spends_one_and_stops_at_the_cap(client, port):
    _member(client)
    client.post("/api/assistant/report")

    left = []
    for _ in range(3):
        client.post("/api/assistant/report/regenerate")
        left.append(client.get("/api/assistant/report").json()["regenerations_left"])
    over = client.post("/api/assistant/report/regenerate")

    assert left == [2, 1, 0]
    assert _error(over) == (429, "assistant_limit")
    assert len(port.calls) == 4
    assert client.get("/api/assistant/report").json()["state"] == "ready"


def test_a_municipality_cap_overrides_the_default(client, port):
    _member(client, regenerations_per_day=1)
    client.post("/api/assistant/report")

    first = client.post("/api/assistant/report/regenerate")
    second = client.post("/api/assistant/report/regenerate")

    assert first.status_code == 200
    assert _error(second) == (429, "assistant_limit")
    shown = client.get("/api/assistant/report").json()
    assert (shown["regenerations_cap"], shown["regenerations_left"]) == (1, 0)


def test_two_regenerations_at_once_run_once(client, port):
    municipality = _member(client)
    _stuck(municipality, _user(), age=timedelta(minutes=1))

    first = client.post("/api/assistant/report/regenerate")
    second = client.post("/api/assistant/report/regenerate")

    assert first.json()["state"] == second.json()["state"] == "generating"
    assert port.calls == []
    assert _row().regenerations == 0


def test_a_stuck_generation_can_be_requested_again(client, port):
    municipality = _member(client)
    _stuck(municipality, _user())

    shown = client.get("/api/assistant/report").json()
    client.post("/api/assistant/report")

    assert (shown["state"], shown["error"]) == ("failed", "timeout")
    assert len(port.calls) == 1
    assert client.get("/api/assistant/report").json()["state"] == "ready"
    assert _row().regenerations == 0


def test_a_provider_failure_leaves_the_report_failed_and_spends_nothing(client):
    _member(client)
    failing = Failing("limit")
    client.app.dependency_overrides[get_port] = lambda: failing

    client.post("/api/assistant/report")
    failed = client.get("/api/assistant/report").json()
    # It can be asked again, and the failure did not take one of the regenerations.
    working = FakePort()
    client.app.dependency_overrides[get_port] = lambda: working
    client.post("/api/assistant/report")
    ready = client.get("/api/assistant/report").json()

    assert (failed["state"], failed["error"], failed["regenerations_left"]) == (
        "failed",
        "limit",
        3,
    )
    assert ready["state"] == "ready" and ready["regenerations_left"] == 3
    assert failing.calls == 1 and len(working.calls) == 1


def test_a_failed_regeneration_gives_back_the_regeneration(client, port):
    _member(client)
    client.post("/api/assistant/report")
    client.app.dependency_overrides[get_port] = lambda: Failing("rejected")

    client.post("/api/assistant/report/regenerate")
    after = client.get("/api/assistant/report").json()

    assert (after["state"], after["error"], after["regenerations_left"]) == (
        "failed",
        "rejected",
        3,
    )
    assert _row().regenerations == 0


def test_the_error_of_a_report_is_only_a_reason_code(client):
    _member(client)

    class Leaky:
        def complete(self, **_):
            error = AiError("unavailable")
            error.args = ("sk-secret token and body",)
            raise error

    client.app.dependency_overrides[get_port] = lambda: Leaky()
    client.post("/api/assistant/report")

    body = client.get("/api/assistant/report")
    assert body.json()["error"] == "unavailable"
    assert "sk-secret" not in body.text and "sk-secret" not in _row().error


def test_a_new_prompt_marks_the_report_outdated(client, port):
    municipality = _member(client)
    client.post("/api/assistant/report")
    assert client.get("/api/assistant/report").json()["outdated"] is False

    turn_on(municipality, "Otro énfasis.")
    with admin_session() as session, session.begin():
        session.scalars(select(AiMunicipalitySettings)).one().prompt_version = 2

    assert client.get("/api/assistant/report").json()["outdated"] is True


def test_the_prompt_of_the_municipality_reaches_the_provider(client, port):
    _member(client, prompt="Hablá de los barrios de la costa.")

    client.post("/api/assistant/report")

    assert port.calls[0]["system"].endswith("Hablá de los barrios de la costa.")


def test_the_routes_are_closed_when_it_is_off(client, port):
    _member(client, enabled=False)

    for method, url in (
        ("get", "/api/assistant/report"),
        ("post", "/api/assistant/report"),
        ("post", "/api/assistant/report/regenerate"),
    ):
        assert _error(getattr(client, method)(url)) == (403, "assistant_unavailable")
    assert client.get("/api/assistant/status").json() == {"available": False}
    assert port.calls == []


def test_it_is_open_when_it_is_on(client, port):
    _member(client)

    assert client.get("/api/assistant/status").json() == {"available": True}


def test_a_member_without_dashboards_gets_an_empty_report_state(client, port):
    municipality = make_municipality()
    make_membership(make_user(EMAIL), municipality, grants={})
    turn_on(municipality)
    login(client, EMAIL)
    pin_clock(client, NOW)

    started = client.post("/api/assistant/report")

    assert started.json()["state"] == "none" and started.json()["dashboards"] == []
    assert port.calls == []


def test_the_log_has_no_text_of_the_report(client, port, caplog):
    _member(client, prompt="Frase muy particular del prompt.")
    caplog.set_level(logging.DEBUG)

    client.post("/api/assistant/report")
    client.get("/api/assistant/report")

    assert "Respuesta de prueba" not in caplog.text
    assert "Frase muy particular" not in caplog.text
    assert "Producción" not in caplog.text


def test_today_is_the_argentine_day():
    assert reports.today_of(NOW) == date(2026, 12, 15)
