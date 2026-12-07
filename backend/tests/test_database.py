"""Mock-only database adapter regression tests; never create a real engine."""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app import database as db
from backend.app.database_config import DatabaseConfigurationError

VALID = "postgresql+psycopg://synthetic:sentinel@127.0.0.1:5432/safesite_local"


class DatabaseConfigurationTests(unittest.TestCase):
    def test_import_did_not_load_private_settings(self):
        with patch.object(db, "project_dotenv_text", side_effect=AssertionError("private file")):
            with patch.object(db.os, "environ", {"DATABASE_URL": VALID}):
                self.assertEqual(db.get_database_url().database, "safesite_local")

    def test_project_env_path_is_source_relative(self):
        self.assertEqual(db.ENV_FILE_PATH, Path(__file__).resolve().parents[2] / ".env")

    def test_missing_and_empty_configuration_are_rejected(self):
        with patch.object(db.os, "environ", {}), patch.object(db, "project_dotenv_text", return_value=""):
            with self.assertRaises(DatabaseConfigurationError):
                db.get_database_url()
        with patch.object(db.os, "environ", {"DATABASE_URL": ""}):
            with self.assertRaises(DatabaseConfigurationError):
                db.get_database_url()

    def test_explicit_empty_does_not_fallback(self):
        with patch.object(db, "get_database_url", side_effect=AssertionError("fallback")):
            with self.assertRaises(DatabaseConfigurationError):
                db.create_database_engine("")

    def test_engine_factory_is_mocked(self):
        fake = Mock()
        with patch.object(db, "create_engine", return_value=fake) as maker:
            self.assertIs(db.create_database_engine(VALID, profile="local"), fake)
            self.assertEqual(maker.call_args.args[0].database, "safesite_local")

    def test_session_factory_preserves_explicit_engine(self):
        engine, factory = Mock(), Mock()
        with patch.object(db, "sessionmaker", return_value=factory) as maker:
            self.assertIs(db.create_session_factory(engine), factory)
            self.assertIs(maker.call_args.kwargs["bind"], engine)

    def test_cache_reuses_validated_engine(self):
        fake = Mock()
        with patch.object(db, "get_database_url", return_value=db.validate_database_url(VALID)):
            with patch.object(db, "create_database_engine", return_value=fake) as maker:
                with patch.object(db, "_cached_engine", None), patch.object(db, "_cached_database_url", None):
                    with patch.object(db, "_cached_session_factory", None):
                        self.assertIs(db.get_engine(), fake)
                        self.assertIs(db.get_engine(), fake)
                        maker.assert_called_once()

    def test_engine_replacement_disposes_previous_engine(self):
        first_url = db.validate_database_url(VALID)
        second_url = db.validate_database_url(VALID.replace("127.0.0.1", "localhost"))
        first, second = Mock(), Mock()
        with patch.object(db, "_cached_engine", None), patch.object(db, "_cached_database_url", None), patch.object(db, "_cached_session_factory", None):
            with patch.object(db, "get_database_url", side_effect=[first_url, second_url]), patch.object(db, "create_database_engine", side_effect=[first, second]):
                self.assertIs(db.get_engine(), first)
                self.assertIs(db.get_engine(), second)
        first.dispose.assert_called_once()
        second.dispose.assert_not_called()

    def test_session_factory_rebuilt_after_engine_replacement(self):
        first_url = db.validate_database_url(VALID)
        second_url = db.validate_database_url(VALID.replace("127.0.0.1", "localhost"))
        first_engine, second_engine = Mock(), Mock()
        first_factory, second_factory = Mock(), Mock()
        first_factory.kw = {"bind": first_engine}
        second_factory.kw = {"bind": second_engine}
        with patch.object(db, "_cached_engine", None), patch.object(db, "_cached_database_url", None), patch.object(db, "_cached_session_factory", None):
            with patch.object(db, "get_database_url", side_effect=[first_url, first_url, second_url]), patch.object(db, "create_database_engine", side_effect=[first_engine, second_engine]):
                with patch.object(db, "create_session_factory", side_effect=[first_factory, second_factory]) as maker:
                    self.assertIs(db.get_session_factory(), first_factory)
                    self.assertIs(db.get_session_factory(), first_factory)
                    self.assertIs(db.get_session_factory(), second_factory)
                    self.assertEqual(maker.call_count, 2)

    def test_connectivity_success_with_fake_connection_only(self):
        engine = Mock()
        connection = Mock()
        engine.connect.return_value.__enter__ = Mock(return_value=connection)
        engine.connect.return_value.__exit__ = Mock(return_value=False)
        self.assertTrue(db.check_database_connection(engine))
        connection.execute.assert_called_once()
        engine.dispose.assert_not_called()

    def test_connectivity_failure_with_fake_engine_only(self):
        from sqlalchemy.exc import SQLAlchemyError
        engine = Mock()
        engine.connect.side_effect = SQLAlchemyError("synthetic failure")
        self.assertFalse(db.check_database_connection(engine))
        engine.dispose.assert_not_called()

    def test_runtime_provider_independent_of_working_directory(self):
        fake_path = Mock()
        fake_path.read_text.return_value = "DATABASE_URL=" + VALID + "\n"
        with patch.object(db, "ENV_FILE_PATH", fake_path), patch.object(db.os, "environ", {}):
            with patch.object(Path, "cwd", side_effect=AssertionError("cwd must not determine configuration")):
                self.assertEqual(db.get_database_url().database, "safesite_local")
        fake_path.read_text.assert_called_once_with(encoding="utf-8-sig")


if __name__ == "__main__":
    unittest.main(verbosity=2)
