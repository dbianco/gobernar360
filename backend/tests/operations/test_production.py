"""What an installation checks before serving anybody, and how it answers and writes."""

import io
import json
import logging
from datetime import time

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from typer.testing import CliRunner

from gobernar360.cli import _work_jobs
from gobernar360.cli import app as cli
from gobernar360.core import logs
from gobernar360.core.config import Settings, get_settings
from gobernar360.core.db import _engine, get_admin_engine
from gobernar360.main import create_app
from gobernar360.operations import checks, database
from tests.factories import login, make_membership, make_municipality, make_user

SERVER = "localhost:5434"


def _installed(**changes) -> Settings:
    """The settings of an installation that is in order."""
    passwords = {
        name: f"postgresql+psycopg://{role}:una-clave-bien-larga-{number}@db/gobernar360"
        for number, (name, role) in enumerate(
            {
                "database_url": "gobernar360_app",
                "admin_database_url": "gobernar360",
                "public_database_url": "gobernar360_public",
            }.items()
        )
    }
    return Settings(
        _env_file=None,
        **{
            "environment": "production",
            "cookie_secure": True,
            "app_url": "https://gobernar360.test",
            "secrets_key": Fernet.generate_key().decode(),
            "backup_key": Fernet.generate_key().decode(),
            **passwords,
            **changes,
        },
    )


def test_an_installation_in_order_has_no_problems():
    assert checks.check_settings(_installed()) == []


@pytest.mark.parametrize(
    ("changes", "name"),
    [
        (
            {"database_url": "postgresql+psycopg://gobernar360_app:gobernar360_app@db/g"},
            "DATABASE_URL",
        ),
        ({"admin_database_url": "postgresql+psycopg://o:corta@db/g"}, "ADMIN_DATABASE_URL"),
        (
            {"public_database_url": "postgresql+psycopg://p:CAMBIAR-por-otra-clave@db/g"},
            "PUBLIC_DATABASE_URL",
        ),
        ({"admin_database_url": "postgresql+psycopg://o@db/g"}, "ADMIN_DATABASE_URL"),
        ({"secrets_key": ""}, "SECRETS_KEY"),
        ({"secrets_key": "no es base64!"}, "SECRETS_KEY"),
        ({"backup_key": "CAMBIAR"}, "BACKUP_KEY"),
        ({"app_url": "http://gobernar360.test"}, "APP_URL"),
        ({"cookie_secure": False}, "COOKIE_SECURE"),
        ({"environment": "development"}, "ENVIRONMENT"),
    ],
)
def test_each_problem_of_the_settings_is_named(changes, name):
    [problem] = checks.check_settings(_installed(**changes))

    assert problem.startswith(f"GOBERNAR360_{name}: ")


def test_the_command_fails_while_there_is_something_to_correct(monkeypatch):
    result = CliRunner().invoke(cli, ["check-settings"])
    assert result.exit_code == 1
    assert "GOBERNAR360_DATABASE_URL: falta, es muy corta o es la del ejemplo." in result.output

    monkeypatch.setattr("gobernar360.cli.get_settings", _installed)
    result = CliRunner().invoke(cli, ["check-settings"])
    assert (result.exit_code, result.output) == (0, "La configuración está en orden.\n")


def test_the_roles_of_the_api_are_under_row_level_security(monkeypatch):
    checks.check_roles()

    monkeypatch.setattr(checks, "get_engine", get_admin_engine)
    with pytest.raises(RuntimeError) as error:
        checks.check_roles()

    message = str(error.value)
    assert "gobernar360 is a superuser; gobernar360 bypasses row-level security" in message
    assert "gobernar360 owns " in message
    assert "municipalities would not be isolated from each other" in message


def test_the_api_does_not_start_with_a_role_that_sees_everything(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(checks, "get_engine", get_admin_engine)
    # In development it is only a nuisance.
    with TestClient(create_app()) as client:
        assert client.get("/api/health").status_code == 200

    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(Settings, "known_passwords", lambda self: [])
    with pytest.raises(RuntimeError, match="would not be isolated"), TestClient(create_app()):
        pass


def test_in_production_the_api_does_not_document_itself(monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")
    monkeypatch.setattr(Settings, "known_passwords", lambda self: [])

    assert TestClient(create_app()).get("/api/docs").status_code == 404


def test_statements_in_an_error_do_not_show_their_values(monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")
    engine = _engine(get_settings().database_url)

    with engine.connect() as connection, pytest.raises(Exception) as error:
        connection.execute(text("SELECT 1 FROM nothing WHERE dni = :dni"), {"dni": "30111222"})

    assert "30111222" not in str(error.value)
    engine.dispose()


# Whether it is up and whether it can answer


def test_ready_says_whether_the_database_is_there_and_migrated(client, monkeypatch):
    assert client.get("/api/health/ready").json() == {"status": "ready"}

    monkeypatch.setattr(checks, "SCHEMA_REVISION", "9999")
    response = client.get("/api/health/ready")
    assert (response.status_code, response.json()) == (503, {"status": "schema"})

    with get_admin_engine().begin() as connection:
        connection.execute(text("REVOKE SELECT ON alembic_version FROM gobernar360_app"))
    try:
        assert client.get("/api/health/ready").json() == {"status": "schema"}
    finally:
        with get_admin_engine().begin() as connection:
            connection.execute(text("GRANT SELECT ON alembic_version TO gobernar360_app"))

    away = create_engine("postgresql+psycopg://nobody:x@localhost:1/none")
    monkeypatch.setattr(checks, "get_engine", lambda: away)
    response = client.get("/api/health/ready")
    assert (response.status_code, response.json()) == (503, {"status": "database"})
    # The process is still up: restarting it would mend nothing.
    assert client.get("/api/health").json() == {"status": "ok"}


def test_answers_are_not_kept_nor_guessed(client):
    make_membership(make_user(), make_municipality(), admin=True)
    login(client, "ana@noetinger.test")

    for path in ("/api/auth/me", "/api/nothing"):
        headers = client.get(path).headers
        assert headers["cache-control"] == "no-store"
        assert headers["x-content-type-options"] == "nosniff"


# How many passwords can be tried


def _try(client, email="ana@noetinger.test", password="wrong-password"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


@pytest.fixture
def few(monkeypatch):
    monkeypatch.setattr(get_settings(), "login_failures_limit", 3)
    monkeypatch.setattr(get_settings(), "login_failures_total", 5)


def test_after_some_failures_nobody_gets_in_until_the_window_ends(client, few):
    make_user("ana@noetinger.test", "the-right-password")
    for _ in range(3):
        assert _try(client).status_code == 401

    refused = _try(client, password="the-right-password")

    assert (refused.status_code, refused.json()["error"]["code"]) == (429, "rate_limited")
    assert 0 < int(refused.headers["retry-after"]) <= 15 * 60 + 1
    # Typed otherwise, it is the same email; another one is not.
    assert _try(client, " ANA@noetinger.test").status_code == 429
    assert _try(client, "eva@noetinger.test").status_code == 401

    with get_admin_engine().begin() as connection:
        connection.execute(
            text("UPDATE login_failures SET created_at = created_at - interval '16 minutes'")
        )
    assert _try(client, password="the-right-password").status_code == 200


def test_an_email_without_an_account_answers_the_same(client, few):
    answers = [_try(client, "nadie@noetinger.test") for _ in range(4)]

    assert [answer.status_code for answer in answers] == [401, 401, 401, 429]


def test_getting_in_starts_the_count_again(client, few):
    make_user("ana@noetinger.test", "the-right-password")
    for _ in range(2):
        for _ in range(2):
            _try(client)
        assert _try(client, password="the-right-password").status_code == 200


def test_many_emails_from_one_address_are_stopped_too(client, few):
    codes = [_try(client, f"user{number}@noetinger.test").status_code for number in range(6)]

    assert codes == [401] * 5 + [429]


def test_one_email_from_many_addresses_is_stopped_too(app, few):
    codes = []
    for number in range(6):
        other = TestClient(
            app, headers={"X-Requested-With": "gobernar360"}, client=(f"10.0.0.{number}", 1)
        )
        codes.append(_try(other).status_code)

    assert codes == [401] * 5 + [429]


def test_neither_the_email_nor_the_address_is_kept_and_nothing_for_long(client):
    _try(client)
    with get_admin_engine().begin() as connection:
        [row] = connection.execute(text("SELECT row::text FROM login_failures AS row")).scalars()
        assert "ana" not in row and "testclient" not in row
        connection.execute(
            text("UPDATE login_failures SET created_at = created_at - interval '25 hours'")
        )

    _try(client)

    with get_admin_engine().connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM login_failures")) == 1


# What is written


@pytest.fixture
def written(monkeypatch):
    """What goes to the standard output, with the logging of an installation."""
    root = logging.getLogger()
    before = root.handlers, root.level
    output = io.StringIO()
    monkeypatch.setattr("sys.stdout", output)
    logs.configure("json")
    yield lambda: [json.loads(line) for line in output.getvalue().splitlines()]
    root.handlers, root.level = before


def test_a_request_is_written_without_data_of_anybody(client, written):
    make_membership(make_user(), make_municipality(), grants={"social": "editor"})
    login(client, "ana@noetinger.test")
    identifier = "0ea3a087-e589-4d53-91f7-b7c4f0c1f015"
    client.get("/api/dashboards/social/people/lookup?dni=30111222")
    client.get(f"/api/dashboards/social/people/{identifier}")
    client.get("/api/nothing/30111222")
    client.get("/api/health")

    entries = [entry for entry in written() if entry["logger"] == "gobernar360.access"]

    assert [(entry["method"], entry["route"], entry["status"]) for entry in entries] == [
        ("POST", "/api/auth/login", 200),
        ("GET", "/api/dashboards/social/people/lookup", 200),
        ("GET", "/api/dashboards/social/people/{person_id}", 404),
        ("GET", "(no route)", 404),
    ]
    assert all(entry["ms"] >= 0 and entry["level"] == "info" for entry in entries)
    told = json.dumps(written())
    for secret in ("30111222", identifier, "ana@noetinger.test", "testclient"):
        assert secret not in told


def test_a_failure_is_written_with_its_trace(app, written, monkeypatch):
    def fail():
        raise RuntimeError("boom")

    monkeypatch.setattr(checks, "readiness", fail)
    app.dependency_overrides.clear()
    monkeypatch.setattr(logs, "QUIET", set())
    client = TestClient(app, raise_server_exceptions=False)

    assert client.get("/api/health/ready").status_code == 500
    [entry] = [entry for entry in written() if entry["logger"] == "gobernar360.access"]
    assert (entry["route"], entry["status"]) == ("/api/health/ready", 500)
    try:
        fail()
    except RuntimeError:
        logging.getLogger("x").exception("It failed.")
    assert "RuntimeError: boom" in written()[-1]["error"]


def test_in_development_a_line_is_for_people(monkeypatch, written):
    output = io.StringIO()
    monkeypatch.setattr("sys.stdout", output)
    logs.configure("text")

    logging.getLogger("gobernar360.x").info("Hola")

    assert output.getvalue().endswith(" INFO gobernar360.x: Hola\n")


# The database


def test_migrating_gives_the_roles_the_passwords_of_the_settings(monkeypatch):
    settings = get_settings()
    before = settings.database_url, settings.public_database_url
    strange = "cl%ve 'rara' \\ñ\""
    url = make_url(settings.public_database_url).set(
        username="gobernar360_migrate_test", password=strange
    )
    monkeypatch.setattr(settings, "public_database_url", url.render_as_string(hide_password=False))
    try:
        for _ in range(2):
            result = CliRunner().invoke(cli, ["migrate"])
            assert result.exit_code == 0, result.output
            assert "Roles: gobernar360_app, gobernar360_migrate_test." in result.output
        engine = create_engine(url)
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT current_user")) == "gobernar360_migrate_test"
        engine.dispose()
    finally:
        with get_admin_engine().begin() as connection:
            connection.execute(text("DROP ROLE IF EXISTS gobernar360_migrate_test"))
    assert settings.database_url == before[0]
    assert database.BACKEND.joinpath("alembic.ini").exists()


# The commands that keep running


def test_serving_trusts_the_proxy_and_writes_its_own_logs(monkeypatch):
    given = {}
    monkeypatch.setattr("uvicorn.run", lambda app, **options: given.update(options, app=app))
    formats = []
    monkeypatch.setattr("gobernar360.cli.logs.configure", formats.append)

    assert CliRunner().invoke(cli, ["serve", "--port", "9000"]).exit_code == 0

    assert formats == ["text"]
    assert given["app"] == "gobernar360.main:create_app"
    assert (given["port"], given["proxy_headers"], given["forwarded_allow_ips"]) == (
        9000,
        True,
        "*",
    )
    assert (given["log_config"], given["access_log"]) == (None, False)


def test_the_work_of_an_installation_can_all_be_done(client, monkeypatch, capsys):
    given = []
    monkeypatch.setattr("gobernar360.cli.run_forever", lambda jobs, now: given.extend(jobs))
    monkeypatch.setattr("gobernar360.cli.logs.configure", lambda log_format: None)

    assert CliRunner().invoke(cli, ["work"]).exit_code == 0

    assert [job.name for job in given] == [job.name for job in _work_jobs()]
    assert {job.name: job.daily_at for job in given if job.daily_at} == {
        "Monthly indicators": time(2, 30),
        "Old map layers": time(3, 0),
        "Unfinished files": time(3, 10),
        "Contacts of complaints": time(3, 20),
        "Notifications": time(7, 30),
    }
    for job in given:
        job.run()
    assert "Notification emails queued: 0" in capsys.readouterr().out
