"""Read-only insurance preview API tests using synthetic in-memory SQLite data."""

import os
import sys
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

os.environ["DATABASE_URL"] = ""
os.environ["TEST_DATABASE_URL"] = ""
sys.path.insert(0, str(Path(__file__).parents[1]))

from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, event, func, select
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
    ComplianceReview,
    DetectedHazardRecord,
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


class InsurancePreviewApiTests(unittest.TestCase):
    observation_id = "insurance-preview-observation"

    def setUp(self):
        self.engine = create_engine(
            "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
        )
        Base.metadata.create_all(self.engine)
        self.session = Session(self.engine, expire_on_commit=False)
        self.officer = UserAccount(
            user_id="insurance-officer", email="officer@insurance.test",
            password_hash="unused", role="safety_officer", is_active=True,
        )
        self.regular = UserAccount(
            user_id="insurance-user", email="user@insurance.test",
            password_hash="unused", role="user", is_active=True,
        )
        self.observation = Observation(
            observation_id=self.observation_id,
            observed_at=datetime(2026, 11, 25, 9, 30, tzinfo=timezone.utc),
            source="synthetic test fixture", work_area="Synthetic North Zone",
            people_count=2, duration_minutes=30, repeated_count=0, raw_metadata={},
        )
        self.hazard = DetectedHazardRecord(
            observation=self.observation,
            hazard_type="missing_safety_helmet",
            source_label="no_helmet",
            detection_confidence=Decimal("0.91"),
            detector_name="synthetic-fixture",
            detector_version="fixture-1",
            evidence={"fixture": True},
        )
        self.assessment = RiskAssessment(
            detected_hazard=self.hazard, assessment_version=1, status="completed",
            severity=3, likelihood=4, exposure=2, risk_score=24, risk_band="Moderate",
            scoring_rule_version="fixture-risk-v1",
            assessed_at=datetime(2026, 11, 25, 9, 35, tzinfo=timezone.utc),
        )
        self.alert = Alert(
            observation=self.observation,
            detected_hazard=self.hazard,
            alert_type="high_risk_hazard",
            message="Synthetic alert for preview API test",
            risk_band="Moderate",
            status="open",
            created_at=datetime(2026, 11, 25, 9, 36, tzinfo=timezone.utc),
        )
        self.session.add_all([self.officer, self.regular, self.observation, self.hazard, self.assessment, self.alert])
        self.session.commit()
        self.actor = self.officer
        app.dependency_overrides[get_current_user] = lambda: self.actor
        app.dependency_overrides[get_db] = lambda: self.session
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.session.rollback()
        self.session.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def _payload(self, **changes):
        body = {"incident_id": "synthetic-incident-001"}
        body.update(changes)
        return body

    def _table_counts(self):
        tables = (
            Observation, DetectedHazardRecord, RiskAssessment, Alert,
            ComplianceEvaluation, ComplianceEvaluationResult, ComplianceReview,
        )
        return {model.__tablename__: self.session.scalar(select(func.count()).select_from(model)) for model in tables}

    def test_preview_assembles_observation_risk_alert_and_explicit_unverified_severity_without_writes(self):
        before = self._table_counts()
        mutations = []

        def record_mutation(_connection, _cursor, statement, _parameters, _context, _many):
            if statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE", "TRUNCATE", "ALTER", "DROP")):
                mutations.append(statement.split(None, 1)[0].upper())

        event.listen(self.engine, "before_cursor_execute", record_mutation)
        response = self.client.post(
            f"/insurance/observations/{self.observation_id}/preview",
            json=self._payload(severity_evidence=[{
                "source_reference": "synthetic incident intake",
                "reported_severity": "moderate",
            }]),
        )
        event.remove(self.engine, "before_cursor_execute", record_mutation)
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertTrue(data["preview_only"])
        self.assertFalse(data["persisted"])
        self.assertEqual(data["observation"]["observation_id"], self.observation_id)
        self.assertEqual(data["observation"]["overall_risk"]["overall_risk_score"], 24)
        self.assertEqual(data["observation"]["overall_risk"]["overall_risk_band"], "Moderate")
        self.assertEqual(data["alerts"][0]["alert_id"], self.alert.alert_id)
        self.assertEqual(data["safety_case"]["case_id"], f"observation:{self.observation_id}")
        self.assertEqual(data["insurance_report"]["severity"]["status"], "reported_unverified")
        self.assertEqual(data["insurance_report"]["severity"]["severity"], "moderate")
        self.assertIsNone(data["insurance_report"]["claim_decision"])
        self.assertTrue(data["insurance_report"]["human_review_before_external_use"])
        self.assertTrue(any(ref["kind"] == "risk_assessment" for ref in data["source_references"]))
        self.assertTrue(any(ref["kind"] == "alert" for ref in data["source_references"]))
        self.assertEqual(data["compliance"]["availability"], "unavailable")
        self.assertTrue(data["compliance"]["review_required"])
        self.assertEqual(self._table_counts(), before)
        self.assertFalse(self.session.new or self.session.dirty or self.session.deleted)
        self.assertEqual(mutations, [])

    def test_no_alert_and_no_saved_compliance_are_explicit_not_pass(self):
        self.session.delete(self.alert)
        self.session.commit()
        response = self.client.post(
            f"/insurance/observations/{self.observation_id}/preview",
            json=self._payload(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["alerts"], [])
        self.assertIsNone(data["safety_case"])
        self.assertEqual(data["compliance"]["availability"], "unavailable")
        self.assertTrue(data["compliance"]["review_required"])
        self.assertIn("No Pass result is inferred", data["compliance"]["message"])

    def test_saved_compliance_snapshot_and_review_are_returned_without_recomputation(self):
        evaluation = ComplianceEvaluation(
            evaluation_id=uuid4(), observation_id=self.observation_id,
            work_area="Synthetic North Zone", policy_version="synthetic-policy-v1",
            evaluation_status="needs_review", idempotency_key="integration-key-1",
            request_fingerprint="f" * 64, created_by_user_id=self.officer.user_id,
            evaluated_at=datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc),
            event_snapshot={"fixture": "saved-snapshot"},
        )
        result = ComplianceEvaluationResult(
            evaluation_id=evaluation.evaluation_id, rule_id="C001",
            policy_version="synthetic-policy-v1", check_id="C001:obs",
            result="Violation", review_required=True,
            snapshot={"reason": "synthetic stored result", "evidence_references": [{"kind": "fixture"}]},
        )
        self.session.add(evaluation)
        self.session.flush()
        self.session.add(result)
        self.session.flush()
        review = ComplianceReview(
            evaluation_result_id=result.evaluation_result_id,
            reviewer_user_id=self.officer.user_id,
            decision="approved", note="Synthetic human review only",
            evidence_reference="synthetic-review-reference", idempotency_key="review-key-1",
            request_fingerprint="e" * 64,
        )
        self.session.add(review)
        self.session.commit()
        before = self._table_counts()

        response = self.client.post(
            f"/insurance/observations/{self.observation_id}/preview",
            json=self._payload(),
        )
        self.assertEqual(response.status_code, 200, response.text)
        compliance = response.json()["compliance"]
        self.assertEqual(compliance["availability"], "saved_with_human_reviews")
        saved_result = compliance["latest_evaluation"]["results"][0]
        self.assertEqual(saved_result["result"], "Violation")
        self.assertEqual(saved_result["review_history"][0]["decision"], "approved")
        self.assertEqual(saved_result["snapshot"]["reason"], "synthetic stored result")
        self.assertEqual(response.json()["provenance"]["saved_compliance_is_recomputed"], False)
        self.assertEqual(self._table_counts(), before)

    def test_conflicting_injury_evidence_stays_unknown_and_financial_values_remain_explicit(self):
        body = self._payload(
            severity_evidence=[
                {"source_reference": "synthetic source A", "reported_severity": "minor"},
                {"source_reference": "synthetic source B", "reported_severity": "serious"},
            ],
            financials={"currency": "USD", "basis": "hypothetical", "source_reference": "classroom scenario", "medical_cost": "12.34"},
        )
        response = self.client.post(f"/insurance/observations/{self.observation_id}/preview", json=body)
        self.assertEqual(response.status_code, 200, response.text)
        report = response.json()["insurance_report"]
        self.assertEqual(report["severity"]["status"], "conflicting")
        self.assertEqual(report["severity"]["severity"], "unknown")
        self.assertEqual(report["exposure"]["known_subtotal"], "12.34")
        self.assertIsNone(report["exposure"]["total_exposure"])
        self.assertEqual(report["exposure"]["status"], "partial")
        self.assertEqual(response.json()["provenance"]["financial_basis"], "hypothetical")

    def test_complete_financial_inputs_are_summed_as_exact_decimal_strings(self):
        financials = {
            "currency": "USD", "basis": "recorded", "source_reference": "synthetic cost ledger",
            "medical_cost": "10.10", "property_damage_cost": "2.20",
            "business_interruption_cost": "3.30", "other_cost": "0.40",
        }
        response = self.client.post(
            f"/insurance/observations/{self.observation_id}/preview",
            json=self._payload(financials=financials),
        )
        self.assertEqual(response.status_code, 200, response.text)
        exposure = response.json()["insurance_report"]["exposure"]
        self.assertEqual(exposure["known_subtotal"], "16.00")
        self.assertEqual(exposure["total_exposure"], "16.00")
        self.assertEqual(exposure["status"], "complete")

    def test_mentor_form_expenses_and_explicit_zero_scenario(self):
        before = self._table_counts()
        for amounts, expected in [(("1250.50", "200.00", "0", "49.50"), "1500.00"), (("0", "0", "0", "0"), "0")]:
            with self.subTest(amounts=amounts):
                financials = dict(zip(("medical_cost", "property_damage_cost", "business_interruption_cost", "other_cost"), amounts))
                financials.update(currency="INR", basis="hypothetical", source_reference="Synthetic mentor demo - not actual losses")
                response = self.client.post(
                    f"/insurance/observations/{self.observation_id}/preview",
                    json=self._payload(severity_evidence=[{"reported_severity": "none_reported", "source_reference": "Synthetic no-injury scenario"}], financials=financials),
                )
                self.assertEqual(response.status_code, 200, response.text)
                report = response.json()["insurance_report"]
                self.assertEqual(report["exposure"]["total_exposure"], expected)
                self.assertEqual(report["exposure"]["missing_components"], [])
                self.assertEqual(report["severity"]["status"], "reported_unverified")
                self.assertTrue(report["human_review_before_external_use"])
                self.assertIsNone(report["claim_decision"])
        self.assertEqual(before, self._table_counts())

    def test_form_missing_expenses_remain_missing_and_unverified(self):
        response = self.client.post(
            f"/insurance/observations/{self.observation_id}/preview",
            json=self._payload(financials={"currency": "INR", "basis": "hypothetical", "source_reference": "Synthetic partial input", "medical_cost": "100.10", "property_damage_cost": None, "business_interruption_cost": None, "other_cost": None}),
        )
        self.assertEqual(response.status_code, 200, response.text)
        report = response.json()["insurance_report"]
        self.assertEqual(report["severity"]["severity"], "unknown")
        self.assertEqual(report["exposure"]["known_subtotal"], "100.10")
        self.assertIsNone(report["exposure"]["total_exposure"])
        self.assertEqual(report["exposure"]["missing_components"], ["property_damage", "business_interruption", "other"])

    def test_invalid_form_fields_and_missing_sources_return_validation_errors(self):
        before = self._table_counts()
        cases = [
            ({"financials": {"medical_cost": "0"}}, "cost values must be labeled recorded or hypothetical"),
            ({"financials": {"medical_cost": "0", "basis": "hypothetical"}}, "cost values require a source reference"),
            ({"financials": {"currency": "12"}}, ["body", "financials", "currency"]),
            ({"financials": {"medical_cost": "1,000"}}, ["body", "financials", "medical_cost"]),
            ({"severity_evidence": [{"reported_severity": "minor", "source_reference": ""}]}, ["body", "severity_evidence", 0, "source_reference"]),
        ]
        for fields, expected in cases:
            with self.subTest(fields=fields):
                response = self.client.post(f"/insurance/observations/{self.observation_id}/preview", json=self._payload(**fields))
                self.assertEqual(response.status_code, 422, response.text)
                detail = response.json()["detail"]
                if isinstance(expected, list):
                    self.assertEqual(detail[0]["loc"], expected)
                else:
                    self.assertEqual(detail, expected)
        self.assertEqual(before, self._table_counts())

    def test_missing_observation_unauthorized_and_invalid_inputs_are_rejected(self):
        missing = self.client.post("/insurance/observations/unknown-observation/preview", json=self._payload())
        self.assertEqual(missing.status_code, 404)
        app.dependency_overrides.pop(get_current_user)
        unauthenticated = self.client.post(
            f"/insurance/observations/{self.observation_id}/preview", json=self._payload()
        )
        self.assertEqual(unauthenticated.status_code, 401)
        app.dependency_overrides[get_current_user] = lambda: self.actor
        self.actor = self.regular
        forbidden = self.client.post(
            f"/insurance/observations/{self.observation_id}/preview", json=self._payload()
        )
        self.assertEqual(forbidden.status_code, 403)
        self.actor = self.officer
        negative = self.client.post(
            f"/insurance/observations/{self.observation_id}/preview",
            json=self._payload(financials={"basis": "recorded", "source_reference": "synthetic", "medical_cost": "-1"}),
        )
        self.assertEqual(negative.status_code, 422)
        self.assertEqual(negative.json()["detail"], "medical_cost cannot be negative")
        same_id = self.client.post(
            f"/insurance/observations/{self.observation_id}/preview",
            json=self._payload(incident_id=self.observation_id),
        )
        self.assertEqual(same_id.status_code, 422)
        verification_attempt = self.client.post(
            f"/insurance/observations/{self.observation_id}/preview",
            json=self._payload(severity_evidence=[{
                "source_reference": "synthetic", "reported_severity": "moderate", "verified": True,
            }]),
        )
        self.assertEqual(verification_attempt.status_code, 422)


if __name__ == "__main__":
    unittest.main()
