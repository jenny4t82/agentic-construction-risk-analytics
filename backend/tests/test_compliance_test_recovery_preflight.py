"""Database-free tests for the disposable PostgreSQL recovery preflight."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT_PATH = Path(__file__).parents[2] / "scripts" / "preflight_compliance_test_recovery.py"
PROJECT_ROOT = SCRIPT_PATH.parents[1]
SPEC = importlib.util.spec_from_file_location("compliance_test_recovery_preflight", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
preflight = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = preflight
SPEC.loader.exec_module(preflight)

RECOVERY_PATH = Path(__file__).parents[2] / "scripts" / "recover_compliance_test_database.py"
RECOVERY_SPEC = importlib.util.spec_from_file_location("compliance_test_database_recovery", RECOVERY_PATH)
assert RECOVERY_SPEC is not None and RECOVERY_SPEC.loader is not None
recovery = importlib.util.module_from_spec(RECOVERY_SPEC)
sys.modules[RECOVERY_SPEC.name] = recovery
RECOVERY_SPEC.loader.exec_module(recovery)


def safe_snapshot() -> dict:
    tables = tuple(sorted(preflight.EXPECTED_PUBLIC_TABLES))
    return {
        "database": "safesite_compliance_test",
        "current_user": "safesite_compliance_test",
        "current_schema": "public",
        "role_flags": (False, False, False),
        "owns_database": True,
        "can_create_schema_objects": True,
        "inherits_admin_role": False,
        "schemas": ("public",),
        "schema_owners": (("public", "pg_database_owner"),),
        "public_schema_owner": "pg_database_owner",
        "tables": tables,
        "revisions": ("0004_compliance_management",),
        "row_counts": {name: 0 for name in tables if name != "alembic_version"},
        "relations": (),
        "non_test_role_owned_objects": (),
        "insurance_objects": (),
        "unexpected_relation_objects": (),
        "schema_diffs": (),
    }


class ComplianceTestRecoveryPreflightTests(unittest.TestCase):
    def test_exact_empty_0004_snapshot_is_eligible_for_manual_review(self):
        self.assertEqual(preflight.evaluate_snapshot(safe_snapshot()), [])

    def test_database_identity_revision_and_role_mismatches_stop(self):
        variants = (
            ("database", "safesite_local", "safesite_compliance_test"),
            ("current_user", "postgres", "dedicated safesite_compliance_test role"),
            ("revisions", ("0005_insurance_persistence",), "0004_compliance_management"),
            ("role_flags", (True, False, False), "privileges"),
            ("inherits_admin_role", True, "administrative role"),
        )
        for key, value, expected_text in variants:
            with self.subTest(key=key):
                snapshot = safe_snapshot()
                snapshot[key] = value
                self.assertIn(expected_text, " ".join(preflight.evaluate_snapshot(snapshot)))

    def test_nonempty_or_unexpected_schema_stops(self):
        snapshot = safe_snapshot()
        first_table = next(iter(snapshot["row_counts"]))
        snapshot["row_counts"][first_table] = 1
        snapshot["insurance_objects"] = ("insurance_incident_drafts",)
        snapshot["non_test_role_owned_objects"] = (("observations", "postgres"),)
        snapshot["schema_diffs"] = ("missing expected constraint",)
        snapshot["schemas"] = ("public", "unexpected_schema")
        reasons = " ".join(preflight.evaluate_snapshot(snapshot))
        for expected_text in (
            "contain rows",
            "migration-0005 objects",
            "not all owned",
            "differs from the checked-out 0004",
            "Unexpected non-system schemas",
        ):
            self.assertIn(expected_text, reasons)

    def test_missing_test_url_stops_without_opening_a_database(self):
        output = io.StringIO()
        with patch.dict(os.environ, {"TEST_DATABASE_URL": ""}), \
                patch.object(preflight, "create_database_engine", side_effect=AssertionError("must not connect")), \
                contextlib.redirect_stdout(output):
            result = preflight.main()
        self.assertEqual(result, 2)
        self.assertIn("TEST_DATABASE_URL is not explicitly set", output.getvalue())
        self.assertNotIn("must not connect", output.getvalue())

    def test_documented_direct_cli_invocation_imports_from_repository_root(self):
        environment = os.environ.copy()
        environment.pop("TEST_DATABASE_URL", None)
        result = subprocess.run(
            [sys.executable, str(SCRIPT_PATH.relative_to(PROJECT_ROOT))],
            cwd=PROJECT_ROOT,
            env=environment,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("TEST_DATABASE_URL is not explicitly set", result.stdout)
        self.assertNotIn("ModuleNotFoundError", result.stderr)
        self.assertNotIn("backend", result.stderr)

    def test_recovery_cli_imports_from_repository_root_without_database_url(self):
        environment = os.environ.copy()
        environment.pop("TEST_DATABASE_URL", None)
        result = subprocess.run(
            [sys.executable, str(RECOVERY_PATH.relative_to(PROJECT_ROOT))],
            cwd=PROJECT_ROOT,
            env=environment,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("TEST_DATABASE_URL is not explicitly set", result.stdout)
        self.assertNotIn("ModuleNotFoundError", result.stderr)
        self.assertNotIn("backend", result.stderr)

    def test_recovery_requires_explicit_test_url_before_preflight(self):
        output = io.StringIO()
        preflight_calls = []
        with contextlib.redirect_stdout(output):
            result = recovery.run_recovery(
                test_url=None,
                preflight=lambda _url: preflight_calls.append("called"),
            )
        self.assertEqual(result, 2)
        self.assertEqual(preflight_calls, [])
        self.assertIn("TEST_DATABASE_URL is not explicitly set", output.getvalue())

    def test_recovery_rejects_non_test_database_before_preflight(self):
        output = io.StringIO()
        preflight_calls = []
        with contextlib.redirect_stdout(output):
            result = recovery.run_recovery(
                test_url=(
                    "postgresql+psycopg://safesite_compliance_test:synthetic@"
                    "localhost:5432/safesite_restore_test"
                ),
                preflight=lambda _url: preflight_calls.append("called"),
            )
        self.assertEqual(result, 2)
        self.assertEqual(preflight_calls, [])
        self.assertIn("only permitted test database", output.getvalue())

    def test_recovery_cancels_without_exact_interactive_confirmation(self):
        output = io.StringIO()
        snapshot = safe_snapshot()
        preflight_calls = []
        downgrade_calls = []
        with contextlib.redirect_stdout(output):
            result = recovery.run_recovery(
                test_url=(
                    "postgresql+psycopg://safesite_compliance_test:synthetic@"
                    "localhost:5432/safesite_compliance_test"
                ),
                confirm=lambda _prompt: "yes",
                preflight=lambda url: preflight_calls.append(url) or snapshot,
                downgrade=lambda *args: downgrade_calls.append(args),
            )
        self.assertEqual(result, 1)
        self.assertEqual(len(preflight_calls), 1)
        self.assertEqual(downgrade_calls, [])
        self.assertIn("RECOVERY CANCELLED", output.getvalue())

    def test_recovery_rechecks_preflight_before_downgrade_and_runs_empty_guard(self):
        output = io.StringIO()
        snapshot = safe_snapshot()
        preflight_calls = []
        downgrade_calls = []
        guard_calls = []

        class FakeEngine:
            disposed = False

            def dispose(self):
                self.disposed = True

        engine = FakeEngine()
        test_url = (
            "postgresql+psycopg://safesite_compliance_test:synthetic@"
            "localhost:5432/safesite_compliance_test"
        )
        with contextlib.redirect_stdout(output):
            result = recovery.run_recovery(
                test_url=test_url,
                confirm=lambda _prompt: "safesite_compliance_test",
                preflight=lambda url: preflight_calls.append(url) or snapshot,
                downgrade=lambda config, revision: downgrade_calls.append((config, revision)),
                engine_factory=lambda _url: engine,
                empty_database_guard=lambda actual_engine, *, expected_user:
                    guard_calls.append((actual_engine, expected_user)),
            )
        self.assertEqual(result, 0)
        self.assertEqual(preflight_calls, [test_url, test_url])
        self.assertEqual(downgrade_calls[0][1], "base")
        self.assertEqual(guard_calls, [(engine, "safesite_compliance_test")])
        self.assertTrue(engine.disposed)

    def test_final_preflight_failure_never_calls_downgrade(self):
        output = io.StringIO()
        safe = safe_snapshot()
        dirty = safe_snapshot()
        dirty["revisions"] = ("0005_insurance_persistence",)
        snapshots = iter((safe, dirty))
        downgrade_calls = []
        with contextlib.redirect_stdout(output):
            result = recovery.run_recovery(
                test_url=(
                    "postgresql+psycopg://safesite_compliance_test:synthetic@"
                    "localhost:5432/safesite_compliance_test"
                ),
                confirm=lambda _prompt: "safesite_compliance_test",
                preflight=lambda _url: next(snapshots),
                downgrade=lambda *args: downgrade_calls.append(args),
            )
        self.assertEqual(result, 2)
        self.assertEqual(downgrade_calls, [])
        self.assertIn("RECOVERY STOP", output.getvalue())

    def test_downgrade_failure_does_not_run_guard_or_retry(self):
        output = io.StringIO()
        calls = []
        preflight_calls = []

        def fail_downgrade(*_args):
            calls.append("downgrade")
            raise OSError("synthetic migration failure")

        with contextlib.redirect_stdout(output):
            result = recovery.run_recovery(
                test_url=(
                    "postgresql+psycopg://safesite_compliance_test:synthetic@"
                    "localhost:5432/safesite_compliance_test"
                ),
                confirm=lambda _prompt: "safesite_compliance_test",
                preflight=lambda url: preflight_calls.append(url) or safe_snapshot(),
                downgrade=fail_downgrade,
                engine_factory=lambda _url: self.fail("post-check must not run"),
            )
        self.assertEqual(result, 2)
        self.assertEqual(calls, ["downgrade"])
        self.assertEqual(len(preflight_calls), 3)  # preflight, final preflight, read-only failure report
        self.assertIn("Post-failure read-only state inspection", output.getvalue())
        self.assertIn("No automatic cleanup or retry", output.getvalue())


if __name__ == "__main__":
    unittest.main()
