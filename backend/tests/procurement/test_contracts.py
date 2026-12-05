"""Contracts, payments and deliveries."""

from datetime import date

import pytest

from tests.procurement.factories import (
    award,
    builder,
    called,
    contract,
    pin,
    refused,
    send,
    signed_in,
    whole,
)


@pytest.fixture
def awarded(client) -> str:
    """The id of an award in force, of the 5th of October."""
    municipality = signed_in(client)
    return award(client, called(client), builder(municipality))["awards"][0]["id"]


def _only(detail: dict) -> dict:
    [entry] = detail["awards"][0]["contracts"]
    return entry


def test_a_contract_is_in_force_once_it_is_signed(client, awarded):
    unsigned = _only(contract(client, awarded, signed_on=None))
    path = f"contracts/{unsigned['id']}"

    assert (unsigned["status"], unsigned["signed_on"]) == ("pending", None)
    assert unsigned == {
        "id": unsigned["id"],
        "reference": "Contrato 8/2026",
        "description": "",
        "status": "pending",
        "signed_on": None,
        "starts_on": "2026-10-15",
        "ends_on": "2027-03-31",
        "ended_on": None,
        "value": "900000.00",
        "paid": "0.00",
        "payments": [],
        "milestones": [],
    }
    signed = _only(send(client, "PATCH", path, {"signed_on": "2026-10-09", "value": "950000"}))
    assert (signed["status"], signed["signed_on"], signed["value"]) == (
        "active",
        "2026-10-09",
        "950000.00",
    )
    assert refused(client, "PATCH", path, {"signed_on": None}) == (
        422,
        "validation_error",
        "A contract in force needs signed_on.",
    )


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"signed_on": "2026-10-04"}, "signed_on must not be before the award."),
        ({"signed_on": "2026-10-21"}, "signed_on cannot be in the future."),
        ({"starts_on": "2027-04-01"}, "ends_on must not be before starts_on."),
    ],
)
def test_a_contract_s_dates_make_sense(client, awarded, fields, message):
    body = {"value": "1", "ends_on": "2027-03-31"} | fields

    refusal = refused(client, "POST", f"awards/{awarded}/contracts", body)

    assert refusal == (422, "validation_error", message)


def test_only_an_award_in_force_has_contracts(client, awarded):
    cancel = {"status": "cancelled", "date": "2026-10-06"}
    send(client, "POST", f"awards/{awarded}/moves", cancel)

    assert refused(client, "POST", f"awards/{awarded}/contracts", {"value": "1"}) == (
        409,
        "process_state",
        "The award is not in force.",
    )


def test_a_contract_ends_and_may_be_taken_up_again(client, awarded):
    signed = _only(contract(client, awarded))
    path = f"contracts/{signed['id']}/moves"

    def moved(status: str, day: str) -> dict:
        return _only(send(client, "POST", path, {"status": status, "date": day}))

    assert refused(client, "POST", path, {"status": "cancelled", "date": "2026-10-11"})[1:] == (
        "process_state",
        "It cannot go from active to cancelled.",
    )
    for day, message in (
        ("2026-10-09", "date must not be before signed_on."),
        ("2026-10-21", "date cannot be in the future."),
    ):
        refusal = refused(client, "POST", path, {"status": "terminated", "date": day})
        assert refusal[2] == message
    ended = moved("terminated", "2026-10-18")
    assert (ended["status"], ended["ended_on"]) == ("terminated", "2026-10-18")
    again = moved("active", "2026-10-19")
    assert (again["status"], again["ended_on"], again["signed_on"]) == (
        "active",
        None,
        "2026-10-10",
    )


def test_an_unsigned_contract_is_signed_or_cancelled(client, awarded):
    unsigned = _only(contract(client, awarded, signed_on=None))
    path = f"contracts/{unsigned['id']}/moves"
    assert refused(client, "POST", path, {"status": "active", "date": "2026-10-04"})[2] == (
        "date must not be before the award."
    )

    signed = _only(send(client, "POST", path, {"status": "active", "date": "2026-10-07"}))
    assert (signed["status"], signed["signed_on"]) == ("active", "2026-10-07")

    other = contract(client, awarded, signed_on=None, reference="Otro")
    other_id = next(
        entry["id"] for entry in other["awards"][0]["contracts"] if entry["reference"] == "Otro"
    )
    cancel = {"status": "cancelled", "date": "2026-10-08"}
    milestone = {"title": "Entrega", "due_on": "2026-11-01"}
    due = send(client, "POST", f"contracts/{other_id}/milestones", milestone)
    assert refused(client, "POST", f"contracts/{other_id}/moves", cancel) == (
        409,
        "in_use",
        "The contract has deliveries.",
    )
    [entry] = [e for e in due["awards"][0]["contracts"] if e["id"] == other_id]
    send(client, "DELETE", f"milestones/{entry['milestones'][0]['id']}")
    send(client, "POST", f"contracts/{other_id}/moves", cancel)
    for method, path, body in (
        ("PATCH", f"contracts/{other_id}", {"value": "1"}),
        ("POST", f"contracts/{other_id}/milestones", milestone),
    ):
        assert refused(client, method, path, body)[1:] == (
            "process_state",
            "The contract was cancelled.",
        )


def test_a_contract_loaded_by_mistake_is_taken_out(client, awarded):
    signed = _only(contract(client, awarded))
    payment = {"date": "2026-10-16", "amount": "1"}
    paid = _only(send(client, "POST", f"contracts/{signed['id']}/payments", payment))

    assert refused(client, "DELETE", f"contracts/{signed['id']}")[:2] == (409, "in_use")
    send(client, "DELETE", f"payments/{paid['payments'][0]['id']}")
    assert send(client, "DELETE", f"contracts/{signed['id']}")["awards"][0]["contracts"] == []


def test_what_is_paid_adds_up(client):
    tender = whole(client, signed_in(client))
    path = f"contracts/{_only(tender)['id']}/payments"

    more = _only(send(client, "POST", path, {"date": "2026-10-15", "amount": "0.75"}))

    assert more["paid"] == "100001.00"
    assert [(entry["date"], entry["amount"], entry["reference"]) for entry in more["payments"]] == [
        ("2026-10-15", "0.75", ""),
        ("2026-10-16", "100000.25", "Orden de pago 7"),
    ]
    changes = {"amount": "2", "date": "2026-10-17", "reference": "Orden 8"}
    changed = _only(send(client, "PATCH", f"payments/{more['payments'][0]['id']}", changes))
    assert (changed["paid"], changed["payments"][1]["reference"]) == ("100002.25", "Orden 8")
    left = _only(send(client, "DELETE", f"payments/{more['payments'][0]['id']}"))
    assert left["paid"] == "100000.25"


def test_only_what_was_signed_is_paid_and_not_before(client, awarded):
    unsigned = _only(contract(client, awarded, signed_on=None))
    path = f"contracts/{unsigned['id']}"
    payment = {"date": "2026-10-16", "amount": "1"}
    assert refused(client, "POST", f"{path}/payments", payment) == (
        409,
        "process_state",
        "Only a signed contract is paid.",
    )
    send(client, "PATCH", path, {"signed_on": "2026-10-10"})

    for changes, message in (
        ({"date": "2026-10-09"}, "date must not be before signed_on."),
        ({"date": "2026-10-21"}, "date cannot be in the future."),
    ):
        assert refused(client, "POST", f"{path}/payments", payment | changes)[2] == message
    assert refused(client, "POST", f"{path}/payments", payment | {"amount": "0"})[0] == 422
    paid = _only(send(client, "POST", f"{path}/payments", payment))
    assert refused(client, "PATCH", path, {"signed_on": "2026-10-17"}) == (
        422,
        "validation_error",
        "a payment must not be before signed_on.",
    )
    # The last bill often comes after the end.
    send(client, "POST", f"{path}/moves", {"status": "terminated", "date": "2026-10-18"})
    last = _only(send(client, "POST", f"{path}/payments", payment | {"date": "2026-10-19"}))
    assert last["paid"] == "2.00"
    assert refused(client, "PATCH", f"payments/{paid['payments'][0]['id']}", {"amount": None})[
        1
    ] == ("validation_error")


def test_a_delivery_is_late_from_the_day_after(client):
    tender = whole(client, signed_in(client))
    path = f"tenders/{tender['id']}"

    def overdue() -> list[tuple[str, bool]]:
        return [
            (entry["title"], entry["overdue"])
            for entry in _only(send(client, "GET", path))["milestones"]
        ]

    assert overdue() == [("Movimiento de suelos", False), ("Hormigonado", False)]
    pin(client, date(2026, 12, 20))
    assert overdue()[1] == ("Hormigonado", False)
    pin(client, date(2026, 12, 21))
    assert overdue()[1] == ("Hormigonado", True)
    concrete = _only(send(client, "GET", path))["milestones"][1]
    assert refused(client, "PATCH", f"milestones/{concrete['id']}", {"met_on": "2026-12-22"})[
        2
    ] == ("met_on cannot be in the future.")
    met = send(client, "PATCH", f"milestones/{concrete['id']}", {"met_on": "2026-12-21"})
    assert _only(met)["milestones"][1]["met_on"] == "2026-12-21"
    assert overdue()[1] == ("Hormigonado", False)
    # Of a contract that ended, nothing is waited for.
    send(client, "PATCH", f"milestones/{concrete['id']}", {"met_on": None})
    assert overdue()[1] == ("Hormigonado", True)
    contract_id = _only(send(client, "GET", path))["id"]
    ended = {"status": "terminated", "date": "2026-12-21"}
    send(client, "POST", f"contracts/{contract_id}/moves", ended)
    assert overdue()[1] == ("Hormigonado", False)
