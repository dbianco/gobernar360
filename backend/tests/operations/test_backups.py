"""Backups of the real test database: made, kept, and restored over one that was destroyed."""

import os
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from typer.testing import CliRunner

from gobernar360.cli import app as cli
from gobernar360.core.config import get_settings
from gobernar360.core.db import Base, get_admin_engine
from gobernar360.operations import backups
from gobernar360.operations.backups import BackupError
from gobernar360.operations.storage import Directory
from tests.factories import make_membership, make_municipality, make_user
from tests.projects.factories import make_term

NOW = datetime(2026, 12, 7, 5, 0, tzinfo=UTC)

# In CI they have to be there: a backup nobody tried to restore is not one.
pytestmark = pytest.mark.skipif(
    shutil.which("pg_dump") is None and "CI" not in os.environ,
    reason="It needs pg_dump and pg_restore of PostgreSQL 16 in the PATH.",
)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    current = get_settings()
    monkeypatch.setattr(current, "backup_dir", str(tmp_path / "backups"))
    monkeypatch.setattr(current, "backup_key", Fernet.generate_key().decode())
    return current


@pytest.fixture
def server():
    """Another database of the server, to make and drop others from."""
    url = make_url(get_settings().admin_database_url).set(database="postgres")
    engine = create_engine(url, isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        yield connection
    engine.dispose()


def _create(settings, now=NOW):
    return backups.create(settings, [Directory(Path(settings.backup_dir))], now)


def _files(settings) -> list[str]:
    return sorted(file.name for file in Path(settings.backup_dir).iterdir())


def test_a_backup_is_encrypted_private_and_leaves_nothing_else(settings):
    make_user("ana@noetinger.test")

    backup = _create(settings)

    assert backup.name == "gobernar360-20261207T050000Z.dump.enc"
    assert _files(settings) == [backup.name]
    path = Path(settings.backup_dir) / backup.name
    assert path.stat().st_mode & 0o777 == 0o600
    assert backup.size == path.stat().st_size > 10_000
    content = path.read_bytes()
    assert b"PGDMP" not in content and b"ana@noetinger.test" not in content


def test_one_that_cannot_be_made_leaves_nothing(settings, monkeypatch):
    wrong = make_url(settings.admin_database_url).set(database="no_such_database")
    monkeypatch.setattr(settings, "admin_database_url", wrong.render_as_string(hide_password=False))

    with pytest.raises(BackupError, match="pg_dump failed: .*no_such_database"):
        _create(settings)

    assert _files(settings) == []


def test_without_the_programs_of_postgresql_it_says_so(settings, monkeypatch):
    monkeypatch.setenv("PATH", "/nowhere")

    with pytest.raises(BackupError, match="pg_dump is not installed"):
        _create(settings)


def _sandbox(settings, monkeypatch, server) -> str:
    """Work on a copy of the test database, which the other tests keep using."""
    original = make_url(settings.admin_database_url)
    name = f"{original.database}_sandbox"
    server.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    get_admin_engine().dispose()
    backup = _create(settings)
    server.execute(text(f'CREATE DATABASE "{name}"'))
    monkeypatch.setattr(
        settings,
        "admin_database_url",
        original.set(database=name).render_as_string(hide_password=False),
    )
    return backup.name


def _engine(settings, role: str | None = None):
    url = make_url(settings.admin_database_url)
    return create_engine(url.set(username=role, password=role) if role else url)


def _drop_all(server, prefix: str) -> None:
    names = server.scalars(
        text("SELECT datname FROM pg_database WHERE starts_with(datname, :prefix)"),
        {"prefix": prefix},
    ).all()
    for name in names:
        server.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))


def test_restoring_brings_back_the_rows_the_rules_and_the_triggers(settings, monkeypatch, server):
    noetinger, saira = make_municipality("Noetinger"), make_municipality("Saira")
    make_membership(make_user("ana@noetinger.test"), noetinger, admin=True)
    make_term(noetinger)
    make_term(saira)
    with get_admin_engine().connect() as connection:
        counted = {
            table.name: connection.scalar(select(func.count()).select_from(table))
            for table in Base.metadata.sorted_tables
        }
    name = _sandbox(settings, monkeypatch, server)
    sandbox = make_url(settings.admin_database_url).database
    try:
        # The volume was lost: there is an empty database with its name.
        result = CliRunner().invoke(cli, ["restore", "latest", "--yes"])

        assert result.exit_code == 0, result.output
        assert f"Restored {name}." in result.output
        assert f"The database there was is now {sandbox}_before_" in result.output
        engine = _engine(settings)
        with engine.connect() as connection:
            assert {
                table.name: connection.scalar(select(func.count()).select_from(table))
                for table in Base.metadata.sorted_tables
            } == counted
            assert connection.scalar(
                text("SELECT count(*) FROM pg_trigger WHERE tgname = 'assign_zones'")
            )
        engine.dispose()
        # And each municipality still sees only its own.
        engine = _engine(settings, "gobernar360_app")
        with engine.begin() as connection:
            terms = text("SELECT count(*) FROM projects_terms")
            assert connection.scalar(terms) == 0
            connection.execute(
                text("SELECT set_config('app.municipality_id', :id, true)"),
                {"id": str(noetinger.id)},
            )
            assert connection.scalar(terms) == 1
        engine.dispose()
        engine = _engine(settings, "gobernar360_public")
        with engine.connect() as connection:
            with pytest.raises(Exception, match="permission denied"):
                connection.scalar(terms)
        engine.dispose()
    finally:
        _drop_all(server, sandbox)


def test_a_backup_that_cannot_be_restored_leaves_the_database_as_it_was(
    settings, monkeypatch, server
):
    name = _sandbox(settings, monkeypatch, server)
    sandbox = make_url(settings.admin_database_url).database
    path = Path(settings.backup_dir) / name
    try:
        with _engine(settings).begin() as connection:
            connection.execute(text("CREATE TABLE mine (id int)"))
        monkeypatch.setattr(settings, "backup_key", Fernet.generate_key().decode())
        with pytest.raises(BackupError, match="The key is not the one"):
            backups.restore(path, settings, NOW)

        # One that decrypts and is not a dump.
        monkeypatch.setattr(backups, "_opened", _not_a_dump)
        with pytest.raises(BackupError, match="pg_restore failed"):
            backups.restore(path, settings, NOW)

        with _engine(settings).connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM mine")) == 0
        assert not server.scalar(
            text("SELECT count(*) FROM pg_database WHERE datname = :name"),
            {"name": f"{sandbox}_restoring"},
        )
    finally:
        _drop_all(server, sandbox)


class _not_a_dump:  # noqa: N801 - it stands for a function
    def __init__(self, path, settings):
        self._path = path.with_name("plain")

    def __enter__(self):
        self._path.write_text("hola")
        return self._path

    def __exit__(self, *error):
        self._path.unlink()


def _name(moment: datetime) -> str:
    return f"gobernar360-{moment:%Y%m%dT%H%M%SZ}.dump.enc"


def test_the_last_of_each_day_week_and_month_is_kept(settings, monkeypatch):
    monkeypatch.setattr(settings, "backup_keep_daily", 3)
    monkeypatch.setattr(settings, "backup_keep_weekly", 2)
    monkeypatch.setattr(settings, "backup_keep_monthly", 3)
    # Two a day for a hundred days, until Monday 7 December.
    names = [
        _name(NOW - timedelta(days=day, hours=hours)) for day in range(100) for hours in (0, 2)
    ]

    kept = set(names) - set(backups.expired([*names, "notas.txt"], settings))

    assert sorted(kept) == [
        _name(datetime(2026, month, day, 5))
        # The end of each of the two months before, the Sunday of last week and the last days.
        for month, day in ((10, 31), (11, 30), (12, 5), (12, 6), (12, 7))
    ]


def test_the_newest_one_is_never_deleted(settings, monkeypatch):
    for period in ("daily", "weekly", "monthly"):
        monkeypatch.setattr(settings, f"backup_keep_{period}", 0)

    assert backups.expired([_name(NOW), _name(NOW - timedelta(days=1))], settings) == [
        _name(NOW - timedelta(days=1))
    ]


# The commands


def test_the_command_makes_one_and_deletes_the_old_ones(settings, monkeypatch):
    directory = Path(settings.backup_dir)
    directory.mkdir()
    monkeypatch.setattr(settings, "backup_keep_weekly", 0)
    monkeypatch.setattr(settings, "backup_keep_monthly", 0)
    monkeypatch.setattr(settings, "backup_keep_daily", 1)
    (directory / _name(NOW - timedelta(days=400))).write_text("old")
    runner = CliRunner()
    late = runner.invoke(cli, ["check-backups"])
    assert late.exit_code == 1
    assert f"Without a backup of the last 26 hours: {directory}." in late.output

    made = runner.invoke(cli, ["backup"])

    assert made.exit_code == 0, made.output
    assert "MB. Old backups deleted: 1." in made.output
    [name] = _files(settings)
    assert runner.invoke(cli, ["list-backups"]).output == f"{directory}: 1\n  {name}\n"
    assert runner.invoke(cli, ["check-backups"]).output == "The backups are recent.\n"


def test_without_a_key_nothing_is_written(settings, monkeypatch):
    monkeypatch.setattr(settings, "backup_key", "")

    result = CliRunner().invoke(cli, ["backup"])

    assert result.exit_code == 2 and "GOBERNAR360_BACKUP_KEY is not set" in result.output
    assert not Path(settings.backup_dir).exists()


def test_the_daily_one_is_left_to_the_schedule(settings, monkeypatch):
    given = []
    monkeypatch.setattr("gobernar360.cli.run_forever", lambda jobs, now: given.extend(jobs))
    monkeypatch.setattr("gobernar360.cli.logs.configure", lambda log_format: None)

    assert CliRunner().invoke(cli, ["backup", "--daily-at", "02:00"]).exit_code == 0
    assert (given[0].name, given[0].daily_at.hour) == ("Backup", 2)
    wrong = CliRunner().invoke(cli, ["backup", "--daily-at", "25:00"])
    assert wrong.exit_code == 2 and "Use the form HH:MM" in wrong.output


def test_what_cannot_be_done_is_said(settings, monkeypatch):
    runner = CliRunner()
    missing = runner.invoke(cli, ["restore", "gobernar360-x.dump.enc", "--yes"])
    assert (missing.exit_code, missing.output) == (
        1,
        "There is no backup 'gobernar360-x.dump.enc'.\n",
    )
    monkeypatch.setenv("PATH", "/nowhere")
    assert runner.invoke(cli, ["backup"]).output.startswith("pg_dump is not installed")


def test_restoring_asks_first(settings):
    backup = _create(settings)

    result = CliRunner().invoke(cli, ["restore", backup.name], input="n\n")

    assert result.exit_code == 1
    assert f"Replace the database with {backup.name}?" in result.output
