"""Pure database configuration. Importing this module performs no I/O."""

from collections.abc import Callable, Mapping
from io import StringIO
import re

from dotenv.parser import parse_stream
from sqlalchemy.engine import URL, make_url


class DatabaseConfigurationError(ValueError):
    """Fixed, credential-safe configuration failure."""


LOCAL_PORT = 5432  # Tracked .env.example and local setup contract.
HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
DRIVERS = frozenset({"postgresql", "postgresql+psycopg"})
TARGETS = {"local": "safesite_local", "demo": "safesite_demo"}
TEST_TARGETS = {"safesite_compliance_test", "safesite_insurance_test"}


def parse_settings(text: str) -> dict[str, str | None]:
    """Parse controlled dotenv text without interpolation, logging or mutation."""
    settings: dict[str, str | None] = {}
    invalid = False
    try:
        for binding in parse_stream(StringIO(text)):
            if binding.error:
                invalid = True
            if binding.key is not None:
                if binding.key in settings:
                    invalid = True
                settings[binding.key] = binding.value
    except Exception:
        invalid = True
    if invalid:
        raise DatabaseConfigurationError("Configuration structure is invalid.")
    return settings


def parse_database_url(value: str | URL | None) -> URL:
    """Only parse; never import a driver or construct an engine."""
    if value is None:
        raise DatabaseConfigurationError("Database configuration is missing.")
    if isinstance(value, str) and not value.strip():
        raise DatabaseConfigurationError("Database configuration is empty.")
    invalid = False
    url = None
    try:
        if isinstance(value, str) and (
            value != value.strip() or re.search(r"[\x00-\x20\x7f]", value)
            or "${" in value or "$" in value
        ):
            invalid = True
        else:
            url = make_url(value)
            # Force validation of parser properties (including the port).
            if url.drivername not in DRIVERS or not url.username or not url.host:
                invalid = True
            if url.port is not None and not 1 <= url.port <= 65535:
                invalid = True
            if not url.database or re.search(r"[\s/=\\?#$]", url.database):
                invalid = True
    except Exception:
        invalid = True
    # Raise outside the parser's except block: no secret-bearing exception context.
    if invalid or url is None:
        raise DatabaseConfigurationError("Database URL is invalid.")
    return url


def validate_database_url(value: str | URL | None, *, profile: str = "local") -> URL:
    url = parse_database_url(value)
    if url.query:
        raise DatabaseConfigurationError("Database connection options are not permitted.")
    if url.host not in HOSTS:
        raise DatabaseConfigurationError("Database host is not permitted.")
    if profile in TARGETS:
        if url.database != TARGETS[profile] or (url.port or LOCAL_PORT) != LOCAL_PORT:
            raise DatabaseConfigurationError("Database target is not permitted.")
    elif profile == "test":
        if url.database not in TEST_TARGETS:
            raise DatabaseConfigurationError("Test database target is not permitted.")
        if url.database == "safesite_insurance_test":
            if (url.host, url.port, url.username) != (
                "127.0.0.1", 55440, "safesite_insurance_test_runner"
            ):
                raise DatabaseConfigurationError("Test database target is not permitted.")
        elif url.username == "safesite_compliance_test_runner":
            if (url.host, url.port) != ("127.0.0.1", 55439):
                raise DatabaseConfigurationError("Test database target is not permitted.")
        elif url.username != "safesite_compliance_test":
            raise DatabaseConfigurationError("Test database role is not permitted.")
    else:
        raise DatabaseConfigurationError("Database profile is not permitted.")
    # Make allowed defaults explicit so libpq ambient PGPORT cannot select a server.
    # This never changes the database name or credential components.
    return url.set(
        port=url.port if url.port is not None else LOCAL_PORT,
        drivername="postgresql+psycopg" if url.drivername == "postgresql" else url.drivername,
    )


def resolve_database_url(
    environment: Mapping[str, str],
    *,
    dotenv_provider: Callable[[], str] | None = None,
    profile: str = "local",
) -> URL:
    """Select by presence. An invalid inherited value never falls back."""
    if "DATABASE_URL" in environment:
        value = environment["DATABASE_URL"]
    else:
        failed = False
        text = ""
        if dotenv_provider is not None:
            try:
                text = dotenv_provider()
            except Exception:
                failed = True
        if failed:
            raise DatabaseConfigurationError("Configuration could not be read.")
        value = parse_settings(text).get("DATABASE_URL")
    return validate_database_url(value, profile=profile)


def resolve_migration_url(
    environment: Mapping[str, str], *, dotenv_provider=None, profile: str | None = None,
) -> URL:
    """Shared application/migration selection; explicit test intent never falls back."""
    selected = profile if profile is not None else environment.get("SAFESITE_DATABASE_PROFILE")
    if selected is not None and selected not in {"local", "demo", "test"}:
        raise DatabaseConfigurationError("Database profile is not permitted.")
    test_present = "TEST_DATABASE_URL" in environment
    test_value = environment.get("TEST_DATABASE_URL")
    if test_present and (not isinstance(test_value, str) or not test_value.strip()):
        raise DatabaseConfigurationError("Test database configuration is empty.")
    if selected == "test" or (selected is None and test_present):
        if not test_present:
            raise DatabaseConfigurationError("Test database configuration is missing.")
        if environment.get("DATABASE_URL") != test_value:
            raise DatabaseConfigurationError("Test migration configuration does not match.")
        return resolve_database_url(environment, profile="test")
    if test_present:
        raise DatabaseConfigurationError("Database profile and test configuration do not match.")
    return resolve_database_url(
        environment, dotenv_provider=dotenv_provider, profile=selected or "local",
    )


def cleanup_database_resource(cleanup: Callable[[], None]) -> bool:
    """Attempt cleanup, returning only failure state, never an exception or message."""
    try:
        cleanup()
    except Exception:
        return True
    return False


def raise_migration_failure(primary_failed: bool, cleanup_failed: bool) -> None:
    """Report the primary sanitized failure ahead of a secondary cleanup failure."""
    if primary_failed:
        raise DatabaseConfigurationError("Migration stopped; verify configuration and recovery prerequisites.")
    if cleanup_failed:
        raise DatabaseConfigurationError("Migration cleanup failed; verify authorized recovery prerequisites.")


def require_database_identity(actual: str, expected: str) -> None:
    """Explicit, non-removable guard; caller supplies same-connection identity."""
    if actual != expected:
        raise DatabaseConfigurationError("Connected database identity is not permitted.")


def require_signing_setting(environment: Mapping[str, str], text: str) -> str:
    """No generation or writes. Validate structure even with an inherited secret."""
    settings = parse_settings(text)
    # Validate any declared URL before accepting signing configuration.
    if "DATABASE_URL" in settings:
        parse_database_url(settings["DATABASE_URL"])
    value = environment.get("SAFESITE_JWT_SECRET", settings.get("SAFESITE_JWT_SECRET"))
    if not isinstance(value, str) or len(value.strip()) < 32 or any(c.isspace() for c in value):
        raise DatabaseConfigurationError("Signing configuration requires separate setup.")
    return value
