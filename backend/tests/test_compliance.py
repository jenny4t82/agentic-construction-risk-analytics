"""Isolated tests for the preview-only policy checklist."""

import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ["DATABASE_URL"] = ""
sys.path.insert(0, str(Path(__file__).parents[1]))

from fastapi.testclient import TestClient

from app.auth import get_current_user, require_admin, require_safety_manager
from app.compliance import POLICY_CATALOG, POLICY_VERSION, PolicyRule, check_compliance, evaluate_automatic_ppe, observation_to_event
from app.database import get_db
from app.db_models import (Alert, ComplianceEvaluation, ComplianceEvaluationResult, ComplianceReview,
                           DetectedHazardRecord, Observation, RiskAssessment,
                           UserAccount, WorkAreaPolicyAssignment)
from app.main import app


NOW = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
APPLICABLE = {"rules_by_work_area": {"North Tower": ["C001"]}}


def event(*, area: str | None = "North Tower", findings=None, **extra):
    return {
        "observation_id": "obs-compliance-1",
        "observed_at": NOW,
        "work_area": area,
        "findings": findings or [],
        "evidence": {"original_available": True, "annotated_available": False},
        **extra,
    }


def helmet_finding(hazard_id: int = 11, **extra):
    return {
        "detected_hazard_id": hazard_id,
        "hazard_type": "missing_safety_helmet",
        "source_label": "no_helmet",
        "alerts": [],
        **extra,
    }


def hazard_finding(hazard_id: int, hazard_type: str, source_label: str):
    return {
        "detected_hazard_id": hazard_id,
        "hazard_type": hazard_type,
        "source_label": source_label,
        "alerts": [],
    }


class CompliancePureFunctionTests(unittest.TestCase):
    def evaluate(self, source, policies=None, context=APPLICABLE):
        return check_compliance(source, policies=policies or POLICY_CATALOG, site_context=context, checked_at=NOW)

    def test_c001_explicit_helmet_finding_in_verified_zone_is_violation(self):
        result = self.evaluate(event(findings=[helmet_finding()]))["results"][0]
        self.assertEqual((result["rule_id"], result["result"], result["applicability"]), ("C001", "Violation", "applicable"))
        self.assertTrue(result["review_required"])
        self.assertEqual(result["detected_hazard_id"], 11)

    def test_c001_unknown_area_applicability_is_needs_review(self):
        result = self.evaluate(event(area="Unknown", findings=[helmet_finding()]))["results"][0]
        self.assertEqual(result["result"], "Needs Review")
        self.assertEqual(result["applicability"], "unknown")

    def test_absent_finding_is_not_compliance_without_positive_inspection(self):
        result = self.evaluate(event())["results"][0]
        self.assertEqual(result["result"], "Needs Review")
        self.assertIn("not proof of compliance", result["reason"])

    def test_authorized_positive_inspection_can_pass_isolated_evaluation(self):
        result = self.evaluate(event(manual_inspection={"authorized": True, "helmet_present": True, "inspection_reference": "fixture-inspection"}), policies=[POLICY_CATALOG[0]])["results"][0]
        self.assertEqual(result["result"], "Pass")
        self.assertEqual(result["review_status"], "not_required")

    def test_conflicting_finding_and_positive_inspection_requires_review(self):
        result = self.evaluate(event(findings=[helmet_finding()], manual_inspection={"authorized": True, "helmet_present": True}))["results"][0]
        self.assertEqual(result["result"], "Needs Review")

    def test_c002_is_review_required_until_kit_components_are_defined(self):
        result = self.evaluate(event(), context={"rules_by_work_area": {"North Tower": ["C001", "C002"]}})["results"][1]
        self.assertEqual(result["rule_id"], "C002")
        self.assertEqual(result["result"], "Needs Review")
        self.assertIsNone(POLICY_CATALOG[1].required_components)

    def test_c003_vest_finding_is_violation_when_policy_applies(self):
        result = self.evaluate(
            event(findings=[hazard_finding(13, "missing_safety_vest", "no_vest")]),
            policies=[POLICY_CATALOG[2]],
            context={"rules_by_work_area": {"North Tower": ["C003"]}},
        )["results"][0]
        self.assertEqual((result["rule_id"], result["result"]), ("C003", "Violation"))

    def test_c004_mask_finding_is_reviewed_when_applicability_is_unknown(self):
        result = self.evaluate(
            event(findings=[hazard_finding(14, "missing_protective_mask", "no_mask")]),
            policies=[POLICY_CATALOG[3]],
            context=None,
        )["results"][0]
        self.assertEqual((result["applicability"], result["result"]), ("unknown", "Needs Review"))

    def test_c004_mask_finding_is_violation_when_policy_applies(self):
        result = self.evaluate(
            event(findings=[hazard_finding(16, "missing_protective_mask", "no_mask")]),
            policies=[POLICY_CATALOG[3]],
            context={"rules_by_work_area": {"North Tower": ["C004"]}},
        )["results"][0]
        self.assertEqual((result["rule_id"], result["result"]), ("C004", "Violation"))

    def test_c003_missing_evidence_does_not_become_a_pass(self):
        result = self.evaluate(
            event(), policies=[POLICY_CATALOG[2]],
            context={"rules_by_work_area": {"North Tower": ["C003"]}},
        )["results"][0]
        self.assertEqual(result["result"], "Needs Review")
        self.assertIn("positive inspection is missing", result["reason"])

    def test_c004_requires_explicit_positive_inspection_to_pass(self):
        inspection = {"authorized": True, "face_mask_present": True, "inspection_reference": "fixture-mask-inspection"}
        result = self.evaluate(
            event(manual_inspection=inspection), policies=[POLICY_CATALOG[3]],
            context={"rules_by_work_area": {"North Tower": ["C004"]}},
        )["results"][0]
        self.assertEqual(result["result"], "Pass")
        self.assertTrue(any(ref.get("kind") == "manual_inspection_fixture" for ref in result["evidence_references"]))

    def test_c003_requires_explicit_positive_inspection_to_pass(self):
        inspection = {"authorized": True, "safety_vest_present": True, "inspection_reference": "fixture-vest-inspection"}
        result = self.evaluate(
            event(manual_inspection=inspection), policies=[POLICY_CATALOG[2]],
            context={"rules_by_work_area": {"North Tower": ["C003"]}},
        )["results"][0]
        self.assertEqual(result["result"], "Pass")

    def test_positive_inspection_without_attributable_reference_is_not_a_pass(self):
        result = self.evaluate(event(manual_inspection={"authorized": True, "helmet_present": True}), policies=[POLICY_CATALOG[0]])["results"][0]
        self.assertEqual(result["result"], "Needs Review")

    def test_three_state_automatic_ppe_outcomes_and_aggregation(self):
        applicable = ("C001", "C003", "C004")
        inspection = {
            rule: {"authorized": True, field: True, "inspection_reference": f"fixture-{rule}"}
            for rule, field in (("C001", "helmet_present"), ("C003", "safety_vest_present"), ("C004", "face_mask_present"))
        }
        compliant = evaluate_automatic_ppe(event(positive_inspections=inspection), checked_at=NOW, applicable_rule_ids=applicable)
        self.assertEqual(compliant["overall_outcome"], "COMPLIANT")
        self.assertTrue(all(row["outcome"] == "COMPLIANT" for row in compliant["results"]))
        self.assertEqual(compliant["metrics"]["compliance_rate"], 100)

        violation_event = event(findings=[{
            **helmet_finding(), "detection_confidence": 0.91,
        }])
        violation = evaluate_automatic_ppe(violation_event, checked_at=NOW, applicable_rule_ids=applicable)
        self.assertEqual(violation["overall_outcome"], "NON_COMPLIANT")
        self.assertEqual(violation["results"][0]["outcome"], "NON_COMPLIANT")

        uncertain = evaluate_automatic_ppe(event(), checked_at=NOW)
        self.assertEqual(uncertain["overall_outcome"], "UNCERTAIN")
        self.assertTrue(all(row["outcome"] == "UNCERTAIN" for row in uncertain["results"]))
        self.assertIsNone(uncertain["metrics"]["compliance_rate"])

    def test_low_confidence_or_missing_evidence_is_uncertain(self):
        low = event(findings=[{**helmet_finding(), "detection_confidence": 0.2}])
        result = evaluate_automatic_ppe(low, checked_at=NOW, applicable_rule_ids=("C001",))
        self.assertEqual(result["results"][0]["outcome"], "UNCERTAIN")
        no_image = event(findings=[{**helmet_finding(), "detection_confidence": 0.9}], evidence={"original_available": False, "annotated_available": False})
        result = evaluate_automatic_ppe(no_image, checked_at=NOW, applicable_rule_ids=("C001",))
        self.assertEqual(result["results"][0]["outcome"], "UNCERTAIN")

    def test_c003_non_applicable_rule_is_not_counted_as_a_pass(self):
        result = self.evaluate(
            event(findings=[hazard_finding(15, "missing_safety_vest", "no_vest")]),
            policies=[POLICY_CATALOG[2]],
            context={"rules_by_work_area": {"North Tower": []}},
        )["results"][0]
        self.assertEqual((result["applicability"], result["result"]), ("not_applicable", "Not Applicable"))

    def test_catalog_contains_twelve_versioned_rules_with_auto_manual_split(self):
        from app.compliance import policy_catalog
        catalog = policy_catalog()
        self.assertEqual([item["rule_id"] for item in catalog], [f"C{i:03}" for i in range(1, 13)])
        self.assertTrue(all(item["category"] and item["applicable_conditions"] and item["evidence_expectations"] for item in catalog))
        self.assertTrue(all(item["policy_version"] == POLICY_VERSION for item in catalog))
        self.assertEqual([item["rule_id"] for item in catalog if item["automatic_assessment_supported"]], ["C001", "C003", "C004"])
        self.assertTrue(all(item["manual_inspection_required"] for item in catalog))
        self.assertTrue(all(item["operational"] is False for item in catalog))

    def test_c002_configured_components_need_explicit_component_inspection(self):
        context = {"verified_assignments_by_work_area": {"North Tower": {
            "C002": {"assignment_id": 4, "policy_version": POLICY_VERSION,
                     "applicability": "applicable", "source_reference": "fixture-policy",
                     "required_components": ["helmet", "vest"]}
        }}}
        no_inspection = self.evaluate(event(), policies=[POLICY_CATALOG[1]], context=context)["results"][0]
        self.assertEqual(no_inspection["result"], "Needs Review")
        passed = self.evaluate(event(manual_inspection={"authorized": True, "inspection_reference": "fixture-inspection", "ppe_components_present": ["helmet", "vest"]}), policies=[POLICY_CATALOG[1]], context=context)["results"][0]
        self.assertEqual(passed["result"], "Pass")
        violation = self.evaluate(event(manual_inspection={"authorized": True, "inspection_reference": "fixture-inspection", "ppe_components_present": ["helmet"]}), policies=[POLICY_CATALOG[1]], context=context)["results"][0]
        self.assertEqual(violation["result"], "Violation")

    def test_c002_explicitly_not_applicable_is_not_counted_as_pass(self):
        context = {"verified_assignments_by_work_area": {"North Tower": {
            "C002": {"assignment_id": 4, "policy_version": POLICY_VERSION,
                     "applicability": "not_applicable", "source_reference": "fixture-policy",
                     "required_components": None}
        }}}
        result = self.evaluate(event(), policies=[POLICY_CATALOG[1]], context=context)["results"][0]
        self.assertEqual((result["applicability"], result["result"]), ("not_applicable", "Not Applicable"))

    def test_unverified_or_absent_area_policy_cannot_establish_applicability(self):
        context = {"verified_assignments_by_work_area": {"North Tower": {}}}
        result = self.evaluate(event(findings=[helmet_finding()]), policies=[POLICY_CATALOG[0]], context=context)["results"][0]
        self.assertEqual((result["applicability"], result["result"]), ("unknown", "Needs Review"))

    def test_manual_only_rules_do_not_turn_unsupported_hazards_into_detector_violations(self):
        result = self.evaluate(event(findings=[hazard_finding(90, "missing_safety_gloves", "no_gloves")]), policies=[POLICY_CATALOG[5]], context={"rules_by_work_area": {"North Tower": ["C006"]}})["results"][0]
        self.assertEqual(result["result"], "Needs Review")
        self.assertIn("human inspection", result["reason"])

    def test_known_non_applicable_policy_is_never_counted_as_pass(self):
        result = self.evaluate(event(), context={"rules_by_work_area": {"North Tower": []}})["results"][0]
        self.assertEqual(result["result"], "Not Applicable")
        self.assertFalse(result["review_required"])

    def test_unknown_policy_and_modified_catalog_definition_are_rejected(self):
        unknown = PolicyRule("X999", "Unknown", "Unknown", None, None, None, "manual")
        with self.assertRaisesRegex(ValueError, "unsupported policy"):
            self.evaluate(event(), policies=[unknown])
        changed = PolicyRule("C001", "Changed", "Changed", None, None, None, "manual")
        with self.assertRaisesRegex(ValueError, "does not match"):
            self.evaluate(event(), policies=[changed])

    def test_malformed_event_and_missing_observation_id_are_rejected(self):
        for value in ({}, {"observation_id": "", "observed_at": NOW}, {"observation_id": "x", "observed_at": "not a date"}, {"observation_id": "x", "observed_at": NOW, "findings": [{"detected_hazard_id": 0}]}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.evaluate(value)

    def test_unknown_area_does_not_establish_applicability_even_with_rule_mapping(self):
        result = self.evaluate(event(area=None, findings=[helmet_finding()]))["results"][0]
        self.assertEqual(result["applicability"], "unknown")
        self.assertEqual(result["result"], "Needs Review")

    def test_duplicate_hazard_evidence_is_deduplicated_and_ids_are_stable(self):
        source = event(findings=[helmet_finding(), helmet_finding()])
        first = self.evaluate(source, policies=[POLICY_CATALOG[0]])["results"]
        second = self.evaluate(source, policies=[POLICY_CATALOG[0]])["results"]
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0]["check_id"], second[0]["check_id"])

    def test_result_references_observation_hazard_alert_and_safe_evidence_metadata(self):
        obs = Observation(observation_id="obs-link", observed_at=NOW, source="test", work_area="North Tower")
        hazard = DetectedHazardRecord(detected_hazard_id=12, observation_id="obs-link", hazard_type="missing_safety_helmet", source_label="no_helmet")
        assessment = RiskAssessment(assessment_id=22, detected_hazard_id=12, assessment_version=1, status="pending")
        hazard.assessments.append(assessment)
        obs.detected_hazards.append(hazard)
        alert = Alert(alert_id=32, observation_id="obs-link", detected_hazard_id=12, alert_type="safety", message="Fixture", status="open")
        built = observation_to_event(obs, [alert], evidence_availability={"original_available": True, "annotated_available": False})
        result = check_compliance(built, policies=[POLICY_CATALOG[0]], site_context=APPLICABLE, checked_at=NOW)["results"][0]
        refs = result["evidence_references"]
        self.assertIn({"kind": "detected_hazard", "observation_id": "obs-link", "detected_hazard_id": 12, "hazard_type": "missing_safety_helmet", "source_label": "no_helmet"}, refs)
        self.assertTrue(any(ref.get("alert_id") == 32 and ref.get("status") == "open" for ref in refs))
        self.assertTrue(any(ref.get("original_available") is True for ref in refs))
        self.assertTrue(any(ref.get("kind") == "risk_assessment" and ref.get("assessment_id") == 22 for ref in refs))
        self.assertFalse(any("path" in key.lower() for ref in refs for key in ref))

    def test_invalid_evidence_availability_degrades_to_unavailable(self):
        result = self.evaluate({**event(), "evidence": {"original_available": "yes"}})["results"][0]
        self.assertFalse(result["evidence_references"][0]["original_available"])


class ComplianceApiTests(unittest.TestCase):
    def setUp(self):
        overrides = patch.dict(app.dependency_overrides)
        overrides.start()
        self.addCleanup(overrides.stop)
        self.client = TestClient(app)
        app.dependency_overrides[get_current_user] = lambda: object()
        self.db = MagicMock()
        app.dependency_overrides[get_db] = lambda: self.db

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_policy_catalog_requires_authentication(self):
        # Keep the fake database; exercise only the real authentication dependency.
        app.dependency_overrides.pop(get_current_user, None)
        response = self.client.get("/compliance/policies")
        self.assertEqual(response.status_code, 401)

    def test_catalog_and_checklist_endpoints_are_read_only_preview(self):
        catalog = self.client.get("/compliance/policies")
        self.assertEqual(catalog.status_code, 200)
        self.assertEqual([item["rule_id"] for item in catalog.json()], [f"C{i:03}" for i in range(1, 13)])
        self.assertTrue(all(item["applicable_conditions"] and item["evidence_expectations"] for item in catalog.json()))
        obs = Observation(observation_id="obs-api", observed_at=NOW, source="fixture", work_area=None)
        with patch("app.main.get_observation_record", return_value=obs):
            self.db.execute.return_value.scalars.return_value.all.return_value = []
            response = self.client.get("/compliance/observations/obs-api/checklist")
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertTrue(payload["preview_only"])
        self.assertEqual(payload["policy_version"], POLICY_VERSION)
        self.assertEqual([row["result"] for row in payload["results"]], ["Needs Review"] * 12)
        self.assertEqual(payload["demo_ppe_screening"]["policy_count"], 3)
        self.assertIsNone(payload["demo_ppe_screening"]["percentage_supported_met"])
        self.assertTrue(payload["demo_ppe_screening"]["provisional"])
        self.db.add.assert_not_called()
        self.db.commit.assert_not_called()

    def test_demo_preview_matches_persisted_finding_without_assignment_and_keeps_site_result(self):
        obs = Observation(observation_id="obs-demo-api", observed_at=NOW, source="fixture", work_area="Zone B")
        obs.detected_hazards = [DetectedHazardRecord(detected_hazard_id=41, hazard_type="missing_safety_helmet", source_label="no_helmet", detection_confidence=0.91)]
        with patch("app.main.get_observation_record", return_value=obs), patch("app.main._observation_evidence", return_value={"original_available": True, "annotated_available": False}):
            self.db.execute.return_value.scalars.return_value.all.return_value = []
            response = self.client.get("/compliance/observations/obs-demo-api/checklist")
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["results"][0]["result"], "Needs Review")
        demo = payload["demo_ppe_screening"]
        self.assertEqual(demo["results"][0]["result"], "Potential violation")
        self.assertEqual(demo["results"][0]["findings"][0]["detected_hazard_id"], 41)
        self.assertEqual(demo["results"][0]["findings"][0]["confidence"], 0.91)
        self.assertEqual(demo["potential_violation_count"], 1)
        self.assertEqual(demo["percentage_supported_met"], 0)
        self.assertEqual(demo["percentage_denominator"], 1)
        self.db.add.assert_not_called()
        self.db.commit.assert_not_called()

    def test_catalog_includes_aggregate_configuration_status_without_exposing_area_names(self):
        verified = WorkAreaPolicyAssignment(
            assignment_id=1, work_area="Tower A", work_area_key="tower a", rule_id="C001",
            policy_version=POLICY_VERSION, applicability="applicable", source_reference="source-a",
            revision=2, configured_by_user_id="officer", verification_state="verified",
        )
        unverified = WorkAreaPolicyAssignment(
            assignment_id=2, work_area="Tower B", work_area_key="tower b", rule_id="C001",
            policy_version=POLICY_VERSION, applicability="applicable", source_reference="source-b",
            revision=1, configured_by_user_id="officer", verification_state="unverified",
        )
        self.db.execute.return_value = self.query_result([verified, unverified])
        response = self.client.get("/compliance/policies")
        self.assertEqual(response.status_code, 200, response.text)
        helmet = response.json()[0]
        self.assertEqual(helmet["configuration_status"], "mixed")
        self.assertEqual((helmet["verified_assignment_count"], helmet["unverified_assignment_count"]), (1, 1))
        self.assertNotIn("Tower A", response.text)
        self.assertNotIn("Tower B", response.text)

    def test_missing_database_returns_503(self):
        app.dependency_overrides[get_db] = lambda: None
        self.assertEqual(self.client.get("/compliance/observations/x/checklist").status_code, 503)

    def test_missing_observation_returns_404(self):
        with patch("app.main.get_observation_record", return_value=None):
            response = self.client.get("/compliance/observations/missing/checklist")
        self.assertEqual(response.status_code, 404)

    def test_preview_does_not_change_finding_risk_or_alert_lifecycle(self):
        obs = Observation(observation_id="obs-readonly", observed_at=NOW, source="fixture", work_area="North Tower")
        hazard = DetectedHazardRecord(detected_hazard_id=51, observation_id="obs-readonly", hazard_type="missing_safety_helmet", source_label="no_helmet")
        assessment = RiskAssessment(assessment_id=61, detected_hazard_id=51, assessment_version=1, status="completed", risk_score=60, risk_band="High")
        hazard.assessments.append(assessment)
        obs.detected_hazards.append(hazard)
        alert = Alert(alert_id=71, observation_id="obs-readonly", detected_hazard_id=51, alert_type="safety", message="Fixture", status="acknowledged")
        before = (assessment.risk_score, assessment.risk_band, alert.status, alert.acknowledged_at)
        with patch("app.main.get_observation_record", return_value=obs):
            self.db.execute.return_value.scalars.return_value.all.return_value = [alert]
            response = self.client.get("/compliance/observations/obs-readonly/checklist")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["related_alerts"], [{"alert_id": 71, "status": "acknowledged"}])
        after = (assessment.risk_score, assessment.risk_band, alert.status, alert.acknowledged_at)
        self.assertEqual(after, before)
        self.db.add.assert_not_called()
        self.db.commit.assert_not_called()

    def manager(self, role="safety_officer"):
        user = UserAccount(user_id=f"test-{role}", email=f"{role}@example.test", password_hash="not-used", role=role, is_active=True)
        app.dependency_overrides[get_current_user] = lambda: user
        return user

    @staticmethod
    def query_result(values):
        result = MagicMock()
        result.scalars.return_value.all.return_value = values
        return result

    def test_ordinary_user_cannot_configure_or_review(self):
        self.manager("user")
        configured = self.client.post("/compliance/work-area-policies", json={
            "work_area": "North Tower", "rule_id": "C001", "applicability": "applicable", "source_reference": "site-plan-001",
        })
        self.assertEqual(configured.status_code, 403)
        verified = self.client.post("/compliance/work-area-policies/1/verify")
        self.assertEqual(verified.status_code, 403)
        saved = self.client.post("/compliance/observations/obs-restricted/evaluations", json={
            "idempotency_key": "restricted-evaluation-01",
        })
        self.assertEqual(saved.status_code, 403)
        reviewed = self.client.post("/compliance/evaluation-results/1/reviews", json={
            "idempotency_key": "review-key-001", "decision": "more_evidence", "note": "Need inspection evidence",
        })
        self.assertEqual(reviewed.status_code, 403)
        self.db.add.assert_not_called()
        self.db.commit.assert_not_called()

    def test_assignment_is_bound_to_existing_work_area_and_starts_unverified(self):
        officer = self.manager()
        area_result = self.query_result(["North Tower"])
        assignment_result = self.query_result([])
        self.db.execute.side_effect = [area_result, assignment_result]
        response = self.client.post("/compliance/work-area-policies", json={
            "work_area": " north   tower ", "rule_id": "C001", "applicability": "applicable", "source_reference": "project-policy-7",
        })
        self.assertEqual(response.status_code, 201, response.text)
        saved = next(call.args[0] for call in self.db.add.call_args_list if isinstance(call.args[0], WorkAreaPolicyAssignment))
        self.assertEqual(saved.work_area, "North Tower")
        self.assertEqual(saved.work_area_key, "north tower")
        self.assertEqual(saved.configured_by_user_id, officer.user_id)
        self.assertEqual(saved.verification_state, "unverified")

    def test_assignment_rejects_work_area_not_present_in_observations(self):
        self.manager()
        self.db.execute.side_effect = [self.query_result(["Other Area"])]
        response = self.client.post("/compliance/work-area-policies", json={
            "work_area": "North Tower", "rule_id": "C001", "applicability": "applicable", "source_reference": "project-policy-7",
        })
        self.assertEqual(response.status_code, 422)
        self.db.add.assert_not_called()

    def test_repeated_identical_assignment_does_not_create_a_revision(self):
        self.manager()
        prior = WorkAreaPolicyAssignment(
            assignment_id=15, work_area="North Tower", work_area_key="north tower", rule_id="C001",
            policy_version=POLICY_VERSION, applicability="applicable", source_reference="project-policy-7",
            revision=2, configured_by_user_id="test-safety_officer", verification_state="verified",
        )
        self.db.execute.side_effect = [self.query_result(["North Tower"]), self.query_result([prior])]
        response = self.client.post("/compliance/work-area-policies", json={
            "work_area": "North Tower", "rule_id": "C001", "applicability": "applicable", "source_reference": "project-policy-7",
        })
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["assignment_id"], 15)
        self.db.add.assert_not_called()

    def test_repeated_admin_verification_returns_existing_verified_revision(self):
        self.manager("admin")
        configured = WorkAreaPolicyAssignment(
            assignment_id=3, work_area="North Tower", work_area_key="north tower", rule_id="C001",
            policy_version=POLICY_VERSION, applicability="applicable", source_reference="project-policy-7",
            revision=1, configured_by_user_id="officer", verification_state="unverified",
        )
        verified = WorkAreaPolicyAssignment(
            assignment_id=4, work_area="North Tower", work_area_key="north tower", rule_id="C001",
            policy_version=POLICY_VERSION, applicability="applicable", source_reference="project-policy-7",
            revision=2, supersedes_assignment_id=3, configured_by_user_id="officer",
            verification_state="verified", verified_by_user_id="test-admin",
        )
        self.db.get.return_value = configured
        self.db.execute.return_value = self.query_result([verified])
        response = self.client.post("/compliance/work-area-policies/3/verify")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["assignment_id"], 4)
        self.db.add.assert_not_called()

    def test_admin_verification_appends_new_verified_revision(self):
        officer = self.manager("safety_officer")
        response = self.client.post("/compliance/work-area-policies/3/verify")
        self.assertEqual(response.status_code, 409)  # Authorized officer reaches stale-revision guard.
        admin = self.manager("admin")
        current = WorkAreaPolicyAssignment(
            assignment_id=3, work_area="North Tower", work_area_key="north tower", rule_id="C001",
            policy_version=POLICY_VERSION, applicability="applicable", source_reference="project-policy-7",
            revision=1, configured_by_user_id=officer.user_id, verification_state="unverified",
        )
        self.db.get.return_value = current
        self.db.execute.return_value = self.query_result([current])
        response = self.client.post("/compliance/work-area-policies/3/verify")
        self.assertEqual(response.status_code, 200, response.text)
        verified = next(call.args[0] for call in self.db.add.call_args_list if isinstance(call.args[0], WorkAreaPolicyAssignment))
        self.assertEqual(verified.verification_state, "verified")
        self.assertEqual(verified.supersedes_assignment_id, current.assignment_id)
        self.assertEqual(verified.revision, 2)
        self.assertEqual(verified.verified_by_user_id, admin.user_id)

    def test_saved_evaluation_persists_policy_snapshot_and_result_rows(self):
        actor = self.manager()
        self.db.execute.side_effect = [
            MagicMock(**{"scalar_one_or_none.return_value": None}),
            self.query_result([]),
            self.query_result([]),
        ]
        obs = Observation(observation_id="obs-save", observed_at=NOW, source="fixture", work_area=None)
        with patch("app.main.get_observation_record", return_value=obs):
            response = self.client.post("/compliance/observations/obs-save/evaluations", json={"idempotency_key": "eval-key-0001"})
        self.assertEqual(response.status_code, 201, response.text)
        saved = next(call.args[0] for call in self.db.add.call_args_list if isinstance(call.args[0], ComplianceEvaluation))
        result_rows = [call.args[0] for call in self.db.add.call_args_list if isinstance(call.args[0], ComplianceEvaluationResult)]
        self.assertEqual(saved.created_by_user_id, actor.user_id)
        self.assertEqual(saved.event_snapshot["policy_version"], "safesite-catalogue-check-v1")
        self.assertEqual(len(result_rows), 12)
        self.assertTrue(all(row.policy_version == "safesite-catalogue-check-v1" for row in result_rows))
        self.assertEqual(saved.evaluation_status, "needs_review")

    def test_review_is_separate_append_only_record_and_is_idempotent(self):
        actor = self.manager()
        result = ComplianceEvaluationResult(
            evaluation_result_id=9, evaluation_id=__import__("uuid").uuid4(), rule_id="C001",
            policy_version=POLICY_VERSION, check_id="preview:abc", result="Violation",
            review_required=True, snapshot={"result": "Violation"},
        )
        self.db.execute.return_value = MagicMock(**{"scalar_one_or_none.return_value": None})
        self.db.get.return_value = result
        request = {"idempotency_key": "review-key-0001", "decision": "more_evidence", "note": "Request a current inspection record"}
        response = self.client.post("/compliance/evaluation-results/9/reviews", json=request)
        self.assertEqual(response.status_code, 201, response.text)
        saved = next(call.args[0] for call in self.db.add.call_args_list if isinstance(call.args[0], ComplianceReview))
        self.assertEqual(saved.reviewer_user_id, actor.user_id)
        self.assertEqual(saved.decision, "more_evidence")
        self.assertEqual(saved.request_fingerprint, __import__("hashlib").sha256(b"9\0more_evidence\0Request a current inspection record\0").hexdigest())
        self.assertEqual(result.result, "Violation")

    def test_idempotency_key_cannot_be_reused_for_another_observation(self):
        self.manager()
        existing = MagicMock(request_fingerprint="different-observation")
        self.db.execute.return_value = MagicMock(**{"scalar_one_or_none.return_value": existing})
        response = self.client.post("/compliance/observations/obs-save/evaluations", json={"idempotency_key": "eval-key-0001"})
        self.assertEqual(response.status_code, 409)


if __name__ == "__main__":
    unittest.main()
