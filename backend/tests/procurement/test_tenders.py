"""Processes and their states."""

import uuid
from datetime import date

import pytest
from sqlalchemy import select

from gobernar360.dashboards.procurement.models import Tender
from gobernar360.dashboards.procurement.rules import TENDER_MOVES
from tests.factories import admin_session, login, make_membership, make_municipality, make_user
from tests.procurement.factories import (
    BASE,
    award,
    builder,
    called,
    direct,
    join,
    move,
    new_tender,
    offer,
    party,
    pin,
    refused,
    send,
    signed_in,
)


def test_a_process_begins_in_planning_with_the_next_number(client):
    signed_in(client)

    first = new_tender(client, reference="Licitación 3/2026", closes_at="10:30")
    second = new_tender(client, title="Luminarias", value=None, opens_on=None, closes_on=None)

    assert (first["number"], second["number"]) == (1, 2)
    assert first == {
        "id": first["id"],
        "number": 1,
        "year": 2026,
        "ocid": "ocds-000000-noetinger-1",
        "reference": "Licitación 3/2026",
        "title": "Pavimento de la calle San Martín",
        "description": "",
        "status": "planning",
        "status_since": "2026-10-20",
        "moves": ["planned", "active", "cancelled", "withdrawn"],
        "method": "open",
        "method_details": "",
        "method_rationale": "",
        "category": "works",
        "currency": "ARS",
        "value": "1000000.00",
        "rationale": "",
        "opens_on": "2026-09-01",
        "closes_on": "2026-09-30",
        "closes_at": "10:30",
        "receiving": False,
        "awarded": None,
        "suppliers": [],
        "budget_line": None,
        "project": None,
        "internal_notes": "",
        "offers": [],
        "awards": [],
    }
    assert second["value"] is None
    assert send(client, "GET", f"tenders/{first['id']}") == first


def test_numbers_are_each_municipality_s_and_are_never_given_twice(client):
    municipality = signed_in(client)
    tender = new_tender(client)
    assert client.delete(f"{BASE}/tenders/{tender['id']}").status_code == 204

    assert new_tender(client)["number"] == 2

    join(client, make_municipality("Saira"), "bea@saira.test", procurement="editor")
    assert new_tender(client)["number"] == 1
    with admin_session() as session:
        numbers = session.scalars(
            select(Tender.number).where(Tender.municipality_id == municipality.id)
        )
        assert list(numbers) == [2]


def test_a_process_moves_from_the_need_to_the_end(client):
    municipality = signed_in(client)
    actor = builder(municipality)
    tender = new_tender(client, opens_on=None)

    planned = move(client, tender, "planned", "2026-08-20")
    active = move(client, tender, "active", "2026-09-01")
    award(client, tender, actor)
    complete = move(client, tender, "complete", "2026-10-06", reason="Se adjudicó todo.")

    assert (planned["status"], planned["status_since"]) == ("planned", "2026-08-20")
    # Offers are received since it was called, unless it said otherwise.
    assert (active["status"], active["opens_on"]) == ("active", "2026-09-01")
    assert (complete["status"], complete["moves"]) == ("complete", ["active"])


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (before, after)
        for before, allowed in TENDER_MOVES.items()
        for after in TENDER_MOVES
        if after not in allowed
    ],
)
def test_a_process_does_not_jump(client, before, after):
    municipality = signed_in(client)
    path = {
        "planning": [],
        "complete": ["active", "complete"],
        "unsuccessful": ["active", "unsuccessful"],
    }.get(before, [before])
    tender = new_tender(client)
    for status in path:
        if status == "complete":
            award(client, tender, builder(municipality))
        tender = move(client, tender, status, "2026-10-10")
    assert tender["status"] == before

    assert refused(
        client, "POST", f"tenders/{tender['id']}/moves", {"status": after, "date": "2026-10-11"}
    ) == (409, "process_state", f"It cannot go from {before} to {after}.")


def _move_refused(client, tender, status, day) -> tuple[str, str]:
    body = {"status": status, "date": day}
    _, code, message = refused(client, "POST", f"tenders/{tender['id']}/moves", body)
    return code, message


def test_a_call_needs_a_closing_date_unless_it_is_a_direct_purchase(client):
    signed_in(client)
    tender = new_tender(client, opens_on=None, closes_on=None)

    needs = ("validation_error", "closes_on is needed to call for offers.")
    assert _move_refused(client, tender, "active", "2026-10-01") == needs
    assert send(client, "GET", f"tenders/{tender['id']}")["status"] == "planning"
    early = new_tender(client, opens_on=None, closes_on="2026-09-30")
    assert _move_refused(client, early, "active", "2026-10-01") == (
        "validation_error",
        "closes_on must not be before opens_on.",
    )
    quotes = new_tender(client, method="direct", opens_on=None, closes_on=None)
    active = move(client, quotes, "active", "2026-10-01")
    assert (active["status"], active["opens_on"]) == ("active", None)
    # Nor may it lose it afterwards.
    called_for = called(client)
    body = {"closes_on": None}
    assert refused(client, "PATCH", f"tenders/{called_for['id']}", body)[1:] == needs
    assert refused(client, "PATCH", f"tenders/{quotes['id']}", {"method": "limited"})[1:] == needs


def test_dates_of_a_move_go_forward_and_not_past_today(client):
    signed_in(client)
    tender = called(client)

    assert _move_refused(client, tender, "unsuccessful", "2026-10-21") == (
        "validation_error",
        "date cannot be in the future.",
    )
    assert _move_refused(client, tender, "unsuccessful", "2026-08-31") == (
        "validation_error",
        "date must not be before the last change of state.",
    )
    assert move(client, tender, "unsuccessful", "2026-09-01")["status"] == "unsuccessful"


def test_a_process_ends_by_its_awards(client):
    municipality = signed_in(client)
    actor = builder(municipality)
    tender = called(client)
    code = "process_state"

    nothing = (code, "Without an award it is not complete.")
    assert _move_refused(client, tender, "complete", "2026-10-10") == nothing
    award(client, tender, actor, status="pending")
    assert _move_refused(client, tender, "complete", "2026-10-10") == nothing
    for status in ("cancelled", "unsuccessful", "withdrawn"):
        assert _move_refused(client, tender, status, "2026-10-10") == (
            code,
            "It has an award: cancel that first.",
        )
    award(client, tender, actor, "1")
    assert _move_refused(client, tender, "complete", "2026-10-10") == (
        code,
        "There is an award still to be decided.",
    )


def test_a_finished_process_can_be_opened_again(client):
    municipality = signed_in(client)
    tender = called(client)
    move(client, tender, "unsuccessful", "2026-10-01")

    again = move(client, tender, "active", "2026-10-02", reason="Hubo un error.")

    assert again["status"] == "active"
    assert award(client, tender, builder(municipality))["awarded"] == "900000.00"


def test_only_what_nobody_heard_of_is_deleted(client):
    signed_in(client)
    tender = move(client, new_tender(client), "planned", "2026-10-01")
    url = f"{BASE}/tenders/{tender['id']}"

    assert refused(client, "DELETE", f"tenders/{tender['id']}") == (
        409,
        "process_state",
        "Only a process in planning can be deleted.",
    )
    move(client, tender, "planning", "2026-10-02")
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404
    assert client.delete(url).status_code == 404


def test_a_call_receives_offers_until_the_minute_it_closes(client):
    signed_in(client)
    tender = called(client, opens_on="2026-09-10", closes_at="10:30")
    whole_day = called(client, title="Sin hora")

    def receiving(process) -> bool:
        return send(client, "GET", f"tenders/{process['id']}")["receiving"]

    for day, hour, minute, expected in (
        (9, 23, 59, (False, True)),
        (10, 0, 0, (True, True)),
        (30, 10, 29, (True, True)),
        (30, 10, 30, (False, True)),
        (30, 23, 59, (False, True)),
    ):
        pin(client, date(2026, 9, day), hour, minute)
        assert (receiving(tender), receiving(whole_day)) == expected, (day, hour, minute)
    pin(client, date(2026, 10, 1), 0, 0)
    assert (receiving(tender), receiving(whole_day)) == (False, False)


def test_what_was_typed_wrong_is_corrected(client):
    municipality = signed_in(client)
    tender = called(client)

    changed = send(
        client,
        "PATCH",
        f"tenders/{tender['id']}",
        {
            "title": " Pavimento ",
            "value": "1200000.5",
            "closes_on": "2026-10-04",
            "closes_at": "12:00:30",
            "internal_notes": "Pedir garantía.",
            "reason": "Se prorrogó.",
        },
    )

    assert changed["title"] == "Pavimento"
    assert (changed["value"], changed["closes_on"]) == ("1200000.50", "2026-10-04")
    assert (changed["closes_at"], changed["internal_notes"]) == ("12:00", "Pedir garantía.")
    # An award cannot end up being from before the offers were in.
    award(client, tender, builder(municipality))
    assert refused(client, "PATCH", f"tenders/{tender['id']}", {"closes_on": "2026-10-06"}) == (
        422,
        "validation_error",
        "an award must not be before closes_on.",
    )
    assert refused(client, "PATCH", f"tenders/{tender['id']}", {"currency": "USD"}) == (
        422,
        "validation_error",
        "currency cannot change: there are amounts in it.",
    )
    same = send(client, "PATCH", f"tenders/{tender['id']}", {"currency": "ARS"})
    assert same["currency"] == "ARS"


def test_the_currency_stays_once_there_are_offers(client):
    municipality = signed_in(client)
    tender = called(client)
    assert (
        send(client, "PATCH", f"tenders/{tender['id']}", {"currency": "USD"})["currency"] == "USD"
    )

    offer(client, tender, builder(municipality))

    assert refused(client, "PATCH", f"tenders/{tender['id']}", {"currency": "ARS"})[0] == 422


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"opens_on": "2026-10-01"}, "closes_on must not be before opens_on."),
        ({"closes_on": None, "closes_at": "10:00"}, "closes_at needs closes_on."),
    ],
)
def test_dates_that_make_no_sense_are_refused(client, fields, message):
    signed_in(client)
    body = {"title": "x", "year": 2026, "method": "open", "category": "goods"}
    dates = {"opens_on": "2026-09-01", "closes_on": "2026-09-30"}

    assert refused(client, "POST", "tenders", body | dates | fields) == (
        422,
        "validation_error",
        message,
    )


@pytest.mark.parametrize(
    "fields",
    [
        {"title": " "},
        {"title": "x" * 201},
        {"method": "auction"},
        {"category": "land"},
        {"value": "-1"},
        {"value": "1.005"},
        # Past what a JSON number keeps to the cent.
        {"value": "10000000000000.00"},
        {"currency": "pesos"},
        {"year": 1899},
        {"closes_at": "25:00"},
    ],
)
def test_what_is_not_valid_is_refused(client, fields):
    signed_in(client)
    body = {"title": "x", "year": 2026, "method": "open", "category": "goods"}

    assert refused(client, "POST", "tenders", body | fields)[:2] == (422, "validation_error")


def test_the_largest_amount_is_kept_to_the_cent(client):
    signed_in(client)

    assert new_tender(client, value="9999999999999.99")["value"] == "9999999999999.99"


def test_a_withdrawn_process_does_not_change(client):
    signed_in(client)
    tender = move(client, new_tender(client), "withdrawn", "2026-10-01")

    assert refused(client, "PATCH", f"tenders/{tender['id']}", {"title": "Otro"}) == (
        409,
        "process_state",
        "A withdrawn process does not change.",
    )


def test_a_direct_purchase_already_made_is_one_form(client):
    municipality = signed_in(client)
    actor = builder(municipality)

    made = direct(client, actor, method_rationale="Menor al límite de la ordenanza.")

    assert (made["status"], made["method"]) == ("complete", "direct")
    assert (made["status_since"], made["awarded"]) == ("2026-10-01", "50000.50")
    assert made["method_rationale"] == "Menor al límite de la ordenanza."
    [only] = made["awards"]
    assert (only["status"], only["date"], only["value"]) == ("active", "2026-10-01", "50000.50")
    assert only["supplier"]["name"] == actor.name
    body = {
        "title": "x",
        "year": 2026,
        "category": "goods",
        "supplier": party(actor),
        "value": "1",
        "date": "2026-10-21",
    }
    assert refused(client, "POST", "direct-purchases", body)[1:] == (
        "validation_error",
        "date cannot be in the future.",
    )
    unknown = party(actor) | {"ref": str(uuid.uuid4())}
    body |= {"date": "2026-10-20", "supplier": unknown}
    assert refused(client, "POST", "direct-purchases", body)[1:] == (
        "invalid_reference",
        "supplier does not reference an existing record.",
    )
    assert [row["title"] for row in send(client, "GET", "tenders")["items"]] == [made["title"]]


def test_processes_are_found_by_what_they_are(client):
    municipality = signed_in(client)
    called(client, reference="Licitación 3/2026")
    new_tender(client, title="Cámaras", method="limited", category="goods", year=2025)
    direct(client, builder(municipality), title="Médanos y podas", category="services")

    def titles(**params) -> list[str]:
        response = client.get(f"{BASE}/tenders", params=params)
        assert response.status_code == 200, response.text
        return [row["title"] for row in response.json()["items"]]

    # The latest year first and, in it, the last number.
    everything = ["Médanos y podas", "Pavimento de la calle San Martín", "Cámaras"]
    assert titles() == everything
    assert titles(q="medanos") == ["Médanos y podas"]
    assert titles(q="licitacion 3/2026") == ["Pavimento de la calle San Martín"]
    assert titles(q="calle camaras") == []
    assert titles(year=2025) == ["Cámaras"]
    assert titles(status="active") == ["Pavimento de la calle San Martín"]
    assert titles(method="limited") == ["Cámaras"]
    assert titles(category="services") == ["Médanos y podas"]
    assert titles(limit=1, offset=1) == ["Pavimento de la calle San Martín"]
    listed = client.get(f"{BASE}/tenders", params={"limit": 1}).json()
    assert listed["total"] == 3
    assert listed["items"][0]["suppliers"][0]["name"] == "Constructora del Centro SRL"
    assert client.get(f"{BASE}/tenders", params={"status": "closed"}).status_code == 422


WRITES = (
    ("POST", "tenders"),
    ("POST", "direct-purchases"),
    ("PATCH", "tenders/{id}"),
    ("DELETE", "tenders/{id}"),
    ("POST", "tenders/{id}/moves"),
    ("POST", "tenders/{id}/offers"),
    ("PATCH", "offers/{id}"),
    ("DELETE", "offers/{id}"),
    ("POST", "tenders/{id}/awards"),
    ("PATCH", "awards/{id}"),
    ("POST", "awards/{id}/moves"),
    ("POST", "awards/{id}/contracts"),
    ("PATCH", "contracts/{id}"),
    ("DELETE", "contracts/{id}"),
    ("POST", "contracts/{id}/moves"),
    ("POST", "contracts/{id}/payments"),
    ("PATCH", "payments/{id}"),
    ("DELETE", "payments/{id}"),
    ("POST", "contracts/{id}/milestones"),
    ("PATCH", "milestones/{id}"),
    ("DELETE", "milestones/{id}"),
)
READS = (
    "tenders",
    "tenders/{id}",
    "tenders/{id}/history",
    "tenders/{id}/release.json",
    "settings",
    "summary",
    "export/tenders.csv",
    "export/releases.json",
)


def test_whoever_only_reads_changes_nothing(client):
    signed_in(client, "viewer")

    for method, path in (*WRITES, ("GET", "parties"), ("PUT", "settings")):
        response = client.request(method, f"{BASE}/{path.format(id=uuid.uuid4())}", json={})
        assert response.status_code == 403, path


def test_without_the_dashboard_there_is_nothing(client):
    municipality = signed_in(client)
    tender = new_tender(client)
    make_membership(make_user("leo@noetinger.test"), municipality, grants={"economic": "admin"})
    login(client, "leo@noetinger.test")

    for path in READS:
        assert client.get(f"{BASE}/{path.format(id=tender['id'])}").status_code == 403, path


def test_another_municipality_s_process_does_not_exist(client):
    municipality = signed_in(client)
    actor = builder(municipality)
    tender = called(client)
    offered = offer(client, tender, actor)["offers"][0]
    awarded = award(client, tender, actor)["awards"][0]
    join(client, make_municipality("Saira"), "bea@saira.test", procurement="admin")

    assert send(client, "GET", "tenders") == {"items": [], "total": 0}
    for path in READS[1:4]:
        assert client.get(f"{BASE}/{path.format(id=tender['id'])}").status_code == 404, path
    for method, path, body in (
        ("PATCH", f"tenders/{tender['id']}", {"title": "x"}),
        ("DELETE", f"tenders/{tender['id']}", None),
        ("POST", f"tenders/{tender['id']}/moves", {"status": "complete", "date": "2026-10-10"}),
        ("PATCH", f"offers/{offered['id']}", {"amount": "1"}),
        ("DELETE", f"offers/{offered['id']}", None),
        ("PATCH", f"awards/{awarded['id']}", {"value": "1"}),
        ("POST", f"awards/{awarded['id']}/contracts", {"value": "1"}),
    ):
        assert refused(client, method, path, body)[0] == 404, path
    # Nor may one of its own be given another's supplier.
    body = {"supplier": party(actor), "date": "2026-10-05", "value": "1"}
    assert refused(client, "POST", f"tenders/{called(client)['id']}/awards", body)[1] == (
        "invalid_reference"
    )
