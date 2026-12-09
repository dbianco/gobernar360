"""What somebody saw at a record: written once, safe to send twice, photos included."""

import datetime as dt
import uuid

import pytest
from sqlalchemy import func, select

from gobernar360.platform.clock import get_now, get_today
from gobernar360.platform.field_models import FieldInspection, FieldPhoto, FieldVisit
from tests.contract import check_trace
from tests.factories import admin_session, login, make_membership, make_municipality, make_user
from tests.factories_field import (
    a_complaint,
    a_project,
    complaint_subject,
    field_team,
    project_subject,
)
from tests.platform.test_photos import photo

URL = "/api/field/inspections"
NOW = dt.datetime(2026, 3, 10, 14, 0, tzinfo=dt.UTC)
POINT = {"type": "Point", "coordinates": [-62.3, -31.5]}


@pytest.fixture
def team(client):
    found = field_team()
    found["project"] = a_project(found["municipality"])
    client.app.dependency_overrides[get_now] = lambda: NOW
    client.app.dependency_overrides[get_today] = lambda: NOW.date()
    return found


def as_(client, name: str) -> None:
    client.cookies.clear()
    login(client, f"{name}@noetinger.test")


def body(team, **more) -> dict:
    return {
        "subject": project_subject(team["project"]),
        "note": "Kerb cracked",
        "recorded_at": NOW.isoformat(),
    } | more


def put(client, team, inspection_id=None, expect=201, **more):
    inspection_id = inspection_id or uuid.uuid4()
    response = client.put(f"{URL}/{inspection_id}", json=body(team, **more))
    assert response.status_code == expect, response.text
    return inspection_id, response.json()


def send_photo(client, inspection_id, photo_id=None, content=None, expect=201):
    photo_id = photo_id or uuid.uuid4()
    response = client.put(
        f"{URL}/{inspection_id}/photos/{photo_id}",
        content=photo() if content is None else content,
        headers={"Content-Type": "image/jpeg"},
    )
    assert response.status_code == expect, response.text
    return photo_id


def stored(model) -> int:
    with admin_session() as session:
        return session.scalar(select(func.count()).select_from(model))


def test_an_inspection_is_stored_with_both_clocks(client, team):
    as_(client, "leo")
    inspection_id, saved = put(
        client, team, location=POINT, accuracy_m=12.5, recorded_at="2026-03-10T11:00:00-03:00"
    )
    assert saved["id"] == str(inspection_id)
    assert saved["inspector"] == team["leo"].full_name
    assert saved["subject"]["label"] == "Pavimentación"
    assert saved["location"] == POINT and saved["accuracy_m"] == 12.5
    # The same moment, whatever zone the phone wrote it in.
    assert dt.datetime.fromisoformat(saved["recorded_at"]) == NOW
    assert dt.datetime.fromisoformat(saved["received_at"]) == NOW
    assert saved["clock_off"] is False and saved["photo_ids"] == []


def test_sending_it_twice_stores_it_once_and_answers_the_first(client, team):
    as_(client, "leo")
    inspection_id, first = put(client, team)
    _, again = put(client, team, inspection_id, expect=200, note="Something else")
    assert again == first
    assert stored(FieldInspection) == 1


def test_another_member_cannot_take_or_read_an_id_that_exists(client, team):
    as_(client, "leo")
    inspection_id, _ = put(client, team)
    as_(client, "ana")
    put(client, team, inspection_id, expect=404, note="Mine now")
    with admin_session() as session:
        assert session.get(FieldInspection, inspection_id).note == "Kerb cracked"


def test_an_id_of_another_municipality_is_not_revealed_nor_taken(client, team):
    other = make_municipality("Otra")
    stranger = make_user("ines@otra.test")
    make_membership(stranger, other, grants={"projects": "editor"}, enable=["projects"])
    elsewhere = a_project(other)
    inspection_id = uuid.uuid4()
    with admin_session() as session, session.begin():
        session.add(
            FieldInspection(
                id=inspection_id,
                municipality_id=other.id,
                inspector_id=stranger.id,
                recorded_at=NOW,
                received_at=NOW,
                note="theirs",
                subject_dashboard="projects",
                subject_kind="project",
                subject_ref=str(elsewhere.id),
            )
        )
    as_(client, "leo")
    response = client.put(f"{URL}/{inspection_id}", json=body(team))
    assert (response.status_code, response.json()["error"]["code"]) == (404, "not_found")
    with admin_session() as session:
        assert session.get(FieldInspection, inspection_id).note == "theirs"


@pytest.mark.parametrize(
    "location",
    [
        {"type": "LineString", "coordinates": [[-62.3, -31.5], [-62.2, -31.4]]},
        {"type": "Point", "coordinates": [-62.3, 95]},
        {"type": "Point", "coordinates": ["a", 1]},
        "here",
    ],
)
def test_a_position_is_checked_as_a_typed_one_is(client, team, location):
    as_(client, "leo")
    inspection_id = uuid.uuid4()
    response = client.put(f"{URL}/{inspection_id}", json=body(team, location=location))
    assert response.status_code == 422
    assert stored(FieldInspection) == 0


def test_the_inspector_must_know_the_record(client, team):
    as_(client, "zoe")
    inspection_id = uuid.uuid4()
    assert client.put(f"{URL}/{inspection_id}", json=body(team)).status_code == 422
    assert stored(FieldInspection) == 0


def test_a_month_is_not_something_to_inspect(client, team):
    as_(client, "leo")
    subject = {"dashboard_key": "projects", "kind": "month", "ref": "2026-03"}
    response = client.put(f"{URL}/{uuid.uuid4()}", json=body(team, subject=subject))
    assert response.status_code == 422


def test_it_needs_a_time_with_its_zone(client, team):
    as_(client, "leo")
    response = client.put(
        f"{URL}/{uuid.uuid4()}", json=body(team, recorded_at="2026-03-10T11:00:00")
    )
    assert response.status_code == 422


def test_recording_against_a_visit_makes_it_done_once(client, team):
    as_(client, "ana")
    visit = client.post(
        "/api/field/visits",
        json={"subject": project_subject(team["project"]), "assignee_id": str(team["leo"].id)},
    ).json()["id"]
    as_(client, "leo")
    _, saved = put(client, team, visit_id=visit)
    assert saved["visit_id"] == visit
    with admin_session() as session:
        done = session.get(FieldVisit, uuid.UUID(visit))
        assert (done.state, done.done_on) == ("done", dt.date(2026, 3, 10))
    put(client, team, visit_id=visit, expect=422)


def test_a_visit_must_be_the_callers_own_and_about_the_same_record(client, team):
    as_(client, "ana")
    given = client.post(
        "/api/field/visits",
        json={"subject": project_subject(team["project"]), "assignee_id": str(team["leo"].id)},
    ).json()["id"]
    as_(client, "ana")
    put(client, team, visit_id=given, expect=422)
    as_(client, "leo")
    other = a_project(team["municipality"], name="Otra obra")
    put(client, team, visit_id=given, subject=project_subject(other), expect=422)
    put(client, team, visit_id=str(uuid.uuid4()), expect=422)


def test_another_inspection_corrects_one_of_the_same_record(client, team):
    as_(client, "leo")
    first, _ = put(client, team)
    _, second = put(client, team, corrects_id=str(first), note="It was the other kerb")
    assert second["corrects_id"] == str(first)
    other = a_project(team["municipality"], name="Otra obra")
    put(client, team, subject=project_subject(other), corrects_id=str(first), expect=422)
    put(client, team, corrects_id=str(uuid.uuid4()), expect=422)


@pytest.mark.parametrize(
    ("recorded", "off"),
    [
        ("2026-03-10T13:55:00+00:00", False),
        ("2026-03-10T13:49:00+00:00", True),
        ("2026-03-10T14:04:00+00:00", False),
        ("2026-03-10T14:06:00+00:00", True),
    ],
)
def test_a_clock_that_is_wrong_shows(client, team, recorded, off):
    as_(client, "leo")
    _, saved = put(client, team, recorded_at=recorded)
    assert saved["clock_off"] is off


def test_a_written_inspection_leaves_its_trace(client, team):
    as_(client, "leo")
    inspection_id = uuid.uuid4()
    check_trace(
        client,
        "PUT",
        f"{URL}/{inspection_id}",
        body(team, recorded_at="2026-03-10T14:00:00Z"),
        "create",
    )


def test_nothing_changes_or_deletes_an_inspection(client, team):
    as_(client, "leo")
    inspection_id, _ = put(client, team)
    assert client.patch(f"{URL}/{inspection_id}", json={"note": "x"}).status_code == 405
    assert client.delete(f"{URL}/{inspection_id}").status_code == 405


def test_a_photo_sent_twice_is_stored_once(client, team):
    as_(client, "leo")
    inspection_id, _ = put(client, team)
    photo_id = send_photo(client, inspection_id)
    send_photo(client, inspection_id, photo_id, expect=200)
    assert stored(FieldPhoto) == 1
    [saved] = client.get(URL, params=_subject_params(team)).json()
    assert saved["photo_ids"] == [str(photo_id)]


def _subject_params(team):
    return {"dashboard_key": "projects", "kind": "project", "ref": str(team["project"].id)}


def test_a_photo_is_made_again_before_it_is_kept(client, team):
    as_(client, "leo")
    inspection_id, _ = put(client, team)
    photo_id = send_photo(client, inspection_id)
    served = client.get(f"{URL}/{inspection_id}/photos/{photo_id}")
    assert served.status_code == 200 and served.headers["content-type"] == "image/jpeg"
    assert served.content != photo() and served.content[:2] == b"\xff\xd8"


def test_a_file_that_is_not_a_photo_is_refused(client, team):
    as_(client, "leo")
    inspection_id, _ = put(client, team)
    response = client.put(f"{URL}/{inspection_id}/photos/{uuid.uuid4()}", content=b"not an image")
    assert (response.status_code, response.json()["error"]["code"]) == (422, "photo_invalid")
    assert stored(FieldPhoto) == 0


def test_an_inspection_takes_no_more_than_six_photos(client, team):
    as_(client, "leo")
    inspection_id, _ = put(client, team)
    for _ in range(6):
        send_photo(client, inspection_id)
    response = client.put(
        f"{URL}/{inspection_id}/photos/{uuid.uuid4()}",
        content=photo(),
        headers={"Content-Type": "image/jpeg"},
    )
    assert (response.status_code, response.json()["error"]["code"]) == (409, "photos_closed")
    assert stored(FieldPhoto) == 6


def test_only_its_inspector_adds_photos(client, team):
    as_(client, "leo")
    inspection_id, _ = put(client, team)
    as_(client, "ana")
    send_photo(client, inspection_id, expect=404)
    assert stored(FieldPhoto) == 0


def test_a_photo_id_cannot_be_used_on_another_inspection(client, team):
    as_(client, "leo")
    first, _ = put(client, team)
    second, _ = put(client, team)
    photo_id = send_photo(client, first)
    send_photo(client, second, photo_id, expect=404)


def test_the_history_and_photos_are_for_whoever_may_know_the_record(client, team):
    as_(client, "leo")
    inspection_id, _ = put(client, team)
    photo_id = send_photo(client, inspection_id)
    for name in ("zoe", "max"):
        as_(client, name)
        assert client.get(URL, params=_subject_params(team)).status_code in (403, 404)
        assert client.get(f"{URL}/{inspection_id}/photos/{photo_id}").status_code == 404
    as_(client, "ana")
    assert client.get(f"{URL}/{inspection_id}/photos/{photo_id}").status_code == 200
    assert len(client.get(URL, params=_subject_params(team)).json()) == 1


def test_another_municipality_reads_neither(client, team):
    as_(client, "leo")
    inspection_id, _ = put(client, team)
    photo_id = send_photo(client, inspection_id)
    other = make_municipality("Otra")
    make_membership(
        make_user("ines@otra.test"), other, grants={"projects": "editor"}, enable=["projects"]
    )
    client.cookies.clear()
    login(client, "ines@otra.test")
    assert client.get(f"{URL}/{inspection_id}/photos/{photo_id}").status_code == 404
    # Nothing is shown of what is not theirs, not even that it exists.
    assert client.get(URL, params=_subject_params(team)).json() == []


def test_the_history_is_newest_first(client, team):
    as_(client, "leo")
    first, _ = put(client, team)
    client.app.dependency_overrides[get_now] = lambda: NOW + dt.timedelta(hours=1)
    second, _ = put(client, team)
    shown = client.get(URL, params=_subject_params(team)).json()
    assert [item["id"] for item in shown] == [str(second), str(first)]


def test_a_complaint_is_inspected_by_those_who_edit_complaints(client, team):
    complaint = a_complaint(team["municipality"])
    as_(client, "max")
    put(client, team, subject=complaint_subject(complaint))
    as_(client, "leo")
    put(client, team, subject=complaint_subject(complaint), expect=422)


def test_the_same_inspection_sent_twice_at_once_is_stored_once(client, team):
    import threading

    from gobernar360.core.db import tenant_session
    from gobernar360.platform import field
    from gobernar360.platform.access import RequestContext
    from gobernar360.platform.field_schemas import InspectionIn
    from gobernar360.platform.models import Membership

    inspection_id = uuid.uuid4()
    payload = InspectionIn.model_validate(body(team))
    start = threading.Barrier(2)
    created = []

    def send():
        with tenant_session(team["municipality"].id) as db:
            membership = db.scalar(select(Membership).where(Membership.user_id == team["leo"].id))
            ctx = RequestContext(team["leo"], team["municipality"].id, membership, db)
            start.wait()
            created.append(field.record(ctx, inspection_id, payload, NOW, NOW.date())[1])

    threads = [threading.Thread(target=send) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(created) == [False, True]
    assert stored(FieldInspection) == 1


def test_a_photo_id_of_another_municipality_is_not_revealed_nor_taken(client, team):
    other = make_municipality("Otra")
    stranger = make_user("ines@otra.test")
    make_membership(stranger, other, grants={"projects": "editor"}, enable=["projects"])
    elsewhere, photo_id = uuid.uuid4(), uuid.uuid4()
    with admin_session() as session, session.begin():
        session.add(
            FieldInspection(
                id=elsewhere,
                municipality_id=other.id,
                inspector_id=stranger.id,
                recorded_at=NOW,
                received_at=NOW,
                subject_dashboard="projects",
                subject_kind="project",
                subject_ref=str(a_project(other).id),
            )
        )
        session.flush()
        session.add(
            FieldPhoto(
                id=photo_id,
                municipality_id=other.id,
                inspection_id=elsewhere,
                position=0,
                body=b"theirs",
            )
        )
    as_(client, "leo")
    inspection_id, _ = put(client, team)
    send_photo(client, inspection_id, photo_id, expect=404)
    with admin_session() as session:
        assert session.get(FieldPhoto, photo_id).body == b"theirs"
