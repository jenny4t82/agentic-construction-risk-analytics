"""Static checks for the additive compliance migration.

Database execution requires an isolated PostgreSQL TEST_DATABASE_URL and is
intentionally not attempted against local/demo application databases.
"""

import importlib.util
import unittest
from pathlib import Path

from backend.app.db_models import Base


MIGRATION = Path(__file__).parents[2] / "alembic" / "versions" / "0004_compliance_management.py"


class ComplianceMigrationTests(unittest.TestCase):
    def test_revision_follows_current_head(self):
        spec = importlib.util.spec_from_file_location("compliance_migration", MIGRATION)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        self.assertEqual(module.revision, "0004_compliance_management")
        self.assertEqual(module.down_revision, "0003_alert_dismissed_at")
        self.assertTrue(callable(module.upgrade))
        self.assertTrue(callable(module.downgrade))

    def test_all_persistence_tables_exist_with_observation_and_user_references(self):
        expected = {
            "work_area_policy_assignments",
            "compliance_evaluations",
            "compliance_evaluation_results",
            "compliance_reviews",
        }
        self.assertTrue(expected.issubset(Base.metadata.tables))
        self.assertTrue(any(fk.target_fullname == "observations.observation_id" for fk in Base.metadata.tables["compliance_evaluations"].foreign_keys))
        self.assertTrue(any(fk.target_fullname == "user_accounts.user_id" for fk in Base.metadata.tables["compliance_reviews"].foreign_keys))

    def test_evaluation_and_review_idempotency_constraints_exist(self):
        evaluation_constraints = {constraint.name for constraint in Base.metadata.tables["compliance_evaluations"].constraints}
        review_constraints = {constraint.name for constraint in Base.metadata.tables["compliance_reviews"].constraints}
        self.assertIn("uq_compliance_eval_actor_idempotency", evaluation_constraints)
        self.assertIn("uq_compliance_review_actor_idempotency", review_constraints)


if __name__ == "__main__":
    unittest.main()
