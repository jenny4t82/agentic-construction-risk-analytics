"""Lazy validated database access; importing never reads private configuration."""

import os
from pathlib import Path
from typing import Generator, Optional

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from .database_config import (
    DatabaseConfigurationError, parse_settings, resolve_database_url,
    resolve_migration_url, validate_database_url,
)

DATABASE_URL_ENV = "DATABASE_URL"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE_PATH = PROJECT_ROOT / ".env"


def project_dotenv_text() -> str:
    """Runtime-only provider. Never called at import or by pure tests."""
    try:
        return ENV_FILE_PATH.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeError):
        pass
    raise DatabaseConfigurationError("Configuration could not be read.")


def load_project_environment() -> dict[str, str | None]:
    """Return settings without interpolation or environment mutation."""
    failed = False
    try:
        return parse_settings(project_dotenv_text())
    except Exception:
        failed = True
    if failed:
        raise DatabaseConfigurationError("Configuration could not be read.")


def get_runtime_setting(name: str) -> str | None:
    if name in os.environ:
        value = os.environ[name]
    else:
        value = load_project_environment().get(name)
    if not isinstance(value, str) or not value.strip() or "${" in value:
        raise DatabaseConfigurationError("Runtime configuration is missing or invalid.")
    return value


def get_database_url(*, profile: str | None = None) -> URL:
    return resolve_migration_url(os.environ, dotenv_provider=project_dotenv_text, profile=profile)


_cached_database_url: Optional[URL] = None
_cached_engine: Optional[Engine] = None
_cached_session_factory: Optional[sessionmaker[Session]] = None


def get_engine() -> Engine:
    global _cached_database_url, _cached_engine, _cached_session_factory
    url = get_database_url()
    if _cached_engine is not None and _cached_database_url == url:
        return _cached_engine
    if _cached_engine is not None:
        _cached_engine.dispose()
    _cached_engine = create_database_engine(url)
    _cached_database_url = url
    _cached_session_factory = None
    return _cached_engine


def get_session_factory() -> sessionmaker[Session]:
    global _cached_session_factory
    engine = get_engine()
    if _cached_session_factory is None or _cached_session_factory.kw.get("bind") is not engine:
        _cached_session_factory = create_session_factory(engine)
    return _cached_session_factory


def get_db() -> Generator[Optional[Session], None, None]:
    """Fail on bad local configuration. Isolated tests override this dependency."""
    session = get_session_factory()()
    database_failed = False
    cleanup_failed = False
    application_error = None
    try:
        yield session
        session.commit()
    except SQLAlchemyError:
        database_failed = True
    except BaseException as error:
        application_error = error
    finally:
        if database_failed or application_error is not None:
            try:
                session.rollback()
            except Exception:
                cleanup_failed = True
        try:
            session.close()
        except Exception:
            cleanup_failed = True
    if database_failed or cleanup_failed:
        raise DatabaseConfigurationError("Database operation failed; check authorized configuration.")
    if application_error is not None:
        raise application_error.with_traceback(application_error.__traceback__) from None


def create_database_engine(database_url: str | URL | None = None, *, profile: str | None = None) -> Engine:
    # None is omission; explicit empty must fail, never consult private files.
    if database_url is None:
        url = get_database_url(profile=profile)
    else:
        selected = profile if profile is not None else os.environ.get("SAFESITE_DATABASE_PROFILE", "local")
        if profile is None and "TEST_DATABASE_URL" in os.environ:
            # Explicit test engine injection (including guarded preflight/recovery)
            # need not replace the application's environment. Alembic still requires
            # the paired explicit URLs through resolve_migration_url.
            if os.environ.get("SAFESITE_DATABASE_PROFILE") not in {None, "test"}:
                raise DatabaseConfigurationError("Database profile and test configuration do not match.")
            configured = validate_database_url(os.environ["TEST_DATABASE_URL"], profile="test")
            url = validate_database_url(database_url, profile="test")
            if url != configured:
                raise DatabaseConfigurationError("Test database configuration does not match.")
        else:
            url = validate_database_url(database_url, profile=selected)
    try:
        return create_engine(url, hide_parameters=True)
    except Exception:
        pass
    raise DatabaseConfigurationError("Database engine could not be configured.")


def create_session_factory(engine: Optional[Engine] = None) -> sessionmaker[Session]:
    return sessionmaker(
        bind=engine if engine is not None else create_database_engine(),
        autoflush=False, expire_on_commit=False,
    )


def check_database_connection(engine: Optional[Engine] = None) -> bool:
    owns_engine = engine is None
    database_engine = engine if engine is not None else create_database_engine()
    try:
        with database_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False
    finally:
        if owns_engine:
            database_engine.dispose()
