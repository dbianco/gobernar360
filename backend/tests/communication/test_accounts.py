"""Accounts of the municipality and of the mayor."""

from tests.communication.factories import BASE, make_account, make_post, member
from tests.contract import check_trace

NEW = {"network": "instagram", "kind": "mayor", "label": "Intendente", "active": True}


def test_an_administrator_makes_corrects_and_deletes_an_account(client):
    member(client, "admin")

    made = client.post(f"{BASE}/accounts", json=NEW)

    assert made.status_code == 201, made.text
    account = made.json()
    assert account == {"id": account["id"], **NEW, "uses": 0}
    fixed = client.put(f"{BASE}/accounts/{account['id']}", json=NEW | {"label": "Intendente Pérez"})
    assert fixed.json()["label"] == "Intendente Pérez"
    assert client.delete(f"{BASE}/accounts/{account['id']}").status_code == 204
    assert client.get(f"{BASE}/accounts").json() == []


def test_a_viewer_reads_accounts_and_cannot_write(client):
    municipality = member(client, "viewer")
    account = make_account(municipality)

    assert [a["id"] for a in client.get(f"{BASE}/accounts").json()] == [str(account.id)]
    assert client.post(f"{BASE}/accounts", json=NEW).status_code == 403
    assert client.put(f"{BASE}/accounts/{account.id}", json=NEW).status_code == 403
    assert client.delete(f"{BASE}/accounts/{account.id}").status_code == 403


def test_an_editor_cannot_touch_accounts(client):
    municipality = member(client, "editor")
    account = make_account(municipality)

    assert client.post(f"{BASE}/accounts", json=NEW).status_code == 403
    assert client.delete(f"{BASE}/accounts/{account.id}").status_code == 403


def test_an_account_with_posts_cannot_be_deleted(client):
    from datetime import date

    municipality = member(client, "admin")
    account = make_account(municipality)
    make_post(municipality, account, published_on=date(2026, 6, 1))

    listed = client.get(f"{BASE}/accounts").json()
    refused = client.delete(f"{BASE}/accounts/{account.id}")

    assert listed[0]["uses"] == 1
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "in_use"


def test_an_unknown_network_or_kind_is_refused(client):
    member(client, "admin")

    assert client.post(f"{BASE}/accounts", json=NEW | {"network": "myspace"}).status_code == 422
    assert client.post(f"{BASE}/accounts", json=NEW | {"kind": "other"}).status_code == 422
    assert client.post(f"{BASE}/accounts", json=NEW | {"label": ""}).status_code == 422


def test_accounts_of_another_municipality_are_not_seen(client):
    from tests.factories import make_municipality

    other = make_municipality("Otra")
    make_account(other, label="Ajena")
    member(client, "admin")

    assert client.get(f"{BASE}/accounts").json() == []


def test_accounts_leave_a_trail(client):
    member(client, "admin")
    check_trace(client, "POST", f"{BASE}/accounts", NEW, "create")
