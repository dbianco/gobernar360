"""Export, restore and deletion of whole municipalities (task 08)."""

import json
import re
import uuid
import zipfile
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Column, ForeignKey, Numeric, String, Table, Text, Uuid, func, select, text
from typer.testing import CliRunner

from gobernar360.cli import app as cli
from gobernar360.core.db import Base, get_admin_engine, platform_session
from gobernar360.dashboards.procurement.ocds import open_id
from gobernar360.platform.lifecycle.export import write_archive
from gobernar360.platform.lifecycle.models import PlatformEvent
from gobernar360.platform.lifecycle.restore import ArchiveError, restore_archive
from gobernar360.platform.lifecycle.tables import (
    belongs_to,
    exported_tables,
    municipality_tables,
)
from gobernar360.platform.models import (
    DashboardGrant,
    Membership,
    Municipality,
    MunicipalityDashboard,
    PublicSettings,
    User,
)
from gobernar360.seed import DEMO_PASSWORD, seed_demo
from tests.factories import (
    admin_session,
    login,
    make_membership,
    make_municipality,
    make_user,
)

OPERATOR = "operador@gobernar360.test"
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
TODAY = datetime.now(UTC).date()


def _municipality(slug: str) -> Municipality:
    with admin_session() as session:
        return session.scalar(select(Municipality).where(Municipality.slug == slug))


def _counts(municipality_id: uuid.UUID) -> dict[str, int]:
    """Rows of each table of a municipality, with the owner's eyes."""
    with get_admin_engine().connect() as connection:
        return {
            table.name: connection.scalar(
                select(func.count()).select_from(table).where(belongs_to(table, municipality_id))
            )
            for table in municipality_tables()
        }


def _everything(client: TestClient) -> dict[str, str]:
    """The answer of every address that needs nothing but a member to be read."""
    answers = {}
    for path, methods in sorted(client.app.openapi()["paths"].items()):
        route = methods.get("get")
        if route is None or "{" in path or path.startswith(("/api/platform", "/api/auth/sso")):
            continue
        query = "&".join(
            f"{parameter['name']}={TODAY.year}"
            for parameter in route.get("parameters", [])
            if parameter["required"] and parameter["in"] == "query"
        )
        response = client.get(f"{path}?{query}")
        if response.headers.get("content-type", "").startswith(("application/json", "text/csv")):
            answers[path] = f"{response.status_code} {response.text}"
    return answers


def _enable_everything(municipality_id: uuid.UUID, client: TestClient) -> None:
    with admin_session() as session, session.begin():
        enabled = set(
            session.scalars(
                select(MunicipalityDashboard.dashboard_key).where(
                    MunicipalityDashboard.municipality_id == municipality_id
                )
            )
        )
        paths = client.app.openapi()["paths"]
        keys = {path.split("/")[3] for path in paths if path.startswith("/api/dashboards/")}
        session.add_all(
            MunicipalityDashboard(municipality_id=municipality_id, dashboard_key=key)
            for key in keys - enabled - {"{dashboard_key}"}
        )


def _activate(client: TestClient, municipality_id: uuid.UUID) -> None:
    response = client.post(
        "/api/auth/active-municipality", json={"municipality_id": str(municipality_id)}
    )
    assert response.status_code == 200, response.text


def _export(municipality: Municipality, path) -> None:
    with path.open("wb") as file:
        write_archive(municipality.id, file, datetime.now(UTC))


def test_a_restored_municipality_answers_as_the_original_everywhere(client, tmp_path):
    seed_demo()
    original = _municipality("noetinger")
    _enable_everything(original.id, client)
    with admin_session() as session, session.begin():
        page = session.scalar(
            select(PublicSettings).where(PublicSettings.municipality_id == original.id)
        )
        assert page.enabled
    archive = tmp_path / "noetinger.zip"
    _export(original, archive)

    with platform_session() as db:
        report = restore_archive(db, archive, TODAY, slug="noetinger-copia")
        copy_id = report.municipality.id

    login(client, "admin@noetinger.test", DEMO_PASSWORD)
    _activate(client, original.id)
    before = _everything(client)
    _activate(client, copy_id)
    after = _everything(client)

    # As the open contracting data writes them.
    published = {
        open_id(uuid.UUID(old)): open_id(uuid.UUID(new)) for old, new in report.ids.items()
    }

    def told(answer: str) -> object:
        """With the original's identifiers as the copy has them, and without the address."""
        renamed = UUID.sub(lambda found: report.ids.get(found.group(), found.group()), answer)
        # A release is identified by a digest of what it says, the address included.
        renamed = re.sub(r"(ocds-[\w-]+-\d+)-[a-p]{16}", r"\1", renamed)
        renamed = re.sub(
            r"\b[a-p]{32}\b", lambda found: published.get(found.group(), found.group()), renamed
        )
        status, body = renamed.replace("noetinger-copia", "noetinger").split(" ", 1)
        # What an object says does not depend on the order of its keys.
        return status, json.loads(body) if body.startswith(("{", "[")) else body

    # All the dashboards, lists, summaries and CSV files.
    assert len(before) > 100
    assert sum(answer.startswith("200") for answer in before.values()) > 90
    # This one says which municipality is the active one.
    paths = before.keys() - {"/api/auth/me"}
    assert [path for path in sorted(paths) if told(before[path]) != told(after[path])] == []
    # Also what the triggers write and what is published, which are not in the archive.
    counted = _counts(original.id)
    assert _counts(copy_id) == counted
    assert counted["record_zones"] > 0 and counted["public_dashboards"] > 0
    assert counted["audit_log"] > 0


def test_the_archive_says_what_it_has_and_has_no_secret(client, tmp_path):
    seed_demo()
    municipality = _municipality("noetinger")
    login(client, "admin@noetinger.test", DEMO_PASSWORD)
    path = tmp_path / "noetinger.zip"
    _export(municipality, path)

    counted = _counts(municipality.id)
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        contents = b"".join(archive.read(name) for name in archive.namelist()).decode()
        users = [json.loads(line) for line in archive.read("users.jsonl").splitlines()]
    rows = {table["name"]: table["rows"] for table in manifest["tables"]}
    assert rows == {table.name: counted[table.name] for table in exported_tables()}
    assert manifest["municipality"]["slug"] == "noetinger"
    assert (manifest["format"], manifest["version"]) == ("gobernar360-municipality", 1)
    assert {"id", "email", "full_name"} == {key for user in users for key in user}
    assert "admin@noetinger.test" in {user["email"] for user in users}
    # Nobody of the other municipality.
    assert "admin@comuna-demo.test" not in contents
    with admin_session() as session:
        hashes = [
            *session.scalars(select(User.password_hash).where(User.password_hash.is_not(None))),
            *session.scalars(text("SELECT token_hash FROM sessions")),
        ]
    assert len(hashes) > 1
    assert not any(value in contents for value in hashes)
    assert "argon2" not in contents


def _small(tmp_path):
    municipality = make_municipality("Saira")
    member = make_user("ana@saira.test")
    make_membership(member, municipality, grants={"projects": "editor"})
    path = tmp_path / "saira.zip"
    _export(municipality, path)
    return municipality, path


def _forget(municipality: Municipality, *emails: str) -> None:
    """As if the archive came from another installation."""
    with admin_session() as session, session.begin():
        session.execute(text("DELETE FROM municipality_dashboards"))
        session.delete(session.get(Municipality, municipality.id))
        for email in emails:
            session.delete(session.scalar(select(User).where(User.email == email)))


def test_members_keep_their_permissions_and_accounts_are_found_by_email(client, tmp_path):
    municipality, path = _small(tmp_path)
    _forget(municipality)

    with platform_session() as db:
        report = restore_archive(db, path, TODAY)

    assert report.new_accounts == []
    with admin_session() as session:
        membership = session.scalar(select(Membership))
        assert membership.municipality_id == report.municipality.id
        assert membership.user.email == "ana@saira.test"
        assert [(grant.dashboard_key, grant.level) for grant in membership.grants] == [
            ("projects", "editor")
        ]
        restored = session.get(Municipality, report.municipality.id)
        assert (restored.name, restored.slug, restored.kind, restored.created_at) == (
            municipality.name,
            "saira",
            municipality.kind,
            municipality.created_at,
        )


def test_an_unknown_account_is_made_without_a_password_and_reported(client, tmp_path):
    municipality, path = _small(tmp_path)
    _forget(municipality, "ana@saira.test")

    result = CliRunner().invoke(cli, ["import-municipality", str(path), "--name", "Saira bis"])

    assert result.exit_code == 0, result.output
    assert "Saira bis (saira): " in result.output
    assert "  ana@saira.test" in result.output
    with admin_session() as session:
        user = session.scalar(select(User).where(User.email == "ana@saira.test"))
        assert (user.full_name, user.password_hash) == ("Ana", None)
        event = session.scalar(select(PlatformEvent).where(PlatformEvent.action == "restored"))
        assert (event.slug, event.name, event.user_id) == ("saira", "Saira bis", None)
        assert event.details["new_accounts"] == 1


def _rewritten(path, tmp_path, change):
    """The archive with its files changed by `change(name, content)`; None leaves one out."""
    other = tmp_path / "changed.zip"
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(other, "w") as target:
        for name in source.namelist():
            content = change(name, source.read(name))
            if content is not None:
                target.writestr(name, content)
    return other


def _manifest(**changes):
    return lambda name, content: (
        json.dumps(json.loads(content) | changes).encode() if name == "manifest.json" else content
    )


def _other_columns(name, content):
    if name != "manifest.json":
        return content
    manifest = json.loads(content)
    manifest["tables"][0]["columns"].append("color")
    manifest["tables"].append({**manifest["tables"][0], "name": "horoscopes", "columns": ["id"]})
    return json.dumps(manifest).encode()


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (
            lambda name, content: content.replace(b"Ana", b"Eva"),
            "users.jsonl is not what the manifest says: it was changed.",
        ),
        (
            lambda name, content: None if name == "tables/memberships.jsonl" else content,
            "tables/memberships.jsonl is missing or damaged.",
        ),
        (
            lambda name, content: None if name == "manifest.json" else content,
            "It is not an archive of a municipality: it has no manifest.",
        ),
        (_manifest(format="other"), "It is not an archive of a municipality."),
        (_manifest(version=2), "The archive has version 2 of the format; this installation reads"),
        (_other_columns, "The archive is of another version of gobernar360: "),
        (_other_columns, "has other columns (color); horoscopes does not exist here."),
    ],
)
def test_an_archive_that_is_not_right_is_refused_whole(client, tmp_path, change, message):
    municipality, path = _small(tmp_path)
    _forget(municipality)

    result = CliRunner().invoke(
        cli, ["import-municipality", str(_rewritten(path, tmp_path, change))]
    )

    assert result.exit_code == 1
    assert "Nothing was changed. " in result.output
    assert message in result.output
    assert _municipality("saira") is None


def test_what_is_not_a_zip_is_refused(client, tmp_path):
    path = tmp_path / "notes.zip"
    path.write_text("not an archive")

    with pytest.raises(ArchiveError, match="It is not an archive of a municipality"):
        with platform_session() as db:
            restore_archive(db, path, TODAY)


@pytest.mark.parametrize(
    ("slug", "message"),
    [(None, "There already is a municipality 'saira'"), ("No va", "'No va' is not a slug")],
)
def test_the_slug_has_to_be_free_and_well_written(client, tmp_path, slug, message):
    _, path = _small(tmp_path)

    with pytest.raises(ArchiveError, match=message):
        with platform_session() as db:
            restore_archive(db, path, TODAY, slug=slug)


def test_a_restore_that_fails_halfway_leaves_no_row(client, tmp_path):
    """With its files and their sums in order, but a row the database refuses."""
    municipality, path = _small(tmp_path)
    _forget(municipality, "ana@saira.test")

    import hashlib

    with zipfile.ZipFile(path) as source:
        name = "tables/dashboard_grants.jsonl"
        broken = source.read(name).replace(b'"editor"', b'"emperor"')
        manifest = json.loads(source.read("manifest.json"))
    entry = next(entry for entry in manifest["tables"] if entry["file"] == name)
    entry["sha256"] = hashlib.sha256(broken).hexdigest()
    files = {name: broken, "manifest.json": json.dumps(manifest).encode()}
    path = _rewritten(path, tmp_path, lambda name, content: files.get(name, content))

    result = CliRunner().invoke(cli, ["import-municipality", str(path)])

    assert result.exit_code != 0
    with admin_session() as session:
        for model in (Municipality, User, Membership, DashboardGrant, PlatformEvent):
            assert session.scalar(select(func.count()).select_from(model)) == 0, model


# A dashboard only this test knows, with a table of its own and no code for any of this.
@pytest.fixture
def made_up_table(client):
    table = Table(
        "made_up_notes",
        Base.metadata,
        Column("id", Uuid, primary_key=True, default=uuid.uuid4),
        Column("municipality_id", ForeignKey("municipalities.id"), nullable=False),
        Column("previous_id", ForeignKey("made_up_notes.id")),
        Column("amount", Numeric(30, 10)),
        Column("author_id", ForeignKey("users.id")),
        Column("path", String(200)),
        Column("body", Text),
    )
    with get_admin_engine().begin() as connection:
        table.create(connection)
        connection.execute(text("GRANT ALL ON made_up_notes TO gobernar360_app"))
    yield table
    with get_admin_engine().begin() as connection:
        table.drop(connection)
    Base.metadata.remove(table)


def test_a_table_nobody_told_it_about_is_exported_restored_and_deleted(
    client, tmp_path, made_up_table
):
    municipality = make_municipality("Saira")
    other = make_municipality("Leones")
    writer = make_user("ex@saira.test")
    ids = sorted(uuid.uuid4() for _ in range(3))
    gone = uuid.uuid4()
    rows = [
        {
            "id": ids[index],
            "municipality_id": municipality.id,
            # The first points at the last, which comes after it.
            "previous_id": ids[2] if index == 0 else None,
            "amount": "12345678901234567890.0123456789",
            # Not a member: still the author.
            "author_id": writer.id,
            "path": f"/notes/{ids[1]}",
            "body": f'"{gone}" á\n\\',
        }
        for index in range(3)
    ]
    with get_admin_engine().begin() as connection:
        connection.execute(made_up_table.insert(), rows[::-1])
        connection.execute(
            made_up_table.insert(), {"id": uuid.uuid4(), "municipality_id": other.id}
        )
    path = tmp_path / "saira.zip"
    _export(municipality, path)

    with platform_session() as db:
        report = restore_archive(db, path, TODAY, slug="saira-copia")

    new = [uuid.UUID(report.ids[str(old)]) for old in ids]
    assert new == sorted(new) and not set(new) & set(ids)
    with get_admin_engine().connect() as connection:
        restored = connection.execute(
            select(made_up_table)
            .where(made_up_table.c.municipality_id == report.municipality.id)
            .order_by(made_up_table.c.id)
        ).all()
    assert [row.id for row in restored] == new
    assert [row.previous_id for row in restored] == [new[2], None, None]
    assert {str(row.amount) for row in restored} == {"12345678901234567890.0123456789"}
    assert {row.author_id for row in restored} == {writer.id}
    assert {row.path for row in restored} == {f"/notes/{new[1]}"}
    # It points at something that was already gone: nothing to point it at.
    assert {row.body for row in restored} == {f'"{gone}" á\n\\'}

    operator = make_user(OPERATOR, operator=True)
    login(client, operator.email)
    _suspend(client, report.municipality.id)
    assert _download(client, report.municipality.id).status_code == 200
    assert _delete(client, report.municipality.id, "Saira").status_code == 204
    assert _counts(report.municipality.id)["made_up_notes"] == 0
    assert _counts(municipality.id)["made_up_notes"] == 3
    assert _counts(other.id)["made_up_notes"] == 1


# The operator's side


def _url(municipality_id) -> str:
    return f"/api/platform/municipalities/{municipality_id}"


def _suspend(client, municipality_id) -> None:
    response = client.post(f"{_url(municipality_id)}/suspension", json={"reason": "Se muda"})
    assert response.status_code == 201


def _download(client, municipality_id):
    return client.post(f"{_url(municipality_id)}/export")


def _delete(client, municipality_id, name: str):
    return client.request("DELETE", _url(municipality_id), json={"name": name})


def _detail(client, municipality_id) -> dict:
    return next(
        item
        for item in client.get("/api/platform/municipalities").json()
        if item["id"] == str(municipality_id)
    )


def test_the_operator_downloads_an_archive_that_can_be_restored(client, tmp_path):
    municipality, _ = _small(tmp_path)
    operator = make_user(OPERATOR, operator=True)
    login(client, operator.email)
    assert _detail(client, municipality.id)["exported_at"] is None

    response = _download(client, municipality.id)

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    disposition = response.headers["content-disposition"]
    assert re.search(r'filename="saira-\d{4}-\d\d-\d\d\.zip"', disposition)
    assert _detail(client, municipality.id)["exported_at"] is not None
    path = tmp_path / "downloaded.zip"
    path.write_bytes(response.content)
    with platform_session() as db:
        assert restore_archive(db, path, TODAY, slug="otra").rows > 0
    with admin_session() as session:
        event = session.scalar(select(PlatformEvent))
        assert (event.action, event.municipality, event.user_id, event.user_name) == (
            "exported",
            municipality.id,
            operator.id,
            operator.full_name,
        )
        assert event.details["users"] == 1


def test_only_the_operator_exports_and_deletes(client, tmp_path):
    municipality, _ = _small(tmp_path)
    admin = make_user("admin@saira.test")
    make_membership(admin, municipality, admin=True)
    login(client, admin.email)

    assert _download(client, municipality.id).status_code == 403
    assert _delete(client, municipality.id, "Saira").status_code == 403


def test_deleting_needs_a_suspension_then_an_export_and_the_name(client, tmp_path):
    municipality, _ = _small(tmp_path)
    login(client, make_user(OPERATOR, operator=True).email)
    code = lambda response: (response.status_code, response.json()["error"]["code"])  # noqa: E731

    # One made while people were still working does not do.
    assert _download(client, municipality.id).status_code == 200
    assert code(_delete(client, municipality.id, "Saira")) == (409, "municipality_not_suspended")
    _suspend(client, municipality.id)
    assert code(_delete(client, municipality.id, "Saira")) == (409, "municipality_not_exported")
    assert _download(client, municipality.id).status_code == 200
    assert code(_delete(client, municipality.id, "saira")) == (422, "name_mismatch")
    assert _municipality("saira") is not None

    assert _delete(client, municipality.id, " Saira ").status_code == 204

    assert _municipality("saira") is None
    assert _delete(client, municipality.id, "Saira").status_code == 404
    with admin_session() as session:
        last = session.scalars(select(PlatformEvent).order_by(PlatformEvent.at)).all()[-1]
        assert (last.action, last.slug, last.name) == ("deleted", "saira", "Saira")
        assert last.details["rows"] > 0


def test_deleting_one_leaves_no_row_of_it_and_the_others_as_they_were(client):
    seed_demo()
    noetinger, commune = _municipality("noetinger"), _municipality("comuna-demo")
    with admin_session() as session, session.begin():
        shared = session.scalar(select(User).where(User.email == "carga@noetinger.test"))
        session.add(Membership(user_id=shared.id, municipality_id=commune.id))
        accounts = session.scalar(select(func.count()).select_from(User))
    before = _counts(commune.id)
    login(client, OPERATOR, DEMO_PASSWORD)
    _suspend(client, noetinger.id)
    assert _download(client, noetinger.id).status_code == 200

    assert _delete(client, noetinger.id, "Noetinger").status_code == 204

    assert _counts(commune.id) == before
    with get_admin_engine().connect() as connection:
        # Looked for in every table, whatever its columns are called.
        left = [
            table.name
            for table in Base.metadata.sorted_tables
            if table.name != "platform_events"
            and connection.scalar(
                text(f'SELECT count(*) FROM "{table.name}" AS row WHERE row::text LIKE :id'),
                {"id": f"%{noetinger.id}%"},
            )
        ]
    assert left == []
    with admin_session() as session:
        assert session.scalar(select(func.count()).select_from(User)) == accounts
    login(client, "carga@noetinger.test", DEMO_PASSWORD)
    me = client.get("/api/auth/me").json()
    assert [item["municipality"]["slug"] for item in me["memberships"]] == ["comuna-demo"]


def test_an_export_that_fails_leaves_no_file_and_no_record(client, tmp_path, monkeypatch):
    municipality, _ = _small(tmp_path)
    login(client, make_user(OPERATOR, operator=True).email)
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path / "temporary"))
    (tmp_path / "temporary").mkdir()

    def fail(*args):
        raise RuntimeError("disk full")

    monkeypatch.setattr("gobernar360.platform.operator_router.write_archive", fail)
    with pytest.raises(RuntimeError, match="disk full"):
        _download(client, municipality.id)

    assert list((tmp_path / "temporary").iterdir()) == []
    with admin_session() as session:
        assert session.scalar(select(func.count()).select_from(PlatformEvent)) == 0


def test_a_suspended_municipality_has_no_public_page_until_it_is_resumed(client):
    seed_demo()
    noetinger = _municipality("noetinger")
    anonymous = TestClient(client.app)
    shown = anonymous.get("/api/public/noetinger").json()
    assert shown["dashboards"]
    login(client, OPERATOR, DEMO_PASSWORD)

    _suspend(client, noetinger.id)
    assert anonymous.get("/api/public/noetinger").status_code == 404
    # Nor does anything else the operator changes bring it back.
    client.patch(_url(noetinger.id), json={"name": "Noetinger"})
    assert anonymous.get("/api/public/noetinger").status_code == 404

    assert client.delete(f"{_url(noetinger.id)}/suspension").status_code == 200
    assert anonymous.get("/api/public/noetinger").json() == shown


def test_the_command_writes_a_file_only_its_owner_reads(client, tmp_path):
    municipality, _ = _small(tmp_path)
    path = tmp_path / "out.zip"
    runner = CliRunner()

    result = runner.invoke(cli, ["export-municipality", "saira", "-o", str(path)])

    assert result.exit_code == 0, result.output
    assert re.search(r"out\.zip: \d+ rows of \d+ tables, 1 accounts", result.output)
    assert path.stat().st_mode & 0o777 == 0o600
    again = runner.invoke(cli, ["export-municipality", "saira", "-o", str(path)])
    assert again.exit_code == 2 and "already exists" in again.output
    unknown = runner.invoke(cli, ["export-municipality", "nada", "-o", str(tmp_path / "x.zip")])
    assert unknown.exit_code == 2 and "There is no municipality nada" in unknown.output
    assert not (tmp_path / "x.zip").exists()
    with admin_session() as session:
        event = session.scalar(select(PlatformEvent))
        assert (event.municipality, event.user_name) == (municipality.id, "")
        assert event.at - datetime.now(UTC) < timedelta(minutes=1)
