"""Who did what in a process, when and why, and who may read it."""

from datetime import UTC, datetime

from tests.budget.factories import make_budget, make_line
from tests.contract import check_trace, trail
from tests.factories import login
from tests.procurement.factories import (
    BASE,
    BUILDER,
    EMAIL,
    award,
    builder,
    called,
    contract,
    direct,
    join,
    move,
    new_tender,
    offer,
    party,
    send,
    signed_in,
)


def _events(client, tender, **params) -> list[dict]:
    response = client.get(f"{BASE}/tenders/{tender['id']}/history", params=params)
    assert response.status_code == 200, response.text
    return response.json()["items"]


def _brief(event) -> tuple:
    return (
        event["target"],
        event["action"],
        event["label"],
        event["party"] and event["party"]["name"],
        event["status"],
        event["date"],
        event["reason"],
        [(change["field"], change["before"], change["after"]) for change in event["changes"]],
    )


def test_every_step_of_a_process_leaves_its_entry(client):
    municipality = signed_in(client)
    before = datetime.now(UTC)
    actor = builder(municipality)
    tender = new_tender(client)
    path = f"tenders/{tender['id']}"
    move(client, tender, "active", "2026-09-01", reason="Decreto 12.")
    offered = offer(client, tender, actor)["offers"][0]["id"]
    send(client, "PATCH", f"offers/{offered}", {"amount": "800000"})
    awarded = award(client, tender, actor, description="Todo", status="pending")["awards"][0]["id"]
    send(
        client,
        "POST",
        f"awards/{awarded}/moves",
        {"status": "active", "date": "2026-10-06", "reason": "Firme."},
    )
    send(client, "PATCH", f"awards/{awarded}", {"value": "1", "reason": "Error de carga."})
    signed = contract(client, awarded)["awards"][0]["contracts"][0]["id"]
    send(client, "PATCH", f"contracts/{signed}", {"ends_on": None, "reason": "Sin plazo."})
    body = {"date": "2026-10-16", "amount": "5", "reference": "OP 7"}
    detail = send(client, "POST", f"contracts/{signed}/payments", body)
    paid = detail["awards"][0]["contracts"][0]["payments"][0]["id"]
    send(client, "PATCH", f"payments/{paid}", {"amount": "6"})
    send(client, "DELETE", f"payments/{paid}")
    body = {"title": "Entrega", "due_on": "2026-11-01"}
    detail = send(client, "POST", f"contracts/{signed}/milestones", body)
    due = detail["awards"][0]["contracts"][0]["milestones"][0]["id"]
    send(client, "PATCH", f"milestones/{due}", {"met_on": "2026-10-20"})
    send(client, "DELETE", f"milestones/{due}")
    send(
        client,
        "POST",
        f"contracts/{signed}/moves",
        {"status": "terminated", "date": "2026-10-20", "reason": "Terminado."},
    )
    send(client, "DELETE", f"contracts/{signed}")
    send(client, "PATCH", path, {"title": "Otro", "closes_at": "10:00", "reason": "Aclaración."})

    events = _events(client, tender)

    assert {event["author"] for event in events} == {"Ana"}
    moments = [datetime.fromisoformat(event["happened_at"]) for event in events]
    assert moments == sorted(moments, reverse=True)
    assert before <= moments[-1] <= moments[0] <= datetime.now(UTC)
    assert [_brief(event) for event in reversed(events)] == [
        ("tender", "created", "", None, "planning", "2026-10-20", "", []),
        ("tender", "moved", "", None, "active", "2026-09-01", "Decreto 12.", []),
        (
            "offer",
            "created",
            "",
            BUILDER,
            None,
            None,
            "",
            [("amount", None, "900000.00")],
        ),
        (
            "offer",
            "updated",
            "",
            BUILDER,
            None,
            None,
            "",
            [("amount", "900000.00", "800000.00")],
        ),
        (
            "award",
            "created",
            "Todo",
            BUILDER,
            "pending",
            "2026-10-05",
            "",
            [("value", None, "900000.00")],
        ),
        ("award", "moved", "Todo", BUILDER, "active", "2026-10-06", "Firme.", []),
        (
            "award",
            "updated",
            "Todo",
            BUILDER,
            None,
            None,
            "Error de carga.",
            [("value", "900000.00", "1.00")],
        ),
        (
            "contract",
            "created",
            "Contrato 8/2026",
            None,
            "active",
            "2026-10-10",
            "",
            [("value", None, "900000.00")],
        ),
        (
            "contract",
            "updated",
            "Contrato 8/2026",
            None,
            None,
            None,
            "Sin plazo.",
            [("ends_on", "2027-03-31", None)],
        ),
        (
            "payment",
            "created",
            "OP 7",
            None,
            None,
            None,
            "",
            [("date", None, "2026-10-16"), ("amount", None, "5.00")],
        ),
        ("payment", "updated", "OP 7", None, None, None, "", [("amount", "5.00", "6.00")]),
        (
            "payment",
            "deleted",
            "OP 7",
            None,
            None,
            None,
            "",
            [("date", "2026-10-16", None), ("amount", "6.00", None)],
        ),
        (
            "milestone",
            "created",
            "Entrega",
            None,
            None,
            None,
            "",
            [("due_on", None, "2026-11-01")],
        ),
        (
            "milestone",
            "updated",
            "Entrega",
            None,
            None,
            None,
            "",
            [("met_on", None, "2026-10-20")],
        ),
        ("milestone", "deleted", "Entrega", None, None, None, "", []),
        (
            "contract",
            "moved",
            "Contrato 8/2026",
            None,
            "terminated",
            "2026-10-20",
            "Terminado.",
            [],
        ),
        (
            "contract",
            "deleted",
            "Contrato 8/2026",
            None,
            None,
            None,
            "",
            [("value", "900000.00", None)],
        ),
        (
            "tender",
            "updated",
            "",
            None,
            None,
            None,
            "Aclaración.",
            [("title", "Pavimento de la calle San Martín", "Otro"), ("closes_at", None, "10:00")],
        ),
    ]
    assert _events(client, tender, limit=1, offset=1) == events[1:2]


def test_what_is_saved_as_it_was_leaves_no_entry(client):
    municipality = signed_in(client)
    tender = called(client)
    offered = offer(client, tender, builder(municipality))["offers"][0]["id"]
    count = len(_events(client, tender))

    send(client, "PATCH", f"tenders/{tender['id']}", {"value": "1000000.00", "reason": "x"})
    send(client, "PATCH", f"offers/{offered}", {"amount": "900000"})

    assert len(_events(client, tender)) == count


def test_an_offer_taken_out_is_still_told(client):
    municipality = signed_in(client)
    tender = called(client)
    offered = offer(client, tender, builder(municipality), None)["offers"][0]["id"]

    send(client, "DELETE", f"offers/{offered}")

    deleted, created, *_ = _events(client, tender)
    assert _brief(deleted) == ("offer", "deleted", "", BUILDER, None, None, "", [])
    assert _brief(created) == ("offer", "created", "", BUILDER, None, None, "", [])


def test_a_link_is_told_to_have_changed_and_not_to_what(client):
    municipality = signed_in(client)
    line = make_line(make_budget(municipality), "20.03", "Pavimentación")
    join(client, municipality, "jefa@noetinger.test", procurement="editor", budget="viewer")
    ref = {"dashboard_key": "budget", "kind": "line", "ref": str(line.id)}
    tender = new_tender(client)

    send(client, "PATCH", f"tenders/{tender['id']}", {"budget_line": ref})
    send(client, "PATCH", f"tenders/{tender['id']}", {"budget_line": ref})

    updated, created = _events(client, tender)
    assert _brief(updated)[-1] == [("budget_line", None, None)]
    assert created["action"] == "created"


def test_whoever_only_reads_gets_the_states_and_not_their_reasons(client):
    municipality = signed_in(client)
    tender = called(client)
    offer(client, tender, builder(municipality))
    move(client, tender, "unsuccessful", "2026-10-01", reason="Las dos eran caras.")
    join(client, municipality, "leo@noetinger.test", procurement="viewer", economic="viewer")

    response = client.get(f"{BASE}/tenders/{tender['id']}/history").json()

    assert response["total"] == 3
    assert [_brief(event) for event in response["items"]] == [
        ("tender", "moved", "", None, "unsuccessful", "2026-10-01", "", []),
        ("tender", "moved", "", None, "active", "2026-09-01", "", []),
        ("tender", "created", "", None, "planning", "2026-10-20", "", []),
    ]
    login(client, EMAIL)
    assert len(_events(client, tender)) == 4


def test_a_direct_purchase_has_its_two_entries(client):
    municipality = signed_in(client)

    made, created = _events(client, direct(client, builder(municipality)))

    assert _brief(created) == ("tender", "created", "", None, "complete", "2026-10-01", "", [])
    assert _brief(made) == (
        "award",
        "created",
        "",
        BUILDER,
        "active",
        "2026-10-01",
        "",
        [("value", None, "50000.50")],
    )


# The audit log, which is the platform operator's


def test_every_write_is_in_the_audit_log_with_amounts_as_text(client):
    municipality = signed_in(client)
    actor = builder(municipality)
    tender = called(client)
    path = f"{BASE}/tenders/{tender['id']}"

    check_trace(client, "PATCH", path, {"value": "5.10"}, "update")
    body = {"tenderer": party(actor), "received_on": "2026-09-20", "amount": "4.20"}
    check_trace(client, "POST", f"{path}/offers", body, "create")
    body = {"supplier": party(actor), "date": "2026-10-05", "value": "4.20"}
    check_trace(client, "POST", f"{path}/awards", body, "create")
    awarded = send(client, "GET", f"tenders/{tender['id']}")["awards"][0]["id"]
    check_trace(client, "PATCH", f"{BASE}/awards/{awarded}", {"value": "4.10"}, "update")
    url = f"{BASE}/awards/{awarded}/contracts"
    body = {"value": "4.10", "signed_on": "2026-10-10"}
    check_trace(client, "POST", url, body, "create")
    detail = send(client, "GET", f"tenders/{tender['id']}")
    signed = detail["awards"][0]["contracts"][0]["id"]
    url = f"{BASE}/contracts/{signed}"
    check_trace(client, "PATCH", url, {"value": "4.30"}, "update")
    body = {"date": "2026-10-16", "amount": "1.10"}
    check_trace(client, "POST", f"{url}/payments", body, "create")
    check_trace(
        client, "POST", f"{url}/milestones", {"title": "x", "due_on": "2026-11-01"}, "create"
    )
    body = {"status": "terminated", "date": "2026-10-20"}
    check_trace(client, "POST", f"{url}/moves", body, "update", reason="")
    body = {"status": "complete", "date": "2026-10-20"}
    check_trace(client, "POST", f"{path}/moves", body, "update", reason="")
    assert {entry.entity_type for entry in trail()} == {
        f"procurement_{name}"
        for name in ("tenders", "offers", "awards", "contracts", "payments", "milestones")
    }
