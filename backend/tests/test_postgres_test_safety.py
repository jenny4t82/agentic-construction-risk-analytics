"""Unit checks for fail-closed PostgreSQL test-target safety guards."""

import unittest
from unittest.mock import patch

from sqlalchemy.engine import make_url

from backend.tests.postgres_test_safety import (
    EXPECTED_TEST_DATABASE,
    INSURANCE_TEST_DATABASE,
    assert_empty_test_database,
    validate_database_identity,
    validate_initial_schema,
    validate_teardown_schema,
    validate_test_database_url,
)


class PostgreSQLTestSafetyTests(unittest.TestCase):
    def test_insurance_target_is_explicit_and_cannot_target_compliance(self):
        target = "postgresql+psycopg://safesite_insurance_test_runner:synthetic@127.0.0.1:55440/safesite_insurance_test"
        self.assertEqual(validate_test_database_url(target, application_urls=[], expected_database=INSURANCE_TEST_DATABASE).database, INSURANCE_TEST_DATABASE)
        with self.assertRaises(ValueError):
            validate_test_database_url(target, application_urls=[])
        for wrong in [target.replace("55440", "55439"), target.replace("insurance_test", "compliance_test"), target.replace("_runner:", "_admin:")]:
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                validate_test_database_url(wrong, application_urls=[], expected_database=INSURANCE_TEST_DATABASE)

    def test_missing_explicit_test_url_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "TEST_DATABASE_URL is required"):
            validate_test_database_url(None, application_urls=[])
        with patch.dict(
            "os.environ",
            {
                "DATABASE_URL": "postgresql+psycopg://app_role:secret@127.0.0.1:5432/safesite_local",
                "TEST_DATABASE_URL": "",
            },
        ):
            with self.assertRaisesRegex(RuntimeError, "TEST_DATABASE_URL is required"):
                validate_test_database_url(None)

    def test_application_database_names_are_rejected(self):
        for database in ("safesite_local", "safesite_demo"):
            with self.subTest(database=database), self.assertRaisesRegex(ValueError, "Application databases"):
                validate_test_database_url(
                    f"postgresql+psycopg://test_role:secret@127.0.0.1:5432/{database}",
                    application_urls=[],
                )

    def test_wrong_database_and_remote_host_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "only permitted test database"):
            validate_test_database_url(
                "postgresql+psycopg://test_role:secret@127.0.0.1:5432/other_db",
                application_urls=[],
            )
        with self.assertRaisesRegex(ValueError, "restricted to a local server"):
            validate_test_database_url(
                f"postgresql+psycopg://test_role:secret@example.invalid:5432/{EXPECTED_TEST_DATABASE}",
                application_urls=[],
            )

    def test_non_postgresql_or_missing_dedicated_role_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must target PostgreSQL"):
            validate_test_database_url("sqlite:///safesite_compliance_test", application_urls=[])
        with self.assertRaisesRegex(ValueError, "dedicated test role"):
            validate_test_database_url(
                f"postgresql+psycopg://127.0.0.1:5432/{EXPECTED_TEST_DATABASE}",
                application_urls=[],
            )

    def test_same_application_database_endpoint_or_role_is_rejected(self):
        target = f"postgresql+psycopg://test_role:secret@localhost:5432/{EXPECTED_TEST_DATABASE}"
        with self.assertRaisesRegex(ValueError, "resolves to the configured application database"):
            validate_test_database_url(
                target,
                application_urls=["postgresql+psycopg://app:secret@127.0.0.1:5432/safesite_compliance_test"],
            )
        with self.assertRaisesRegex(ValueError, "role separate"):
            validate_test_database_url(
                target,
                application_urls=["postgresql+psycopg://test_role:secret@127.0.0.1:5432/safesite_local"],
            )

    def test_valid_url_is_parsed_without_rendering_or_printing_credentials(self):
        url = validate_test_database_url(
            f"postgresql+psycopg://compliance_test:secret@localhost:5432/{EXPECTED_TEST_DATABASE}",
            application_urls=[],
        )
        self.assertEqual(url.database, EXPECTED_TEST_DATABASE)
        self.assertEqual(url.host, "localhost")
        self.assertEqual(url.username, "compliance_test")
        self.assertEqual(make_url(url.render_as_string(hide_password=True)).password, "***")

    def test_connection_identity_rejects_wrong_database_or_privileged_role(self):
        safe_role = {
            "expected_user": "compliance_test",
            "role_flags": (False, False, False),
            "owns_database": True,
            "can_create_schema_objects": True,
            "inherits_admin_role": False,
        }
        validate_database_identity(EXPECTED_TEST_DATABASE, "compliance_test", **safe_role)
        with self.assertRaisesRegex(RuntimeError, "not the approved test database"):
            validate_database_identity("safesite_local", "compliance_test", **safe_role)
        with self.assertRaisesRegex(RuntimeError, "must not be a superuser"):
            validate_database_identity(
                EXPECTED_TEST_DATABASE, "compliance_test", expected_user="compliance_test",
                role_flags=(True, False, False), owns_database=True,
                can_create_schema_objects=True, inherits_admin_role=False,
            )
        with self.assertRaisesRegex(RuntimeError, "must own the test database"):
            validate_database_identity(
                EXPECTED_TEST_DATABASE, "compliance_test", expected_user="compliance_test",
                role_flags=(False, False, False), owns_database=False,
                can_create_schema_objects=True, inherits_admin_role=False,
            )
        with self.assertRaisesRegex(RuntimeError, "must not inherit"):
            validate_database_identity(
                EXPECTED_TEST_DATABASE, "compliance_test", expected_user="compliance_test",
                role_flags=(False, False, False), owns_database=True,
                can_create_schema_objects=True, inherits_admin_role=True,
            )

    def test_existing_tables_or_migration_history_prevent_setup(self):
        validate_initial_schema([])
        validate_initial_schema(["alembic_version"], [])
        with self.assertRaisesRegex(RuntimeError, "not empty"):
            validate_initial_schema(["observations"])
        with self.assertRaisesRegex(RuntimeError, "migration history"):
            validate_initial_schema(["alembic_version"], ["0003_alert_dismissed_at"])

    def test_teardown_requires_expected_schema_and_revision(self):
        expected = {"observations", "compliance_evaluations"}
        validate_teardown_schema(
            expected | {"alembic_version"},
            ["0005_insurance_persistence"],
            expected_tables=expected,
            expected_revision="0005_insurance_persistence",
        )
        with self.assertRaisesRegex(RuntimeError, "refusing teardown"):
            validate_teardown_schema(
                expected | {"alembic_version", "unexpected_table"},
                ["0005_insurance_persistence"],
                expected_tables=expected,
                expected_revision="0005_insurance_persistence",
            )
        with self.assertRaisesRegex(RuntimeError, "revision is unexpected"):
            validate_teardown_schema(
                expected | {"alembic_version"},
                ["0003_alert_dismissed_at"],
                expected_tables=expected,
                expected_revision="0005_insurance_persistence",
            )


if __name__ == "__main__":
    unittest.main()
