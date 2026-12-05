"""Builders for the purchases dashboard. Processes are made through the API, as people do it:
what each step needs of the others is what there is to test."""

from datetime import date, datetime

from gobernar360.platform.clock import LOCAL_TIMEZONE, get_now, get_today
from gobernar360.platform.models import Municipality
from tests.economic.factories import make_actor
from tests.factories import login, make_membership, make_municipality, make_user

BASE = "/api/dashboards/procurement"
EMAIL = "ana@noetinger.test"
TODAY = date(2026, 10, 20)
BUILDER = "Constructora del Centro SRL"
# CUITs with their right check digit: the first two are companies, the third a person.
BUILDER_CUIT, SUPPLIES_CUIT, PERSON_CUIT = "30711111118", "33722222229", "20288888883"


def pin(client, day: date = TODAY, hour: int = 9, minute: int = 0) -> None:
    """Make it that moment for the API."""
    moment = datetime(day.year, day.month, day.day, hour, minute, tzinfo=LOCAL_TIMEZONE)
    client.app.dependency_overrides[get_today] = lambda: day
    client.app.dependency_overrides[get_now] = lambda: moment


def join(
    client, municipality: Municipality, email: str = EMAIL, admin: bool = False, **grants: str
) -> None:
    """Sign in somebody new with those levels, on a fixed day. Both dashboards are enabled."""
    make_membership(
        make_user(email),
        municipality,
        admin=admin,
        grants=grants,
        enable=["procurement", "economic", *grants],
    )
    login(client, email)
    pin(client)


def signed_in(client, level: str = "editor", economic: str | None = "viewer") -> Municipality:
    """A member of a new municipality."""
    municipality = make_municipality()
    grants = {"procurement": level} | ({"economic": economic} if economic else {})
    join(client, municipality, **grants)
    return municipality


def party(actor) -> dict[str, str]:
    return {"dashboard_key": "economic", "kind": "actor", "ref": str(actor.id)}


def builder(municipality, name: str = BUILDER, cuit: str = BUILDER_CUIT, **fields):
    return make_actor(municipality, name, cuit=cuit, **fields)


def send(client, method: str, path: str, body: dict | None = None, status: int | None = None):
    """A request that must go well, or with the status said."""
    response = client.request(method, f"{BASE}/{path}", json=body)
    expected = {status} if status else {200, 201, 204}
    assert response.status_code in expected, (path, response.status_code, response.text)
    return response.json() if response.content else None


def refused(client, method: str, path: str, body: dict | None = None) -> tuple[int, str, str]:
    response = client.request(method, f"{BASE}/{path}", json=body)
    assert response.status_code >= 400, response.text
    error = response.json()["error"]
    return response.status_code, error["code"], error["message"]


def new_tender(client, **fields) -> dict:
    body = {
        "title": "Pavimento de la calle San Martín",
        "year": 2026,
        "method": "open",
        "category": "works",
        "value": "1000000",
        "opens_on": "2026-09-01",
        "closes_on": "2026-09-30",
    }
    return send(client, "POST", "tenders", body | fields)


def move(client, tender: dict, status: str, day: str, **fields) -> dict:
    body = {"status": status, "date": day} | fields
    return send(client, "POST", f"tenders/{tender['id']}/moves", body)


def called(client, **fields) -> dict:
    """A process that calls for offers since the 1st of September."""
    return move(client, new_tender(client, **fields), "active", "2026-09-01")


def offer(client, tender: dict, actor, amount: str | None = "900000", **fields) -> dict:
    body = {"tenderer": party(actor), "received_on": "2026-09-20", "amount": amount} | fields
    return send(client, "POST", f"tenders/{tender['id']}/offers", body)


def award(client, tender: dict, actor, value: str = "900000", **fields) -> dict:
    body = {"supplier": party(actor), "date": "2026-10-05", "value": value} | fields
    return send(client, "POST", f"tenders/{tender['id']}/awards", body)


def contract(client, award_id: str, **fields) -> dict:
    body = {
        "reference": "Contrato 8/2026",
        "signed_on": "2026-10-10",
        "starts_on": "2026-10-15",
        "ends_on": "2027-03-31",
        "value": "900000",
    }
    return send(client, "POST", f"awards/{award_id}/contracts", body | fields)


def direct(client, actor, **fields) -> dict:
    body = {
        "title": "Toner para impresoras",
        "year": 2026,
        "category": "goods",
        "date": "2026-10-01",
        "supplier": party(actor),
        "value": "50000.50",
    }
    return send(client, "POST", "direct-purchases", body | fields)


def whole(client, municipality, **fields) -> dict:
    """A process with all that one can have: two offers, an award, its contract, a payment and
    two deliveries."""
    winner = builder(municipality)
    loser = builder(municipality, "Obras del Sur SA", SUPPLIES_CUIT)
    tender = called(client, **fields)
    offer(client, tender, loser, "950000", notes="Sin plan de trabajo.")
    offer(client, tender, winner, "900000")
    tender = award(client, tender, winner, completes=True)
    tender = contract(client, tender["awards"][0]["id"])
    contract_id = tender["awards"][0]["contracts"][0]["id"]
    payment = {"date": "2026-10-16", "amount": "100000.25", "reference": "Orden de pago 7"}
    send(client, "POST", f"contracts/{contract_id}/payments", payment)
    for title, due_on, met_on in (
        ("Movimiento de suelos", "2026-10-18", "2026-10-17"),
        ("Hormigonado", "2026-12-20", None),
    ):
        body = {"title": title, "due_on": due_on, "met_on": met_on}
        send(client, "POST", f"contracts/{contract_id}/milestones", body)
    return send(client, "GET", f"tenders/{tender['id']}")
