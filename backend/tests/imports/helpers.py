"""What a person does in the import screen, as requests."""

from pathlib import Path

from tests.factories import REPOSITORY

API = "/api/imports"
FILES: Path = REPOSITORY / "backend/tests/imports/files"
HEADERS = {"Content-Type": "application/octet-stream"}


def post_file(client, kind: str, content: bytes | str, name="archivo.csv", dashboard="budget"):
    if isinstance(content, str):
        content = content.encode()
    return client.post(
        f"{API}/dashboards/{dashboard}/kinds/{kind}",
        params={"file_name": name},
        content=content,
        headers=HEADERS,
    )


def upload(client, kind: str, content: bytes | str, **more) -> dict:
    response = post_file(client, kind, content, **more)
    assert response.status_code == 201, response.text
    return response.json()


def sample(name: str) -> bytes:
    return (FILES / name).read_bytes()


def choose(client, draft: dict, **changes) -> dict:
    """Change the settings of a draft, keeping the rest."""
    options = draft["settings"]["options"] | changes.pop("options", {})
    body = draft["settings"] | {"options": options} | changes
    response = client.put(f"{API}/{draft['id']}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def rows(client, draft: dict, **params) -> list[dict]:
    response = client.get(f"{API}/{draft['id']}/rows", params={"limit": 200} | params)
    assert response.status_code == 200, response.text
    return response.json()["items"]


def problems(client, draft: dict) -> dict[int, list[tuple]]:
    """Why each rejected line was: its fields and reasons."""
    return {
        row["line"]: [(problem["field"], problem["message"]) for problem in row["problems"]]
        for row in rows(client, draft, action="rejected")
    }


def apply(client, draft: dict) -> dict:
    response = client.post(f"{API}/{draft['id']}/apply")
    assert response.status_code == 200, response.text
    return response.json()


def load(client, kind: str, content: bytes | str, **options) -> dict:
    """Load a file from end to end, all of its rows accepted."""
    draft = upload(client, kind, content)
    if options:
        draft = choose(client, draft, options=options)
    assert draft["preview"]["counts"]["rejected"] == 0, problems(client, draft)
    return apply(client, draft)
