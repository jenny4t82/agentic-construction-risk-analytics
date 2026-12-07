"""Interactively downgrade only a verified empty disposable test database."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Callable
from unittest.mock import patch

# Direct execution sets sys.path[0] to scripts/, so make backend and scripts
# importable when this file is launched using the documented PowerShell command.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from alembic import command
from alembic.config import Config

from backend.app.database import create_database_engine
from backend.tests.postgres_test_safety import (
    EXPECTED_TEST_DATABASE,
    assert_empty_test_database,
    validate_test_database_url,
)
from scripts.preflight_compliance_test_recovery import (
    evaluate_snapshot,
    inspect_database,
    print_report,
)


def run_recovery(
    *,
    test_url: str | None = None,
    confirm: Callable[[str], str] = input,
    preflight: Callable[[str], dict[str, Any]] = inspect_database,
    downgrade: Callable[..., Any] | None = None,
    engine_factory: Callable[[str], Any] = create_database_engine,
    empty_database_guard: Callable[..., None] = assert_empty_test_database,
) -> int:
    """Run two full preflights, exact-name confirmation, real Alembic downgrade."""
    downgrade_started = False
    if not test_url:
        print("RECOVERY STOP — TEST_DATABASE_URL is not explicitly set.")
        print("DATABASE_URL and the project .env are never used as a fallback.")
        return 2

    try:
        target = validate_test_database_url(test_url)
        if target.username != EXPECTED_TEST_DATABASE:
            raise RuntimeError(
                "TEST_DATABASE_URL must use the dedicated safesite_compliance_test role"
            )

        print("Running the complete read-only preflight before confirmation.")
        first_snapshot = preflight(test_url)
        if not print_report(first_snapshot):
            return 2

        try:
            answer = confirm(
                "To downgrade this disposable database to base, type "
                "safesite_compliance_test exactly: "
            )
        except (EOFError, KeyboardInterrupt):
            print("RECOVERY CANCELLED — no migration command was run.")
            return 1
        if answer != EXPECTED_TEST_DATABASE:
            print("RECOVERY CANCELLED — confirmation did not match; no migration command was run.")
            return 1

        # Repeat the complete identity, ownership, schema, revision and row-count
        # inspection immediately before Alembic. Do not proceed on any mismatch.
        print("Confirmation received. Re-running the complete preflight before downgrade.")
        final_snapshot = preflight(test_url)
        if not print_report(final_snapshot):
            print("RECOVERY STOP — state changed or failed validation after confirmation.")
            return 2
        if evaluate_snapshot(final_snapshot):
            print("RECOVERY STOP — final preflight is not clean.")
            return 2

        config = Config(str(PROJECT_ROOT / "alembic.ini"))
        migration = downgrade or command.downgrade
        downgrade_started = True
        with patch.dict(os.environ, {"DATABASE_URL": target.render_as_string(hide_password=False)}):
            migration(config, "base")

        # This is a verification-only guard. If it fails, leave the resulting
        # database state untouched for manual inspection; never retry or clean up.
        engine = engine_factory(target.render_as_string(hide_password=False))
        try:
            empty_database_guard(engine, expected_user=EXPECTED_TEST_DATABASE)
        finally:
            engine.dispose()

        print("RECOVERY PASS — Alembic downgraded the disposable test database to base.")
        print("The existing empty-test-database guard passed. No cleanup or retry was needed.")
        return 0
    except (RuntimeError, ValueError) as error:
        if downgrade_started:
            print(
                "RECOVERY STOP — migration or post-check failed "
                f"({type(error).__name__}); connection details were suppressed."
            )
            _report_state_after_failure(test_url, preflight)
        else:
            print(f"RECOVERY STOP — safety validation failed: {error}")
        print("No automatic cleanup or retry was attempted.")
        return 2
    except Exception as error:
        # Driver and migration exceptions can include connection details. Keep
        # output redacted and leave the database as-is for manual inspection.
        print(
            "RECOVERY STOP — operation failed "
            f"({type(error).__name__}); connection details were suppressed."
        )
        if downgrade_started:
            _report_state_after_failure(test_url, preflight)
        print("No automatic cleanup or retry was attempted.")
        return 2


def _report_state_after_failure(
    test_url: str,
    preflight: Callable[[str], dict[str, Any]],
) -> None:
    """Collect a read-only state report after failure; never repair or retry."""
    print("Post-failure read-only state inspection:")
    try:
        snapshot = preflight(test_url)
        print_report(snapshot)
    except Exception as error:
        print(
            "State inspection also failed "
            f"({type(error).__name__}); connection details were suppressed."
        )


def main() -> int:
    return run_recovery()


if __name__ == "__main__":
    raise SystemExit(main())
