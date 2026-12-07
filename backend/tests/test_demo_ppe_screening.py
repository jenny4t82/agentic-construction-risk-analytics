"""Synthetic, database-free coverage of the optional project demo policy."""
import copy
import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

os.environ["DATABASE_URL"] = ""
os.environ["TEST_DATABASE_URL"] = ""
sys.path.insert(0, str(Path(__file__).parents[1]))

from app.compliance import check_compliance, screen_demo_ppe

NOW = datetime(2026, 11, 27, tzinfo=timezone.utc)


def finding(index=1, hazard="missing_safety_helmet", label="no_helmet", confidence=0.91):
    return {"detected_hazard_id": index, "hazard_type": hazard, "source_label": label,
            "detection_confidence": confidence, "alerts": [], "assessments": []}


def event(findings=None, **changes):
    return {"observation_id": "synthetic-demo-observation", "observed_at": NOW,
            "work_area": None, "findings": findings or [],
            "evidence": {"original_available": True, "annotated_available": False}, **changes}


class DemoPPEScreeningTests(unittest.TestCase):
    def screen(self, source):
        return screen_demo_ppe(source, checked_at=NOW)

    def test_unassigned_area_needs_no_setup_but_legacy_checklist_remains_unknown(self):
        source = event([finding()])
        before = copy.deepcopy(source)
        demo = self.screen(source)
        self.assertEqual(demo["assessed_count"], 1)
        self.assertEqual(demo["potential_violation_count"], 1)
        self.assertEqual(demo["uncertain_count"], 2)
        self.assertEqual(demo["percentage_supported_met"], 0)
        self.assertEqual(demo["percentage_denominator"], 1)
        self.assertEqual(demo["results"][0]["result"], "Potential violation")
        self.assertTrue(demo["provisional"])
        self.assertEqual(check_compliance(source, checked_at=NOW)["results"][0]["result"], "Needs Review")
        self.assertEqual(before, source)

    def test_no_detections_never_means_pass(self):
        demo = self.screen(event())
        self.assertEqual((demo["supported_met_count"], demo["assessed_count"], demo["uncertain_count"]), (0, 0, 3))
        self.assertEqual(demo["status"], "Insufficient evidence")
        self.assertIsNone(demo["percentage_supported_met"])
        self.assertEqual(demo["percentage_denominator"], 0)

    def test_all_three_negative_requirements_support_zero_not_three_passes(self):
        demo = self.screen(event([finding(), finding(2, "missing_safety_vest", "no_vest"), finding(3, "missing_protective_mask", "no_mask")]))
        self.assertEqual((demo["policy_count"], demo["assessed_count"], demo["potential_violation_count"]), (3, 3, 3))
        self.assertEqual(demo["percentage_supported_met"], 0)
        self.assertEqual(demo["percentage_denominator"], 3)

    def test_multiple_detections_and_duplicate_ids_do_not_inflate_rule_counts(self):
        demo = self.screen(event([finding(), finding(), finding(2)]))
        self.assertEqual(demo["potential_violation_count"], 1)
        self.assertEqual(demo["assessed_count"], 1)
        self.assertEqual(len(demo["results"][0]["findings"]), 2)

    def test_low_missing_and_invalid_confidence_remain_uncertain(self):
        for confidence in (None, 0.49, -1, 1.1, float("nan"), float("inf"), True, "invalid"):
            with self.subTest(confidence=confidence):
                demo = self.screen(event([finding(confidence=confidence)]))
                self.assertEqual(demo["potential_violation_count"], 1)
                self.assertEqual(demo["assessed_count"], 0)
                self.assertEqual(demo["percentage_denominator"], 0)
                self.assertIsNone(demo["percentage_supported_met"])
                self.assertEqual(demo["results"][0]["result"], "Needs Review")
                self.assertTrue(demo["results"][0]["missing_information"])
        self.assertEqual(self.screen(event([finding(confidence=0.5)]))["assessed_count"], 1)

    def test_missing_images_remain_uncertain(self):
        demo = self.screen(event([finding()], evidence={}))
        self.assertEqual(demo["assessed_count"], 0)
        self.assertIn("image unavailable", " ".join(demo["results"][0]["missing_information"]))

    def test_unsupported_or_mismatched_labels_are_not_inferred(self):
        demo = self.screen(event([finding(label="Hardhat"), finding(2, "missing_harness", "no_harness")]))
        self.assertEqual(demo["potential_violation_count"], 0)
        self.assertEqual(demo["unmatched_finding_count"], 2)
        self.assertEqual(demo["uncertain_count"], 3)

    def test_only_existing_attributed_positive_inspection_contract_can_support_met(self):
        source = event(manual_inspection={"authorized": True, "inspection_reference": "synthetic trusted inspection",
                                          "helmet_present": True, "safety_vest_present": True, "face_mask_present": True})
        demo = self.screen(source)
        self.assertEqual(demo["supported_met_count"], 3)
        self.assertEqual(demo["percentage_supported_met"], 100)
        source["manual_inspection"].pop("inspection_reference")
        self.assertEqual(self.screen(source)["supported_met_count"], 0)

    def test_conflicting_positive_and_negative_evidence_remains_uncertain(self):
        demo = self.screen(event([finding()], manual_inspection={"authorized": True, "inspection_reference": "synthetic", "helmet_present": True}))
        self.assertEqual(demo["results"][0]["result"], "Needs Review")
        self.assertEqual(demo["potential_violation_count"], 1)
        self.assertEqual(demo["assessed_count"], 0)

    def test_rule_and_source_identifiers_preserved_without_verification_claims(self):
        source = event([finding()])
        demo = self.screen(source)
        refs = demo["results"][0]["evidence_references"]
        self.assertTrue(any(ref["kind"] == "project_demo_policy" for ref in refs))
        self.assertFalse(any(ref["kind"] == "verified_policy_assignment" for ref in refs))
        self.assertEqual(demo["results"][0]["findings"][0]["detected_hazard_id"], 1)
        self.assertEqual(demo, self.screen(source))


if __name__ == "__main__":
    unittest.main()
