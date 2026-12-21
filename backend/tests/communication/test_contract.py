"""The checks every resource gets: an audit trail and ids of another municipality refused."""

from datetime import date

from tests.communication.factories import BASE, make_account, make_post, member
from tests.contract import check_trace


def test_updates_leave_exactly_what_changed(client):
    municipality = member(client)
    account = make_account(municipality)
    post = make_post(municipality, account, published_on=date(2026, 6, 1), url="https://x.test/a")

    check_trace(
        client,
        "PUT",
        f"{BASE}/posts/{post.id}",
        {
            "account_id": str(account.id),
            "published_on": "2026-06-01",
            "url": "https://x.test/a",
            "format": "video",
            "summary": "Nuevo",
            "reach": None,
            "impressions": None,
            "likes": None,
            "comments": None,
            "shares": None,
            "saves": None,
            "link_clicks": None,
            "metrics_as_of": None,
        },
        "update",
    )
