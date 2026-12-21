"""Posts and the figures copied from the networks' statistics."""

import csv
import io
from datetime import date

from tests.communication.factories import BASE, make_account, make_post, member
from tests.contract import check_reference, check_trace
from tests.economic.factories import make_person


def new(account, **more) -> dict:
    return {
        "account_id": str(account.id),
        "published_on": "2026-06-01",
        "url": "https://www.instagram.com/p/abc",
        "format": "photo",
        "summary": "Obra de cordón cuneta",
        **more,
    }


def test_a_post_is_made_corrected_and_deleted(client):
    municipality = member(client)
    account = make_account(municipality, label="Municipalidad")

    made = client.post(
        f"{BASE}/posts",
        json=new(
            account, likes=10, comments=2, shares=3, saves=5, reach=500, metrics_as_of="2026-06-10"
        ),
    )

    assert made.status_code == 201, made.text
    post = made.json()
    assert post["account_label"] == "Municipalidad"
    assert post["interactions"] == 20
    assert post["achievement_ids"] == []
    fixed = client.put(
        f"{BASE}/posts/{post['id']}",
        json=new(account, likes=11, reach=500, metrics_as_of="2026-06-10"),
    )
    assert fixed.json()["likes"] == 11
    assert client.get(f"{BASE}/posts/{post['id']}").json()["likes"] == 11
    assert client.delete(f"{BASE}/posts/{post['id']}").status_code == 204
    assert client.get(f"{BASE}/posts").json() == {"items": [], "total": 0}


def test_interactions_is_empty_when_no_figure_was_copied(client):
    municipality = member(client)
    account = make_account(municipality)

    post = client.post(f"{BASE}/posts", json=new(account)).json()

    assert post["interactions"] is None


def test_the_url_is_the_identity_of_a_post(client):
    municipality = member(client)
    account = make_account(municipality)
    assert (
        client.post(
            f"{BASE}/posts", json=new(account, url="https://Instagram.com/p/abc/")
        ).status_code
        == 201
    )

    for same in (
        "https://instagram.com/p/abc?utm_source=x",
        "HTTPS://INSTAGRAM.COM/p/abc#top",
        "https://instagram.com/p/abc/",
    ):
        again = client.post(f"{BASE}/posts", json=new(account, url=same))
        assert again.status_code == 409, same
        assert again.json()["error"]["code"] == "communication_url_taken"
    assert client.get(f"{BASE}/posts").json()["total"] == 1


def test_a_post_keeps_its_url_normalised(client):
    municipality = member(client)
    account = make_account(municipality)

    post = client.post(
        f"{BASE}/posts", json=new(account, url="  HTTPS://Example.com/Path/?x=1 ")
    ).json()

    assert post["url"] == "https://example.com/Path"


def test_only_http_urls_are_accepted(client):
    municipality = member(client)
    account = make_account(municipality)

    for bad in ("javascript:alert(1)", "ftp://x.test/a", "instagram.com/p/abc", "", "https://"):
        response = client.post(f"{BASE}/posts", json=new(account, url=bad))
        assert response.status_code == 422, bad


def test_a_summary_naming_a_person_of_the_registry_is_refused(client):
    municipality = member(client)
    account = make_account(municipality)
    make_person(municipality, "Juana", "Pérez")

    refused = client.post(
        f"{BASE}/posts", json=new(account, summary="Visita de Juana Pérez a la obra")
    )

    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "communication_personal_data"
    assert (
        client.post(f"{BASE}/posts", json=new(account, summary="Visita a la obra")).status_code
        == 201
    )


def test_a_summary_has_at_most_200_characters(client):
    municipality = member(client)
    account = make_account(municipality)

    assert client.post(f"{BASE}/posts", json=new(account, summary="a" * 200)).status_code == 201
    assert (
        client.post(
            f"{BASE}/posts", json=new(account, url="https://x.test/2", summary="a" * 201)
        ).status_code
        == 422
    )


def test_figures_need_the_date_they_were_copied(client):
    municipality = member(client)
    account = make_account(municipality)

    assert client.post(f"{BASE}/posts", json=new(account, likes=3)).status_code == 422
    assert (
        client.post(
            f"{BASE}/posts", json=new(account, likes=-1, metrics_as_of="2026-06-02")
        ).status_code
        == 422
    )
    assert (
        client.post(f"{BASE}/posts", json=new(account, metrics_as_of="2026-06-02")).status_code
        == 201
    )


def test_a_post_is_not_published_in_the_future(client):
    municipality = member(client)
    account = make_account(municipality)

    assert (
        client.post(f"{BASE}/posts", json=new(account, published_on="2026-06-16")).status_code
        == 422
    )


def test_a_viewer_reads_and_cannot_write(client):
    municipality = member(client, "viewer")
    account = make_account(municipality)
    post = make_post(municipality, account, published_on=date(2026, 6, 1))

    assert client.get(f"{BASE}/posts").json()["total"] == 1
    assert client.post(f"{BASE}/posts", json=new(account)).status_code == 403
    assert client.put(f"{BASE}/posts/{post.id}", json=new(account)).status_code == 403
    assert client.delete(f"{BASE}/posts/{post.id}").status_code == 403


def test_the_list_searches_by_summary_ignoring_accents_and_pages(client):
    municipality = member(client)
    account = make_account(municipality)
    for number in range(12):
        make_post(
            municipality,
            account,
            published_on=date(2026, 5, number + 1),
            summary="Inauguración de plaza" if number % 2 else "Reunión",
        )

    found = client.get(f"{BASE}/posts", params={"q": "inauguracion"}).json()
    first = client.get(f"{BASE}/posts", params={"limit": 5}).json()

    assert found["total"] == 6
    assert first["total"] == 12 and len(first["items"]) == 5
    dates = [item["published_on"] for item in first["items"]]
    assert dates == sorted(dates, reverse=True)


def test_the_list_filters_by_account_format_and_year(client):
    municipality = member(client)
    city = make_account(municipality, label="Municipalidad")
    mayor = make_account(municipality, kind="mayor", label="Intendente")
    make_post(municipality, city, published_on=date(2026, 5, 1), format="photo")
    make_post(municipality, mayor, published_on=date(2026, 5, 2), format="video")
    make_post(municipality, mayor, published_on=date(2025, 5, 2), format="video")

    def total(**params):
        return client.get(f"{BASE}/posts", params=params).json()["total"]

    assert total(account_id=str(mayor.id)) == 2
    assert total(format="video", year=2026) == 1
    assert total(**{"from": "2026-05-02", "to": "2026-05-02"}) == 1


def test_a_post_cannot_use_an_account_of_another_municipality(client):
    from tests.factories import make_municipality

    other = make_account(make_municipality("Otra"))
    municipality = member(client)
    account = make_account(municipality)

    check_reference(client, "POST", f"{BASE}/posts", new(account), "account_id")
    assert (
        client.post(f"{BASE}/posts", json=new(account) | {"account_id": str(other.id)}).status_code
        == 422
    )


def test_posts_leave_a_trail(client):
    municipality = member(client)
    account = make_account(municipality)
    body = new(account, likes=1, metrics_as_of="2026-06-02")

    check_trace(client, "POST", f"{BASE}/posts", body, "create")


def test_the_csv_has_one_row_per_post(client):
    municipality = member(client)
    account = make_account(municipality, label="Municipalidad")
    make_post(
        municipality,
        account,
        published_on=date(2026, 5, 1),
        summary="=cmd",
        likes=4,
        comments=1,
        metrics_as_of=date(2026, 5, 3),
    )
    make_post(municipality, account, published_on=date(2026, 5, 2))

    response = client.get(f"{BASE}/export/posts.csv", params={"year": 2026})

    assert response.status_code == 200
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert rows[0][:4] == ["published_on", "account", "format", "url"]
    assert len(rows) == 3
    assert "'=cmd" in rows[1]


def test_posts_of_another_municipality_are_not_listed(client):
    from tests.factories import make_municipality

    other = make_municipality("Otra")
    make_post(other, make_account(other), published_on=date(2026, 5, 1))
    member(client)

    assert client.get(f"{BASE}/posts").json()["total"] == 0
