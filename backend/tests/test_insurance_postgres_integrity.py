"""Insurance-only PostgreSQL constraints/concurrency; never a Compliance DB."""

import copy
import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import UUID, uuid4

from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from backend.tests import test_00_insurance_postgres_integration as legacy
from backend.app.compliance import AUTOMATIC_PPE_RULE_VERSION
from backend.app.db_models import ComplianceEvaluation, ComplianceEvaluationResult, ComplianceReview
from backend.app import insurance_service


class PostgreSQLInsuranceIntegrityTests(legacy.PostgreSQLInsurancePersistenceTests):
    def parallel(self, function):
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(function, range(2)))

    def assessment(self):
        self._create_draft()
        response = self._save_assessment()
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def clone(self, saved, **changes):
        with self.session_factory() as session:
            source = session.get(legacy.InsuranceAssessmentSnapshot, UUID(saved["assessment_id"]))
            values = {column.name: copy.deepcopy(getattr(source, column.name)) for column in source.__table__.columns}
        values.update(assessment_id=uuid4(), assessment_version=99, idempotency_key=uuid4().hex)
        values.update(changes)
        return values

    def test_composite_links_nullability_and_revision_provenance(self):
        saved = self.assessment()
        self.assertEqual(saved["draft_revision_number"], 1)
        inspector = inspect(self.engine)
        fk = {item["name"] for item in inspector.get_foreign_keys("insurance_assessment_snapshots")}
        self.assertTrue({"fk_insurance_compliance_observation", "fk_insurance_assessment_draft_revision"}.issubset(fk))
        other_id = f"other-{self.suffix}"
        evaluation_id = uuid4()
        with self.session_factory() as session:
            session.add(legacy.Observation(observation_id=other_id, observed_at=self.observation.observed_at,
                                          source="synthetic", work_area="Other", people_count=1,
                                          duration_minutes=1, repeated_count=0, raw_metadata={}))
            session.flush()
            session.add(ComplianceEvaluation(evaluation_id=evaluation_id, observation_id=other_id, work_area="Other",
                        policy_version="synthetic", evaluation_status="completed", idempotency_key=uuid4().hex,
                        request_fingerprint="synthetic", created_by_user_id=self.officer.user_id, event_snapshot={}))
            session.commit()
        for changes in [
            {"compliance_evaluation_id": evaluation_id},
            {"compliance_evaluation_id": evaluation_id, "observation_id": None},
            {"draft_revision_number": 999},
            {"input_snapshot": {**saved["input_snapshot"], "financials": {"currency": "USD"}}},
        ]:
            with self.subTest(changes=list(changes)), self.session_factory() as session:
                session.add(legacy.InsuranceAssessmentSnapshot(**self.clone(saved, **changes)))
                with self.assertRaises(IntegrityError):
                    session.commit()
                session.rollback()
        # No Compliance link and no observation is still a legitimate draft.
        body = self._draft_body(incident_id=f"unlinked-{self.suffix}", key="unlinked-create-123")
        body["observation_id"] = None
        created = self.client.post("/insurance/incidents", json=body)
        self.assertEqual(created.status_code, 201, created.text)
        unlinked = self._save_assessment(body["incident_id"], key="unlinked-assessment-123")
        self.assertEqual(unlinked.status_code, 201, unlinked.text)
        self.assertIsNone(unlinked.json()["compliance_evaluation_id"])

    def test_database_history_rejects_update_delete_and_truncate(self):
        saved = self.assessment()
        response = self.client.post(f"/insurance/assessments/{saved['assessment_id']}/reviews", json={
            "idempotency_key": "immutable-review-001", "decision": "reviewed", "note": "Synthetic review"})
        self.assertEqual(response.status_code, 201, response.text)
        for table, column in [("insurance_assessment_snapshots", "assessment_version"),
                              ("insurance_incident_draft_revisions", "revision_number"),
                              ("insurance_human_reviews", "note")]:
            for statement in [f"UPDATE {table} SET {column}={column}", f"DELETE FROM {table}", f"TRUNCATE {table} CASCADE"]:
                with self.subTest(statement=statement), self.assertRaises(DBAPIError) as caught:
                    with self.engine.begin() as connection:
                        connection.execute(text(statement))
                self.assertEqual(caught.exception.orig.sqlstate, "55000")
        detail = self.client.get(f"/insurance/assessments/{saved['assessment_id']}").json()
        self.assertEqual(detail["report_snapshot"], saved["report_snapshot"])
        self.assertEqual(len(detail["review_history"]), 1)

    def test_concurrent_identical_draft_update_returns_original_success(self):
        self._create_draft()
        body = {"observation_id": self.observation_id, "expected_revision": 1,
                "idempotency_key": "same-update-key-001", "severity_evidence": [], "financials": {"currency": "USD"}}
        responses = self.parallel(lambda _: self.client.put(f"/insurance/incidents/{self.incident_id}/draft", json=body))
        self.assertEqual([row.status_code for row in responses], [200, 200])
        self.assertEqual(responses[0].json()["draft_revision_id"], responses[1].json()["draft_revision_id"])
        with self.session_factory() as session:
            self.assertEqual(session.query(legacy.InsuranceIncidentDraftRevision).filter_by(incident_id=self.incident_id).count(), 2)

    def test_concurrent_conflicting_updates_and_stale_revisions(self):
        self._create_draft()
        def submit(index):
            return self.client.put(f"/insurance/incidents/{self.incident_id}/draft", json={
                "observation_id": self.observation_id, "expected_revision": 1,
                "idempotency_key": "conflicting-update-key", "severity_evidence": [],
                "financials": {"currency": "USD" if index == 0 else "INR"}})
        responses = self.parallel(submit)
        self.assertEqual(sorted(row.status_code for row in responses), [200, 409])
        stale = self.client.put(f"/insurance/incidents/{self.incident_id}/draft", json={
            "observation_id": self.observation_id, "expected_revision": 1,
            "idempotency_key": "different-stale-key", "severity_evidence": [], "financials": {"currency": "USD"}})
        self.assertEqual(stale.status_code, 409)

    def test_concurrent_distinct_assessments_allocate_unique_versions(self):
        self._create_draft()
        rows = self.parallel(lambda index: self._save_assessment(key=f"distinct-assessment-{index}"))
        self.assertEqual([row.status_code for row in rows], [201, 201])
        self.assertEqual(sorted(row.json()["assessment_version"] for row in rows), [1, 2])

    def test_concurrent_identical_review_retries_and_conflicting_retry(self):
        saved = self.assessment()
        path = f"/insurance/assessments/{saved['assessment_id']}/reviews"
        body = {"idempotency_key": "same-review-key-001", "decision": "reviewed", "note": "Synthetic concurrent review"}
        rows = self.parallel(lambda _: self.client.post(path, json=body))
        self.assertEqual([row.status_code for row in rows], [201, 201])
        self.assertEqual(rows[0].json()["review_id"], rows[1].json()["review_id"])
        conflict = self.client.post(path, json={**body, "note": "Different synthetic review"})
        self.assertEqual(conflict.status_code, 409)

    def test_compliance_source_is_consistent_when_review_arrives_mid_assembly(self):
        evaluation_id = uuid4()
        with self.session_factory() as session:
            session.add(ComplianceEvaluation(evaluation_id=evaluation_id, observation_id=self.observation_id,
                work_area="Synthetic Test Zone", policy_version=AUTOMATIC_PPE_RULE_VERSION, evaluation_status="needs_review",
                idempotency_key=uuid4().hex, request_fingerprint="synthetic", created_by_user_id=self.officer.user_id, event_snapshot={}))
            session.flush()
            result = ComplianceEvaluationResult(evaluation_id=evaluation_id, rule_id="C001", policy_version=AUTOMATIC_PPE_RULE_VERSION,
                check_id="C001", result="Needs Review", review_required=True,
                snapshot={"outcome": "UNCERTAIN", "applicability": "verified_applicable"})
            session.add(result)
            session.commit()
            result_id = result.evaluation_result_id
        self._create_draft()
        original = insurance_service._saved_compliance
        def arriving_review(session, observation_id, evaluation_id=None):
            # Observation SELECT has already established the read transaction's
            # snapshot. Commit a new review on an independently opened session.
            with self.session_factory() as writer:
                writer.add(ComplianceReview(evaluation_result_id=result_id, reviewer_user_id=self.officer.user_id,
                    decision="approved", note="Synthetic review arriving during assembly", evidence_reference="synthetic-ref",
                    idempotency_key=uuid4().hex, request_fingerprint="synthetic"))
                writer.commit()
            return original(session, observation_id, evaluation_id)
        with patch.object(insurance_service, "_saved_compliance", side_effect=arriving_review):
            response = self._save_assessment(key="consistent-assessment-001")
        self.assertEqual(response.status_code, 201, response.text)
        first = response.json()
        row = first["report_snapshot"]["compliance"]["latest_evaluation"]["results"][0]
        self.assertEqual(row["effective_outcome"], "UNCERTAIN")
        self.assertEqual(row["review_history"], [])
        later = self._save_assessment(key="consistent-assessment-002").json()
        self.assertEqual(later["report_snapshot"]["compliance"]["latest_evaluation"]["results"][0]["effective_outcome"], "NON_COMPLIANT")
        retrieved = self.client.get(f"/insurance/assessments/{first['assessment_id']}").json()
        self.assertEqual(retrieved["report_snapshot"], first["report_snapshot"])

    def test_forward_migration_roundtrip_preserves_existing_snapshots(self):
        saved = self.assessment()
        with patch.dict(os.environ, {"DATABASE_URL": self._database_url}):
            command.downgrade(self.alembic_config, "0005_insurance_persistence")
            with self.engine.connect() as connection:
                raw = connection.execute(text("SELECT report_snapshot FROM insurance_assessment_snapshots WHERE assessment_id=:id"), {"id": UUID(saved["assessment_id"])}).scalar_one()
            self.assertEqual(raw, saved["report_snapshot"])
            command.upgrade(self.alembic_config, "0006_insurance_integrity")
        retrieved = self.client.get(f"/insurance/assessments/{saved['assessment_id']}").json()
        self.assertEqual(retrieved["report_snapshot"], saved["report_snapshot"])
        self.assertEqual(retrieved["input_snapshot"], saved["input_snapshot"])
        self.assertEqual(retrieved["draft_revision_number"], 1)
