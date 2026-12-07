"""Isolated API tests for auditable insurance drafts and snapshots."""

import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

os.environ["DATABASE_URL"] = ""
os.environ["TEST_DATABASE_URL"] = ""
sys.path.insert(0, str(Path(__file__).parents[1]))

from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, event, func, select, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine

from app.auth import get_current_user
from app.database import get_db
from app.db_models import (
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
from app.main import app


@compiles(JSONB, "sqlite")
def _compile_jsonb(_type, _compiler, **_kwargs):
    return "JSON"


@compiles(ARRAY, "sqlite")
def _compile_array(_type, _compiler, **_kwargs):
    return "TEXT"


@compiles(BigInteger, "sqlite")
def _compile_bigint(_type, _compiler, **_kwargs):
    return "INTEGER"


class InsurancePersistenceApiTests(unittest.TestCase):
    observation_id = "synthetic-insurance-persistence-observation"

    def setUp(self):
        self.engine = create_engine(
            "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
        )
        @event.listens_for(self.engine, "connect")
        def _enable_sqlite_foreign_keys(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")

        Base.metadata.create_all(self.engine)
        self.session = Session(self.engine, expire_on_commit=False)
        self.officer = UserAccount(
            user_id="insurance-persistence-officer", email="persist-officer@test.invalid",
            password_hash="not-used", role="safety_officer", is_active=True,
        )
        self.regular = UserAccount(
            user_id="insurance-persistence-user", email="persist-user@test.invalid",
            password_hash="not-used", role="user", is_active=True,
        )
        self.observation = Observation(
            observation_id=self.observation_id,
            observed_at=datetime(2026, 11, 25, 9, 30, tzinfo=timezone.utc),
            source="synthetic test fixture", work_area="Synthetic Zone",
            people_count=1, duration_minutes=10, repeated_count=0, raw_metadata={},
        )
        self.hazard = DetectedHazardRecord(
            observation=self.observation, hazard_type="missing_safety_helmet",
            source_label="no_helmet", detection_confidence=0.9,
            detector_name="synthetic-fixture", detector_version="fixture-1",
            evidence={"synthetic": True},
        )
        self.assessment = RiskAssessment(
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
        self.session.add_all([self.officer, self.regular, self.observation, self.hazard, self.assessment, self.alert])
        self.session.commit()
        self.actor = self.officer
        app.dependency_overrides[get_current_user] = lambda: self.actor
        app.dependency_overrides[get_db] = lambda: self.session
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.session.close()
        self.engine.dispose()

    def _draft_body(self, **overrides):
        body = {
            "incident_id": "synthetic-incident-001",
            "observation_id": self.observation_id,
            "incident_occurred_at": "2026-11-25T09:40:00Z",
            "severity_evidence": [{
                "source_reference": "synthetic intake statement",
                "reported_severity": "moderate",
            }],
            "financials": {
                "currency": "USD", "basis": "hypothetical",
                "source_reference": "synthetic estimate", "medical_cost": "125.10",
            },
            "idempotency_key": "draft-create-001",
        }
        body.update(overrides)
        return body

    def _create_draft(self):
        response = self.client.post("/insurance/incidents", json=self._draft_body())
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def _counts(self):
        models = (
            InsuranceIncidentDraft, InsuranceIncidentDraftRevision,
            InsuranceAssessmentSnapshot, InsuranceHumanReview,
        )
        return [self.session.scalar(select(func.count()).select_from(model)) for model in models]

    def test_draft_create_update_idempotency_and_append_only_revision_history(self):
        created = self._create_draft()
        retry = self.client.post("/insurance/incidents", json=self._draft_body())
        self.assertEqual(retry.status_code, 201, retry.text)
        self.assertEqual(retry.json()["draft_revision_id"], created["draft_revision_id"])
        self.assertEqual(self._counts(), [1, 1, 0, 0])

        update = self.client.put("/insurance/incidents/synthetic-incident-001/draft", json={
            "observation_id": self.observation_id,
            "expected_revision": 1,
            "idempotency_key": "draft-update-001",
            "severity_evidence": [],
            "financials": {"currency": "USD"},
        })
        self.assertEqual(update.status_code, 200, update.text)
        self.assertEqual(update.json()["revision_number"], 2)
        conflict = self.client.put("/insurance/incidents/synthetic-incident-001/draft", json={
            "observation_id": self.observation_id,
            "expected_revision": 1,
            "idempotency_key": "draft-update-002",
            "severity_evidence": [], "financials": {"currency": "USD"},
        })
        self.assertEqual(conflict.status_code, 409)
        history = self.client.get("/insurance/incidents/synthetic-incident-001/draft-revisions")
        self.assertEqual(history.status_code, 200)
        self.assertEqual([row["revision_number"] for row in history.json()["items"]], [1, 2])
        draft = self.client.get("/insurance/incidents/synthetic-incident-001").json()
        self.assertEqual(draft["financials"]["medical_cost"], None)

    def test_assessment_snapshot_links_sources_preserves_decimal_and_is_idempotent(self):
        self._create_draft()
        request = {"expected_draft_revision": 1, "idempotency_key": "assessment-save-001"}
        before_source_counts = [
            self.session.scalar(select(func.count()).select_from(model))
            for model in (Observation, DetectedHazardRecord, RiskAssessment, Alert, ComplianceEvaluation)
        ]
        response = self.client.post("/insurance/incidents/synthetic-incident-001/assessments", json=request)
        self.assertEqual(response.status_code, 201, response.text)
        saved = response.json()
        self.assertEqual(saved["incident_id"], "synthetic-incident-001")
        self.assertNotEqual(saved["incident_id"], saved["observation_id"])
        self.assertEqual(saved["report_snapshot"]["insurance_report"]["exposure"]["currency"], "USD")
        exposure = saved["report_snapshot"]["insurance_report"]["exposure"]
        self.assertEqual(exposure["status"], "partial")
        self.assertEqual(exposure["known_subtotal"], "125.10")
        self.assertIsNone(exposure["total_exposure"])
        self.assertEqual(saved["input_snapshot"]["financials"]["medical_cost"], "125.10")
        self.assertTrue(saved["input_snapshot"]["incident_occurred_at"].endswith("+00:00"))
        self.assertFalse(saved["report_snapshot"]["preview_only"])
        self.assertTrue(saved["report_snapshot"]["persisted"])
        self.assertTrue(any(ref["kind"] == "alert" for ref in saved["source_references"]))
        self.assertTrue(any(ref["kind"] == "image_evidence" for ref in saved["source_references"]))
        self.assertFalse(any("filesystem_path" in ref or "image_bytes" in ref for ref in saved["source_references"]))
        case_ref = next(ref for ref in saved["source_references"] if ref["kind"] == "safety_case")
        self.assertEqual(case_ref["case_id"], f"observation:{self.observation_id}")
        self.assertEqual(before_source_counts, [
            self.session.scalar(select(func.count()).select_from(model))
            for model in (Observation, DetectedHazardRecord, RiskAssessment, Alert, ComplianceEvaluation)
        ])
        retry = self.client.post("/insurance/incidents/synthetic-incident-001/assessments", json=request)
        self.assertEqual(retry.status_code, 201, retry.text)
        self.assertEqual(retry.json()["assessment_id"], saved["assessment_id"])
        conflicting_retry = self.client.post("/insurance/incidents/synthetic-incident-001/assessments", json={
            "expected_draft_revision": 2, "idempotency_key": "assessment-save-001",
        })
        self.assertEqual(conflicting_retry.status_code, 409)
        self.assertEqual(self._counts(), [1, 1, 1, 0])

        listed = self.client.get("/insurance/incidents/synthetic-incident-001/assessments")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()["total"], 1)
        detail = self.client.get(f"/insurance/assessments/{saved['assessment_id']}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["assessment_id"], saved["assessment_id"])
        self.observation.work_area = "Changed synthetic source after snapshot"
        self.session.commit()
        detail_after_source_change = self.client.get(f"/insurance/assessments/{saved['assessment_id']}")
        self.assertEqual(
            detail_after_source_change.json()["report_snapshot"]["observation"]["work_area"],
            "Synthetic Zone",
        )

    def test_saved_compliance_decision_is_referenced_without_recalculation(self):
        evaluation_id = uuid4()
        evaluation = ComplianceEvaluation(
            evaluation_id=evaluation_id,
            observation_id=self.observation_id,
            work_area="Synthetic Zone",
            policy_version="synthetic-policy-v1",
            evaluation_status="needs_review",
            idempotency_key="compliance-fixture-key",
            request_fingerprint="fixture-fingerprint",
            created_by_user_id=self.officer.user_id,
            event_snapshot={"synthetic": True},
        )
        result = ComplianceEvaluationResult(
            evaluation_id=evaluation_id, rule_id="C001", policy_version="synthetic-policy-v1",
            check_id="synthetic-check-1", result="Violation", review_required=True,
            snapshot={"result": "Violation", "synthetic": True},
        )
        self.session.add_all([evaluation, result])
        self.session.commit()
        self._create_draft()
        response = self.client.post("/insurance/incidents/synthetic-incident-001/assessments", json={
            "expected_draft_revision": 1, "idempotency_key": "assessment-with-compliance-1",
        })
        self.assertEqual(response.status_code, 201, response.text)
        snapshot = response.json()
        self.assertEqual(snapshot["compliance_evaluation_id"], str(evaluation_id))
        compliance = snapshot["report_snapshot"]["compliance"]
        self.assertEqual(compliance["latest_evaluation"]["results"][0]["result"], "Violation")
        self.assertTrue(any(
            ref["kind"] == "saved_compliance_result" and ref["rule_id"] == "C001"
            for ref in snapshot["source_references"]
        ))
        stored = self.session.get(ComplianceEvaluationResult, result.evaluation_result_id)
        self.assertEqual(stored.result, "Violation")
        self.assertEqual(stored.snapshot, {"result": "Violation", "synthetic": True})

    def test_negative_cost_is_rejected_without_persistence(self):
        before = self._counts()
        response = self.client.post("/insurance/incidents", json=self._draft_body(
            financials={
                "currency": "USD", "basis": "recorded", "source_reference": "synthetic",
                "medical_cost": "-0.01",
            },
        ))
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self._counts(), before)

    def test_unlinked_incomplete_draft_requires_review_and_review_history_is_append_only(self):
        create = self.client.post("/insurance/incidents", json=self._draft_body(
            incident_id="synthetic-unlinked-incident", observation_id=None,
            incident_occurred_at=None, severity_evidence=[],
            financials={"currency": "USD"}, idempotency_key="unlinked-create-001",
        ))
        self.assertEqual(create.status_code, 201, create.text)
        saved = self.client.post("/insurance/incidents/synthetic-unlinked-incident/assessments", json={
            "expected_draft_revision": 1, "idempotency_key": "unlinked-assessment-001",
        })
        self.assertEqual(saved.status_code, 201, saved.text)
        payload = saved.json()
        self.assertIsNone(payload["observation_id"])
        self.assertEqual(payload["report_snapshot"]["compliance"]["availability"], "unavailable")
        self.assertTrue(payload["report_snapshot"]["compliance"]["review_required"])
        self.assertTrue(payload["report_snapshot"]["insurance_report"]["human_review_before_external_use"])
        review_request = {
            "idempotency_key": "insurance-review-001", "decision": "more_information_required",
            "note": "Synthetic review requires source documentation.",
        }
        review = self.client.post(f"/insurance/assessments/{payload['assessment_id']}/reviews", json=review_request)
        self.assertEqual(review.status_code, 201, review.text)
        retry = self.client.post(f"/insurance/assessments/{payload['assessment_id']}/reviews", json=review_request)
        self.assertEqual(retry.status_code, 201, retry.text)
        self.assertEqual(retry.json()["review_id"], review.json()["review_id"])
        appended = self.client.post(f"/insurance/assessments/{payload['assessment_id']}/reviews", json={
            "idempotency_key": "insurance-review-002", "decision": "reviewed",
            "note": "Synthetic evidence reviewed for demonstration only.",
        })
        self.assertEqual(appended.status_code, 201, appended.text)
        history = self.client.get(f"/insurance/assessments/{payload['assessment_id']}/reviews")
        self.assertEqual(history.json()["total"], 2)
        rejected_claim = self.client.post(f"/insurance/assessments/{payload['assessment_id']}/reviews", json={
            "idempotency_key": "claim-approval-001", "decision": "approved", "note": "Not a supported review action.",
        })
        self.assertEqual(rejected_claim.status_code, 422)

    def test_authorization_and_bad_links_are_rejected_without_changes(self):
        before = self._counts()
        self.actor = self.regular
        denied = self.client.post("/insurance/incidents", json=self._draft_body())
        self.assertEqual(denied.status_code, 403)
        self.actor = self.officer
        missing = self.client.post("/insurance/incidents", json=self._draft_body(
            observation_id="no-such-observation", idempotency_key="missing-observation-1",
        ))
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(self._counts(), before)

    def test_regular_user_cannot_save_or_review_insurance_records(self):
        self._create_draft()
        self.actor = self.regular
        save = self.client.post("/insurance/incidents/synthetic-incident-001/assessments", json={
            "expected_draft_revision": 1, "idempotency_key": "regular-save-denied-1",
        })
        self.assertEqual(save.status_code, 403)
        self.actor = self.officer
        saved = self.client.post("/insurance/incidents/synthetic-incident-001/assessments", json={
            "expected_draft_revision": 1, "idempotency_key": "authorized-save-001",
        })
        self.assertEqual(saved.status_code, 201, saved.text)
        self.actor = self.regular
        review = self.client.post(f"/insurance/assessments/{saved.json()['assessment_id']}/reviews", json={
            "idempotency_key": "regular-review-denied-1", "decision": "reviewed",
            "note": "Synthetic test review.",
        })
        self.assertEqual(review.status_code, 403)
        self.assertEqual(self._counts(), [1, 1, 1, 0])

    def test_non_owner_cannot_read_or_update_draft(self):
        self._create_draft()
        self.actor = UserAccount(
            user_id="second-synthetic-officer", email="second-officer@test.invalid",
            password_hash="not-used", role="safety_officer", is_active=True,
        )
        self.session.add(self.actor)
        self.session.commit()
        read = self.client.get("/insurance/incidents/synthetic-incident-001")
        self.assertEqual(read.status_code, 403)
        update = self.client.put("/insurance/incidents/synthetic-incident-001/draft", json={
            "observation_id": self.observation_id, "expected_revision": 1,
            "idempotency_key": "other-owner-update-1", "financials": {"currency": "USD"},
        })
        self.assertEqual(update.status_code, 403)
        self.assertEqual(self._counts(), [1, 1, 0, 0])


if __name__ == "__main__":
    unittest.main()
