"""Fail-closed guards for PostgreSQL integration-test database operations."""

from __future__ import annotations

import os
import ipaddress
from pathlib import Path
from typing import Iterable

from dotenv import dotenv_values
from sqlalchemy import Engine, inspect, text
from sqlalchemy.engine import URL, make_url


EXPECTED_TEST_DATABASE = "safesite_compliance_test"
INSURANCE_TEST_DATABASE = "safesite_insurance_test"
INSURANCE_TEST_ROLE = "safesite_insurance_test_runner"
INSURANCE_TEST_PORT = 55440
FORBIDDEN_DATABASES = {"safesite_local", "safesite_demo", "safesite_restore_test"}
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _normalized_host(value: str | None) -> str:
    host = (value or "").strip("[]").casefold()
    if host == "localhost":
        return "loopback"
    try:
        if ipaddress.ip_address(host).is_loopback:
            return "loopback"
    except ValueError:
        pass
    return host


def _configured_application_urls() -> list[str]:
    """Read configured application URLs for comparison only; never use as fallback."""
    values: list[str] = []
    process_url = os.getenv("DATABASE_URL")
    if process_url:
        values.append(process_url)
    private_env_url = dotenv_values(PROJECT_ROOT / ".env").get("DATABASE_URL")
    if isinstance(private_env_url, str) and private_env_url:
        values.append(private_env_url)
    return values


def validate_test_database_url(
    test_url: str | None = None,
    *,
    application_urls: Iterable[str] | None = None,
    expected_database: str = EXPECTED_TEST_DATABASE,
) -> URL:
    """Validate an explicit local test URL without connecting or exposing secrets."""
    if not test_url:
        raise RuntimeError("TEST_DATABASE_URL is required; DATABASE_URL is never used for tests")

    try:
        target = make_url(test_url)
    except Exception as error:
        raise ValueError("TEST_DATABASE_URL is not a valid SQLAlchemy URL") from error

    host = _normalized_host(target.host)
    database = target.database or ""
    if not target.drivername.startswith("postgresql"):
        raise ValueError("TEST_DATABASE_URL must target PostgreSQL")
    if host != "loopback":
        raise ValueError("PostgreSQL integration tests are restricted to a local server")
    if database in FORBIDDEN_DATABASES:
        raise ValueError("Application databases cannot be used for integration tests")
    if expected_database not in {EXPECTED_TEST_DATABASE, INSURANCE_TEST_DATABASE}:
        raise ValueError("Unsupported disposable test database")
    if database != expected_database:
        raise ValueError(f"The only permitted test database for this suite is {expected_database}")
    if not target.username:
        raise ValueError("TEST_DATABASE_URL must use the dedicated test role")
    if expected_database == INSURANCE_TEST_DATABASE and (
        target.host != "127.0.0.1" or target.port != INSURANCE_TEST_PORT or target.username != INSURANCE_TEST_ROLE
    ):
        raise ValueError("Insurance tests require their exact isolated TCP endpoint and restricted role")

    configured_urls = list(application_urls) if application_urls is not None else _configured_application_urls()
    for configured_url in configured_urls:
        try:
            application = make_url(configured_url)
        except Exception as error:
            raise RuntimeError("Configured application database URL cannot be safely compared") from error
        if (
            application.host
            and _normalized_host(application.host) == host
            and (application.port or 5432) == (target.port or 5432)
            and application.database == database
        ):
            raise ValueError("Test target resolves to the configured application database")
        if application.username and application.username == target.username:
            raise ValueError("The test database must use a role separate from the application database")

    return target


def validate_database_identity(
    database: str,
    current_user: str,
    *,
    expected_user: str,
    role_flags: tuple[bool, bool, bool],
    owns_database: bool,
    can_create_schema_objects: bool,
    inherits_admin_role: bool,
    expected_database: str = EXPECTED_TEST_DATABASE,
) -> None:
    """Require the exact disposable DB and a non-privileged dedicated role."""
    if expected_database not in {EXPECTED_TEST_DATABASE, INSURANCE_TEST_DATABASE} or database != expected_database:
        raise RuntimeError("Connected PostgreSQL database is not the approved test database")
    if not current_user or current_user != expected_user:
        raise RuntimeError("Connected PostgreSQL role does not match the dedicated test role")
    if any(role_flags):
        raise RuntimeError("Test role must not be a superuser, create databases, or create roles")
    if not owns_database or not can_create_schema_objects:
        raise RuntimeError("Dedicated test role must own the test database and create objects only in its public schema")
    if inherits_admin_role:
        raise RuntimeError("Test role must not inherit superuser or database/role administration privileges")


def validate_initial_schema(table_names: Iterable[str], alembic_versions: Iterable[str] = ()) -> None:
    """Allow only a genuinely empty database or an empty Alembic marker table."""
    tables = set(table_names)
    versions = tuple(alembic_versions)
    if tables == {"alembic_version"} and not versions:
        return
    if tables == {"alembic_version"} and versions:
        raise RuntimeError("Test database contains migration history; refusing destructive setup")
    if tables:
        raise RuntimeError("Test database is not empty; refusing to run migrations or tests")
    if versions:
        raise RuntimeError("Test database contains migration history; refusing destructive setup")


def validate_teardown_schema(
    table_names: Iterable[str],
    alembic_versions: Iterable[str],
    *,
    expected_tables: set[str],
    expected_revision: str,
) -> None:
    """Permit teardown only for the exact schema and revision created by this suite."""
    actual_tables = set(table_names)
    if actual_tables != expected_tables | {"alembic_version"}:
        raise RuntimeError("Test database schema differs from the schema created by this suite; refusing teardown")
    versions = tuple(alembic_versions)
    if versions != (expected_revision,):
        raise RuntimeError("Test database migration revision is unexpected; refusing teardown")


def _connection_identity(engine: Engine, expected_user: str, expected_database: str = EXPECTED_TEST_DATABASE) -> str:
    with engine.connect() as connection:
        database, current_user, _current_schema = connection.execute(
            text("SELECT current_database(), current_user, current_schema()")
        ).one()
        role = connection.execute(text("""
            SELECT r.rolsuper, r.rolcreatedb, r.rolcreaterole,
                   d.datdba = r.oid,
                   has_database_privilege(current_user, current_database(), 'CREATE')
                       AND has_schema_privilege(current_user, 'public', 'CREATE'),
                   EXISTS (
                       SELECT 1 FROM pg_roles inherited
                       WHERE (inherited.rolsuper OR inherited.rolcreatedb OR inherited.rolcreaterole
                              OR inherited.rolreplication OR inherited.rolbypassrls)
                         AND pg_has_role(current_user, inherited.oid, 'MEMBER')
                   )
            FROM pg_roles r
            JOIN pg_database d ON d.datname = current_database()
            WHERE r.rolname = current_user
        """)).one_or_none()
    if role is None:
        raise RuntimeError("Unable to validate PostgreSQL test-role permissions")
    validate_database_identity(
        database,
        current_user,
        expected_user=expected_user,
        role_flags=tuple(bool(value) for value in role[:3]),
        owns_database=bool(role[3]),
        can_create_schema_objects=bool(role[4]),
        inherits_admin_role=bool(role[5]),
        expected_database=expected_database,
    )
    with engine.connect() as connection:
        unsafe = connection.execute(text("SELECT rolreplication OR rolbypassrls FROM pg_roles WHERE rolname=current_user")).scalar_one()
        if unsafe:
            raise RuntimeError("Test role must not have replication or bypass-RLS privileges")
    if _current_schema != "public":
        raise RuntimeError("PostgreSQL test connection must use the public schema")
    return database


def assert_empty_test_database(engine: Engine, *, expected_user: str, expected_database: str = EXPECTED_TEST_DATABASE) -> None:
    """Preflight before Alembic or any integration-test schema/data operation."""
    _connection_identity(engine, expected_user, expected_database)
    inspector = inspect(engine)
    tables = inspector.get_table_names(schema="public")
    versions: tuple[str, ...] = ()
    if "alembic_version" in tables:
        with engine.connect() as connection:
            versions = tuple(connection.execute(text("SELECT version_num FROM alembic_version")).scalars())
    validate_initial_schema(tables, versions)


def assert_test_schema_owned_by_run(
    engine: Engine,
    *,
    expected_user: str,
    expected_tables: set[str],
    expected_revision: str,
    expected_database: str = EXPECTED_TEST_DATABASE,
) -> None:
    """Revalidate identity/schema before the integration suite's destructive downgrade."""
    _connection_identity(engine, expected_user, expected_database)
    actual_tables = inspect(engine).get_table_names(schema="public")
    with engine.connect() as connection:
        versions = tuple(connection.execute(text("SELECT version_num FROM alembic_version")).scalars())
    validate_teardown_schema(
        actual_tables,
        versions,
        expected_tables=expected_tables,
        expected_revision=expected_revision,
    )
