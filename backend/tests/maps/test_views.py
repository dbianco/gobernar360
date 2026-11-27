"""Saved views: who owns them, who sees them, and what happens to what they point at."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update

from gobernar360.dashboards.maps import catalogue
from gobernar360.dashboards.maps.models import MapView
from gobernar360.platform.geo.models import Zone
from gobernar360.platform.models import MunicipalitySettings
from tests import contract
from tests.factories import (
    admin_session,
    enable_dashboards,
    login,
    make_membership,
    make_municipality,
    make_user,
)
from tests.platform.geo.factories import make_zone

URL = "/api/dashboards/maps/views"
LAYER = catalogue.LAYERS[0].key
OWNER = "owner@noetinger.test"
OTHER = "other@noetinger.test"
SECRET = "Obras reservadas del intendente"


def _state(**more) -> dict:
    return {
        "version": 1,
        "background": "standard",
        "zone_ids": [],
        "layers": [LAYER],
        "center": [-32.36, -62.31],
        "zoom": 14,
    } | more


def _body(name="Mi mapa", shared=False, **state) -> dict:
    return {"name": name, "shared": shared, "state": _state(**state)}


def _municipality(*emails, level="viewer", name="Noetinger"):
    municipality = make_municipality(name)
    enable_dashboards(municipality, ["maps"])
    for email in emails:
        make_membership(make_user(email), municipality, grants={"maps": level})
    return municipality


def _create(client, email, **body):
    login(client, email)
    response = client.post(URL, json=_body(**body))
    assert response.status_code == 201, response.text
    return response.json()


def _error(response) -> dict:
    return response.json()["error"]


def test_owner_creates_lists_and_opens(client):
    _municipality(OWNER)
    created = _create(client, OWNER, name="  Primero  ")
    assert created["name"] == "Primero"
    assert created["mine"] is True
    assert created["shared"] is False
    second = client.post(URL, json=_body(name="Segundo")).json()
    listed = client.get(URL).json()
    assert [item["name"] for item in listed] == ["Segundo", "Primero"]
    assert listed[0]["id"] == second["id"]
    opened = client.get(f"{URL}/{created['id']}").json()
    assert opened["state"] == _state()
    assert opened["skipped"] == {"zones": 0, "layers": 0, "background": False}
    with admin_session() as session:
        [owner] = [u for u in session.scalars(select(MapView)) if u.name == "Primero"]
        assert str(owner.owner_id) == created["owner_id"]


def test_owner_is_never_taken_from_the_body(client):
    _municipality(OWNER, OTHER)
    login(client, OWNER)
    with admin_session() as session:
        from gobernar360.platform.models import User

        other = session.scalar(select(User).where(User.email == OTHER))
    body = _body() | {"owner_id": str(other.id)}
    created = client.post(URL, json=body).json()
    assert created["owner_id"] != str(other.id)
    assert created["mine"] is True


def test_private_view_is_404_for_another_member(client):
    _municipality(OWNER, OTHER)
    view = _create(client, OWNER)
    login(client, OTHER)
    assert client.get(URL).json() == []
    for method in ("get", "patch", "delete"):
        response = client.request(method, f"{URL}/{view['id']}", json={"name": "x"})
        assert response.status_code == 404, method
        assert _error(response)["code"] == "not_found"


def test_shared_view_is_visible_to_members_with_the_grant(client):
    _municipality(OWNER, OTHER)
    view = _create(client, OWNER, shared=True)
    login(client, OTHER)
    [listed] = client.get(URL).json()
    assert listed["id"] == view["id"]
    assert listed["mine"] is False
    opened = client.get(f"{URL}/{view['id']}").json()
    assert opened["mine"] is False
    assert opened["state"] == _state()


def test_member_without_maps_grant_gets_403(client):
    municipality = _municipality(OWNER)
    make_membership(make_user(OTHER), municipality, grants={"projects": "viewer"})
    view = _create(client, OWNER, shared=True)
    login(client, OTHER)
    assert client.get(URL).status_code == 403
    assert client.get(f"{URL}/{view['id']}").status_code == 403
    assert client.post(URL, json=_body()).status_code == 403


def test_other_municipality_gets_404(client):
    _municipality(OWNER)
    view = _create(client, OWNER, shared=True)
    _municipality("stranger@other.test", name="Otra")
    login(client, "stranger@other.test")
    assert client.get(URL).json() == []
    for method in ("get", "patch", "delete"):
        response = client.request(method, f"{URL}/{view['id']}", json={"name": "x"})
        assert response.status_code == 404, method


def test_zone_of_another_municipality_is_rejected_on_write(client):
    municipality = _municipality(OWNER)
    foreign = make_zone(make_municipality("Otra"), "Ajena")
    own = make_zone(municipality, "Propia")
    login(client, OWNER)
    response = client.post(URL, json=_body(zone_ids=[str(foreign.id)]))
    assert response.status_code == 422
    assert _error(response) == {
        "code": "invalid_reference",
        "message": "zone_ids does not reference an existing record.",
    }
    created = client.post(URL, json=_body(zone_ids=[str(own.id)]))
    assert created.status_code == 201
    assert created.json()["state"]["zone_ids"] == [str(own.id)]


def test_unknown_layer_or_background_is_rejected_on_write(client):
    _municipality(OWNER)
    login(client, OWNER)
    for state in (
        {"layers": ["no_such_layer"]},
        {"background": "no_such_background"},
        # A provider that needs a key the municipality has not given.
        {"background": "cycle"},
        # A satellite image the municipality has no layer for.
        {"background": "satellite"},
    ):
        response = client.post(URL, json=_body(**state))
        assert response.status_code == 422, state
        assert _error(response)["code"] == "validation_error", state
    assert client.get(URL).json() == []


def test_background_with_a_key_or_satellite_is_accepted(client):
    municipality = _municipality(OWNER)
    with admin_session() as session, session.begin():
        session.add(
            MunicipalitySettings(
                municipality_id=municipality.id,
                map_api_key="abc123",
                conae_layer="Localidades:Cordoba_Noetinger_2023",
            )
        )
    login(client, OWNER)
    for key in ("cycle", "satellite"):
        assert client.post(URL, json=_body(background=key)).status_code == 201, key
    assert client.post(URL, json=_body(background=None)).status_code == 201


def test_malformed_state_is_rejected(client):
    _municipality(OWNER)
    login(client, OWNER)
    for state in (
        {"version": 2},
        {"zoom": -1},
        {"zoom": 30},
        {"center": [200, 0]},
        {"center": [0, 200]},
        {"center": [1.0]},
        {"zone_ids": ["not-a-uuid"]},
    ):
        assert client.post(URL, json=_body(**state)).status_code == 422, state
    for name in ("", "   ", "x" * 101):
        assert client.post(URL, json=_body(name=name)).status_code == 422, name
    assert client.post(URL, json=_body(name="x" * 100)).status_code == 201


def test_retired_zone_or_removed_layer_is_skipped_with_counts_on_open(client):
    municipality = _municipality(OWNER)
    kept = make_zone(municipality, "Se queda")
    retired = make_zone(municipality, "Se retira")
    gone = uuid.uuid4()
    view = _create(client, OWNER, zone_ids=[str(kept.id), str(retired.id)])
    with admin_session() as session, session.begin():
        session.execute(
            update(Zone).where(Zone.id == retired.id).values(retired_at=datetime.now(UTC))
        )
        row = session.get(MapView, uuid.UUID(view["id"]))
        row.state = row.state | {
            "zone_ids": [str(kept.id), str(retired.id), str(gone)],
            "layers": [LAYER, "layer_removed_from_catalogue"],
            "background": "background_removed",
        }
    opened = client.get(f"{URL}/{view['id']}")
    assert opened.status_code == 200
    body = opened.json()
    assert body["state"]["zone_ids"] == [str(kept.id)]
    assert body["state"]["layers"] == [LAYER]
    assert body["state"]["background"] is None
    assert body["skipped"] == {"zones": 2, "layers": 1, "background": True}


def test_owner_renames_and_shares_and_others_cannot(client):
    _municipality(OWNER, OTHER)
    view = _create(client, OWNER)
    updated = client.patch(f"{URL}/{view['id']}", json={"name": " Nuevo ", "shared": True})
    assert updated.status_code == 200
    assert updated.json()["name"] == "Nuevo"
    assert updated.json()["shared"] is True
    assert client.patch(f"{URL}/{view['id']}", json={"name": "  "}).status_code == 422
    login(client, OTHER)
    forbidden = client.patch(f"{URL}/{view['id']}", json={"name": "Mío"})
    assert forbidden.status_code == 403
    assert _error(forbidden)["code"] == "forbidden"
    assert client.get(f"{URL}/{view['id']}").json()["name"] == "Nuevo"


def test_owner_deletes_and_it_is_gone(client):
    _municipality(OWNER)
    view = _create(client, OWNER)
    assert client.delete(f"{URL}/{view['id']}").status_code == 204
    assert client.get(f"{URL}/{view['id']}").status_code == 404


def test_admin_deletes_shared_but_not_private(client):
    municipality = _municipality(OWNER)
    make_membership(make_user("boss@noetinger.test"), municipality, grants={"maps": "admin"})
    shared = _create(client, OWNER, name="Compartida", shared=True)
    private = _create(client, OWNER, name="Privada")
    login(client, "boss@noetinger.test")
    assert client.delete(f"{URL}/{private['id']}").status_code == 404
    assert client.delete(f"{URL}/{shared['id']}").status_code == 204
    login(client, OWNER)
    assert [v["name"] for v in client.get(URL).json()] == ["Privada"]


def test_municipality_administrator_deletes_a_shared_view(client):
    municipality = _municipality(OWNER)
    make_membership(make_user("mayor@noetinger.test"), municipality, admin=True)
    shared = _create(client, OWNER, shared=True)
    login(client, "mayor@noetinger.test")
    assert client.delete(f"{URL}/{shared['id']}").status_code == 204


def test_editor_cannot_delete_a_shared_view_of_another(client):
    municipality = _municipality(OWNER)
    make_membership(make_user("editor@noetinger.test"), municipality, grants={"maps": "editor"})
    shared = _create(client, OWNER, shared=True)
    login(client, "editor@noetinger.test")
    response = client.delete(f"{URL}/{shared['id']}")
    assert response.status_code == 403
    assert client.get(f"{URL}/{shared['id']}").status_code == 200


def test_view_name_is_not_in_any_404_body(client):
    _municipality(OWNER, OTHER)
    view = _create(client, OWNER, name=SECRET)
    _municipality("stranger@other.test", name="Otra")
    for email in (OTHER, "stranger@other.test"):
        login(client, email)
        for method in ("get", "patch", "delete"):
            response = client.request(method, f"{URL}/{view['id']}", json={"name": "x"})
            assert response.status_code == 404
            assert response.json() == {
                "error": {"code": "not_found", "message": "Resource not found."}
            }
            assert SECRET not in response.text
    assert client.get(f"{URL}/{uuid.uuid4()}").json() == {
        "error": {"code": "not_found", "message": "Resource not found."}
    }


def test_an_owner_cannot_have_more_than_200_views(client):
    municipality = _municipality(OWNER, OTHER)
    login(client, OWNER)
    with admin_session() as session:
        from gobernar360.platform.models import User

        owner = session.scalar(select(User).where(User.email == OWNER))
    with admin_session() as session, session.begin():
        session.add_all(
            MapView(
                municipality_id=municipality.id,
                owner_id=owner.id,
                name=f"v{i}",
                state=_state(),
            )
            for i in range(200)
        )
    response = client.post(URL, json=_body())
    assert response.status_code == 409
    assert _error(response) == {
        "code": "map_views_limit",
        "message": "A member can keep at most 200 saved views.",
    }
    # Another member's views do not count.
    login(client, OTHER)
    assert client.post(URL, json=_body()).status_code == 201


def test_contract_audit_author_and_dates(client):
    municipality = contract.administrator(client, "maps")
    created = contract.write(client, "POST", URL, _body()).json()
    with admin_session() as session:
        row = session.get(MapView, uuid.UUID(created["id"]))
        assert row.municipality_id == municipality.id
        assert row.created_by == row.owner_id
        assert row.created_at is not None and row.updated_at is not None
    contract.check_trace(
        client, "PATCH", f"{URL}/{created['id']}", {"name": "Renombrada", "shared": True}, "update"
    )
    before = len(contract.trail())
    assert client.delete(f"{URL}/{created['id']}").status_code == 204
    assert [e.action for e in contract.trail()][before:] == ["delete"]
    contract.check_trace(
        client, "POST", URL, _body(name="Otra"), "create", owner_id=str(row.owner_id)
    )
