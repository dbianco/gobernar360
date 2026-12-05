"""Offers and awards: what each needs, and who may know of them before there is a winner."""

import uuid

import pytest

from tests.economic.factories import make_actor
from tests.factories import make_municipality
from tests.procurement.factories import (
    BASE,
    BUILDER,
    PERSON_CUIT,
    SUPPLIES_CUIT,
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
    refused,
    send,
    signed_in,
)


def _detail(client, tender) -> dict:
    return send(client, "GET", f"tenders/{tender['id']}")


# Offers


def test_offers_are_loaded_corrected_and_taken_out(client):
    municipality = signed_in(client)
    winner, other = builder(municipality), builder(municipality, "Obras SA", SUPPLIES_CUIT)
    without_price = builder(municipality, "Estudio Norte SRL", "30700000008")
    tender = called(client)

    offer(client, tender, other, "950000", notes="Falta la garantía.")
    offer(client, tender, without_price, None)
    detail = offer(client, tender, winner, "900000.5", received_on="2026-09-30")

    # The cheapest first; what has no single price, last.
    assert [
        (entry["tenderer"]["name"], entry["amount"], entry["status"], entry["notes"])
        for entry in detail["offers"]
    ] == [
        (BUILDER, "900000.50", "valid", ""),
        ("Obras SA", "950000.00", "valid", "Falta la garantía."),
        ("Estudio Norte SRL", None, "valid", ""),
    ]
    first, second, third = detail["offers"]
    assert first["received_on"] == "2026-09-30"
    changes = {"amount": "960000.00", "status": "disqualified", "notes": "Fuera de término."}
    changed = send(client, "PATCH", f"offers/{second['id']}", changes)
    assert {key: changed["offers"][1][key] for key in changes} == changes
    left = send(client, "DELETE", f"offers/{third['id']}")
    assert [entry["id"] for entry in left["offers"]] == [first["id"], second["id"]]


def test_an_offer_needs_a_call_under_way_and_its_own_tenderer(client):
    municipality = signed_in(client)
    actor = builder(municipality)
    planning = new_tender(client)
    tender = called(client)
    body = {"tenderer": party(actor), "received_on": "2026-09-10"}
    path = f"tenders/{tender['id']}/offers"

    assert refused(client, "POST", f"tenders/{planning['id']}/offers", body) == (
        409,
        "process_state",
        "The process is not under way.",
    )
    assert refused(client, "POST", path, body | {"received_on": "2026-10-21"})[2] == (
        "received_on cannot be in the future."
    )
    assert refused(client, "POST", path, body | {"received_on": "2026-08-31"})[2] == (
        "received_on must not be before opens_on."
    )
    unknown = party(actor) | {"ref": str(uuid.uuid4())}
    for tenderer in (unknown, party(actor) | {"ref": "x"}, unknown | {"kind": "person"}):
        assert refused(client, "POST", path, body | {"tenderer": tenderer}) == (
            422,
            "invalid_reference",
            "tenderer does not reference an existing record.",
        )
    send(client, "POST", path, body)
    assert refused(client, "POST", path, body) == (
        409,
        "offer_exists",
        "They already made an offer.",
    )
    move(client, tender, "unsuccessful", "2026-10-01")
    offered = _detail(client, tender)["offers"][0]
    for method in ("PATCH", "DELETE"):
        assert refused(client, method, f"offers/{offered['id']}", {"notes": "x"})[1] == (
            "process_state"
        )


def test_the_offer_that_won_stays(client):
    municipality = signed_in(client)
    actor = builder(municipality)
    tender = called(client)
    offered = offer(client, tender, actor)["offers"][0]
    award(client, tender, actor, status="pending")
    path = f"offers/{offered['id']}"

    for method, body in (("DELETE", None), ("PATCH", {"status": "withdrawn"})):
        assert refused(client, method, path, body) == (409, "in_use", "The offer was awarded.")
    # Its price can still be corrected.
    assert send(client, "PATCH", path, {"amount": "1"})["offers"][0]["amount"] == "1.00"


# Awards


def test_a_process_is_awarded_whole_or_in_parts(client):
    municipality = signed_in(client)
    first, second = builder(municipality), builder(municipality, "Obras SA", SUPPLIES_CUIT)
    tender = called(client)

    award(client, tender, first, "600000", description="Renglones 1 a 4")
    done = award(
        client, tender, second, "300000.5", date="2026-10-06", description="5", completes=True
    )

    assert [(entry["description"], entry["value"], entry["date"]) for entry in done["awards"]] == [
        ("Renglones 1 a 4", "600000.00", "2026-10-05"),
        ("5", "300000.50", "2026-10-06"),
    ]
    assert done["awarded"] == "900000.50"
    assert [supplier["name"] for supplier in done["suppliers"]] == [BUILDER, "Obras SA"]
    assert (done["status"], done["status_since"]) == ("complete", "2026-10-06")


def test_nobody_wins_before_the_offers_are_in(client):
    municipality = signed_in(client)
    actor = builder(municipality)
    planning, tender = new_tender(client), called(client)
    body = {"supplier": party(actor), "date": "2026-09-30", "value": "1"}
    path = f"tenders/{tender['id']}/awards"

    assert refused(client, "POST", f"tenders/{planning['id']}/awards", body)[1:] == (
        "process_state",
        "The process is not under way.",
    )
    for day, message in (
        ("2026-09-29", "date must not be before closes_on."),
        ("2026-08-31", "date must not be before opens_on."),
        ("2026-10-21", "date cannot be in the future."),
    ):
        refusal = refused(client, "POST", path, body | {"date": day})
        assert refusal == (422, "validation_error", message)
    assert send(client, "POST", path, body)["awards"][0]["date"] == "2026-09-30"


def test_with_offers_one_of_the_valid_ones_wins(client):
    municipality = signed_in(client)
    out, other = builder(municipality), builder(municipality, "Obras SA", SUPPLIES_CUIT)
    tender = called(client)
    offer(client, tender, out, status="disqualified")
    path = f"tenders/{tender['id']}/awards"
    body = {"date": "2026-10-05", "value": "1"}

    for actor in (out, other):
        assert refused(client, "POST", path, body | {"supplier": party(actor)}) == (
            422,
            "validation_error",
            "supplier did not make a valid offer.",
        )
    offer(client, tender, other)
    assert award(client, tender, other)["awarded"] == "900000.00"


def test_a_proposal_is_confirmed_or_comes_to_nothing(client):
    municipality = signed_in(client)
    actor = builder(municipality)
    tender = called(client)
    first = award(client, tender, actor, status="pending", date="2026-10-02")
    second = award(client, tender, actor, "800000", status="pending")
    # Nothing is awarded yet.
    assert (second["awarded"], second["suppliers"]) == (None, [])
    ids = [entry["id"] for entry in second["awards"]]
    assert first["awards"][0]["id"] == ids[0]

    move_to = {"status": "active", "date": "2026-10-08", "reason": "Sin impugnaciones."}
    confirmed = send(client, "POST", f"awards/{ids[0]}/moves", move_to)
    dropped = send(
        client, "POST", f"awards/{ids[1]}/moves", {"status": "unsuccessful", "date": "2026-10-09"}
    )

    assert confirmed["awarded"] == "900000.00"
    by_id = {entry["id"]: entry for entry in dropped["awards"]}
    assert (by_id[ids[0]]["status"], by_id[ids[0]]["date"]) == ("active", "2026-10-08")
    assert (by_id[ids[1]]["status"], by_id[ids[1]]["ended_on"]) == ("unsuccessful", "2026-10-09")
    assert refused(
        client, "POST", f"awards/{ids[1]}/moves", {"status": "active", "date": "2026-10-10"}
    ) == (409, "process_state", "It cannot go from unsuccessful to active.")
    assert refused(client, "PATCH", f"awards/{ids[1]}", {"value": "1"}) == (
        409,
        "process_state",
        "The award is no longer in force.",
    )


def test_an_award_is_cancelled_while_nothing_hangs_from_it(client):
    municipality = signed_in(client)
    tender = called(client)
    [made] = award(client, tender, builder(municipality))["awards"]
    path = f"awards/{made['id']}/moves"
    cancel = {"status": "cancelled", "date": "2026-10-12"}
    signed = contract(client, made["id"], signed_on=None)["awards"][0]["contracts"][0]

    assert refused(client, "POST", path, cancel) == (409, "in_use", "The award has a contract.")
    send(client, "POST", f"contracts/{signed['id']}/moves", cancel)
    assert refused(client, "POST", path, cancel | {"date": "2026-10-04"})[2] == (
        "date must not be before the award."
    )
    assert refused(client, "POST", path, cancel | {"date": "2026-10-21"})[2] == (
        "date cannot be in the future."
    )
    after = send(client, "POST", path, cancel)

    assert (after["awards"][0]["status"], after["awards"][0]["ended_on"]) == (
        "cancelled",
        "2026-10-12",
    )
    assert (after["awarded"], after["suppliers"]) == (None, [])
    # It may then end without one.
    assert move(client, tender, "unsuccessful", "2026-10-13")["status"] == "unsuccessful"


def test_a_finished_process_is_opened_before_its_award_is_cancelled(client):
    municipality = signed_in(client)
    made = direct(client, builder(municipality))
    path = f"awards/{made['awards'][0]['id']}/moves"
    cancel = {"status": "cancelled", "date": "2026-10-12"}

    assert refused(client, "POST", path, cancel)[1:] == (
        "process_state",
        "The process is not under way.",
    )
    move(client, made, "active", "2026-10-12")
    assert send(client, "POST", path, cancel)["awards"][0]["status"] == "cancelled"


def test_an_award_is_corrected(client):
    municipality = signed_in(client)
    tender = called(client)
    [made] = award(client, tender, builder(municipality))["awards"]
    path = f"awards/{made['id']}"

    changed = send(
        client, "PATCH", path, {"value": "1", "date": "2026-10-01", "description": "Todo"}
    )["awards"][0]

    assert (changed["value"], changed["date"], changed["description"]) == (
        "1.00",
        "2026-10-01",
        "Todo",
    )
    contract(client, made["id"], signed_on="2026-10-03")
    assert refused(client, "PATCH", path, {"date": "2026-10-04"}) == (
        422,
        "validation_error",
        "signed_on must not be before date.",
    )
    assert refused(client, "PATCH", path, {"date": "2026-09-29"})[2] == (
        "date must not be before closes_on."
    )
    assert refused(client, "PATCH", path, {"supplier": None})[1] == "validation_error"


# Who knows what, and since when


@pytest.fixture
def competing(client):
    """A process with two offers and a proposed award, written by an editor."""
    municipality = signed_in(client)
    winner, loser = builder(municipality), builder(municipality, "Obras SA", SUPPLIES_CUIT)
    tender = called(client, internal_notes="Conviene la más barata.")
    offer(client, tender, loser, "950000", notes="Cara.")
    offer(client, tender, winner)
    award(client, tender, winner, status="pending")
    return municipality, tender, winner


def _told(client, tender) -> str:
    """Everything a reader can get of the process, together."""
    paths = (
        f"tenders/{tender['id']}",
        f"tenders/{tender['id']}/history",
        f"tenders/{tender['id']}/release.json",
        "tenders",
        "summary",
        "export/tenders.csv",
        "export/releases.json",
    )
    responses = [client.get(f"{BASE}/{path}") for path in paths]
    assert [response.status_code for response in responses] == [200] * len(paths)
    return "".join(response.text for response in responses)


SECRETS = (BUILDER, "Obras SA", "950000", "900000", "30711111118", "Cara.", "Conviene")


def test_who_competes_is_reserved_until_there_is_an_award(client, competing):
    municipality, tender, _ = competing
    editor = _detail(client, tender)
    assert (len(editor["offers"]), len(editor["awards"])) == (2, 1)

    join(client, municipality, "leo@noetinger.test", procurement="viewer", economic="admin")

    reader = _detail(client, tender)
    assert (reader["offers"], reader["awards"]) == (None, [])
    assert (reader["awarded"], reader["suppliers"]) == (None, [])
    assert reader["internal_notes"] is None
    told = _told(client, tender)
    assert [secret for secret in SECRETS if secret in told] == []
    # Not even how many there are.
    assert "numberOfTenderers" not in told


def test_from_the_award_on_the_offers_are_for_everybody(client, competing):
    municipality, tender, _ = competing
    [proposal] = _detail(client, tender)["awards"]
    move_to = {"status": "active", "date": "2026-10-08"}
    send(client, "POST", f"awards/{proposal['id']}/moves", move_to)
    join(client, municipality, "leo@noetinger.test", procurement="viewer")

    reader = _detail(client, tender)

    assert [
        (entry["tenderer"]["name"], entry["amount"], entry["notes"]) for entry in reader["offers"]
    ] == [(BUILDER, "900000.00", None), ("Obras SA", "950000.00", None)]
    assert reader["awarded"] == "900000.00"
    # What is internal stays so.
    told = _told(client, tender)
    assert [secret for secret in ("Cara.", "Conviene") if secret in told] == []


def test_an_award_that_was_cancelled_reserves_the_offers_again(client, competing):
    municipality, tender, _ = competing
    path = f"awards/{_detail(client, tender)['awards'][0]['id']}/moves"
    send(client, "POST", path, {"status": "active", "date": "2026-10-08"})
    send(client, "POST", path, {"status": "cancelled", "date": "2026-10-09"})
    join(client, municipality, "leo@noetinger.test", procurement="viewer")

    reader = _detail(client, tender)

    assert reader["offers"] is None
    # That there was one was already known.
    assert [(entry["status"], entry["supplier"]["name"]) for entry in reader["awards"]] == [
        ("cancelled", BUILDER)
    ]


def test_a_person_is_known_as_far_as_the_registry_allows(client):
    municipality = signed_in(client)
    person = builder(municipality, "Tornería Giménez", PERSON_CUIT)
    made = direct(client, person)
    assert made["suppliers"] == [
        {
            "access": "visible",
            "dashboard_key": "economic",
            "kind": "actor",
            "ref": str(person.id),
            "name": "Tornería Giménez",
            "tax_id": PERSON_CUIT,
            "is_organisation": False,
            "path": f"/d/economic/actors/{person.id}",
        }
    ]
    company = builder(municipality)
    direct(client, company, title="Cemento")

    join(client, municipality, "leo@noetinger.test", procurement="admin")

    named, unnamed = send(client, "GET", "tenders")["items"]
    # A company is named to whoever sees the purchase; only its page is not theirs to open.
    assert named["suppliers"][0]["name"] == BUILDER
    assert (named["suppliers"][0]["tax_id"], named["suppliers"][0]["path"]) == (
        "30711111118",
        None,
    )
    assert unnamed["suppliers"] == [
        {
            "access": "restricted",
            "dashboard_key": "economic",
            "kind": "actor",
            "ref": None,
            "name": None,
            "tax_id": None,
            "is_organisation": None,
            "path": None,
        }
    ]
    told = _told(client, made)
    assert [secret for secret in ("Giménez", PERSON_CUIT, str(person.id)) if secret in told] == []


def test_suppliers_are_searched_by_name_or_cuit(client):
    municipality = signed_in(client)
    company = builder(municipality, "Metalúrgica Noetinger S.R.L.")
    person = builder(municipality, "Tornería Giménez", PERSON_CUIT)
    unknown = make_actor(municipality, "Almacén Don Pepe")
    builder(make_municipality("Saira"), "Metalúrgica de otro lado")

    def found(q="", **params) -> list[str]:
        response = client.get(f"{BASE}/parties", params={"q": q} | params)
        assert response.status_code == 200
        return [entry["name"] for entry in response.json()]

    assert found() == [unknown.name, company.name, person.name]
    assert found(limit=1) == [unknown.name]
    assert found("metalurgica") == [company.name]
    assert found("30-71111111-8") == [company.name]
    assert found("20288888883") == [person.name]
    # Whoever may not open the registry finds organisations, and cannot choose anybody else.
    join(client, municipality, "carla@noetinger.test", procurement="editor")
    assert found() == found("metal") == [company.name]
    assert found("Giménez") == found("20288888883") == []
    body = {"tenderer": party(person), "received_on": "2026-09-10"}
    tender = called(client)
    for actor in (person, unknown):
        body["tenderer"] = party(actor)
        assert refused(client, "POST", f"tenders/{tender['id']}/offers", body)[1] == (
            "invalid_reference"
        )
    assert offer(client, tender, company)["offers"][0]["tenderer"]["name"] == company.name


def test_without_a_registry_of_organisations_there_is_nobody_to_choose(client):
    from tests.factories import login, make_membership, make_user
    from tests.procurement.factories import EMAIL, pin

    municipality = make_municipality()
    make_membership(make_user(EMAIL), municipality, grants={"procurement": "editor"})
    login(client, EMAIL)
    pin(client)
    actor = builder(municipality)

    assert send(client, "GET", "parties") == []
    body = {"supplier": party(actor), "date": "2026-10-05", "value": "1"}
    path = f"tenders/{called(client)['id']}/awards"
    assert refused(client, "POST", path, body)[1] == "invalid_reference"


def test_who_sold_something_stays_in_the_registry(client):
    municipality = signed_in(client, economic="editor")
    supplier, tenderer = builder(municipality), builder(municipality, "Obras SA", SUPPLIES_CUIT)
    free = make_actor(municipality, "Otro")
    direct(client, supplier)
    offer(client, called(client), tenderer)
    economic = "/api/dashboards/economic/actors"

    for actor in (supplier, tenderer):
        response = client.delete(f"{economic}/{actor.id}")
        assert (response.status_code, response.json()["error"]["code"]) == (409, "in_use")
    assert client.delete(f"{economic}/{free.id}").status_code == 204
    # Its new name is the one shown.
    assert client.patch(f"{economic}/{supplier.id}", json={"name": "Nuevo SRL"}).status_code == 200
    [row] = send(client, "GET", "tenders?q=toner")["items"]
    assert row["suppliers"][0]["name"] == "Nuevo SRL"
