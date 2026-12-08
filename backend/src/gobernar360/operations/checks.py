"""What has to be true before serving anybody."""

from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError, ProgrammingError

from gobernar360.core.config import Settings
from gobernar360.core.db import SCHEMA_REVISION, get_engine, get_public_engine

READY, NO_DATABASE, OTHER_SCHEMA = "ready", "database", "schema"


def readiness() -> str:
    """Whether requests can be answered; if not, what is missing."""
    try:
        with get_engine().connect() as connection:
            revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
    except OperationalError:
        return NO_DATABASE
    except ProgrammingError:
        # It was never migrated, or not far enough for this role to be let read it.
        return OTHER_SCHEMA
    return READY if revision == SCHEMA_REVISION else OTHER_SCHEMA


def _above_its_rules(engine: Engine) -> list[str]:
    """Why row-level security would not apply to the role of an engine."""
    with engine.connect() as connection:
        role, is_super, bypasses, owned = connection.execute(
            text(
                "SELECT rolname, rolsuper, rolbypassrls, (SELECT count(*) FROM pg_class "
                "WHERE relowner = pg_roles.oid AND relkind IN ('r', 'p') "
                "AND relnamespace = 'public'::regnamespace) "
                "FROM pg_roles WHERE rolname = current_user"
            )
        ).one()
    reasons = {"is a superuser": is_super, "bypasses row-level security": bypasses}
    return [f"{role} {reason}" for reason, holds in reasons.items() if holds] + (
        [f"{role} owns {owned} tables"] if owned else []
    )


def check_roles() -> None:
    """Refuse to serve with a database role that would see every municipality."""
    found = [
        reason for get in (get_engine, get_public_engine) for reason in _above_its_rules(get())
    ]
    if found:
        raise RuntimeError(
            f"{'; '.join(found)}: municipalities would not be isolated from each other. Connect "
            "with the roles the migrations prepare (docs/instalacion.md)."
        )


def check_settings(settings: Settings) -> list[str]:
    """What is wrong with the settings of an installation, in Spanish: whoever installs reads it."""
    problems = [
        f"{name}: falta, es muy corta o es la del ejemplo." for name in settings.weak_secrets()
    ]
    if not settings.app_url.startswith("https://"):
        problems.append("GOBERNAR360_APP_URL: tiene que empezar con https://.")
    if not settings.cookie_secure:
        problems.append("GOBERNAR360_COOKIE_SECURE: tiene que ser true.")
    if settings.environment != "production":
        problems.append("GOBERNAR360_ENVIRONMENT: tiene que ser production.")
    return problems
