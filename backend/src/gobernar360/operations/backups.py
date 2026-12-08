"""Encrypted copies of the whole database, and restoring them.

A backup is what `pg_dump` writes, encrypted, and it is read back as soon as it is made. Restoring
never touches the database in use until the copy is whole: it goes into a new one, which then
takes its place, and the old one stays aside under another name.
"""

import os
import re
import subprocess
from collections.abc import Iterable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.engine import URL, make_url

from gobernar360.core.config import Settings
from gobernar360.operations import encryption
from gobernar360.operations.database import set_role_passwords
from gobernar360.operations.storage import Storage

NAME = re.compile(r"gobernar360-(\d{8}T\d{6}Z)\.dump\.enc")
MOMENT = "%Y%m%dT%H%M%SZ"


class BackupError(Exception):
    """The backup could not be made or restored, and why."""


@dataclass(frozen=True)
class Backup:
    name: str
    size: int


def moment_of(name: str) -> datetime | None:
    match = NAME.fullmatch(name)
    return datetime.strptime(match[1], MOMENT).replace(tzinfo=UTC) if match else None


def _environment(url: URL) -> dict[str, str]:
    """The connection goes in the environment: other users of the machine see the arguments."""
    return os.environ | {
        "PGHOST": url.host or "localhost",
        "PGPORT": str(url.port or 5432),
        "PGUSER": url.username or "",
        "PGPASSWORD": url.password or "",
        "PGDATABASE": url.database or "",
    }


def _run(command: list[str], url: URL) -> None:
    try:
        done = subprocess.run(command, env=_environment(url), capture_output=True, check=False)
    except FileNotFoundError:
        raise BackupError(f"{command[0]} is not installed: it comes with PostgreSQL 16.") from None
    if done.returncode:
        raise BackupError(f"{command[0]} failed: {done.stderr.decode(errors='replace').strip()}")


def create(settings: Settings, storages: list[Storage], now: datetime) -> Backup:
    """A new backup, in every storage, already checked."""
    directory = Path(settings.backup_dir)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    name = f"gobernar360-{now.astimezone(UTC).strftime(MOMENT)}.dump.enc"
    final = directory / name
    with TemporaryDirectory(dir=directory, prefix=".making-") as temporary:
        plain, sealed = Path(temporary) / "plain", Path(temporary) / name
        url = make_url(settings.admin_database_url)
        _run(["pg_dump", "--format=custom", f"--file={plain}"], url)
        with plain.open("rb") as source, sealed.open("xb") as target:
            encryption.encrypt(source, target, settings.backup_key)
        plain.unlink()
        verify(sealed, settings)
        sealed.chmod(0o600)
        sealed.rename(final)
    for storage in storages:
        storage.put(final)
    return Backup(name, final.stat().st_size)


@contextmanager
def _opened(path: Path, settings: Settings):
    """The backup without its encryption, while it is needed."""
    with TemporaryDirectory(dir=path.parent, prefix=".reading-") as temporary:
        plain = Path(temporary) / "plain"
        try:
            with path.open("rb") as source, plain.open("xb") as target:
                encryption.decrypt(source, target, settings.backup_key)
        except encryption.WrongKeyOrDamaged as error:
            raise BackupError(f"{path.name}: {error}") from None
        yield plain


def verify(path: Path, settings: Settings) -> None:
    """It can be decrypted and read to its end. Whether it restores is known by restoring it."""
    with _opened(path, settings) as plain:
        _run(
            ["pg_restore", f"--file={os.devnull}", str(plain)],
            make_url(settings.admin_database_url),
        )


def expired(names: Iterable[str], settings: Settings) -> list[str]:
    """Those no longer needed: the last one of each of the latest days, weeks and months stays,
    counting those that have one. What is not a backup is nobody's to delete."""
    dated = sorted(((moment, name) for name in names if (moment := moment_of(name))), reverse=True)
    kept: set[str] = set()
    for period, count in (
        (lambda moment: moment.date(), settings.backup_keep_daily),
        (lambda moment: moment.isocalendar()[:2], settings.backup_keep_weekly),
        (lambda moment: (moment.year, moment.month), settings.backup_keep_monthly),
    ):
        latest: dict[object, str] = {}
        for moment, name in dated:
            latest.setdefault(period(moment), name)
        kept.update(list(latest.values())[:count])
    # Whatever the numbers say, the newest one is never deleted.
    kept.update(name for _, name in dated[:1])
    return [name for _, name in dated if name not in kept]


def prune(settings: Settings, storages: list[Storage]) -> int:
    deleted = 0
    for storage in storages:
        for name in expired(storage.names(), settings):
            storage.delete(name)
            deleted += 1
    return deleted


def find(name: str, storages: list[Storage]) -> tuple[Storage, str]:
    """A backup by its name, or the `latest`, in the first storage that has it."""
    for storage in storages:
        names = [other for other in storage.names() if moment_of(other)]
        if name == "latest" and names:
            return storage, max(names)
        if name in names:
            return storage, name
    raise BackupError(f"There is no backup {name!r}.")


def age(storage: Storage, now: datetime) -> timedelta | None:
    """How old the newest backup of a storage is."""
    moments = [moment for name in storage.names() if (moment := moment_of(name))]
    return now - max(moments) if moments else None


def _engine(settings: Settings) -> Engine:
    """Connected to another database of the server: one in use cannot be renamed."""
    url = make_url(settings.admin_database_url).set(database="postgres")
    return create_engine(url, isolation_level="AUTOCOMMIT")


def _exists(connection: Connection, database: str) -> bool:
    return bool(
        connection.scalar(
            text("SELECT count(*) FROM pg_database WHERE datname = :name"), {"name": database}
        )
    )


def _rename(connection: Connection, database: str, other: str) -> None:
    connection.execute(
        text(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = :name AND pid <> pg_backend_pid()"
        ),
        {"name": database},
    )
    connection.execute(text(f'ALTER DATABASE "{database}" RENAME TO "{other}"'))


def restore(path: Path, settings: Settings, now: datetime) -> str | None:
    """Put the backup in the place of the database; the name the old one was left under."""
    url = make_url(settings.admin_database_url)
    database = url.database or ""
    incoming = f"{database}_restoring"
    engine = _engine(settings)
    try:
        # The backup gives them permissions, and a new server does not have them.
        set_role_passwords(settings, engine)
        with _opened(path, settings) as plain, engine.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{incoming}" WITH (FORCE)'))
            connection.execute(text(f'CREATE DATABASE "{incoming}"'))
            try:
                _run(
                    [
                        "pg_restore",
                        "--exit-on-error",
                        "--single-transaction",
                        f"--dbname={incoming}",
                        str(plain),
                    ],
                    url.set(database=incoming),
                )
            except BackupError:
                connection.execute(text(f'DROP DATABASE "{incoming}" WITH (FORCE)'))
                raise
            aside = None
            if _exists(connection, database):
                aside = f"{database}_before_{now.astimezone(UTC).strftime('%Y%m%d%H%M%S')}"
                _rename(connection, database, aside)
            _rename(connection, incoming, database)
            return aside
    finally:
        engine.dispose()
