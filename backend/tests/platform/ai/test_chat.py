"""Questions about the day's report: who may ask, how many, and what the model is given."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select

from gobernar360.platform.ai import reports, rules
from gobernar360.platform.ai.models import (
    AiConversation,
    AiMessage,
    AiMunicipalitySettings,
    AiReport,
)
from gobernar360.platform.ai.ports import Turn
from gobernar360.platform.ai.provider import get_port
from gobernar360.platform.models import DashboardGrant, Membership
from tests.complaints.factories import pin_clock
from tests.factories import admin_session, login, make_membership, make_municipality, make_user
from tests.platform.ai.factories import turn_on
from tests.platform.ai.test_reports import EMAIL, NOW, Failing, _member, _user

ASK = "¿Cómo viene la producción?"


def _error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def _ready(client, **fields):
    """A member of a municipality with the day's report made, and an open conversation."""
    municipality = _member(client, **fields)
    client.post("/api/assistant/report")
    return municipality


def _open(client) -> str:
    return client.post("/api/assistant/conversations").json()["id"]


def _ask(client, conversation, text=ASK):
    return client.post(f"/api/assistant/conversations/{conversation}/messages", json={"text": text})


def _another(client, email="luis@noetinger.test", municipality=None, grants=None):
    client.post("/api/auth/logout")
    make_membership(make_user(email), municipality, grants=grants or {"economic": "viewer"})
    login(client, email)
    pin_clock(client, NOW)


def _stuck_answer(conversation, user, age=timedelta(minutes=6)):
    with admin_session() as session, session.begin():
        found = session.get(AiConversation, conversation)
        for role, state, seconds in (("user", "ready", 1), ("assistant", "pending", 0)):
            session.add(
                AiMessage(
                    municipality_id=found.municipality_id,
                    conversation_id=found.id,
                    user_id=user.id,
                    role=role,
                    text=ASK if role == "user" else "",
                    state=state,
                    day=NOW.date(),
                    created_at=datetime.now(UTC) - age - timedelta(seconds=seconds),
                )
            )


def test_a_question_is_answered_from_the_days_report(client, port):
    _ready(client)
    conversation = _open(client)

    asked = _ask(client, conversation)
    shown = client.get(f"/api/assistant/conversations/{conversation}").json()

    assert asked.status_code == 202
    assert [(m["role"], m["text"], m["state"]) for m in shown["messages"]] == [
        ("user", ASK, "ready"),
        ("assistant", "Respuesta de prueba.", "ready"),
    ]
    assert shown["title"] == ASK and shown["outdated"] is False
    call = port.calls[-1]
    with admin_session() as session:
        report = session.scalars(select(AiReport)).one()
    assert call["data"] == rules.data_block(report.context)
    assert call["system"] == rules.system_prompt("")
    assert call["turns"] == [
        Turn("user", reports.ASK),
        Turn("assistant", report.diagnosis),
        Turn("user", ASK),
    ]


def test_the_next_question_carries_the_conversation(client, port):
    _ready(client)
    conversation = _open(client)
    _ask(client, conversation, "Primera")

    _ask(client, conversation, "Segunda")

    assert [t.text for t in port.calls[-1]["turns"][2:]] == [
        "Primera",
        "Respuesta de prueba.",
        "Segunda",
    ]


def test_the_title_is_the_first_question_cut_to_80_characters(client, port):
    _ready(client)
    conversation = _open(client)

    _ask(client, conversation, "x" * 120)

    shown = client.get(f"/api/assistant/conversations/{conversation}").json()
    assert shown["title"] == "x" * 80


def test_the_list_has_only_my_conversations_newest_first(client, port):
    municipality = _ready(client)
    first, second = _open(client), _open(client)
    _ask(client, first, "Hola")
    _another(client, municipality=municipality)
    client.post("/api/assistant/report")

    mine = client.get("/api/assistant/conversations").json()
    _open(client)
    client.post("/api/auth/logout")
    login(client, EMAIL)
    pin_clock(client, NOW)
    listed = client.get("/api/assistant/conversations").json()

    assert mine == []
    assert [c["id"] for c in listed] == [second, first]
    assert [c["messages"] for c in listed] == [0, 2]
    assert {"id", "title", "created_at", "outdated", "messages"} == set(listed[0])


def test_there_is_no_conversation_without_a_report(client, port):
    _member(client)

    assert _error(client.post("/api/assistant/conversations")) == (409, "report_not_ready")


def test_a_conversation_is_only_its_owners(client, port):
    municipality = _ready(client)
    conversation = _open(client)
    _ask(client, conversation)
    other_municipality = make_municipality("Saira")
    outsiders = [
        ("luis@noetinger.test", municipality, {"economic": "viewer"}),
        ("boss@noetinger.test", municipality, None),
        ("eva@saira.test", other_municipality, {"economic": "viewer"}),
    ]
    for email, where, grants in outsiders:
        client.post("/api/auth/logout")
        user = make_user(email)
        make_membership(user, where, admin=grants is None, grants=grants or {})
        turn_on(where)
        login(client, email)
        pin_clock(client, NOW)

        url = f"/api/assistant/conversations/{conversation}"
        assert _error(client.get(url)) == (404, "not_found"), email
        assert _error(_ask(client, conversation)) == (404, "not_found"), email


def test_the_message_limits_per_person_and_per_municipality(client, port):
    with_caps = _ready(client, messages_per_user_day=2, messages_per_municipality_day=3)
    mine = _open(client)
    first, second, third = (_ask(client, mine) for _ in range(3))
    _another(client, municipality=with_caps)
    client.post("/api/assistant/report")
    theirs = _open(client)

    allowed = _ask(client, theirs)
    blocked = _ask(client, theirs)

    assert [first.status_code, second.status_code] == [202, 202]
    assert _error(third) == (429, "assistant_limit")
    assert allowed.status_code == 202
    assert _error(blocked) == (429, "assistant_limit")
    assert len(port.calls) == 1 + 2 + 1


def test_a_failed_answer_does_not_count(client, port):
    _ready(client, messages_per_user_day=1)
    conversation = _open(client)
    client.app.dependency_overrides[get_port] = lambda: Failing("unavailable")

    failed = _ask(client, conversation)
    shown = client.get(f"/api/assistant/conversations/{conversation}").json()
    client.app.dependency_overrides[get_port] = lambda: port
    retried = _ask(client, conversation)

    assert failed.status_code == 202
    assert [m["state"] for m in shown["messages"]] == ["failed", "failed"]
    assert retried.status_code == 202
    again = client.get(f"/api/assistant/conversations/{conversation}").json()
    assert again["messages"][-1]["text"] == "Respuesta de prueba."
    # The failed pair is not what the model is shown.
    assert [t.text for t in port.calls[-1]["turns"][2:]] == [ASK]


def test_a_pending_answer_blocks_the_next_question(client, port):
    _ready(client)
    conversation = _open(client)
    _stuck_answer(conversation, _user(), age=timedelta(minutes=1))

    blocked = _ask(client, conversation)

    assert _error(blocked) == (409, "answer_pending")
    # Only the report was asked of the provider.
    assert len(port.calls) == 1


def test_a_pending_answer_that_never_came_is_shown_failed(client, port):
    _ready(client)
    conversation = _open(client)
    _stuck_answer(conversation, _user())

    shown = client.get(f"/api/assistant/conversations/{conversation}").json()
    retried = _ask(client, conversation)

    assert shown["messages"][-1]["state"] == "failed"
    assert retried.status_code == 202


def test_regenerating_makes_the_conversation_outdated(client, port):
    _ready(client)
    conversation = _open(client)
    client.post("/api/assistant/report/regenerate")

    shown = client.get(f"/api/assistant/conversations/{conversation}")
    listed = client.get("/api/assistant/conversations").json()
    written = _ask(client, conversation)

    assert shown.status_code == 200 and shown.json()["outdated"] is True
    assert listed[0]["outdated"] is True
    assert _error(written) == (409, "conversation_outdated")


def test_a_conversation_of_yesterday_is_read_only(client, port):
    _ready(client)
    conversation = _open(client)
    _ask(client, conversation)

    pin_clock(client, NOW + timedelta(days=1))
    shown = client.get(f"/api/assistant/conversations/{conversation}")

    assert shown.status_code == 200 and shown.json()["outdated"] is True
    assert _error(_ask(client, conversation)) == (409, "conversation_outdated")


def test_while_the_report_is_being_made_nobody_asks(client, port):
    _ready(client)
    conversation = _open(client)
    with admin_session() as session, session.begin():
        session.scalars(select(AiReport)).one().state = "generating"

    assert _error(_ask(client, conversation)) == (409, "report_not_ready")


def test_turning_it_off_stops_an_open_conversation(client, port):
    municipality = _ready(client)
    conversation = _open(client)
    with admin_session() as session, session.begin():
        session.scalars(select(AiMunicipalitySettings)).one().enabled = False

    assert _error(client.get(f"/api/assistant/conversations/{conversation}")) == (
        403,
        "assistant_unavailable",
    )
    assert _error(_ask(client, conversation)) == (403, "assistant_unavailable")
    assert _error(client.get("/api/assistant/conversations")) == (403, "assistant_unavailable")
    assert municipality is not None


def test_a_question_longer_than_2000_characters_is_refused(client, port):
    _ready(client)
    conversation = _open(client)

    ok = _ask(client, conversation, "x" * 2000)
    too_long = _ask(client, conversation, "x" * 2001)
    empty = _ask(client, conversation, "   ")

    assert ok.status_code == 202
    assert too_long.status_code == 422 and empty.status_code == 422


def test_the_chat_never_logs_a_question_or_an_answer(client, port, caplog):
    _ready(client)
    conversation = _open(client)
    caplog.set_level(logging.DEBUG)

    _ask(client, conversation, "Pregunta muy particular sobre Zulema")
    client.get(f"/api/assistant/conversations/{conversation}")

    assert "Pregunta muy particular" not in caplog.text
    assert "Respuesta de prueba" not in caplog.text


def test_a_conversation_ends_when_the_member_loses_a_dashboard_of_its_report(client, port):
    municipality = _member(client, EMAIL, None, "economic", "projects")
    client.post("/api/assistant/report")
    conversation = _open(client)
    assert _ask(client, conversation).status_code == 202
    with admin_session() as session, session.begin():
        membership = session.scalars(
            select(Membership).where(Membership.municipality_id == municipality.id)
        ).one()
        session.execute(
            delete(DashboardGrant).where(
                DashboardGrant.membership_id == membership.id,
                DashboardGrant.dashboard_key == "projects",
            )
        )

    shown = client.get(f"/api/assistant/conversations/{conversation}")
    listed = client.get("/api/assistant/conversations").json()
    asked = _ask(client, conversation)

    assert shown.json()["outdated"] is True and listed[0]["outdated"] is True
    assert _error(asked) == (409, "conversation_outdated")
    # Nothing built for the dashboard that was taken away is sent again.
    assert len(port.calls) == 2
