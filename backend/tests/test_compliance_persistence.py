"""End-to-end compliance persistence checks using only in-memory SQLite."""

import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

os.environ["DATABASE_URL"] = ""
os.environ["TEST_DATABASE_URL"] = ""
sys.path.insert(0, str(Path(__file__).parents[1]))

from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, select, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine

from app.auth import get_current_user
from app.database import get_db
from app.db_models import (
    Base, ComplianceEvaluation, ComplianceEvaluationResult, ComplianceReview,
    DetectedHazardRecord, Observation, UserAccount, WorkAreaPolicyAssignment,
)
from app.main import app
from app.compliance_catalogue import CATALOGUE_VERSION


@compiles(JSONB, "sqlite")
def compile_jsonb_sqlite(_type, _compiler, **_kwargs):
    return "JSON"


@compiles(ARRAY, "sqlite")
def compile_array_sqlite(_type, _compiler, **_kwargs):
    return "TEXT"


@compiles(BigInteger, "sqlite")
def compile_bigint_sqlite(_type, _compiler, **_kwargs):
    return "INTEGER"


class CompliancePersistenceTests(unittest.TestCase):
    def test_verification_credentials_are_not_application_routes(self):
        self.assertEqual(self.client.get('/verification/credentials').status_code, 404)

    def test_synthetic_password_change_keeps_jwt_but_deactivation_revokes_it(self):
        from unittest.mock import patch
        from app.auth import hash_password
        app.dependency_overrides.pop(get_current_user)
        self.officer.password_hash = hash_password('Synthetic-test-password-only')
        self.session.commit()
        with patch.dict(os.environ, {'SAFESITE_JWT_SECRET': 'synthetic-test-signing-key-only-00000000'}):
            login = self.client.post('/auth/login', json={'email': self.officer.email, 'password': 'Synthetic-test-password-only'})
            self.assertEqual(login.status_code, 200)
            headers = {'Authorization': 'Bearer ' + login.json()['access_token']}
            self.officer.password_hash = 'invalidated-synthetic-password'
            self.session.commit()
            self.assertEqual(self.client.get('/auth/me', headers=headers).status_code, 200)
            self.officer.is_active = False
            self.session.commit()
            self.assertEqual(self.client.get('/auth/me', headers=headers).status_code, 401)

    def setUp(self):
        self.engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.session = Session(self.engine, expire_on_commit=False)
        self.officer = UserAccount(user_id="compliance-officer", email="officer@example.test", password_hash="unused", role="safety_officer", is_active=True)
        self.admin = UserAccount(user_id="compliance-admin", email="admin@example.test", password_hash="unused", role="admin", is_active=True)
        now = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
        self.observation = Observation(observation_id="obs-compliance-persist", observed_at=now, source="fixture", work_area="North Tower", raw_metadata={})
        hazard = DetectedHazardRecord(observation=self.observation, hazard_type="missing_safety_helmet", source_label="no_helmet")
        self.observation.detected_hazards.append(hazard)
        self.session.add_all([self.officer, self.admin, self.observation])
        self.session.commit()
        self.current_user = self.officer
        app.dependency_overrides[get_current_user] = lambda: self.current_user
        app.dependency_overrides[get_db] = lambda: self.session
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.session.rollback()
        self.session.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_assignment_evaluation_idempotency_and_review_history_are_persisted(self):
        configured = self.client.post("/compliance/work-area-policies", json={
            "work_area": "North Tower", "rule_id": "C001", "applicability": "applicable",
            "source_reference": "fixture-project-policy-001",
        })
        self.assertEqual(configured.status_code, 201, configured.text)
        assignment_id = configured.json()["assignment_id"]
        self.assertEqual(configured.json()["verification_state"], "unverified")

        self.current_user = self.admin
        verified = self.client.post(f"/compliance/work-area-policies/{assignment_id}/verify")
        self.assertEqual(verified.status_code, 200, verified.text)
        self.assertEqual(verified.json()["verification_state"], "verified")

        preview = self.client.get(f"/compliance/observations/{self.observation.observation_id}/checklist")
        self.assertEqual(preview.status_code, 200, preview.text)
        helmet_result = next(row for row in preview.json()["results"] if row["rule_id"] == "C001")
        self.assertEqual((helmet_result["applicability"], helmet_result["result"]), ("applicable", "Violation"))
        self.assertTrue(any(ref["kind"] == "verified_policy_assignment" for ref in helmet_result["evidence_references"]))

        saved = self.client.post(f"/compliance/observations/{self.observation.observation_id}/evaluations", json={"idempotency_key": "persist-eval-key-001"})
        self.assertEqual(saved.status_code, 201, saved.text)
        evaluation = saved.json()
        self.assertEqual(evaluation["policy_version"], CATALOGUE_VERSION)
        self.assertEqual(evaluation["event_snapshot"]["policy_version"], CATALOGUE_VERSION)
        self.assertEqual(len(evaluation["results"]), 12)
        saved_helmet = next(row for row in evaluation["results"] if row["rule_id"] == "C001")
        self.assertEqual(saved_helmet["result"], "Needs Review")
        count_before_retry = self.session.scalar(select(func.count()).select_from(ComplianceEvaluation))
        retry = self.client.post(f"/compliance/observations/{self.observation.observation_id}/evaluations", json={"idempotency_key": "persist-eval-key-001"})
        self.assertEqual(retry.status_code, 201, retry.text)
        self.assertEqual(retry.json()["evaluation_id"], evaluation["evaluation_id"])
        self.assertEqual(self.session.scalar(select(func.count()).select_from(ComplianceEvaluation)), count_before_retry)

        result_id = saved_helmet["evaluation_result_id"]
        review_body = {"idempotency_key": "persist-review-001", "decision": "more_evidence", "note": "Please attach a current inspection reference."}
        review = self.client.post(f"/compliance/evaluation-results/{result_id}/reviews", json=review_body)
        self.assertEqual(review.status_code, 201, review.text)
        repeated_review = self.client.post(f"/compliance/evaluation-results/{result_id}/reviews", json=review_body)
        self.assertEqual(repeated_review.status_code, 201, repeated_review.text)
        self.assertEqual(repeated_review.json()["review_id"], review.json()["review_id"])
        self.assertEqual(self.session.scalar(select(func.count()).select_from(ComplianceReview)), 1)

        detail = self.client.get(f"/compliance/evaluations/{evaluation['evaluation_id']}")
        self.assertEqual(detail.status_code, 200, detail.text)
        saved_helmet_detail = next(row for row in detail.json()["results"] if row["evaluation_result_id"] == result_id)
        self.assertEqual(saved_helmet_detail["result"], "Needs Review")
        self.assertEqual(saved_helmet_detail["review_history"][0]["decision"], "more_evidence")
        self.assertEqual(self.session.scalar(select(func.count()).select_from(WorkAreaPolicyAssignment)), 2)
        self.assertEqual(self.session.scalar(select(func.count()).select_from(ComplianceEvaluationResult)), 12)

    def test_existing_legacy_twelve_result_evaluation_remains_retrievable(self):
        from app.db_models import ComplianceEvaluation
        historical = ComplianceEvaluation(
            observation_id=self.observation.observation_id, work_area="North Tower",
            policy_version="milestone3-policy-demo-v3", evaluation_status="needs_review",
            idempotency_key="legacy-twelve-results", request_fingerprint="a" * 64,
            created_by_user_id=self.officer.user_id,
            event_snapshot={"legacy_rule_count": 12},
        )
        self.session.add(historical)
        self.session.flush()
        for index in range(12):
            self.session.add(ComplianceEvaluationResult(
                evaluation_id=historical.evaluation_id, rule_id=f"C{index + 1:03d}",
                policy_version="milestone3-policy-demo-v3", check_id=f"legacy:{index}",
                result="Needs Review", review_required=True, snapshot={"legacy": True},
            ))
        self.session.commit()
        response = self.client.get(f"/compliance/evaluations/{historical.evaluation_id}")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(len(response.json()["results"]), 12)

    def _clean_saved_ppe_evaluation(self):
        clean = Observation(
            observation_id="obs-clean-inspection", observed_at=datetime(2026, 11, 21, 9, 0, tzinfo=timezone.utc),
            source="fixture", work_area="North Tower", raw_metadata={},
        )
        self.session.add(clean)
        self.session.commit()
        self.current_user = self.admin
        assignment_ids = []
        for rule_id in ("C001", "C003", "C004"):
            response = self.client.post("/compliance/work-area-policies", json={
                "work_area": "North Tower", "rule_id": rule_id, "applicability": "applicable",
                "source_reference": f"fixture-policy-{rule_id}",
            })
            self.assertEqual(response.status_code, 201, response.text)
            assignment_ids.append(response.json()["assignment_id"])
        for assignment_id in assignment_ids:
            response = self.client.post(f"/compliance/work-area-policies/{assignment_id}/verify")
            self.assertEqual(response.status_code, 200, response.text)
        self.current_user = self.officer
        saved = self.client.post(f"/compliance/observations/{clean.observation_id}/evaluations", json={"idempotency_key": "clean-inspection-eval-001"})
        self.assertEqual(saved.status_code, 201, saved.text)
        return saved.json()

    def test_positive_inspection_persists_effective_compliance_without_rewriting_snapshot(self):
        evaluation = self._clean_saved_ppe_evaluation()
        helmet = next(row for row in evaluation["results"] if row["rule_id"] == "C001")
        self.assertEqual(helmet["result"], "Needs Review")
        self.assertEqual(helmet["snapshot"]["outcome"], "UNCERTAIN")
        body = {
            "idempotency_key": "positive-inspection-001", "review_kind": "positive_inspection",
            "inspection_result": "confirmed_present", "note": "Helmet observed during site inspection.",
            "evidence_reference": "inspection-photo:helmet-001",
        }
        response = self.client.post(f"/compliance/evaluation-results/{helmet['evaluation_result_id']}/reviews", json=body)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["review_kind"], "positive_inspection")
        self.assertEqual(response.json()["reviewer_user_id"], self.officer.user_id)
        self.assertTrue(response.json()["created_at"])
        repeated = self.client.post(f"/compliance/evaluation-results/{helmet['evaluation_result_id']}/reviews", json=body)
        self.assertEqual(repeated.json()["review_id"], response.json()["review_id"])
        detail = self.client.get(f"/compliance/evaluations/{evaluation['evaluation_id']}").json()
        helmet_after = next(row for row in detail["results"] if row["rule_id"] == "C001")
        self.assertEqual(helmet_after["snapshot"]["outcome"], "UNCERTAIN")
        self.assertEqual(helmet_after["effective_outcome"], "COMPLIANT")
        self.assertEqual(helmet_after["review_history"][0]["evidence_reference"], "inspection-photo:helmet-001")
        self.assertEqual(self.client.get(f"/compliance/evaluation-results/{helmet['evaluation_result_id']}/reviews").json()["total"], 1)

    def test_positive_inspection_requires_evidence_and_verified_applicability(self):
        evaluation = self._clean_saved_ppe_evaluation()
        helmet = next(row for row in evaluation["results"] if row["rule_id"] == "C001")
        missing = self.client.post(f"/compliance/evaluation-results/{helmet['evaluation_result_id']}/reviews", json={
            "idempotency_key": "positive-inspection-no-evidence", "review_kind": "positive_inspection",
            "inspection_result": "confirmed_present", "note": "I observed the required helmet.",
        })
        self.assertEqual(missing.status_code, 422)

        unknown_observation = Observation(
            observation_id="obs-unassigned-inspection", observed_at=datetime(2026, 11, 22, 9, 0, tzinfo=timezone.utc),
            source="fixture", work_area="Unverified Yard", raw_metadata={},
        )
        self.session.add(unknown_observation)
        self.session.commit()
        unknown = self.client.post(f"/compliance/observations/{unknown_observation.observation_id}/evaluations", json={"idempotency_key": "unknown-area-eval-001"})
        self.assertEqual(unknown.status_code, 201, unknown.text)
        unknown_helmet = next(row for row in unknown.json()["results"] if row["rule_id"] == "C001")
        not_applicable = self.client.post(f"/compliance/evaluation-results/{unknown_helmet['evaluation_result_id']}/reviews", json={
            "idempotency_key": "positive-inspection-unverified", "review_kind": "positive_inspection",
            "inspection_result": "confirmed_present", "note": "Observed at inspection.",
            "evidence_reference": "inspection-photo:unknown-001",
        })
        self.assertEqual(not_applicable.status_code, 422)

    def test_rejected_detection_does_not_become_compliant_and_inspection_cannot_erase_finding(self):
        evaluation = self.client.post(f"/compliance/observations/{self.observation.observation_id}/evaluations", json={"idempotency_key": "rejected-detection-eval-001"}).json()
        helmet = next(row for row in evaluation["results"] if row["rule_id"] == "C001")
        rejected = self.client.post(f"/compliance/evaluation-results/{helmet['evaluation_result_id']}/reviews", json={
            "idempotency_key": "rejected-detection-review-001", "decision": "rejected",
            "note": "Detection is not supported by the source image.",
        })
        self.assertEqual(rejected.status_code, 201, rejected.text)
        detail = self.client.get(f"/compliance/evaluations/{evaluation['evaluation_id']}").json()
        helmet_after = next(row for row in detail["results"] if row["rule_id"] == "C001")
        self.assertEqual(helmet_after["effective_outcome"], "UNCERTAIN")
        positive = self.client.post(f"/compliance/evaluation-results/{helmet['evaluation_result_id']}/reviews", json={
            "idempotency_key": "rejected-detection-positive-001", "review_kind": "positive_inspection",
            "inspection_result": "confirmed_present", "note": "Helmet present.",
            "evidence_reference": "inspection-photo:conflict-001",
        })
        self.assertEqual(positive.status_code, 422)

    def test_inspection_requires_authorized_safety_officer(self):
        evaluation = self._clean_saved_ppe_evaluation()
        helmet = next(row for row in evaluation["results"] if row["rule_id"] == "C001")
        unauthorized = UserAccount(user_id="viewer", email="viewer@example.test", password_hash="unused", role="user", is_active=True)
        self.session.add(unauthorized)
        self.session.commit()
        self.current_user = unauthorized
        response = self.client.post(f"/compliance/evaluation-results/{helmet['evaluation_result_id']}/reviews", json={
            "idempotency_key": "unauthorized-inspection-001", "review_kind": "positive_inspection",
            "inspection_result": "confirmed_present", "note": "Observed.",
            "evidence_reference": "inspection-photo:unauthorized-001",
        })
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
