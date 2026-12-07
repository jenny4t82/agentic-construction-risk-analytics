"""Guarded PostgreSQL integration tests for insurance persistence.

These tests only run against the explicitly configured, disposable
``safesite_compliance_test`` database. The suite creates synthetic records and
keeps the disposable Insurance schema and records intact for inspection.
"""

from __future__ import annotations

import os
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.auth import get_current_user
from backend.app.database import create_database_engine, get_db
from backend.app.db_models import (
    Alert,
    Base,
    ComplianceEvaluation,
    ComplianceEvaluationResult,
    DetectedHazardRecord,
    InsuranceAssessmentSnapshot,
    InsuranceHumanReview,
    InsuranceIncidentDraft,
    InsuranceIncidentDraftRevision,
    Observation,
    RiskAssessment,
    UserAccount,
)
from backend.app.main import app
from backend.tests.postgres_test_safety import (
    INSURANCE_TEST_DATABASE,
    assert_empty_test_database,
    assert_test_schema_owned_by_run,
    validate_test_database_url,
)


TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
EXPECTED_TABLES = set(Base.metadata.tables)
INSURANCE_TABLES = {
    "insurance_incident_drafts",
    "insurance_incident_draft_revisions",
    "insurance_assessment_snapshots",
    "insurance_human_reviews",
}


@unittest.skipUnless(
    TEST_DATABASE_URL and TEST_DATABASE_URL.strip(),
    "TEST_DATABASE_URL is required for guarded PostgreSQL insurance tests",
)
class PostgreSQLInsurancePersistenceTests(unittest.TestCase):
    """Exercise migration and persistence using only synthetic PostgreSQL data."""

    @classmethod
    def setUpClass(cls) -> None:
        # URL validation is followed by a live identity/privilege/ownership and
        # complete-schema check before Alembic or any fixture write can run.
        url = validate_test_database_url(TEST_DATABASE_URL, expected_database=INSURANCE_TEST_DATABASE)
        if not url.username:
            raise RuntimeError("TEST_DATABASE_URL must use its dedicated test role")
        cls.test_username = url.username
        cls._database_url = url.render_as_string(hide_password=False)
        cls.engine = create_database_engine(cls._database_url)
        cls.session_factory = sessionmaker(
            bind=cls.engine, autoflush=False, expire_on_commit=False,
        )
        cls.alembic_config = Config(str(PROJECT_ROOT / "alembic.ini"))
        cls.migration_completed = False
        try:
            assert_empty_test_database(cls.engine, expected_user=cls.test_username, expected_database=INSURANCE_TEST_DATABASE)
            with patch.dict(os.environ, {"DATABASE_URL": cls._database_url}):
                # This traverses the real chain from the clean base state.
                command.upgrade(cls.alembic_config, "0004_compliance_management")
                cls._assert_revision("0004_compliance_management")
                command.upgrade(cls.alembic_config, "0005_insurance_persistence")
                command.upgrade(cls.alembic_config, "0006_insurance_integrity")
                cls._assert_revision("0006_insurance_integrity")
            cls.migration_completed = True
        except Exception:
            cls.engine.dispose()
            # Fail closed: do not attempt repair, cleanup, or downgrade after a
            # partial migration failure. Leave the schema for explicit identity
            # and ownership inspection before anyone considers cleanup.
            raise

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            if getattr(cls, "migration_completed", False):
                assert_test_schema_owned_by_run(
                    cls.engine,
                    expected_user=cls.test_username,
                    expected_tables=EXPECTED_TABLES,
                    expected_revision="0006_insurance_integrity", expected_database=INSURANCE_TEST_DATABASE,
                )
        finally:
            cls.engine.dispose()

    @classmethod
    def _assert_revision(cls, expected: str) -> None:
        with cls.engine.connect() as connection:
            revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        if revision != expected:
            raise AssertionError(f"Expected migration revision {expected}, got {revision}")

    def setUp(self) -> None:
        assert_test_schema_owned_by_run(
            self.engine,
            expected_user=self.test_username,
            expected_tables=EXPECTED_TABLES,
            expected_revision="0006_insurance_integrity", expected_database=INSURANCE_TEST_DATABASE,
        )
        self.suffix = uuid4().hex[:12]
        self.observation_id = f"synthetic-insurance-observation-{self.suffix}"
        self.incident_id = f"synthetic-insurance-incident-{self.suffix}"
        self.officer = UserAccount(
            user_id=str(uuid4()), email=f"officer-{self.suffix}@test.invalid",
            password_hash="synthetic-not-used", role="safety_officer", is_active=True,
        )
        self.regular_user = UserAccount(
            user_id=str(uuid4()), email=f"user-{self.suffix}@test.invalid",
            password_hash="synthetic-not-used", role="user", is_active=True,
        )
        self.observation = Observation(
            observation_id=self.observation_id,
            observed_at=datetime(2026, 11, 25, 9, 30, tzinfo=timezone.utc),
            source="synthetic PostgreSQL integration fixture", work_area="Synthetic Test Zone",
            people_count=1, duration_minutes=10, repeated_count=0, raw_metadata={"synthetic": True},
        )
        self.hazard = DetectedHazardRecord(
            observation=self.observation, hazard_type="missing_safety_helmet",
            source_label="no_helmet", detection_confidence=0.9,
            detector_name="synthetic-fixture", detector_version="fixture-1",
            evidence={"synthetic": True},
        )
        self.risk_assessment = RiskAssessment(
            detected_hazard=self.hazard, assessment_version=1, status="completed",
            severity=3, likelihood=2, exposure=2, risk_score=12, risk_band="Low",
            scoring_rule_version="synthetic-risk-v1",
            assessed_at=datetime(2026, 11, 25, 9, 35, tzinfo=timezone.utc),
        )
        self.alert = Alert(
            observation=self.observation, detected_hazard=self.hazard,
            alert_type="low_risk_hazard", message="Synthetic alert",
            risk_band="Low", status="open",
        )
        with self.session_factory() as session:
            session.add_all([
                self.officer, self.regular_user, self.observation, self.hazard,
                self.risk_assessment, self.alert,
            ])
            session.commit()

        self._actor = self.officer
        self._previous_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[get_current_user] = lambda: self._actor
        app.dependency_overrides[get_db] = self._session_dependency
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.client.close()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self._previous_overrides)

    def _session_dependency(self):
        session = self.session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def _draft_body(self, *, incident_id: str | None = None, key: str = "draft-create-0001") -> dict:
        return {
            "incident_id": incident_id or self.incident_id,
            "observation_id": self.observation_id,
            "incident_occurred_at": "2026-11-25T09:40:00Z",
            "severity_evidence": [{
                "source_reference": "synthetic incident intake",
                "reported_severity": "moderate",
            }],
            "financials": {
                "currency": "USD", "basis": "hypothetical",
                "source_reference": "synthetic estimate", "medical_cost": "125.10",
            },
            "idempotency_key": key,
        }

    def _create_draft(self, *, incident_id: str | None = None, key: str = "draft-create-0001") -> dict:
        response = self.client.post("/insurance/incidents", json=self._draft_body(incident_id=incident_id, key=key))
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def _save_assessment(self, incident_id: str | None = None, *, key: str = "assessment-save-0001", revision: int = 1):
        target = incident_id or self.incident_id
        return self.client.post(
            f"/insurance/incidents/{target}/assessments",
            json={"expected_draft_revision": revision, "idempotency_key": key},
        )

    def test_00_migration_0005_schema_and_round_trip(self) -> None:
        self._assert_revision("0006_insurance_integrity")
        inspector = inspect(self.engine)
        self.assertTrue(INSURANCE_TABLES.issubset(set(inspector.get_table_names())))
        self.assertTrue({
            "observations", "alerts", "user_accounts", "compliance_evaluations",
            "compliance_evaluation_results",
        }.issubset(set(inspector.get_table_names())))

        expected_foreign_keys = {
            "insurance_incident_drafts": {
                "observations", "user_accounts",
            },
            "insurance_incident_draft_revisions": {
                "insurance_incident_drafts", "user_accounts",
            },
            "insurance_assessment_snapshots": {
                "insurance_incident_drafts", "insurance_incident_draft_revisions", "observations", "compliance_evaluations", "user_accounts",
            },
            "insurance_human_reviews": {
                "insurance_assessment_snapshots", "user_accounts",
            },
        }
        for table_name, expected_targets in expected_foreign_keys.items():
            actual_targets = {
                foreign_key["referred_table"]
                for foreign_key in inspector.get_foreign_keys(table_name)
            }
            self.assertEqual(actual_targets, expected_targets, table_name)

        expected_checks = {
            "insurance_incident_drafts": {"ck_insurance_draft_revision"},
            "insurance_incident_draft_revisions": {
                "ck_insurance_draft_revision_number", "ck_insurance_draft_mutation_type",
            },
            "insurance_assessment_snapshots": {"ck_insurance_assessment_version"},
            "insurance_human_reviews": {"ck_insurance_human_review_decision"},
        }
        expected_unique = {
            "insurance_incident_draft_revisions": {
                "uq_insurance_draft_revision", "uq_insurance_draft_actor_idempotency",
            },
            "insurance_assessment_snapshots": {
                "uq_insurance_assessment_version", "uq_insurance_assessment_actor_idempotency",
            },
            "insurance_human_reviews": {"uq_insurance_review_actor_idempotency"},
        }
        for table_name in INSURANCE_TABLES:
            checks = {item["name"] for item in inspector.get_check_constraints(table_name)}
            self.assertTrue(expected_checks[table_name].issubset(checks), table_name)
            unique = {item["name"] for item in inspector.get_unique_constraints(table_name)}
            self.assertTrue(expected_unique.get(table_name, set()).issubset(unique), table_name)

        revision_indexes = {index["name"] for index in inspector.get_indexes("insurance_incident_draft_revisions")}
        self.assertIn("ix_insurance_incident_draft_revisions_incident_id", revision_indexes)

        # Validate checks/FKs on PostgreSQL itself, not only from SQLAlchemy metadata.
        invalid_draft = InsuranceIncidentDraft(
            incident_id=f"invalid-fk-{self.suffix}", observation_id=f"absent-{self.suffix}",
            occurred_at=None, draft_revision=1, severity_evidence=[], financial_inputs={},
            created_by_user_id=self.officer.user_id, updated_by_user_id=self.officer.user_id,
        )
        with self.session_factory() as session:
            session.add(invalid_draft)
            with self.assertRaises(IntegrityError):
                session.commit()
            session.rollback()

        self._create_draft()
        invalid_revision = InsuranceIncidentDraftRevision(
            incident_id=self.incident_id,
            revision_number=1,
            mutation_type="deleted",
            actor_user_id=self.officer.user_id,
            idempotency_key=f"invalid-mutation-{self.suffix}",
            request_fingerprint="synthetic-invalid-check",
            draft_snapshot={"synthetic": True},
        )
        with self.session_factory() as session:
            session.add(invalid_revision)
            with self.assertRaises(IntegrityError):
                session.commit()
            session.rollback()

    def test_draft_revisions_idempotency_and_decimal_snapshots_survive_new_sessions(self) -> None:
        created = self._create_draft()
        retry = self.client.post("/insurance/incidents", json=self._draft_body())
        self.assertEqual(retry.status_code, 201, retry.text)
        self.assertEqual(retry.json()["draft_revision_id"], created["draft_revision_id"])

        update = self.client.put(f"/insurance/incidents/{self.incident_id}/draft", json={
            "observation_id": self.observation_id,
            "expected_revision": 1,
            "idempotency_key": "draft-update-0001",
            "severity_evidence": [{
                "source_reference": "synthetic follow-up", "reported_severity": "unknown",
            }],
            "financials": {
                "currency": "USD", "basis": "hypothetical",
                "source_reference": "synthetic revised estimate", "medical_cost": "125.10",
            },
        })
        self.assertEqual(update.status_code, 200, update.text)
        conflict = self.client.put(f"/insurance/incidents/{self.incident_id}/draft", json={
            "observation_id": self.observation_id, "expected_revision": 1,
            "idempotency_key": "draft-update-0002", "severity_evidence": [],
            "financials": {"currency": "USD"},
        })
        self.assertEqual(conflict.status_code, 409)
        revisions = self.client.get(f"/insurance/incidents/{self.incident_id}/draft-revisions")
        self.assertEqual([row["revision_number"] for row in revisions.json()["items"]], [1, 2])

        with self.session_factory() as session:
            stored_draft = session.get(InsuranceIncidentDraft, self.incident_id)
            self.assertEqual(stored_draft.draft_revision, 2)
            self.assertEqual(stored_draft.financial_inputs["medical_cost"], "125.10")
            self.assertEqual(session.query(InsuranceIncidentDraftRevision).filter_by(incident_id=self.incident_id).count(), 2)

        saved = self._save_assessment(key="assessment-version-0001", revision=2)
        self.assertEqual(saved.status_code, 201, saved.text)
        first = saved.json()
        exposure = first["report_snapshot"]["insurance_report"]["exposure"]
        self.assertEqual(exposure["known_subtotal"], "125.10")
        self.assertEqual(first["input_snapshot"]["financials"]["medical_cost"], "125.10")

        # A separate request gets a fresh SQLAlchemy session and reads the same snapshot.
        detail = self.client.get(f"/insurance/assessments/{first['assessment_id']}")
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertEqual(detail.json()["input_snapshot"]["financials"]["medical_cost"], "125.10")

        revised = self.client.put(f"/insurance/incidents/{self.incident_id}/draft", json={
            "observation_id": self.observation_id, "expected_revision": 2,
            "idempotency_key": "draft-update-0003", "severity_evidence": [],
            "financials": {
                "currency": "USD", "basis": "hypothetical",
                "source_reference": "synthetic later estimate", "medical_cost": "999.99",
            },
        })
        self.assertEqual(revised.status_code, 200, revised.text)
        unchanged = self.client.get(f"/insurance/assessments/{first['assessment_id']}").json()
        self.assertEqual(unchanged["input_snapshot"]["financials"]["medical_cost"], "125.10")
        self.assertEqual(unchanged["report_snapshot"]["insurance_report"]["exposure"]["known_subtotal"], "125.10")

        second = self._save_assessment(key="assessment-version-0002", revision=3)
        self.assertEqual(second.status_code, 201, second.text)
        self.assertEqual(second.json()["assessment_version"], 2)
        same_key_retry = self._save_assessment(key="assessment-version-0002", revision=3)
        self.assertEqual(same_key_retry.status_code, 201)
        self.assertEqual(same_key_retry.json()["assessment_id"], second.json()["assessment_id"])
        conflicting_key = self._save_assessment(key="assessment-version-0002", revision=2)
        self.assertEqual(conflicting_key.status_code, 409)
        conflicting_draft_key = self.client.post("/insurance/incidents", json=self._draft_body(
            incident_id=f"conflicting-{self.suffix}", key="draft-create-0001",
        ))
        self.assertEqual(conflicting_draft_key.status_code, 409)

        with self.session_factory() as session:
            self.assertEqual(session.query(InsuranceAssessmentSnapshot).filter_by(incident_id=self.incident_id).count(), 2)

    def test_compliance_evaluation_link_is_referenced_without_modifying_it(self) -> None:
        evaluation_id = uuid4()
        with self.session_factory() as session:
            evaluation = ComplianceEvaluation(
                evaluation_id=evaluation_id, observation_id=self.observation_id,
                work_area="Synthetic Test Zone", policy_version="synthetic-policy-v1",
                evaluation_status="needs_review", idempotency_key=f"comp-{self.suffix}",
                request_fingerprint="synthetic-fingerprint", created_by_user_id=self.officer.user_id,
                event_snapshot={"synthetic": True},
            )
            result = ComplianceEvaluationResult(
                evaluation_id=evaluation_id, rule_id="C001", policy_version="synthetic-policy-v1",
                check_id=f"check-{self.suffix}", result="Violation", review_required=True,
                snapshot={"result": "Violation", "synthetic": True},
            )
            session.add_all([evaluation, result])
            session.commit()

        self._create_draft()
        with self.session_factory() as session:
            before = (
                session.get(ComplianceEvaluation, evaluation_id).evaluation_status,
                session.query(ComplianceEvaluationResult).filter_by(evaluation_id=evaluation_id).one().snapshot,
            )
        saved = self._save_assessment(key="assessment-compliance-0001")
        self.assertEqual(saved.status_code, 201, saved.text)
        payload = saved.json()
        assessment_uuid = UUID(payload["assessment_id"])
        self.assertEqual(payload["compliance_evaluation_id"], str(evaluation_id))
        self.assertTrue(any(
            ref.get("kind") == "saved_compliance_result" and ref.get("rule_id") == "C001"
            for ref in payload["source_references"]
        ))
        with self.session_factory() as session:
            after = (
                session.get(ComplianceEvaluation, evaluation_id).evaluation_status,
                session.query(ComplianceEvaluationResult).filter_by(evaluation_id=evaluation_id).one().snapshot,
            )
            snapshot = session.get(InsuranceAssessmentSnapshot, assessment_uuid)
            self.assertEqual(snapshot.compliance_evaluation_id, evaluation_id)
        self.assertEqual(after, before)

    def test_reviews_are_append_only_and_authorization_survives_session_boundaries(self) -> None:
        self._create_draft()
        saved = self._save_assessment(key="assessment-for-review-0001")
        self.assertEqual(saved.status_code, 201, saved.text)
        assessment_id = saved.json()["assessment_id"]
        assessment_uuid = UUID(assessment_id)

        first = self.client.post(f"/insurance/assessments/{assessment_id}/reviews", json={
            "idempotency_key": "insurance-review-0001", "decision": "more_information_required",
            "note": "Synthetic review requests additional source evidence.",
        })
        self.assertEqual(first.status_code, 201, first.text)
        retry = self.client.post(f"/insurance/assessments/{assessment_id}/reviews", json={
            "idempotency_key": "insurance-review-0001", "decision": "more_information_required",
            "note": "Synthetic review requests additional source evidence.",
        })
        self.assertEqual(retry.status_code, 201)
        self.assertEqual(retry.json()["review_id"], first.json()["review_id"])
        second = self.client.post(f"/insurance/assessments/{assessment_id}/reviews", json={
            "idempotency_key": "insurance-review-0002", "decision": "reviewed",
            "note": "Synthetic review recorded; no claim decision made.",
        })
        self.assertEqual(second.status_code, 201, second.text)

        history = self.client.get(f"/insurance/assessments/{assessment_id}/reviews")
        self.assertEqual(history.status_code, 200)
        self.assertEqual([item["review_id"] for item in history.json()["items"]], [
            first.json()["review_id"], second.json()["review_id"],
        ])
        with self.session_factory() as session:
            self.assertEqual(session.query(InsuranceHumanReview).filter_by(assessment_id=assessment_uuid).count(), 2)
            immutable = session.get(InsuranceAssessmentSnapshot, assessment_uuid)
            report_before = immutable.report_snapshot

        self._actor = self.regular_user
        unauthorized_create = self.client.post("/insurance/incidents", json=self._draft_body(
            incident_id=f"unauthorized-{self.suffix}", key="unauthorized-create-001",
        ))
        unauthorized_review = self.client.post(f"/insurance/assessments/{assessment_id}/reviews", json={
            "idempotency_key": "unauthorized-review-001", "decision": "reviewed",
            "note": "Synthetic unauthorized attempt.",
        })
        self.assertEqual(unauthorized_create.status_code, 403)
        unauthorized_update = self.client.put(f"/insurance/incidents/{self.incident_id}/draft", json={
            "observation_id": self.observation_id, "expected_revision": 1,
            "idempotency_key": "unauthorized-update-001", "severity_evidence": [],
            "financials": {"currency": "USD"},
        })
        unauthorized_save = self.client.post(f"/insurance/incidents/{self.incident_id}/assessments", json={
            "expected_draft_revision": 1, "idempotency_key": "unauthorized-save-001",
        })
        self.assertEqual(unauthorized_review.status_code, 403)
        self.assertEqual(unauthorized_update.status_code, 403)
        self.assertEqual(unauthorized_save.status_code, 403)
        with self.session_factory() as session:
            self.assertIsNone(session.get(InsuranceIncidentDraft, f"unauthorized-{self.suffix}"))
            self.assertEqual(session.query(InsuranceHumanReview).filter_by(assessment_id=assessment_uuid).count(), 2)
            self.assertEqual(session.get(InsuranceAssessmentSnapshot, assessment_uuid).report_snapshot, report_before)

    def test_concurrent_identical_draft_create_is_idempotent(self) -> None:
        body = self._draft_body(incident_id=f"concurrent-{self.suffix}", key="concurrent-create-001")

        def submit():
            with TestClient(app) as client:
                return client.post("/insurance/incidents", json=body)

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _index: submit(), range(2)))
        self.assertEqual([response.status_code for response in responses], [201, 201])
        self.assertEqual(responses[0].json()["draft_revision_id"], responses[1].json()["draft_revision_id"])
        with self.session_factory() as session:
            self.assertEqual(session.query(InsuranceIncidentDraft).filter_by(incident_id=body["incident_id"]).count(), 1)
            self.assertEqual(session.query(InsuranceIncidentDraftRevision).filter_by(incident_id=body["incident_id"]).count(), 1)

        save_request = {"expected_draft_revision": 1, "idempotency_key": "concurrent-assess-001"}

        def save_assessment():
            with TestClient(app) as client:
                return client.post(
                    f"/insurance/incidents/{body['incident_id']}/assessments",
                    json=save_request,
                )

        with ThreadPoolExecutor(max_workers=2) as pool:
            saved = list(pool.map(lambda _index: save_assessment(), range(2)))
        self.assertEqual([response.status_code for response in saved], [201, 201])
        self.assertEqual(saved[0].json()["assessment_id"], saved[1].json()["assessment_id"])
        with self.session_factory() as session:
            self.assertEqual(
                session.query(InsuranceAssessmentSnapshot).filter_by(incident_id=body["incident_id"]).count(),
                1,
            )


if __name__ == "__main__":
    unittest.main()
