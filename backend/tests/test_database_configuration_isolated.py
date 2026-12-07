"""Run directly with -B/unittest, never pytest collection or live fixtures.

Only synthetic mappings/text, fake engines and temporary nonprivate files.
Hard guards are installed before application imports. No database drivers allowed.
"""
import builtins
import importlib.abc
import io
import os
import platform
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import traceback
import unittest
from unittest.mock import Mock, patch

if __name__ != "__main__":
    raise unittest.SkipTest("Run this guarded configuration suite directly with Python -B.")


RUNTIME_ENVIRONMENT = ("SYSTEMROOT", "WINDIR", "TEMP", "TMP")


def child_environment(inherited):
    """Only inspect allowlisted runtime values, never enumerate secret values."""
    return {key: inherited[key] for key in RUNTIME_ENVIRONMENT if key in inherited}


if "--isolated-child" not in sys.argv:
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--isolated-child"],
        env=child_environment(os.environ), stdin=subprocess.DEVNULL, check=False,
    )
    raise SystemExit(result.returncode)

if any(key.upper() not in RUNTIME_ENVIRONMENT for key in os.environ):
    raise SystemExit("Isolated configuration runner rejected its child environment.")
sys.argv.remove("--isolated-child")
print("Isolated Python runtime:", sys.version.split()[0], flush=True)

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def forbidden(*args, **kwargs):
    raise AssertionError("Forbidden external operation in isolated configuration tests")


class NoDrivers(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {"psycopg", "psycopg2", "sqlite3", "pg8000", "alembic"}:
            forbidden()


sys.meta_path.insert(0, NoDrivers())
_open, _io_open, _os_open = builtins.open, io.open, os.open
EXPLICIT_PRIVATE_PATHS = set()
PRIVATE_NAMES = frozenset({
    ".pgpass", "pgpass.conf", "pg_service.conf", "credentials.json",
    "service-account.json", "credentials.ini", "secrets.toml", "id_rsa", "id_ed25519",
})
PRIVATE_DIRECTORIES = frozenset({".aws", ".azure", ".ssh", "private-config", "secrets"})


def private_path(file):
    if not isinstance(file, (str, bytes, os.PathLike)):
        return False
    path = Path(os.fsdecode(file))
    # Inspect lexical and canonical components, including symlink destinations.
    for candidate in (path.absolute(), path.resolve()):
        parts = tuple(part.casefold() for part in candidate.parts)
        if os.path.normcase(str(candidate)) in EXPLICIT_PRIVATE_PATHS:
            return True
        if any(part in PRIVATE_DIRECTORIES for part in parts):
            return True
        if any(part == ".env" or part.startswith((".env.", ".env-")) or part.endswith(".env") for part in parts):
            return True
        if parts and parts[-1] in PRIVATE_NAMES:
            return True
    return False


def safe_open(original):
    def guarded(file, *args, **kwargs):
        if private_path(file):
            forbidden()
        return original(file, *args, **kwargs)
    return guarded


builtins.open = safe_open(_open)
io.open = safe_open(_io_open)
os.open = safe_open(_os_open)


def audit_boundary(event, args):
    if event == "open" and args and private_path(args[0]):
        forbidden()
    if event in {"socket.__new__", "socket.connect", "socket.bind", "subprocess.Popen"}:
        forbidden()


sys.addaudithook(audit_boundary)
socket.create_connection = forbidden
socket.socket.connect = forbidden
socket.socket.connect_ex = forbidden
socket.getaddrinfo = forbidden

# SQLAlchemy consults platform.machine at import; Windows may launch a shell probe.
# Architecture is irrelevant to parser/mock tests: keep subprocess denial intact.
platform.machine = lambda: "isolated-synthetic-platform"

import sqlalchemy
from sqlalchemy import orm
sqlalchemy.create_engine = forbidden
sqlalchemy.engine.create_engine = forbidden
sqlalchemy.engine.create.create_engine = forbidden
sqlalchemy.engine.Engine.connect = forbidden
sqlalchemy.engine.Engine.raw_connection = forbidden
sqlalchemy.engine.Connection.execute = forbidden
sqlalchemy.engine.Connection.exec_driver_sql = forbidden
orm.Session.__init__ = forbidden
from backend.app import database_config as cfg
from backend.app import database as db
from backend.tests.test_database import DatabaseConfigurationTests

VALID = "postgresql+psycopg://synthetic:sentinel@127.0.0.1:5432/safesite_local"
DEMO = VALID.replace("safesite_local", "safesite_demo")
COMPLIANCE = "postgresql+psycopg://safesite_compliance_test:sentinel@127.0.0.1:5432/safesite_compliance_test"
COMPLIANCE_RUNNER = COMPLIANCE.replace("safesite_compliance_test:sentinel", "safesite_compliance_test_runner:sentinel").replace(":5432/", ":55439/")
INSURANCE = "postgresql+psycopg://safesite_insurance_test_runner:sentinel@127.0.0.1:55440/safesite_insurance_test"


class ResolverTests(unittest.TestCase):
    def resolve(self, value, **kwargs):
        return cfg.resolve_database_url({"DATABASE_URL": value}, **kwargs)

    def rejected(self, value, **kwargs):
        with self.assertRaises(cfg.DatabaseConfigurationError):
            self.resolve(value, **kwargs)

    def test_valid_local_and_loopback_variants(self):
        for host in ("127.0.0.1", "localhost", "[::1]"):
            with self.subTest(host=host):
                self.assertEqual(self.resolve(VALID.replace("127.0.0.1", host)).database, "safesite_local")

    def test_allowed_defaults_are_explicit_not_ambient(self):
        url = self.resolve(VALID.replace(":5432", "").replace("postgresql+psycopg", "postgresql"))
        self.assertEqual(url.port, 5432)
        self.assertEqual(url.drivername, "postgresql+psycopg")
        self.assertEqual(url.database, "safesite_local")

    def test_wrong_and_missing_database(self):
        for name in ("wrong", "", "safesite_local_suffix", "SAFESITE_LOCAL"):
            with self.subTest(name=name):
                self.rejected(VALID.replace("safesite_local", name))

    def test_missing_remote_multi_and_socket_hosts(self):
        for host in ("", "remote.invalid", "127.0.0.1,localhost", "%2Ftmp"):
            with self.subTest(host=host):
                self.rejected(VALID.replace("127.0.0.1", host))

    def test_invalid_or_wrong_ports(self):
        for port in ("abc", "0", "65536", "5433"):
            with self.subTest(port=port):
                self.rejected(VALID.replace("5432", port))

    def test_backend_and_driver(self):
        for driver in ("sqlite", "mysql", "postgresql+pg8000", "postgresql+untrusted"):
            with self.subTest(driver=driver):
                self.rejected(VALID.replace("postgresql+psycopg", driver))

    def test_missing_configuration(self):
        with self.assertRaisesRegex(cfg.DatabaseConfigurationError, "missing"):
            cfg.resolve_database_url({})

    def test_inherited_empty_and_whitespace_do_not_fallback(self):
        provider = Mock(side_effect=AssertionError("must not load dotenv"))
        for value in ("", "  ", "\t"):
            with self.subTest(value=repr(value)), self.assertRaisesRegex(cfg.DatabaseConfigurationError, "empty"):
                cfg.resolve_database_url({"DATABASE_URL": value}, dotenv_provider=provider)
        provider.assert_not_called()

    def test_inherited_valid_wins_without_io(self):
        provider = Mock(side_effect=AssertionError("must not load dotenv"))
        self.assertEqual(cfg.resolve_database_url({"DATABASE_URL": VALID}, dotenv_provider=provider).database, "safesite_local")
        provider.assert_not_called()

    def test_malformed_urls(self):
        for value in ("not-a-url", "postgresql://", VALID + "\n", VALID + " ", VALID + "#fragment"):
            with self.subTest(value=value):
                self.rejected(value)

    def test_duplicate_dotenv(self):
        with self.assertRaisesRegex(cfg.DatabaseConfigurationError, "structure"):
            cfg.resolve_database_url({}, dotenv_provider=lambda: f"DATABASE_URL={VALID}\nDATABASE_URL={VALID}\n")

    def test_embedded_signing_assignment(self):
        for separator in ("", " "):
            text = f"DATABASE_URL={VALID}{separator}SAFESITE_JWT_SECRET=SYNTHETIC_SENTINEL\n"
            with self.subTest(separator=separator), self.assertRaises(cfg.DatabaseConfigurationError):
                cfg.resolve_database_url({}, dotenv_provider=lambda: text)

    def test_separated_and_quoted_settings(self):
        text = f'DATABASE_URL="{VALID}"\nSAFESITE_JWT_SECRET=SYNTHETIC_SENTINEL\n'
        self.assertEqual(cfg.resolve_database_url({}, dotenv_provider=lambda: text).database, "safesite_local")

    def test_encoded_special_credentials_preserved(self):
        value = VALID.replace("synthetic:sentinel", "synthetic%40actor:p%40%3A%2F%23%25%3D%24")
        parsed = self.resolve(value)
        self.assertEqual(parsed.username, "synthetic@actor")
        self.assertEqual(parsed.password, "p@:/#%=$")

    def test_query_options_all_rejected(self):
        for option in ("host=remote.invalid", "dbname=wrong", "user=other", "service=other", "port=5433", "sslmode=require"):
            with self.subTest(option=option):
                self.rejected(VALID + "?" + option)

    def test_interpolation_never_expands(self):
        for value in ("${DATABASE_URL}", VALID.replace("safesite_local", "${TARGET}")):
            with self.subTest(value=value):
                self.rejected(value)
        with self.assertRaises(cfg.DatabaseConfigurationError):
            cfg.resolve_database_url({}, dotenv_provider=lambda: "DATABASE_URL=${DATABASE_URL}\n")

    def test_safe_errors_even_injected_parser_failure(self):
        sentinel = "SYNTHETIC_SECRET_SENTINEL"
        with patch.object(cfg, "make_url", side_effect=ValueError(sentinel)):
            try:
                self.resolve(VALID)
            except cfg.DatabaseConfigurationError as error:
                self.assertNotIn(sentinel, "".join(traceback.format_exception(error)))
                self.assertIsNone(error.__context__)
            else:
                self.fail("expected fixed configuration error")

    def test_provider_failure_is_safe(self):
        def provider():
            raise ValueError("SYNTHETIC_SECRET_SENTINEL")
        try:
            cfg.resolve_database_url({}, dotenv_provider=provider)
        except cfg.DatabaseConfigurationError as error:
            self.assertNotIn("SYNTHETIC_SECRET_SENTINEL", "".join(traceback.format_exception(error)))
            self.assertIsNone(error.__context__)
        else:
            self.fail("provider failure was not sanitized")

    def test_profiles_are_separate(self):
        self.assertEqual(self.resolve(DEMO, profile="demo").database, "safesite_demo")
        self.rejected(DEMO)
        self.rejected(VALID, profile="demo")
        self.rejected(VALID, profile="test")
        for value in (COMPLIANCE, COMPLIANCE_RUNNER, INSURANCE):
            self.assertIn(self.resolve(value, profile="test").database, cfg.TEST_TARGETS)
            self.rejected(value)
        self.rejected(INSURANCE.replace("55440", "5432"), profile="test")
        self.rejected(COMPLIANCE.replace("safesite_compliance_test:sentinel", "wrong:sentinel"), profile="test")

    def test_explicit_paired_test_migration_selection(self):
        for value in (COMPLIANCE, COMPLIANCE_RUNNER, INSURANCE):
            mapping = {"DATABASE_URL": value, "TEST_DATABASE_URL": value}
            self.assertIn(cfg.resolve_migration_url(mapping).database, cfg.TEST_TARGETS)
        with self.assertRaises(cfg.DatabaseConfigurationError):
            cfg.resolve_migration_url({"DATABASE_URL": VALID, "TEST_DATABASE_URL": COMPLIANCE})

    def test_selection_does_not_mutate_inputs_or_environment(self):
        environment = {"DATABASE_URL": VALID}
        original = dict(environment)
        process = dict(os.environ)
        self.resolve(VALID)
        cfg.resolve_database_url(environment)
        self.assertEqual(environment, original)
        self.assertEqual(dict(os.environ), process)

    def test_explicit_empty_engine_argument_never_falls_back(self):
        with patch.object(db, "get_database_url", side_effect=AssertionError("fallback")):
            with self.assertRaisesRegex(cfg.DatabaseConfigurationError, "empty"):
                db.create_database_engine("")

    def test_engine_is_only_mocked_and_receives_validated_object(self):
        fake = Mock()
        with patch.object(db, "create_engine", return_value=fake) as factory:
            self.assertIs(db.create_database_engine(VALID), fake)
            self.assertEqual(factory.call_args.args[0].database, "safesite_local")
            self.assertTrue(factory.call_args.kwargs["hide_parameters"])

    def test_engine_factory_error_is_credential_safe(self):
        with patch.object(db, "create_engine", side_effect=ValueError("SYNTHETIC_SECRET_SENTINEL")):
            try:
                db.create_database_engine(VALID)
            except cfg.DatabaseConfigurationError as error:
                self.assertIsNone(error.__context__)
                self.assertNotIn("SYNTHETIC_SECRET_SENTINEL", "".join(traceback.format_exception(error)))
            else:
                self.fail("engine failure was not sanitized")

    def test_explicit_guarded_test_engine_does_not_replace_application_config(self):
        environment = {"TEST_DATABASE_URL": COMPLIANCE, "DATABASE_URL": VALID}
        with patch.object(db.os, "environ", environment), patch.object(db, "create_engine", return_value=Mock()):
            db.create_database_engine(COMPLIANCE)
        self.assertEqual(environment["DATABASE_URL"], VALID)

    def test_session_rollback_and_close_with_injected_fake(self):
        session = Mock()
        with patch.object(db, "get_session_factory", return_value=lambda: session):
            iterator = db.get_db()
            next(iterator)
            with self.assertRaisesRegex(ValueError, "synthetic failure"):
                iterator.throw(ValueError("synthetic failure"))
        session.rollback.assert_called_once()
        session.close.assert_called_once()
        session.commit.assert_not_called()

    def test_session_database_error_is_sanitized(self):
        from sqlalchemy.exc import SQLAlchemyError
        session = Mock()
        failure = SQLAlchemyError("SYNTHETIC_SECRET_SENTINEL")
        with patch.object(db, "get_session_factory", return_value=lambda: session):
            iterator = db.get_db()
            next(iterator)
            try:
                iterator.throw(failure)
            except cfg.DatabaseConfigurationError as error:
                self.assertNotIn("SYNTHETIC_SECRET_SENTINEL", "".join(traceback.format_exception(error)))
                self.assertIsNone(error.__context__)
            else:
                self.fail("database failure was not sanitized")

    def test_explicit_engine_session_injection(self):
        engine = Mock()
        factory = Mock()
        with patch.object(db, "sessionmaker", return_value=factory) as maker:
            self.assertIs(db.create_session_factory(engine), factory)
            self.assertIs(maker.call_args.kwargs["bind"], engine)
        session = Mock()
        with patch.object(db, "get_session_factory", return_value=lambda: session):
            iterator = db.get_db()
            self.assertIs(next(iterator), session)
            with self.assertRaises(StopIteration):
                next(iterator)
        session.commit.assert_called_once()
        session.close.assert_called_once()

    def test_missing_local_does_not_disable_persistence(self):
        with patch.object(db.os, "environ", {"DATABASE_URL": ""}):
            with self.assertRaises(cfg.DatabaseConfigurationError):
                next(db.get_db())

    def test_signing_uses_synthetic_tempfiles_without_any_writes(self):
        signing = "SYNTHETIC_SIGNING_SENTINEL_0123456789"
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "synthetic-settings.txt"
            for ending in ("", "\n"):
                text = f"DATABASE_URL={VALID}\nSAFESITE_JWT_SECRET={signing}" + ending
                file.write_text(text, encoding="utf-8")
                before = file.read_bytes()
                self.assertEqual(cfg.require_signing_setting({}, file.read_text()), signing)
                self.assertEqual(file.read_bytes(), before)
            with self.assertRaises(cfg.DatabaseConfigurationError):
                cfg.require_signing_setting({}, f"DATABASE_URL={VALID}")
            with self.assertRaises(cfg.DatabaseConfigurationError):
                cfg.require_signing_setting({}, f"DATABASE_URL={VALID}SAFESITE_JWT_SECRET={signing}")
            with self.assertRaises(cfg.DatabaseConfigurationError):
                cfg.require_signing_setting({}, f"SAFESITE_JWT_SECRET={signing}\nSAFESITE_JWT_SECRET={signing}\n")

    def test_wrong_identity_stops_before_ddl_callback(self):
        ddl = Mock(side_effect=AssertionError("DDL must not run"))
        with self.assertRaises(cfg.DatabaseConfigurationError):
            cfg.require_database_identity("wrong", "safesite_local")
            ddl()
        ddl.assert_not_called()

    def test_imports_did_not_load_driver_or_alembic(self):
        for name in ("psycopg", "psycopg2", "sqlite3", "alembic"):
            self.assertNotIn(name, sys.modules)

    def test_entrypoint_syntax_and_same_connection_guard_order(self):
        import ast
        root = Path(__file__).resolve().parents[2]
        for relative in (
            "backend/app/database_config.py", "backend/app/database.py",
            "backend/app/local_runtime.py", "backend/app/bootstrap_local_accounts.py",
            "backend/app/bootstrap_demo_accounts.py", "backend/app/bootstrap_admin.py",
            "backend/app/auth.py", "alembic/env.py",
            "backend/tests/test_api.py", "backend/tests/test_image_assessment.py",
            "backend/tests/test_compliance.py",
            "backend/tests/test_local_bootstrap.py", "backend/tests/test_demo_bootstrap.py",
        ):
            ast.parse((root / relative).read_text(encoding="utf-8-sig"))
        source = (root / "alembic/env.py").read_text()
        online = source[source.index("def run_migrations_online"):]
        self.assertLess(online.index("require_database_identity("), online.index("context.configure("))
        self.assertIn("context.configure(connection=connection", online)
        self.assertIn("actual = connection.scalar", online)
        self.assertNotIn("assert ", online)
        self.assertIn("cleanup_database_resource(connectable.dispose)", online)
        self.assertIn("raise_migration_failure(failed, cleanup_failed)", online)


class CorrectionTests(unittest.TestCase):
    def assert_safe_failure(self, operation):
        try:
            operation()
        except cfg.DatabaseConfigurationError as error:
            self.assertNotIn("SYNTHETIC_SECRET_SENTINEL", "".join(traceback.format_exception(error)))
            self.assertIsNone(error.__context__)
            return str(error)
        self.fail("expected sanitized failure")

    def test_explicit_test_profile_never_falls_back(self):
        for extra in ({}, {"TEST_DATABASE_URL": ""}, {"TEST_DATABASE_URL": "  "}):
            environment = {"SAFESITE_DATABASE_PROFILE": "test", "DATABASE_URL": VALID, **extra}
            provider = Mock(side_effect=AssertionError("local fallback"))
            with self.subTest(extra=extra):
                self.assert_safe_failure(lambda: cfg.resolve_migration_url(environment, dotenv_provider=provider))
                with patch.object(db.os, "environ", environment):
                    self.assert_safe_failure(db.get_database_url)
            provider.assert_not_called()

    def test_application_and_migration_profile_matrix(self):
        for profile, value in (("local", VALID), ("demo", DEMO), ("test", COMPLIANCE_RUNNER), ("test", INSURANCE)):
            environment = {"SAFESITE_DATABASE_PROFILE": profile, "DATABASE_URL": value}
            if profile == "test":
                environment["TEST_DATABASE_URL"] = value
            with self.subTest(profile=profile, value=value), patch.object(db.os, "environ", environment):
                self.assertEqual(db.get_database_url(), cfg.resolve_migration_url(environment))

    def test_inconsistent_profiles_and_pairs_rejected(self):
        for environment in (
            {"SAFESITE_DATABASE_PROFILE": "local", "DATABASE_URL": VALID, "TEST_DATABASE_URL": COMPLIANCE},
            {"SAFESITE_DATABASE_PROFILE": "demo", "DATABASE_URL": DEMO, "TEST_DATABASE_URL": INSURANCE},
            {"SAFESITE_DATABASE_PROFILE": "test", "DATABASE_URL": VALID, "TEST_DATABASE_URL": COMPLIANCE},
            {"DATABASE_URL": VALID, "TEST_DATABASE_URL": ""},
            {"SAFESITE_DATABASE_PROFILE": "unknown", "DATABASE_URL": VALID},
        ):
            with self.subTest(environment=environment):
                self.assert_safe_failure(lambda: cfg.resolve_migration_url(environment))

    def test_application_exception_preserved_when_cleanup_succeeds(self):
        failure = RuntimeError("synthetic application failure")
        session = Mock()
        with patch.object(db, "get_session_factory", return_value=lambda: session):
            iterator = db.get_db()
            next(iterator)
            with self.assertRaises(RuntimeError) as raised:
                iterator.throw(failure)
        self.assertIs(raised.exception, failure)
        session.rollback.assert_called_once()
        session.close.assert_called_once()

    def test_rollback_failure_after_application_error_is_sanitized(self):
        session = Mock()
        session.rollback.side_effect = RuntimeError("SYNTHETIC_SECRET_SENTINEL")
        with patch.object(db, "get_session_factory", return_value=lambda: session):
            iterator = db.get_db()
            next(iterator)
            self.assert_safe_failure(lambda: iterator.throw(ValueError("synthetic application failure")))
        session.close.assert_called_once()

    def test_rollback_and_close_failures_after_database_error(self):
        from sqlalchemy.exc import SQLAlchemyError
        session = Mock()
        session.rollback.side_effect = SQLAlchemyError("SYNTHETIC_SECRET_SENTINEL")
        session.close.side_effect = SQLAlchemyError("SYNTHETIC_SECRET_SENTINEL")
        failure = SQLAlchemyError("SYNTHETIC_SECRET_SENTINEL")
        with patch.object(db, "get_session_factory", return_value=lambda: session):
            iterator = db.get_db()
            next(iterator)
            self.assert_safe_failure(lambda: iterator.throw(failure))
        session.rollback.assert_called_once()
        session.close.assert_called_once()

    def test_close_alone_failure_is_sanitized(self):
        session = Mock()
        session.close.side_effect = ValueError("SYNTHETIC_SECRET_SENTINEL")
        with patch.object(db, "get_session_factory", return_value=lambda: session):
            iterator = db.get_db()
            next(iterator)
            self.assert_safe_failure(lambda: next(iterator))
        session.commit.assert_called_once()

    def test_migration_disposal_primary_failure_has_priority(self):
        cleanup = Mock(side_effect=RuntimeError("SYNTHETIC_SECRET_SENTINEL"))
        failed = cfg.cleanup_database_resource(cleanup)
        cleanup.assert_called_once()
        primary = self.assert_safe_failure(lambda: cfg.raise_migration_failure(True, failed))
        alone = self.assert_safe_failure(lambda: cfg.raise_migration_failure(False, failed))
        self.assertIn("Migration stopped", primary)
        self.assertIn("cleanup failed", alone)
        self.assertIsNone(cfg.raise_migration_failure(False, False))

    def test_runtime_provider_io_and_decoding_failures(self):
        failures = [OSError("SYNTHETIC_SECRET_SENTINEL"), UnicodeDecodeError("utf-8", b"SYNTHETIC_SECRET_SENTINEL", 0, 1, "synthetic")]
        for failure in failures:
            fake_path = Mock()
            fake_path.read_text.side_effect = failure
            with self.subTest(kind=type(failure).__name__), patch.object(db, "ENV_FILE_PATH", fake_path):
                self.assert_safe_failure(db.project_dotenv_text)
                with patch.object(db.os, "environ", {}):
                    self.assert_safe_failure(lambda: db.get_runtime_setting("SYNTHETIC_SETTING"))

    def test_runtime_lookup_missing_empty_malformed_and_provider_failure(self):
        for text in ("", "SYNTHETIC_SETTING=\n", "SYNTHETIC_SETTING='unterminated\n", "SYNTHETIC_SETTING=${AMBIENT}\n"):
            with self.subTest(text=text), patch.object(db.os, "environ", {}), patch.object(db, "project_dotenv_text", return_value=text):
                self.assert_safe_failure(lambda: db.get_runtime_setting("SYNTHETIC_SETTING"))
        with patch.object(db.os, "environ", {}), patch.object(db, "project_dotenv_text", side_effect=ValueError("SYNTHETIC_SECRET_SENTINEL")):
            self.assert_safe_failure(lambda: db.get_runtime_setting("SYNTHETIC_SETTING"))

    def test_child_environment_allowlist(self):
        supplied = {"SYSTEMROOT": "synthetic-runtime", "TEMP": "synthetic-temp", "DATABASE_URL": "SYNTHETIC_SECRET_SENTINEL", "SAFESITE_JWT_SECRET": "SYNTHETIC_SECRET_SENTINEL", "PGPASSWORD": "SYNTHETIC_SECRET_SENTINEL", "PYTHONPATH": "untrusted"}
        selected = child_environment(supplied)
        self.assertEqual(selected, {"SYSTEMROOT": "synthetic-runtime", "TEMP": "synthetic-temp"})
        self.assertEqual(set(os.environ) - set(RUNTIME_ENVIRONMENT), set())
        if os.name == "nt":
            self.assertIn("SYSTEMROOT", os.environ)

    def test_private_paths_rejected_before_file_access(self):
        root = Path(__file__).resolve().parents[2]
        for relative in (".env", ".env.local", ".env.test", "config/runtime.env", "private-config/runtime.ini", "secrets/settings.json", ".aws/credentials", "credentials.json", ".pgpass"):
            with self.subTest(relative=relative):
                candidate = root / relative
                self.assertTrue(private_path(candidate))
                with self.assertRaises(AssertionError):
                    candidate.read_text()

    def test_explicit_private_path_with_synthetic_tempfile(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "synthetic-config.txt"
            file.write_text("synthetic contents", encoding="utf-8")
            key = os.path.normcase(str(file.resolve()))
            EXPLICIT_PRIVATE_PATHS.add(key)
            try:
                with self.assertRaises(AssertionError):
                    file.read_text()
                with self.assertRaises(AssertionError):
                    os.open(file, os.O_RDONLY)
            finally:
                EXPLICIT_PRIVATE_PATHS.remove(key)
            self.assertEqual(file.read_text(), "synthetic contents")

    def test_normal_source_and_test_access_remains_possible(self):
        self.assertFalse(private_path(__file__))
        self.assertIn("class CorrectionTests", Path(__file__).read_text())
        self.assertIsNotNone(db.create_session_factory)

    def test_engine_connection_session_and_sql_guards(self):
        operations = (
            lambda: sqlalchemy.create_engine("synthetic"),
            lambda: sqlalchemy.engine.Engine.connect(None),
            lambda: sqlalchemy.engine.Engine.raw_connection(None),
            lambda: sqlalchemy.engine.Connection.execute(None, "synthetic"),
            lambda: sqlalchemy.engine.Connection.exec_driver_sql(None, "synthetic"),
            lambda: orm.Session(),
        )
        for operation in operations:
            with self.subTest(operation=operation), self.assertRaises(AssertionError):
                operation()

    def test_network_and_import_guards(self):
        for operation in (lambda: socket.socket(), lambda: socket.create_connection(("synthetic.invalid", 1)), lambda: socket.getaddrinfo("synthetic.invalid", 1)):
            with self.assertRaises(AssertionError):
                operation()
        for name in ("psycopg", "psycopg2", "sqlite3", "pg8000", "alembic"):
            with self.subTest(name=name), self.assertRaises(AssertionError):
                __import__(name)

    def test_authentication_fixture_scoping_static_only(self):
        root = Path(__file__).resolve().parents[2]
        for name in ("test_api.py", "test_image_assessment.py", "test_compliance.py"):
            text = (root / "backend" / "tests" / name).read_text()
            self.assertIn("overrides = patch.dict(app.dependency_overrides)", text)
            self.assertIn("self.addCleanup(overrides.stop)", text)
        text = (root / "backend" / "tests" / "test_compliance.py").read_text()
        method = text.split("def test_policy_catalog_requires_authentication(self):", 1)[1].split("\n    def ", 1)[0]
        self.assertIn("app.dependency_overrides.pop(get_current_user, None)", method)
        self.assertNotIn("dependency_overrides.clear()", method)
        self.assertIn("401", method)


if __name__ == "__main__":
    unittest.main(verbosity=2)
