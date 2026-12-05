"""Every process as open contracting data, valid against the official schema of OCDS 1.1.5."""

import json
import re
from datetime import date

from gobernar360.core.config import get_settings
from tests.budget.factories import make_budget, make_line
from tests.factories import login
from tests.procurement.factories import (
    BASE,
    BUILDER,
    BUILDER_CUIT,
    EMAIL,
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
    pin,
    refused,
    send,
    signed_in,
    whole,
)
from tests.procurement.ocds_schema import assert_package, assert_release, problems
from tests.projects.factories import (
    make_axis,
    make_department,
    make_project,
    make_term,
)


def _release(client, tender) -> dict:
    response = client.get(f"{BASE}/tenders/{tender['id']}/release.json")
    assert response.status_code == 200, response.text
    release = response.json()
    assert_release(release)
    return release


def test_the_schema_notices_what_is_wrong():
    """So that the other tests mean something."""
    release = {"ocid": "x", "id": "1", "date": "2026-10-20", "tag": ["tender"]}

    assert problems(
        release | {"tender": {"id": "1", "status": "open", "value": {"amount": "1"}}}
    ) == [
        ": 'initiationType' is a required property",
        "date: '2026-10-20' is not a 'date-time'",
        "tender/status: 'open' is not one of ['planning', 'planned', 'active', 'cancelled', "
        "'unsuccessful', 'complete', 'withdrawn', None]",
        "tender/value/amount: '1' is not of type 'number', 'null'",
    ]


def test_a_whole_process_says_everything_that_is_public(client):
    municipality = signed_in(client)
    settings = {
        "buyer_name": "Municipalidad de Noetinger",
        "buyer_tax_id": "30-99999999-5",
        "closing_alert_days": 3,
    }
    join(client, municipality, "jefa@noetinger.test", procurement="admin", economic="viewer")
    tender = whole(
        client,
        municipality,
        description="Diez cuadras.",
        rationale="Calles de tierra.",
        reference="Licitación 3/2026",
        method_details="Licitación pública provincial",
        method_rationale="Supera el límite.",
        closes_at="10:30",
        internal_notes="Ojo con la garantía.",
    )
    assert client.put(f"{BASE}/settings", json=settings).status_code == 200

    release = _release(client, tender)

    buyer = {"id": "AR-CUIT-30999999995", "name": "Municipalidad de Noetinger"}
    winner = {"id": f"AR-CUIT-{BUILDER_CUIT}", "name": BUILDER}
    loser = {"id": f"AR-CUIT-{SUPPLIES_CUIT}", "name": "Obras del Sur SA"}
    [awarded], [signed] = release["awards"], release["contracts"]
    [paid] = signed["implementation"]["transactions"]
    first, second = signed["implementation"]["milestones"]
    assert release == {
        "ocid": "ocds-000000-noetinger-1",
        "id": release["id"],
        "date": release["date"],
        "tag": ["planning", "tender", "award", "contract", "implementation"],
        "initiationType": "tender",
        "language": "es",
        "buyer": buyer,
        "parties": [
            {
                **buyer,
                "roles": ["buyer", "procuringEntity", "payer"],
                "identifier": {
                    "scheme": "AR-CUIT",
                    "id": "30999999995",
                    "legalName": "Municipalidad de Noetinger",
                },
            },
            {
                **winner,
                "roles": ["tenderer", "supplier", "payee"],
                "identifier": {"scheme": "AR-CUIT", "id": BUILDER_CUIT, "legalName": BUILDER},
            },
            {
                **loser,
                "roles": ["tenderer"],
                "identifier": {
                    "scheme": "AR-CUIT",
                    "id": SUPPLIES_CUIT,
                    "legalName": "Obras del Sur SA",
                },
            },
        ],
        "planning": {"rationale": "Calles de tierra."},
        "tender": {
            "id": "1",
            "title": "Pavimento de la calle San Martín",
            "description": "Diez cuadras.",
            "status": "complete",
            "procuringEntity": buyer,
            "value": {"amount": 1000000.0, "currency": "ARS"},
            "procurementMethod": "open",
            "procurementMethodDetails": "Licitación pública provincial",
            "procurementMethodRationale": "Supera el límite.",
            "mainProcurementCategory": "works",
            "tenderPeriod": {
                "startDate": "2026-09-01T00:00:00-03:00",
                "endDate": "2026-09-30T10:30:00-03:00",
            },
            "numberOfTenderers": 2,
            "tenderers": [winner, loser],
        },
        "awards": [
            {
                "id": awarded["id"],
                "status": "active",
                "date": "2026-10-05T00:00:00-03:00",
                "value": {"amount": 900000.0, "currency": "ARS"},
                "suppliers": [winner],
            }
        ],
        "contracts": [
            {
                "id": signed["id"],
                "awardID": awarded["id"],
                "title": "Contrato 8/2026",
                "status": "active",
                "period": {
                    "startDate": "2026-10-15T00:00:00-03:00",
                    "endDate": "2027-03-31T23:59:59-03:00",
                },
                "value": {"amount": 900000.0, "currency": "ARS"},
                "dateSigned": "2026-10-10T00:00:00-03:00",
                "implementation": {
                    "transactions": [
                        {
                            "id": paid["id"],
                            "date": "2026-10-16T00:00:00-03:00",
                            "value": {"amount": 100000.25, "currency": "ARS"},
                            "payer": buyer,
                            "payee": winner,
                        }
                    ],
                    "milestones": [
                        {
                            "id": first["id"],
                            "title": "Movimiento de suelos",
                            "type": "delivery",
                            "dueDate": "2026-10-18T23:59:59-03:00",
                            "dateMet": "2026-10-17T00:00:00-03:00",
                            "status": "met",
                        },
                        {
                            "id": second["id"],
                            "title": "Hormigonado",
                            "type": "delivery",
                            "dueDate": "2026-12-20T23:59:59-03:00",
                            "status": "scheduled",
                        },
                    ],
                },
            }
        ],
    }


def test_nothing_internal_is_ever_in_it(client):
    tender = whole(client, signed_in(client), internal_notes="Ojo con la garantía.")
    send(
        client,
        "PATCH",
        f"tenders/{tender['id']}",
        {"title": "Otro título", "reason": "Lo pidió Hacienda."},
    )

    text = json.dumps(_release(client, tender), ensure_ascii=False)

    internal = ("garantía", "Hacienda", "Orden de pago", "Sin plan", "950000")
    assert [word for word in internal if word in text] == []


def test_the_process_in_each_of_its_states_is_valid(client):
    municipality = signed_in(client)
    actor = builder(municipality)

    def told(tender) -> tuple[list[str], set[str]]:
        release = _release(client, tender)
        assert (
            release["tender"]["status"] == send(client, "GET", f"tenders/{tender['id']}")["status"]
        )
        return release["tag"], release.keys() - {"ocid", "id", "date", "tag", "initiationType"}

    always = {"language", "buyer", "parties", "tender"}
    bare = new_tender(client, value=None, opens_on=None, closes_on=None)
    assert told(bare) == (["planning"], always)
    assert told(move(client, bare, "planned", "2026-10-01")) == (["tender"], always)
    tender = called(client, rationale="Hace falta.")
    assert told(tender) == (["planning", "tender"], always | {"planning"})
    offer(client, tender, actor)
    award(client, tender, actor, status="pending")
    # Neither the offer nor the proposal are for anybody to know yet.
    assert told(tender) == (["planning", "tender"], always | {"planning"})
    assert "tenderers" not in _release(client, tender)["tender"]
    [proposal] = send(client, "GET", f"tenders/{tender['id']}")["awards"]
    moves = f"awards/{proposal['id']}/moves"
    send(client, "POST", moves, {"status": "active", "date": "2026-10-05"})
    awarded = always | {"planning", "awards"}
    assert told(tender) == (["planning", "tender", "award"], awarded)
    contract(client, proposal["id"], signed_on=None, reference="", starts_on=None, ends_on=None)
    assert told(tender) == (["planning", "tender", "award", "contract"], awarded | {"contracts"})
    for status in ("cancelled", "unsuccessful"):
        assert told(move(client, called(client), status, "2026-10-01")) == (["tender"], always)
    assert told(direct(client, actor)) == (["tender", "award"], always | {"awards"})


def test_of_a_withdrawn_process_only_that_is_said(client):
    signed_in(client)
    tender = move(client, called(client, rationale="Secreto"), "withdrawn", "2026-10-01")

    release = _release(client, tender)

    assert release["tender"] == {"id": "1", "status": "withdrawn"}
    assert release["tag"] == ["tender"]
    assert release["parties"] == [{"id": "noetinger", "name": "Noetinger", "roles": ["buyer"]}]
    assert "planning" not in release


def test_an_offer_taken_back_is_not_one(client):
    municipality = signed_in(client)
    winner, gone = builder(municipality), builder(municipality, "Obras SA", SUPPLIES_CUIT)
    out = builder(municipality, "Norte SRL", "30700000008")
    tender = called(client)
    offer(client, tender, gone, status="withdrawn")
    offer(client, tender, out, status="disqualified")
    offer(client, tender, winner)
    award(client, tender, winner)

    told = _release(client, tender)["tender"]

    assert told["numberOfTenderers"] == 2
    assert [entry["name"] for entry in told["tenderers"]] == ["Norte SRL", BUILDER]


def test_a_person_has_neither_name_nor_number(client):
    municipality = signed_in(client)
    winner = builder(municipality, "Tornería Giménez", PERSON_CUIT)
    other = builder(municipality, "Sin CUIT", "")
    tender = called(client)
    offer(client, tender, winner)
    offer(client, tender, other)
    [made] = award(client, tender, winner)["awards"]
    signed = contract(client, made["id"])["awards"][0]["contracts"][0]
    send(
        client, "POST", f"contracts/{signed['id']}/payments", {"date": "2026-10-16", "amount": "1"}
    )

    release = _release(client, tender)

    anonymous = "Persona humana (no se publica su nombre)"
    assert release["parties"][1:] == [
        {"id": "person-1", "name": anonymous, "roles": ["tenderer", "supplier", "payee"]},
        {"id": "person-2", "name": anonymous, "roles": ["tenderer"]},
    ]
    text = json.dumps(release, ensure_ascii=False)
    assert [word for word in ("Giménez", PERSON_CUIT, "Sin CUIT") if word in text] == []


def test_corrections_after_the_call_are_amendments(client):
    signed_in(client)
    tender = new_tender(client, title="Borrador")
    path = f"tenders/{tender['id']}"
    send(client, "PATCH", path, {"title": "Pavimento"})
    move(client, tender, "active", "2026-09-01")
    send(client, "PATCH", path, {"internal_notes": "Nada que decir."})
    send(client, "PATCH", path, {"closes_on": "2026-10-15", "closes_at": "12:00", "value": "2"})

    [only] = _release(client, tender)["tender"]["amendments"]

    assert only["description"] == "Se corrigió: importe estimado, fecha de cierre, hora de cierre."
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d-03:00", only["date"])


def test_a_release_changes_its_id_only_when_it_says_something_else(client):
    municipality = signed_in(client)
    tender = whole(client, municipality)
    first = _release(client, tender)

    pin(client, date(2027, 6, 1))
    assert _release(client, tender) == first

    send(client, "PATCH", f"tenders/{tender['id']}", {"title": "Otro"})
    second = _release(client, tender)
    assert second["id"] != first["id"]
    assert second["date"] >= first["date"]
    assert second["ocid"] == first["ocid"]


def test_nothing_in_it_can_be_taken_for_a_document_number(client):
    """Ids are written without digits: eight in a row could be somebody's."""
    release = _release(client, whole(client, signed_in(client)))
    ids = re.findall(r'"id": "([^"]+)"', json.dumps(release))

    ours = [entry for entry in ids if not entry.startswith(("AR-CUIT", "ocds", "30", "33"))]

    assert len(ours) > 5
    assert [entry for entry in ours if re.search(r"\d{2}", entry)] == []
    assert re.fullmatch(r"ocds-000000-noetinger-1-[a-p]{16}", release["id"])


def test_the_prefix_is_the_installation_s(client, monkeypatch):
    signed_in(client)
    monkeypatch.setattr(get_settings(), "ocds_prefix", "ocds-a1b2c3")

    tender = new_tender(client)

    assert tender["ocid"] == _release(client, tender)["ocid"] == "ocds-a1b2c3-noetinger-1"


def _links(municipality):
    line = make_line(make_budget(municipality), "20.03", "Pavimentación")
    term = make_term(municipality)
    project = make_project(
        municipality,
        term,
        make_axis(municipality, term),
        make_department(municipality),
        name="Diez cuadras",
    )
    return (
        {"dashboard_key": "budget", "kind": "line", "ref": str(line.id)},
        {"dashboard_key": "projects", "kind": "project", "ref": str(project.id)},
    )


def test_the_budget_line_and_the_project_are_told_to_whoever_may_know_them(client):
    municipality = signed_in(client)
    line, project = _links(municipality)
    join(
        client,
        municipality,
        "jefa@noetinger.test",
        procurement="editor",
        budget="viewer",
        projects="viewer",
    )
    tender = new_tender(client, budget_line=line, project=project)

    assert _release(client, tender)["planning"] == {
        "budget": {
            "id": "2026/20.03",
            "description": "20.03 · Pavimentación (2026)",
            "project": "Diez cuadras",
            "projectID": _release(client, tender)["planning"]["budget"]["projectID"],
        }
    }
    login(client, EMAIL)
    assert "planning" not in _release(client, tender)


def test_links_are_set_shown_and_kept(client):
    municipality = signed_in(client)
    line, project = _links(municipality)
    grants = {"procurement": "editor", "budget": "viewer", "projects": "viewer"}
    join(client, municipality, "jefa@noetinger.test", **grants)
    tender = new_tender(client, budget_line=line)
    path = f"tenders/{tender['id']}"
    assert (tender["budget_line"]["label"], tender["project"]) == (
        "20.03 · Pavimentación (2026)",
        None,
    )

    changed = send(client, "PATCH", path, {"project": project})

    assert changed["project"]["path"] == f"/d/projects/projects/{project['ref']}"
    assert changed["budget_line"] == tender["budget_line"]
    # Neither takes the place of the other, nor of what is not one of them.
    for body, field in (
        ({"budget_line": project}, "budget_line"),
        ({"project": line}, "project"),
        ({"project": {"dashboard_key": "projects", "kind": "month", "ref": "2026-10"}}, "project"),
        ({"budget_line": party(builder(municipality))}, "budget_line"),
    ):
        assert refused(client, "PATCH", path, body) == (
            422,
            "invalid_reference",
            f"{field} does not reference an existing record.",
        )
    # Whoever may not see them edits the rest, and learns nothing.
    login(client, EMAIL)
    hidden = send(client, "PATCH", path, {"title": "Otro"})
    assert hidden["budget_line"] == {
        "access": "restricted",
        "kind": "line",
        "dashboard_key": "budget",
        "ref": None,
        "label": None,
        "path": None,
        "color": None,
    }
    login(client, "jefa@noetinger.test")
    assert send(client, "GET", path)["project"] == changed["project"]
    other = make_line(make_budget(municipality, 2027), "1", "Otra")
    moved = send(client, "PATCH", path, {"budget_line": line | {"ref": str(other.id)}})
    assert moved["budget_line"]["label"] == "1 · Otra (2027)"
    cleared = send(client, "PATCH", path, {"budget_line": None, "project": None})
    assert (cleared["budget_line"], cleared["project"]) == (None, None)


def test_the_set_is_a_release_package(client):
    municipality = signed_in(client)
    whole(client, municipality)
    new_tender(client, year=2025, title="Del año pasado")
    move(client, called(client), "withdrawn", "2026-10-01")

    everything = client.get(f"{BASE}/export/releases.json")
    last_year = client.get(f"{BASE}/export/releases.json", params={"year": 2025})

    assert everything.headers["content-disposition"] == 'attachment; filename="ocds-noetinger.json"'
    package = everything.json()
    assert_package(package)
    assert [release["ocid"][-1] for release in package["releases"]] == ["3", "1", "2"]
    assert package["version"] == "1.1"
    assert package["publisher"] == {"name": "Noetinger"}
    assert package["uri"] == (
        "http://localhost:5173/api/dashboards/procurement/export/releases.json"
    )
    assert package["publishedDate"] == max(release["date"] for release in package["releases"])
    assert_package(last_year.json())
    assert [release["tender"]["title"] for release in last_year.json()["releases"]] == [
        "Del año pasado"
    ]
    assert last_year.json()["uri"].endswith("releases.json?year=2025")
    assert last_year.headers["content-disposition"].endswith('"ocds-noetinger-2025.json"')
    # There is no such thing as an empty package.
    empty = client.get(f"{BASE}/export/releases.json", params={"year": 2024})
    assert (empty.status_code, empty.json()["error"]["message"]) == (
        404,
        "There is nothing to export.",
    )


def test_the_list_is_downloaded_as_a_csv(client):
    municipality = signed_in(client)
    whole(client, municipality, title="=Pavimento", reference="Licitación 3/2026")
    direct(client, builder(municipality, "Tornería Giménez", PERSON_CUIT))

    lines = client.get(f"{BASE}/export/tenders.csv").content.decode("utf-8-sig").splitlines()

    assert lines == [
        "number,year,reference,title,status,method,method_details,category,currency,value,"
        "closes_on,awarded,suppliers,ocid",
        "2,2026,,Toner para impresoras,complete,direct,,goods,ARS,50000.50,,50000.50,"
        "Tornería Giménez,ocds-000000-noetinger-2",
        "1,2026,Licitación 3/2026,'=Pavimento,complete,open,,works,ARS,1000000.00,2026-09-30,"
        f"900000.00,{BUILDER},ocds-000000-noetinger-1",
    ]
    response = client.get(f"{BASE}/export/tenders.csv", params={"category": "works"})
    assert len(response.text.splitlines()) == 2
