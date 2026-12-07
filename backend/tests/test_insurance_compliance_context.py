"""Synthetic in-memory regressions for assessment-time Compliance context."""

import copy
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

from backend.tests import test_insurance_persistence as fixtures
from app.compliance import AUTOMATIC_PPE_RULE_VERSION
from app.compliance_reviews import INSPECTION_NOTE_PREFIX
from app.db_models import ComplianceEvaluation, ComplianceEvaluationResult, ComplianceReview, InsuranceAssessmentSnapshot
from app.insurance_service import _saved_compliance
from sqlalchemy.orm import Session


class InsuranceComplianceContextTests(unittest.TestCase):
    observation_id = fixtures.InsurancePersistenceApiTests.observation_id
    setUp = fixtures.InsurancePersistenceApiTests.setUp
    tearDown = fixtures.InsurancePersistenceApiTests.tearDown
    _draft_body = fixtures.InsurancePersistenceApiTests._draft_body
    _create_draft = fixtures.InsurancePersistenceApiTests._create_draft

    def evaluation(self, *, legacy=False):
        version = "legacy-v1" if legacy else AUTOMATIC_PPE_RULE_VERSION
        evaluation = ComplianceEvaluation(
            evaluation_id=uuid4(), observation_id=self.observation_id, work_area="Synthetic Zone",
            policy_version=version, evaluation_status="needs_review", idempotency_key=str(uuid4()),
            request_fingerprint="synthetic", created_by_user_id=self.officer.user_id,
            event_snapshot={"policy_evidence": "synthetic verified assignment"},
        )
        self.session.add(evaluation)
        self.session.flush()
        rows = []
        for rule in ([f"C{i:03}" for i in range(1, 13)] if legacy else ["C001", "C003", "C004"]):
            row = ComplianceEvaluationResult(
                evaluation_id=evaluation.evaluation_id, rule_id=rule, policy_version=version,
                check_id=rule, result="Needs Review", review_required=True,
                snapshot={"outcome": "UNCERTAIN", "applicability": "verified_applicable",
                          "evidence_references": [{"kind": "inspection_context", "reference": "synthetic-image"}]},
            )
            self.session.add(row)
            rows.append(row)
        self.session.commit()
        return evaluation, rows

    def review(self, row, decision="more_evidence", *, inspection=None, note="Synthetic review", evidence="synthetic-document"):
        if inspection:
            note = INSPECTION_NOTE_PREFIX + json.dumps({
                "kind": "positive_inspection", "inspection_result": inspection, "note": note,
                "observation_id": self.observation_id, "work_area": "Synthetic Zone",
                "rule_id": row.rule_id, "policy_version": row.policy_version,
            })
        review = ComplianceReview(
            evaluation_result_id=row.evaluation_result_id, reviewer_user_id=self.officer.user_id,
            decision=decision, note=note, evidence_reference=evidence,
            idempotency_key=str(uuid4()), request_fingerprint="synthetic",
            created_at=datetime(2026, 11, 29, tzinfo=timezone.utc) + timedelta(seconds=self.session.query(ComplianceReview).count()),
        )
        self.session.add(review)
        self.session.commit()
        return review

    def result(self, index=0):
        return _saved_compliance(self.session, self.observation_id)["latest_evaluation"]["results"][index]

    def test_positive_inspection_preserves_original_evidence_and_attribution(self):
        evaluation, rows = self.evaluation()
        original = copy.deepcopy(rows[0].snapshot)
        review = self.review(rows[0], inspection="confirmed_present")
        result = self.result()
        self.assertEqual(result["original_automated_outcome"], "UNCERTAIN")
        self.assertEqual(result["effective_outcome"], "COMPLIANT")
        self.assertEqual(result["evaluation_id"], str(evaluation.evaluation_id))
        self.assertEqual(result["policy_context"]["applicability"], "verified_applicable")
        self.assertEqual(result["latest_review"]["reviewer_user_id"], self.officer.user_id)
        self.assertEqual(result["latest_review"]["created_at"], review.created_at)
        self.assertEqual(result["latest_review"]["evidence_reference"], "synthetic-document")
        self.assertEqual(result["review_history"][0]["note"], review.note)
        self.assertEqual(rows[0].snapshot, original)
        self.assertEqual(result["original_evidence_references"], original["evidence_references"])

    def test_confirmed_violation(self):
        _, rows = self.evaluation()
        self.review(rows[0], "approved")
        self.assertEqual(self.result()["effective_outcome"], "NON_COMPLIANT")

    def test_rejected_finding_does_not_prove_compliance(self):
        _, rows = self.evaluation()
        self.review(rows[0], "rejected")
        self.assertEqual(self.result()["effective_outcome"], "UNCERTAIN")

    def test_latest_decision_wins_and_does_not_change_other_results(self):
        _, rows = self.evaluation()
        self.review(rows[0], "approved")
        self.review(rows[0], "rejected")
        latest = self.review(rows[0], inspection="confirmed_present")
        result = self.result()
        self.assertEqual(result["effective_outcome"], "COMPLIANT")
        self.assertEqual(result["latest_review"]["review_id"], latest.review_id)
        self.assertEqual(len(result["review_history"]), 3)
        self.assertEqual(self.result(1)["effective_outcome"], "UNCERTAIN")

    def test_plain_legacy_review_note(self):
        _, rows = self.evaluation()
        self.review(rows[0], "approved", note="Plain historic note")
        self.assertEqual(self.result()["latest_review"]["note"], "Plain historic note")
        self.assertEqual(self.result()["latest_review"]["review_kind"], "decision")

    def test_malformed_tagged_notes_remain_uncertain_and_unchanged(self):
        _, rows = self.evaluation()
        for note in [INSPECTION_NOTE_PREFIX + "{broken", INSPECTION_NOTE_PREFIX + "[]",
                     INSPECTION_NOTE_PREFIX + '{"kind":"positive_inspection","inspection_result":"invalid"}']:
            with self.subTest(note=note):
                self.review(rows[0], note=note)
                self.assertEqual(self.result()["effective_outcome"], "UNCERTAIN")
                self.assertEqual(self.result()["review_history"][-1]["note"], note)

    def test_positive_requires_evidence_and_verified_applicability(self):
        _, rows = self.evaluation()
        self.review(rows[0], inspection="confirmed_present", evidence=None)
        self.assertEqual(self.result()["effective_outcome"], "UNCERTAIN")
        rows[0].snapshot = {**rows[0].snapshot, "applicability": "unknown"}
        self.session.commit()
        self.review(rows[0], inspection="confirmed_present")
        self.assertEqual(self.result()["effective_outcome"], "UNCERTAIN")

    def test_saved_snapshot_is_frozen_after_new_compliance_review(self):
        evaluation, rows = self.evaluation()
        self.review(rows[0], inspection="confirmed_present")
        original = copy.deepcopy(rows[0].snapshot)
        self._create_draft()
        body = {"expected_draft_revision": 1, "idempotency_key": "frozen-assessment-1"}
        response = self.client.post("/insurance/incidents/synthetic-incident-001/assessments", json=body)
        self.assertEqual(response.status_code, 201, response.text)
        saved = response.json()
        self.review(rows[0], "rejected")
        self.assertEqual(self.result()["effective_outcome"], "UNCERTAIN")
        retrieved = self.client.get(f"/insurance/assessments/{saved['assessment_id']}").json()
        self.assertEqual(retrieved["report_snapshot"], saved["report_snapshot"])
        self.assertEqual(retrieved["compliance_evaluation_id"], str(evaluation.evaluation_id))
        context = retrieved["report_snapshot"]["compliance"]["latest_evaluation"]["results"][0]
        self.assertEqual(context["effective_outcome"], "COMPLIANT")
        self.assertEqual(context["snapshot"], original)
        self.assertEqual(len(context["review_history"]), 1)
        self.assertEqual(retrieved["report_snapshot"]["provenance"]["compliance_context"], "frozen_at_insurance_assessment_creation")
        retry = self.client.post("/insurance/incidents/synthetic-incident-001/assessments", json=body)
        self.assertEqual(retry.json()["assessment_id"], saved["assessment_id"])
        with Session(self.engine) as fresh:
            from uuid import UUID
            stored = fresh.get(InsuranceAssessmentSnapshot, UUID(saved["assessment_id"]))
            self.assertEqual(stored.report_snapshot, saved["report_snapshot"])

    def test_explicit_mismatched_evaluation_is_rejected(self):
        evaluation, _ = self.evaluation()
        with self.assertRaisesRegex(ValueError, "must belong"):
            _saved_compliance(self.session, "different-observation", evaluation.evaluation_id)

    def test_save_revalidates_assembled_evaluation_before_inserting(self):
        evaluation, _ = self.evaluation()
        self._create_draft()
        preview = {"insurance_report": {}, "compliance": {"latest_evaluation": {
            "evaluation_id": str(evaluation.evaluation_id), "observation_id": "different-observation"}}}
        with patch("app.main._insurance_preview_for_draft", return_value=preview):
            response = self.client.post("/insurance/incidents/synthetic-incident-001/assessments", json={
                "expected_draft_revision": 1, "idempotency_key": "mismatched-assessment-1"})
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(self.session.query(InsuranceAssessmentSnapshot).count(), 0)

    def test_missing_evaluation_is_unavailable(self):
        context = _saved_compliance(self.session, self.observation_id)
        self.assertEqual(context["availability"], "unavailable")
        self.assertIsNone(context["latest_evaluation"])
        self.assertTrue(context["review_required"])

    def test_save_rejects_database_evaluation_owned_by_another_observation(self):
        evaluation, _ = self.evaluation()
        other = fixtures.Observation(
            observation_id="synthetic-other-observation", observed_at=self.observation.observed_at,
            source="synthetic", work_area="Other synthetic zone", people_count=1,
            duration_minutes=1, repeated_count=0, raw_metadata={},
        )
        self.session.add(other)
        self.session.flush()
        evaluation.observation_id = other.observation_id
        self.session.commit()
        self._create_draft()
        preview = {"insurance_report": {}, "compliance": {"latest_evaluation": {
            "evaluation_id": str(evaluation.evaluation_id), "observation_id": self.observation_id}}}
        with patch("app.main._insurance_preview_for_draft", return_value=preview):
            response = self.client.post("/insurance/incidents/synthetic-incident-001/assessments", json={
                "expected_draft_revision": 1, "idempotency_key": "wrong-observation-assessment"})
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(self.session.query(InsuranceAssessmentSnapshot).count(), 0)

    def test_absent_negative_findings_do_not_create_an_automatic_pass(self):
        self.evaluation()
        results = _saved_compliance(self.session, self.observation_id)["latest_evaluation"]["results"]
        self.assertTrue(all(row["effective_outcome"] == "UNCERTAIN" for row in results))

    def test_superseded_evidence_requests_do_not_override_verified_inspections(self):
        _, rows = self.evaluation()
        for row in rows:
            self.review(row, "more_evidence")
            self.review(row, inspection="confirmed_present")
        context = _saved_compliance(self.session, self.observation_id)
        self.assertFalse(context["review_required"])
        self.assertEqual(context["review_status"], "recorded")

    def test_explicit_evaluation_selection_preserves_exact_older_evaluation(self):
        evaluation, _ = self.evaluation()
        self.evaluation()
        selected = _saved_compliance(self.session, self.observation_id, evaluation.evaluation_id)
        self.assertEqual(selected["latest_evaluation"]["evaluation_id"], str(evaluation.evaluation_id))
        with self.assertRaisesRegex(ValueError, "must belong"):
            _saved_compliance(self.session, self.observation_id, uuid4())

    def test_legacy_twelve_rules_are_preserved_without_translating_outcomes(self):
        _, rows = self.evaluation(legacy=True)
        self.review(rows[0], "approved")
        results = _saved_compliance(self.session, self.observation_id)["latest_evaluation"]["results"]
        self.assertEqual(len(results), 12)
        for result in results:
            self.assertEqual(result["result"], "Needs Review")
            self.assertIsNone(result["effective_outcome"])
            self.assertFalse(result["interpretation_supported"])


if __name__ == "__main__":
    unittest.main()
