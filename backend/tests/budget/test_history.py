"""The history of a line: who changed it, when, how, and every value before and after."""

from datetime import UTC, datetime

from sqlalchemy import delete

from gobernar360.dashboards.budget.models import LineEvent
from gobernar360.platform.models import Membership, User
from tests.budget.factories import (
    BASE,
    areas_of,
    budget_member,
    execute,
    make_budget,
    make_category,
    make_classification,
    make_line,
    signed_in,
)
from tests.factories import admin_session, login
from tests.imports.helpers import API, load, upload


def _events(client, line_id) -> list[dict]:
    response = client.get(f"{BASE}/lines/{line_id}/history", params={"limit": 200})
    assert response.status_code == 200, response.text
    return response.json()["items"]


def _changes(event) -> list[tuple]:
    return [
        (change["field"], change["detail"], change["before"], change["after"])
        for change in event["changes"]
    ]


def _id(client, code, year=2026) -> str:
    [budget] = [row for row in client.get(f"{BASE}/budgets").json() if row["year"] == year]
    lines = client.get(f"{BASE}/budgets/{budget['id']}/lines").json()["items"]
    return next(line["id"] for line in lines if line["code"] == code)


def test_correcting_amounts_says_who_when_and_each_value_before_and_after(client):
    line = make_line(make_budget(signed_in(client)), approved="123456.00")
    execute(line, 2, committed="50.00", paid="7.00")
    before = datetime.now(UTC)

    client.put(
        f"{BASE}/lines/{line.id}/amounts",
        json={
            "approved": "1234.56",
            "months": {"3": {"paid": "1"}, "2": {"committed": "5", "paid": None}},
        },
    )

    [event] = _events(client, line.id)
    assert (event["author"], event["source"], event["file_name"], event["created"]) == (
        "Ana",
        "manual",
        "",
        False,
    )
    assert before <= datetime.fromisoformat(event["happened_at"]) <= datetime.now(UTC)
    # One entry for the whole correction, month by month.
    assert _changes(event) == [
        ("approved", "", "123456.00", "1234.56"),
        ("committed", "2", "50.00", "5.00"),
        ("paid", "2", "7.00", None),
        ("paid", "3", None, "1.00"),
    ]


def test_a_correction_keeps_the_reason_given(client):
    line = make_line(make_budget(signed_in(client)), approved="10.00")
    url = f"{BASE}/lines/{line.id}"

    client.put(f"{url}/amounts", json={"approved": "1", "reason": " Error de coma "})
    client.patch(url, json={"name": "Otro", "reason": "Mal escrito"})
    client.put(f"{url}/amounts", json={"approved": "2"})
    # Without a change there is nothing to explain.
    client.put(f"{url}/amounts", json={"approved": "2", "reason": "x"})
    client.patch(url, json={"reason": "x"})

    assert [event["reason"] for event in _events(client, line.id)] == [
        "",
        "Mal escrito",
        "Error de coma",
    ]
    too_long = {"approved": "3", "reason": "x" * 301}
    assert client.put(f"{url}/amounts", json=too_long).status_code == 422


def test_saving_a_line_as_it_was_leaves_no_entry(client):
    municipality = signed_in(client)
    [works] = areas_of(municipality, "Obras")
    line = make_line(make_budget(municipality), "1", "Uno", "10.00", categories=[works])
    execute(line, 1, paid="5.00")

    url = f"{BASE}/lines/{line.id}"
    client.put(f"{url}/amounts", json={"approved": "10", "months": {"1": {"paid": "5.00"}}})
    client.put(f"{url}/amounts", json={})
    client.patch(url, json={"name": "Uno", "approved": "10", "category_ids": [str(works.id)]})

    assert _events(client, line.id) == []


def test_a_refused_correction_leaves_no_entry(client):
    line = make_line(make_budget(signed_in(client)))

    body = {"approved": "5", "months": {"12": {"paid": "1"}}}
    assert client.put(f"{BASE}/lines/{line.id}/amounts", json=body).status_code == 422

    assert _events(client, line.id) == []


def test_a_line_s_history_begins_with_how_it_was_and_follows_its_data(client):
    municipality = signed_in(client)
    works, health = areas_of(municipality, "Obras", "Salud")
    source = make_category(
        make_classification(municipality, "Fuente", "funding", position=1), "Propios", ""
    )
    budget = make_budget(municipality)
    body = {"budget_id": str(budget.id), "kind": "expense", "code": "1", "name": "Uno"}

    line = client.post(
        f"{BASE}/lines", json=body | {"approved": "10.5", "category_ids": [str(works.id)]}
    ).json()
    client.patch(
        f"{BASE}/lines/{line['id']}",
        json={"code": "2", "category_ids": [str(health.id), str(source.id)]},
    )

    edited, created = _events(client, line["id"])
    assert (created["created"], edited["created"]) == (True, False)
    assert _changes(created) == [
        ("code", "", None, "1"),
        ("name", "", None, "Uno"),
        ("approved", "", None, "10.50"),
        ("category", "Área", None, "01 Obras"),
    ]
    assert _changes(edited) == [
        ("code", "", "1", "2"),
        ("category", "Fuente", None, "Propios"),
        ("category", "Área", "01 Obras", "02 Salud"),
    ]


def test_modifications_are_part_of_the_history(client):
    line = make_line(make_budget(signed_in(client)))
    first = {"date": "2026-04-15", "amount": "200", "reference": "Decreto 31"}
    second = {"date": "2026-05-01", "amount": "-20.5"}

    added = client.post(f"{BASE}/lines/{line.id}/modifications", json=first).json()
    url = f"{BASE}/modifications/{added['modifications'][0]['id']}"
    client.put(url, json=first)
    client.put(url, json=second)
    client.delete(url)

    before, after = "2026-04-15 | 200.00 | Decreto 31", "2026-05-01 | -20.50 | "
    assert [_changes(event) for event in reversed(_events(client, line.id))] == [
        [("modification", "", None, before)],
        [("modification", "", before, after)],
        [("modification", "", after, None)],
    ]


def test_a_file_is_part_of_the_history_of_each_line_it_touches(client):
    municipality = signed_in(client, "admin")
    works, _ = areas_of(municipality, "Obras", "Salud")
    line = make_line(make_budget(municipality), "1", "Uno", "10.00", categories=[works])
    execute(line, 1, committed="4.00")
    untouched = make_line(make_budget(municipality, 2025), "1")

    load(
        client,
        "lines",
        "Partida;Detalle;Importe;Cód. área\n1;Uno bis;12;02\n2;Dos;1.234,56;07\n",
    )
    load(client, "execution", "Partida;Mes;Comprometido;Pagado\n1;2;3;1\n1;1;5;\n")

    execution, lines = _events(client, line.id)
    assert (lines["author"], lines["source"], lines["file_name"], lines["created"]) == (
        "Ana",
        "import",
        "archivo.csv",
        False,
    )
    assert _changes(lines) == [
        ("name", "", "Uno", "Uno bis"),
        ("approved", "", "10.00", "12.00"),
        ("category", "Área", "01 Obras", "02 Salud"),
    ]
    assert _changes(execution) == [
        ("committed", "1", "4.00", "5.00"),
        ("committed", "2", None, "3.00"),
        ("paid", "2", None, "1.00"),
    ]
    [new] = _events(client, _id(client, "2"))
    assert new["created"] is True
    assert _changes(new) == [
        ("code", "", None, "2"),
        ("name", "", None, "Dos"),
        ("approved", "", None, "1234.56"),
        # Without a name, the area took its code.
        ("category", "Área", None, "07 07"),
    ]
    assert _events(client, untouched.id) == []


def test_undoing_a_file_adds_to_the_history_instead_of_erasing_it(client):
    municipality = signed_in(client, "admin")
    [works] = areas_of(municipality, "Obras")
    line = make_line(make_budget(municipality), "1", "Uno", "10.00", categories=[works])
    execute(line, 1, committed="4.00")
    files = [
        load(
            client,
            "lines",
            "Partida;Detalle;Importe;Cód. área;Área\n1;Uno;12;07;Cultura\n2;b;1;;\n",
        ),
        load(client, "execution", "Partida;Mes;Comprometido\n1;1;5\n1;2;6\n"),
    ]
    created = _id(client, "2")

    for done in reversed(files):
        assert client.post(f"{API}/{done['id']}/undo").status_code == 200

    undone_lines, undone_execution, *loaded = _events(client, line.id)
    assert [event["source"] for event in loaded] == ["import", "import"]
    assert (undone_lines["source"], undone_lines["file_name"]) == ("undo", "archivo.csv")
    assert _changes(undone_execution) == [
        ("committed", "1", "5.00", "4.00"),
        ("committed", "2", "6.00", None),
    ]
    # The area the file had brought is gone, and still has its name here.
    assert _changes(undone_lines) == [
        ("approved", "", "12.00", "10.00"),
        ("category", "Área", "07 Cultura", "01 Obras"),
    ]
    # A line the file had created went with it.
    assert client.get(f"{BASE}/lines/{created}/history").status_code == 404


def test_the_same_file_again_adds_nothing(client):
    line = make_line(make_budget(signed_in(client)), "1", "Uno", "10.00")
    content = "Partida;Mes;Pagado\n1;1;5\n"
    load(client, "execution", content)

    assert upload(client, "execution", content)["preview"]["counts"]["skipped"] == 1
    assert len(_events(client, line.id)) == 1


def test_the_history_is_read_by_pages_and_by_whoever_sees_the_budget(client):
    municipality = signed_in(client)
    line = make_line(make_budget(municipality), approved="0.00")
    for amount in range(1, 4):
        client.put(f"{BASE}/lines/{line.id}/amounts", json={"approved": str(amount)})
    budget_member("viewer", "leo@noetinger.test", municipality)
    login(client, "leo@noetinger.test")

    page = client.get(f"{BASE}/lines/{line.id}/history", params={"limit": 1, "offset": 1}).json()

    assert page["total"] == 3
    assert _changes(page["items"][0]) == [("approved", "", "1.00", "2.00")]


def test_the_author_s_name_stays_when_the_account_goes(client):
    line = make_line(make_budget(signed_in(client)))
    client.put(f"{BASE}/lines/{line.id}/amounts", json={"approved": "5"})
    municipality_id = line.municipality_id
    with admin_session() as session, session.begin():
        session.execute(delete(Membership).where(Membership.municipality_id == municipality_id))
        session.execute(delete(User).where(User.email == "ana@noetinger.test"))
        event = session.query(LineEvent).one()
        assert (event.author, event.user_id) == ("Ana", None)
