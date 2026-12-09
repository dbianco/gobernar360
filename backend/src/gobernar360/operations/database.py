"""Leaving the database ready for the application: its migrations and its roles."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url

from gobernar360.core.config import Settings

# Next to `src`, in the repository as in the image.
BACKEND = Path(__file__).resolve().parents[3]


def migrate() -> None:
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    command.upgrade(config, "head")


def set_role_passwords(settings: Settings, engine: Engine) -> list[str]:
    """Give each role the password the settings connect it with, creating it if it is not there.
    So changing one is changing the settings and starting again. Roles are of the whole server:
    any of its databases will do to connect to."""
    names = []
    with engine.begin() as connection:
        for value in (settings.database_url, settings.public_database_url):
            url = make_url(value)
            role, password = url.username, url.password
            found = connection.scalar(
                text("SELECT count(*) FROM pg_roles WHERE rolname = :role"), {"role": role}
            )
            # A statement like these takes no parameters: the database quotes them itself.
            statement = connection.scalar(
                text(
                    "SELECT format(CAST(:statement AS text), CAST(:role AS text), "
                    "CAST(:password AS text))"
                ),
                {
                    "statement": f"{'ALTER' if found else 'CREATE'} ROLE %I LOGIN NOSUPERUSER "
                    "NOBYPASSRLS NOCREATEDB NOCREATEROLE PASSWORD %L",
                    "role": role,
                    "password": password,
                },
            )
            connection.exec_driver_sql(statement.replace("%", "%%"))
            names.append(role)
    return names
