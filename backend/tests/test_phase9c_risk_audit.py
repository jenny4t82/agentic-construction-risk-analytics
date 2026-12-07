"""Synthetic characterization only: no API, engine, dataset or network access.

Integrity gaps are regression assertions after Phase 9C-B; policy remains characterized.
Run with: python -m unittest discover -s backend/tests -p test_phase9c_risk_audit.py -v
"""
import sys
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).parents[1]))
from app.models import NormalizedObservation, DetectedHazard, HazardAssessment
from app.risk_agent import SiteRiskAgent
from app.scoring import calculate_risk_score, risk_band
from app.decision_engine import evaluate_safety_decision
from app.assessment_queries import overall_risk_summary, latest_assessment_result
from app.safety_agent import Detection, DetectionResult, assess_safety


def observation(labels=("no_helmet",), **values):
    args = dict(observation_id="synthetic", timestamp=datetime(2026, 12, 2, tzinfo=timezone.utc),
                source="synthetic", labels=labels, people_count=1, duration_minutes=1,
                repeated_count=0, detection_confidence=.9)
    args.update(values)
    return NormalizedObservation(**args)


def decision(findings, assessments, complete=True):
    return evaluate_safety_decision(findings, assessments, detection_complete=complete)


def run_case(obs):
    agent = SiteRiskAgent()
    return decision(agent.detect_hazards(obs), agent.assess(obs))


def scored(score=100):
    factors = next(((s,l,e) for s in range(1,6) for l in range(1,6) for e in range(1,5)
                    if s*l*e == score), (1,1,1))
    return HazardAssessment("synthetic", "missing_safety_helmet", "no_helmet",
                            *factors, score, risk_band(score), .9, "synthetic")


def hazard_record(score=100, status="completed", version=1, band=None):
    factors = (5,5,4) if score == 100 else (None,None,None)
    return NS(assessments=[NS(assessment_version=version, status=status,
                              severity=factors[0],likelihood=factors[1],exposure=factors[2],
                              risk_score=score, risk_band=band or ("Low" if isinstance(score,bool) else risk_band(score) if score else None))])


class Phase9CRiskAudit(unittest.TestCase):
    def test_all_100_valid_scale_combinations_and_monotonicity(self):
        for s in range(1, 6):
            for l in range(1, 6):
                for e in range(1, 5):
                    self.assertEqual(calculate_risk_score(s, l, e), s*l*e)
                    if s < 5:
                        self.assertLess(calculate_risk_score(s,l,e), calculate_risk_score(s+1,l,e))
                    if l < 5:
                        self.assertLess(calculate_risk_score(s,l,e), calculate_risk_score(s,l+1,e))
                    if e < 4:
                        self.assertLess(calculate_risk_score(s,l,e), calculate_risk_score(s,l,e+1))

    def test_all_band_boundaries(self):
        for score, band in [(1,"Low"),(19,"Low"),(20,"Moderate"),(39,"Moderate"),
                            (40,"High"),(69,"High"),(70,"Critical"),(100,"Critical")]:
            self.assertEqual(risk_band(score), band)
        for score in (1,20,40,75,100):
            result = decision([DetectedHazard("synthetic","missing_safety_helmet","no_helmet",.9)], [scored(score)])
            self.assertEqual(result.outcome, "alert" if score >= 40 else "warning")

    def test_invalid_scales(self):
        for args in [(0,1,1),(6,1,1),(1,0,1),(1,6,1),(1,1,0),(1,1,5),(1.2,1,1),("1",1,1)]:
            with self.assertRaises(ValueError): calculate_risk_score(*args)

    def test_likelihood_boundaries(self):
        self.assertEqual([SiteRiskAgent._likelihood_for(n) for n in range(7)], [2,3,3,4,4,5,5])

    def test_exposure_boundaries(self):
        self.assertEqual([SiteRiskAgent._exposure_for(n,1) for n in (1,2,4,5,9,10)], [1,2,2,3,3,4])
        self.assertEqual([SiteRiskAgent._exposure_for(1,n) for n in (1,29,30,119,120,239,240)], [1,1,2,2,3,3,4])

    def test_each_severity(self):
        self.assertEqual([a.severity for a in SiteRiskAgent().assess(observation(
            ("no_helmet","no_gloves","no_boots","no_goggle","no_vest","no_mask")))], [5,3,3,4,4,2])

    def test_high_severity_minimum_context_is_low(self):
        self.assertEqual(SiteRiskAgent().assess(observation())[0].risk_score, 10)
        self.assertEqual(run_case(observation()).priority, "routine")

    def test_missing_context_is_pending(self):
        for key in ("people_count","duration_minutes","repeated_count"):
            self.assertEqual(run_case(observation(**{key:None})).outcome, "pending")

    def test_unknown_and_positive_labels_do_not_prove_safe(self):
        for labels in [("Hardhat",), ("unknown_crane_hazard",), ("no_harness",)]:
            result = run_case(observation(labels))
            self.assertEqual(result.outcome,"no_alert")
            self.assertIn("does not confirm site safety", result.reason)

    def test_empty_completed_and_incomplete_are_distinct(self):
        self.assertEqual(decision([],[]).outcome,"no_alert")
        self.assertEqual(decision([],[],False).outcome,"pending")

    def test_confidence_does_not_change_score_or_action(self):
        for c in (None,0,.01,.25,.49,.9,1):
            obs = observation(detection_confidence=c, people_count=10, repeated_count=5)
            self.assertEqual(SiteRiskAgent().assess(obs)[0].risk_score,100)
            self.assertEqual(run_case(obs).outcome,"alert")

    def test_duplicates_do_not_increase_max_band_but_repeat_evidence(self):
        self.assertEqual(run_case(observation(("no_helmet",)*3)).risk_band,"Low")
        self.assertEqual(len(run_case(observation(("no_helmet",)*3)).supporting_evidence),3)

    def test_distinct_hazards_use_max_not_sum(self):
        obs = observation(("no_mask","no_vest","no_helmet"),people_count=2,repeated_count=3)
        self.assertEqual(run_case(obs).risk_band,"High")
        self.assertEqual([a.risk_score for a in SiteRiskAgent().assess(obs)],[16,32,40])

    def test_critical_plus_pending_suppresses_overall_alert_current_policy(self):
        h = DetectedHazard("synthetic","missing_safety_helmet","no_helmet",.9)
        other = DetectedHazard("synthetic","missing_protective_mask","no_mask",.9)
        self.assertEqual(decision([h],[scored()]).outcome,"alert")
        self.assertEqual(decision([h,other],[scored()]).outcome,"pending")
        summary = overall_risk_summary(NS(detected_hazards=[hazard_record(),hazard_record(None,"pending")]))
        self.assertEqual((summary["overall_risk_score"],summary["overall_risk_provisional"]),(100,True))

    def test_no_findings_with_orphan_assessment_rejected(self):
        self.assertEqual(decision([],[scored()]).outcome,"pending")

    def test_mismatched_observation_id_rejected(self):
        h = DetectedHazard("other-observation","missing_safety_helmet","no_helmet",.9)
        self.assertEqual(decision([h],[scored()]).outcome,"pending")

    def test_mismatched_confidence_not_guessed(self):
        h = DetectedHazard("synthetic","missing_safety_helmet","no_helmet",.01)
        self.assertEqual(decision([h],[scored()]).outcome,"pending")

    def test_product_inconsistency_rejected_by_decision(self):
        h = DetectedHazard("synthetic","missing_safety_helmet","no_helmet",.9)
        self.assertEqual(decision([h],[replace(scored(),severity=1,likelihood=1,exposure=1)]).outcome,"pending")

    def test_boolean_and_fractional_band_rejected(self):
        with self.assertRaises(ValueError): calculate_risk_score(True,1,1)
        with self.assertRaises(ValueError): risk_band(1.5)
        with self.assertRaises(ValueError): risk_band(19.5)
        h = DetectedHazard("synthetic","missing_safety_helmet","no_helmet",.9)
        self.assertEqual(decision([h],[replace(scored(1),risk_score=True)]).outcome,"pending")

    def test_latest_pending_does_not_fall_back_to_older_score(self):
        record = hazard_record()
        record.assessments += hazard_record(None,"pending",2).assessments
        self.assertEqual(latest_assessment_result(record)["status"],"pending")

    def test_summary_and_decision_reject_bad_band(self):
        self.assertEqual(latest_assessment_result(hazard_record(100,band="Low"))["status"],"incomplete")
        h = DetectedHazard("synthetic","missing_safety_helmet","no_helmet",.9)
        self.assertEqual(decision([h],[replace(scored(),risk_band="Low")]).outcome,"pending")

    def test_summary_missing_and_boolean_are_incomplete(self):
        for record in (NS(assessments=[]),hazard_record(True)):
            self.assertEqual(overall_risk_summary(NS(detected_hazards=[record]))["overall_risk_status"],"incomplete")

    def test_work_area_does_not_affect_risk(self):
        self.assertEqual(run_case(observation(work_area="unverified")),run_case(observation(work_area="other")))

    def test_conflicting_positive_and_negative_are_not_reconciled(self):
        detections = DetectionResult(Path("synthetic-not-opened.png"),100,100,
            (Detection("Hardhat",.99,(0,0,10,10)),Detection("NO-Hardhat",.3,(0,0,10,10))))
        result = assess_safety(detections,observation())
        self.assertEqual(len(result.detected_hazards),1)
        self.assertEqual(result.assessments[0].risk_score,10)

    def test_pure_functions_leave_original_objects_unchanged(self):
        obs = observation(); h = SiteRiskAgent().detect_hazards(obs); a = SiteRiskAgent().assess(obs)
        before = repr((obs,h,a))
        decision(h,a); decision(list(reversed(h)),list(reversed(a)))
        self.assertEqual(repr((obs,h,a)),before)


if __name__ == "__main__":
    unittest.main()
