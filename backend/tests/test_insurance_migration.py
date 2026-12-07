"""Static schema/revision checks; executing migration 0005 requires guarded PostgreSQL."""

import importlib.util
import unittest
from pathlib import Path

from alembic.config import Config
from alembic.ddl.impl import DefaultImpl
from alembic.script import ScriptDirectory
from backend.app.db_models import Base


MIGRATION = Path(__file__).parents[2] / "alembic" / "versions" / "0005_insurance_persistence.py"


class InsuranceMigrationTests(unittest.TestCase):
    def test_forward_integrity_revision_and_metadata_constraints(self):
        corrective = MIGRATION.with_name("0006_insurance_integrity.py")
        spec = importlib.util.spec_from_file_location("insurance_integrity_migration", corrective)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.down_revision, "0005_insurance_persistence")
        self.assertEqual(module.revision, "0006_insurance_integrity")
        snapshot = Base.metadata.tables["insurance_assessment_snapshots"]
        names = {constraint.name for constraint in snapshot.constraints}
        self.assertTrue({"fk_insurance_compliance_observation", "fk_insurance_assessment_draft_revision",
                         "ck_insurance_compliance_observation"}.issubset(names))
        self.assertFalse(snapshot.c.draft_revision_number.nullable)

    def test_revision_is_additive_after_compliance_head(self):
        spec = importlib.util.spec_from_file_location("insurance_persistence_migration", MIGRATION)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        self.assertEqual(module.revision, "0005_insurance_persistence")
        self.assertEqual(module.down_revision, "0004_compliance_management")
        self.assertTrue(callable(module.upgrade))
        self.assertTrue(callable(module.downgrade))

    def test_all_revision_ids_fit_alembic_version_column(self):
        version_table = DefaultImpl.version_table_impl(
            None,
            version_table="alembic_version",
            version_table_schema=None,
            version_table_pk=True,
        )
        version_column = version_table.c.version_num
        self.assertEqual(version_column.type.length, 32)

        project_root = Path(__file__).parents[2]
        scripts = ScriptDirectory.from_config(Config(str(project_root / "alembic.ini")))
        revisions = list(scripts.walk_revisions())
        self.assertTrue(revisions, "Expected the Alembic migration chain to contain revisions")
        for revision in revisions:
            with self.subTest(revision=revision.revision):
                self.assertLessEqual(
                    len(revision.revision),
                    version_column.type.length,
                    f"Revision {revision.revision!r} exceeds alembic_version.version_num",
                )

    def test_tables_preserve_distinct_ids_and_source_foreign_keys(self):
        expected = {
            "insurance_incident_drafts",
            "insurance_incident_draft_revisions",
            "insurance_assessment_snapshots",
            "insurance_human_reviews",
        }
        self.assertTrue(expected.issubset(Base.metadata.tables))
        draft = Base.metadata.tables["insurance_incident_drafts"]
        snapshot = Base.metadata.tables["insurance_assessment_snapshots"]
        review = Base.metadata.tables["insurance_human_reviews"]
        self.assertEqual(draft.primary_key.columns.keys(), ["incident_id"])
        self.assertEqual(snapshot.primary_key.columns.keys(), ["assessment_id"])
        self.assertEqual(review.primary_key.columns.keys(), ["review_id"])
        self.assertIn("observations.observation_id", {fk.target_fullname for fk in draft.foreign_keys})
        self.assertIn("compliance_evaluations.evaluation_id", {fk.target_fullname for fk in snapshot.foreign_keys})
        self.assertIn("insurance_assessment_snapshots.assessment_id", {fk.target_fullname for fk in review.foreign_keys})

    def test_idempotency_versioning_and_review_constraints_are_present(self):
        draft_revision = Base.metadata.tables["insurance_incident_draft_revisions"]
        snapshot = Base.metadata.tables["insurance_assessment_snapshots"]
        review = Base.metadata.tables["insurance_human_reviews"]
        names = lambda table: {constraint.name for constraint in table.constraints}
        self.assertIn("uq_insurance_draft_actor_idempotency", names(draft_revision))
        self.assertIn("uq_insurance_draft_revision", names(draft_revision))
        self.assertIn("uq_insurance_assessment_version", names(snapshot))
        self.assertIn("uq_insurance_assessment_actor_idempotency", names(snapshot))
        self.assertIn("uq_insurance_review_actor_idempotency", names(review))


if __name__ == "__main__":
    unittest.main()
