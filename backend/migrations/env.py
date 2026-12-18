from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
# Loggers that already exist stay on: the tests run migrations in-process, and the
# application's log messages must still reach them.
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
# Importing the model modules registers their tables on Base.metadata.
import gobernar360.dashboards.budget.models  # noqa: E402, F401
import gobernar360.dashboards.cabinet.models  # noqa: E402, F401
import gobernar360.dashboards.communication.models  # noqa: E402, F401
import gobernar360.dashboards.complaints.models  # noqa: E402, F401
import gobernar360.dashboards.economic.models  # noqa: E402, F401
import gobernar360.dashboards.environment.models  # noqa: E402, F401
import gobernar360.dashboards.jobs.models  # noqa: E402, F401
import gobernar360.dashboards.maps.models  # noqa: E402, F401
import gobernar360.dashboards.procedures.models  # noqa: E402, F401
import gobernar360.dashboards.procurement.models  # noqa: E402, F401
import gobernar360.dashboards.projects.models  # noqa: E402, F401
import gobernar360.dashboards.social.models  # noqa: E402, F401
import gobernar360.dashboards.surveys.models  # noqa: E402, F401
import gobernar360.dashboards.traffic.models  # noqa: E402, F401
import gobernar360.platform.ai.models  # noqa: E402, F401
import gobernar360.platform.commitment_models  # noqa: E402, F401
import gobernar360.platform.field_models  # noqa: E402, F401
import gobernar360.platform.geo.models  # noqa: E402, F401
import gobernar360.platform.imports.models  # noqa: E402, F401
import gobernar360.platform.lifecycle.models  # noqa: E402, F401
import gobernar360.platform.models  # noqa: E402, F401
import gobernar360.platform.open_data.models  # noqa: E402, F401
import gobernar360.platform.resident_notice_models  # noqa: E402, F401
import gobernar360.platform.residents  # noqa: E402, F401
import gobernar360.platform.transparency.models  # noqa: E402, F401
import gobernar360.platform.visitor_limit  # noqa: E402, F401
from gobernar360.core.config import get_settings  # noqa: E402
from gobernar360.core.db import Base  # noqa: E402
from gobernar360.platform.geo.types import is_ours  # noqa: E402

target_metadata = Base.metadata
# Migrations always run as the owner role.
config.set_main_option("sqlalchemy.url", get_settings().admin_database_url)

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        include_object=is_ours,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata, include_object=is_ours
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
