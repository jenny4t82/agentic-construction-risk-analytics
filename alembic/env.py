"""Alembic configuration: shared validation and same-connection identity guard."""
import os
from logging.config import fileConfig
from alembic import context
from sqlalchemy import create_engine, pool, text
from backend.app.database import project_dotenv_text
from backend.app.database_config import (
    DatabaseConfigurationError, resolve_migration_url, require_database_identity,
    cleanup_database_resource, raise_migration_failure,
)
from backend.app.db_models import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = resolve_migration_url(os.environ, dotenv_provider=project_dotenv_text)
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True,
                      dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = resolve_migration_url(os.environ, dotenv_provider=project_dotenv_text)
    failed = False
    cleanup_failed = False
    connectable = None
    try:
        connectable = create_engine(url, poolclass=pool.NullPool, hide_parameters=True)
        with connectable.connect() as connection:
            with connection.begin():
                # This is the very connection used for DDL, not a discarded probe.
                actual = connection.scalar(text("SELECT current_database()"))
                require_database_identity(actual, url.database)
                actual_user = connection.scalar(text("SELECT current_user"))
                if actual_user != url.username:
                    raise DatabaseConfigurationError("Connected database role is not permitted.")
                context.configure(connection=connection, target_metadata=target_metadata)
                with context.begin_transaction():
                    context.run_migrations()
    except Exception:
        failed = True
    finally:
        if connectable is not None:
            cleanup_failed = cleanup_database_resource(connectable.dispose)
    raise_migration_failure(failed, cleanup_failed)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
