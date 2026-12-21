"""Achievements: candidates from the dashboards, links to posts, dismissals and manual ones."""

import threading
from datetime import date

import pytest
from sqlalchemy import select

from gobernar360.core.db import tenant_session
from gobernar360.dashboards.communication import achievements, summary
from gobernar360.dashboards.communication.models import Achievement
from gobernar360.platform.access import system_context
from tests.communication.factories import (
    BASE,
    TODAY,
    make_account,
    make_achievement,
    make_post,
    member,
)
from tests.factories import admin_session, make_municipality
from tests.projects.factories import make_axis, make_department, make_project, make_term

DONE = date(2026, 5, 20)


def finished_project(municipality, name="Cordón cuneta", on=DONE):
    term = make_term(municipality)
    return make_project(
        municipality,
        term,
        make_axis(municipality, term),
        make_department(municipality),
        name,
        status="finished",
        milestones=[(on, on)],
    )


def ref_of(project) -> dict:
    return {"source_kind": "project_finished", "ref": str(project.id)}


def listing(client, **params) -> list[dict]:
    response = client.get(f"{BASE}/achievements", params={"year": 2026} | params)
    assert response.status_code == 200, response.text
    return response.json()


def error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


@pytest.fixture
def town(client):
    return member(client)


@pytest.fixture
def post(town):
    return make_post(town, make_account(town), published_on=date(2026, 5, 25))


def test_a_candidate_appears_untold_until_a_post_is_linked(client, town):
    project = finished_project(town)

    [item] = listing(client)

    assert item == {
        "id": None,
        "source_kind": "project_finished",
        "ref": str(project.id),
        "title": "Cordón cuneta",
        "occurred_on": "2026-05-20",
        "dashboard_key": "projects",
        "state": "untold",
        "dismissed_reason": None,
        "posts": [],
    }


def test_linking_materialises_the_candidate_and_marks_it_told(client, town, post):
    project = finished_project(town)

    linked = client.put(
        f"{BASE}/posts/{post.id}/achievements", json={"achievements": [ref_of(project)]}
    )

    assert linked.status_code == 200, linked.text
    [achievement_id] = linked.json()["achievement_ids"]
    [item] = listing(client)
    assert item["id"] == achievement_id
    assert item["state"] == "told"
    assert item["posts"] == [
        {
            "id": str(post.id),
            "url": post.url,
            "account_label": "Municipalidad",
            "published_on": "2026-05-25",
        }
    ]


def test_two_links_to_the_same_candidate_make_one_row(client, town):
    project = finished_project(town)
    ready, release = threading.Event(), threading.Event()
    ids: list = []

    def first():
        with tenant_session(town.id) as db:
            ids.append(
                achievements.materialise(
                    system_context(db, town.id), "project_finished", str(project.id)
                ).id
            )
            ready.set()
            release.wait(5)

    def second():
        ready.wait(5)
        with tenant_session(town.id) as db:
            ids.append(
                achievements.materialise(
                    system_context(db, town.id), "project_finished", str(project.id)
                ).id
            )

    threads = [threading.Thread(target=first), threading.Thread(target=second)]
    for thread in threads:
        thread.start()
    ready.wait(5)
    # The second one waits for the first one's turn, which ends when it commits.
    release.set()
    for thread in threads:
        thread.join(10)

    assert len(ids) == 2 and ids[0] == ids[1]
    with admin_session() as session:
        assert len(session.scalars(select(Achievement)).all()) == 1


def test_unlinking_a_post_makes_it_untold_again(client, town, post):
    project = finished_project(town)
    client.put(f"{BASE}/posts/{post.id}/achievements", json={"achievements": [ref_of(project)]})

    again = client.put(f"{BASE}/posts/{post.id}/achievements", json={"achievements": []})

    assert again.json()["achievement_ids"] == []
    [item] = listing(client)
    assert item["id"] is not None and item["state"] == "untold" and item["posts"] == []


def test_a_candidate_that_does_not_exist_is_404(client, town, post):
    finished_project(town)

    response = client.put(
        f"{BASE}/posts/{post.id}/achievements",
        json={"achievements": [{"source_kind": "project_finished", "ref": "nope"}]},
    )

    assert error(response) == (404, "achievement_unknown")
    assert error(
        client.put(
            f"{BASE}/posts/{post.id}/achievements",
            json={"achievements": [{"source_kind": "manual", "ref": "nope"}]},
        )
    ) == (404, "achievement_unknown")


def test_dismissing_hides_it_from_untold_and_restoring_brings_it_back(client, town, post):
    project = finished_project(town)

    dismissed = client.post(
        f"{BASE}/achievements/dismiss", json=ref_of(project) | {"reason": "Ya fue noticia"}
    )

    assert dismissed.status_code == 200, dismissed.text
    assert dismissed.json()["state"] == "dismissed"
    assert dismissed.json()["dismissed_reason"] == "Ya fue noticia"
    refused = client.put(
        f"{BASE}/posts/{post.id}/achievements", json={"achievements": [ref_of(project)]}
    )
    assert error(refused) == (409, "achievement_dismissed")
    restored = client.post(f"{BASE}/achievements/{dismissed.json()['id']}/restore")
    assert restored.json()["state"] == "untold"
    assert restored.json()["dismissed_reason"] is None


def test_a_told_achievement_cannot_be_dismissed(client, town, post):
    project = finished_project(town)
    client.put(f"{BASE}/posts/{post.id}/achievements", json={"achievements": [ref_of(project)]})

    assert error(client.post(f"{BASE}/achievements/dismiss", json=ref_of(project))) == (
        409,
        "achievement_told",
    )


def test_a_manual_achievement_can_be_created_and_deleted_but_a_derived_one_cannot(
    client, town, post
):
    made = client.post(
        f"{BASE}/achievements",
        json={"title": " Convenio con la provincia ", "occurred_on": "2026-04-02"},
    )

    assert made.status_code == 201, made.text
    manual = made.json()
    assert (manual["source_kind"], manual["title"], manual["state"], manual["dashboard_key"]) == (
        "manual",
        "Convenio con la provincia",
        "untold",
        None,
    )
    assert client.delete(f"{BASE}/achievements/{manual['id']}").status_code == 204
    assert listing(client) == []
    derived = client.put(
        f"{BASE}/posts/{post.id}/achievements",
        json={"achievements": [ref_of(finished_project(town))]},
    ).json()["achievement_ids"][0]
    assert error(client.delete(f"{BASE}/achievements/{derived}")) == (409, "conflict")


def test_a_manual_achievement_is_not_dated_in_the_future(client, town):
    response = client.post(
        f"{BASE}/achievements", json={"title": "Algo", "occurred_on": "2026-06-16"}
    )

    assert response.status_code == 422


def test_a_viewer_cannot_link_dismiss_or_register(client, town, post):
    project = finished_project(town)
    member(client, "viewer", "ver@noetinger.test", town)

    assert client.get(f"{BASE}/achievements", params={"year": 2026}).status_code == 200
    assert (
        client.put(
            f"{BASE}/posts/{post.id}/achievements", json={"achievements": [ref_of(project)]}
        ).status_code
        == 403
    )
    assert client.post(f"{BASE}/achievements/dismiss", json=ref_of(project)).status_code == 403
    assert (
        client.post(
            f"{BASE}/achievements", json={"title": "x", "occurred_on": "2026-01-01"}
        ).status_code
        == 403
    )


def test_a_post_of_another_municipality_cannot_be_linked(client, town):
    other = make_municipality("Otra")
    foreign = make_post(other, make_account(other), published_on=date(2026, 5, 1))

    response = client.put(f"{BASE}/posts/{foreign.id}/achievements", json={"achievements": []})

    assert response.status_code == 404


def test_achievements_of_another_municipality_are_not_listed(client, town):
    other = make_municipality("Otra")
    make_achievement(other, title="Ajeno", occurred_on=DONE)
    finished_project(other, "Ajeno también")

    assert listing(client) == []


def test_a_stored_title_does_not_change_when_the_source_is_renamed(client, town, post):
    project = finished_project(town, "Nombre viejo")
    client.put(f"{BASE}/posts/{post.id}/achievements", json={"achievements": [ref_of(project)]})
    from sqlalchemy import update

    from gobernar360.dashboards.projects.models import Project

    with admin_session() as session, session.begin():
        session.execute(update(Project).where(Project.id == project.id).values(name="Nombre nuevo"))

    assert [item["title"] for item in listing(client)] == ["Nombre viejo"]


def test_the_list_is_of_the_year_and_newest_first(client, town):
    make_achievement(town, title="Primero", occurred_on=date(2026, 2, 1))
    make_achievement(town, title="Segundo", occurred_on=date(2026, 3, 1))
    make_achievement(town, title="Viejo", occurred_on=date(2025, 3, 1))

    assert [item["title"] for item in listing(client)] == ["Segundo", "Primero"]
    assert [item["title"] for item in listing(client, year=2025)] == ["Viejo"]
    default = client.get(f"{BASE}/achievements").json()
    assert [item["title"] for item in default] == ["Segundo", "Primero"]


def values(municipality, day=TODAY) -> dict:
    with tenant_session(municipality.id) as db:
        rows = summary.get_summary(system_context(db, municipality.id), day)
    return {row.key: row.value for row in rows}


def test_the_told_indicator_counts_the_last_ninety_days_and_skips_dismissed(client, town, post):
    one = make_achievement(town, title="Uno", occurred_on=date(2026, 6, 1))
    make_achievement(town, title="Dos", occurred_on=date(2026, 5, 1))
    make_achievement(town, title="Descartado", occurred_on=date(2026, 5, 2), state="dismissed")
    make_achievement(town, title="Viejo", occurred_on=date(2026, 1, 1))
    from tests.communication.factories import link

    link(town, post, one)

    assert values(town)["communication.achievements_told"] == pytest.approx(0.5)


def test_the_told_indicator_is_none_without_achievements(town, post):
    assert values(town)["communication.achievements_told"] is None
