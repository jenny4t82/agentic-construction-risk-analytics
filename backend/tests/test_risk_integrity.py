"""Phase 9C-B fixes and preserved policy. Synthetic data, no external services."""
import sys
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import MagicMock

sys.path.insert(0,str(Path(__file__).parents[1]))
from app.models import DetectedHazard, HazardAssessment, NormalizedObservation
from app.risk_agent import SiteRiskAgent
from app.risk_validation import RiskInputError, match_risk_inputs
from app.scoring import calculate_risk_score, risk_band
from app.decision_engine import evaluate_safety_decision
from app.persistence import build_observation_bundle, persist_observation_bundle
from app.assessment_queries import latest_assessment_result, overall_risk_summary, summarize

NOW = datetime(2026,12,2,tzinfo=timezone.utc)

def finding(obs="A",confidence=.9,label="no_helmet",kind="missing_safety_helmet"):
    return DetectedHazard(obs,kind,label,confidence)

def assessment(s=5,l=5,e=4,h=None):
    h=h or finding()
    score=calculate_risk_score(s,l,e)
    return HazardAssessment(h.observation_id,h.hazard_type,h.source_label,s,l,e,
                            score,risk_band(score),h.detection_confidence,"synthetic",
                            detected_hazard_id=h.detected_hazard_id)

def decide(hs,values):
    return evaluate_safety_decision(hs,values,detection_complete=True)

def record(value):
    return NS(assessments=[NS(**value.__dict__,status="completed",assessment_version=1)])

class RiskIntegrityTests(unittest.TestCase):
    def assertInvalid(self,hs,values):
        d=decide(hs,values)
        self.assertEqual(d.outcome,"pending")
        self.assertTrue(d.reason.startswith("Invalid risk input:"),d)
        self.assertIsNone(d.risk_band)
        with self.assertRaises(RiskInputError):match_risk_inputs(hs,values)

    def test_correct_associations_and_multiple_valid_findings(self):
        h=finding(); other=finding(label="no_mask",kind="missing_protective_mask")
        a=assessment(h=h); b=assessment(2,2,1,other)
        self.assertEqual(match_risk_inputs([h,other],[b,a]),[a,b])
        self.assertEqual(decide([h,other],[b,a]).risk_band,"Critical")

    def test_cross_observation_assessment(self):
        self.assertInvalid([finding()],[replace(assessment(),observation_id="B")])

    def test_mixed_observation_findings(self):
        self.assertInvalid([finding(),finding("B")],[])

    def test_bundle_target_cannot_reassign_findings(self):
        with self.assertRaises(RiskInputError):
            build_observation_bundle("B",NOW,"synthetic",detected_hazards=[finding()],assessments=[assessment()])

    def test_agent_rejects_cross_observation_even_when_context_missing(self):
        obs=NormalizedObservation("B",NOW,"synthetic",("no_helmet",))
        with self.assertRaises(RiskInputError):SiteRiskAgent().assess_hazard(finding(),obs)

    def test_agent_rejects_unsupported_identity(self):
        obs=NormalizedObservation("A",NOW,"synthetic",("no_helmet",))
        with self.assertRaises(RiskInputError):SiteRiskAgent().assess_hazard(finding(kind="unknown"),obs)

    def test_no_hazards_retains_no_alert(self):
        self.assertEqual(decide([],[]).outcome,"no_alert")
        self.assertIn("does not confirm site safety",decide([],[]).reason)

    def test_missing_assessment_is_pending_not_invalid(self):
        d=decide([finding()],[])
        self.assertEqual(d.outcome,"pending")
        self.assertFalse(d.reason.startswith("Invalid risk input:"))

    def test_orphan_without_findings_is_invalid(self):self.assertInvalid([],[assessment()])

    def test_extra_duplicate_assessment_is_invalid(self):self.assertInvalid([finding()],[assessment(),assessment()])

    def test_mismatched_label_or_type(self):
        self.assertInvalid([finding()],[replace(assessment(),source_label="no_mask")])
        self.assertInvalid([finding()],[replace(assessment(),hazard_type="unknown")])

    def test_mismatched_confidence_is_not_guessed(self):
        self.assertInvalid([finding()],[replace(assessment(),detection_confidence=.8)])

    def test_duplicates_with_indistinguishable_identity_and_different_scores_rejected(self):
        self.assertInvalid([finding(),finding()],[assessment(),assessment(5,2,1)])

    def test_identical_duplicate_multiplicity_is_preserved(self):
        d=decide([finding(),finding()],[assessment(),assessment()])
        self.assertEqual((d.outcome,len(d.supporting_evidence)),("alert",2))

    def test_confidence_identifies_reordered_duplicate_occurrences(self):
        h1=finding(confidence=.8);h2=finding(confidence=.9)
        a1=assessment(5,2,1,h1);a2=assessment(h=h2)
        self.assertEqual(match_risk_inputs([h1,h2],[a2,a1]),[a1,a2])

    def test_invalid_score_product(self):
        self.assertInvalid([finding()],[replace(assessment(),risk_score=40,risk_band="High")])

    def test_invalid_factors(self):
        for field,values in [("severity",(0,6,True,1.5,None)),("likelihood",(0,6,False,"2")),("exposure",(0,5,True,float("nan")))]:
            for value in values:
                with self.subTest(field=field,value=value):
                    self.assertInvalid([finding()],[replace(assessment(),**{field:value})])

    def test_invalid_score_and_band_types(self):
        for score in (True,100.0,"100",0,101,None):
            self.assertInvalid([finding()],[replace(assessment(),risk_score=score)])
        for band in (None,"Low","critical",[]):
            self.assertInvalid([finding()],[replace(assessment(),risk_band=band)])

    def test_classifier_boundaries_unchanged(self):
        for v,b in [(1,"Low"),(19,"Low"),(20,"Moderate"),(39,"Moderate"),(40,"High"),(69,"High"),(70,"Critical"),(100,"Critical")]:
            self.assertEqual(risk_band(v),b)

    def test_valid_bands_with_reachable_products(self):
        for s,l,e,outcome,band in [(5,2,1,"warning","Low"),(5,2,2,"warning","Moderate"),(5,4,2,"alert","High"),(5,5,3,"alert","Critical")]:
            d=decide([finding()],[assessment(s,l,e)])
            self.assertEqual((d.outcome,d.risk_band),(outcome,band))

    def test_missing_or_invalid_identifiers(self):
        for obs in (None,"", "  ",42):
            self.assertInvalid([replace(finding(),observation_id=obs)],[])

    def test_invalid_confidence_is_integrity_error_not_threshold_policy(self):
        for confidence in (True,float("nan"),float("inf"),-1,1.1,".9",10**1000):
            self.assertInvalid([replace(finding(),detection_confidence=confidence)],[])

    def test_valid_low_or_missing_confidence_action_unchanged(self):
        for confidence in (None,0,.01,.25,.49,1):
            h=finding(confidence=confidence)
            self.assertEqual(decide([h],[assessment(h=h)]).outcome,"alert")

    def test_partial_critical_or_low_still_pending(self):
        other=finding(label="no_mask",kind="missing_protective_mask")
        for a in (assessment(),assessment(5,2,1)):
            d=decide([finding(),other],[a])
            self.assertEqual(d.outcome,"pending")
            self.assertFalse(d.reason.startswith("Invalid risk input:"))

    def test_valid_orm_shape_and_no_mutation(self):
        h=record(assessment())
        before=repr(h)
        self.assertEqual(latest_assessment_result(h)["risk_score"],100)
        self.assertEqual(repr(h),before)

    def test_invalid_historical_values_are_incomplete_not_repaired(self):
        for a in (replace(assessment(),risk_band="Low"),replace(assessment(),severity=1),replace(assessment(),exposure=None)):
            h=record(a);before=repr(h)
            self.assertEqual(latest_assessment_result(h)["status"],"incomplete")
            obs=NS(detected_hazards=[h])
            self.assertIsNone(overall_risk_summary(obs)["overall_risk_score"])
            self.assertEqual(sum(summarize(obs).values()),0)
            self.assertEqual(repr(h),before)

    def test_builds_valid_current_schema_with_alert(self):
        bundle=build_observation_bundle("A",NOW,"synthetic",detected_hazards=[finding()],assessments=[assessment()])
        a=bundle.detected_hazards[0].assessments[0]
        self.assertEqual((a.status,a.scoring_rule_version,a.risk_score),("completed","milestone1-v1",100))
        self.assertEqual(len(bundle.alerts),1)

    def test_builds_pending_current_schema(self):
        bundle=build_observation_bundle("A",NOW,"synthetic",detected_hazards=[finding()])
        self.assertEqual(bundle.detected_hazards[0].assessments[0].status,"pending")
        self.assertEqual(len(bundle.alerts),0)

    def test_rejected_before_any_session_operation(self):
        for hs,values,target in [([finding()],[replace(assessment(),severity=1)],"A"),
                                 ([],[assessment()],"A"),([finding()],[assessment()],"B")]:
            session=MagicMock()
            with self.assertRaises(RiskInputError):
                persist_observation_bundle(session,target,NOW,"synthetic",detected_hazards=hs,assessments=values)
            self.assertEqual(session.mock_calls,[])

    def test_integer_context_validation(self):
        for key in ("people_count","duration_minutes","repeated_count"):
            for value in (True,1.5,"1"):
                with self.assertRaises(ValueError):
                    NormalizedObservation("A",NOW,"synthetic",("no_helmet",),**{key:value})

    def test_persisted_ids_disambiguate_same_confidence(self):
        first=replace(finding(),detected_hazard_id=1)
        second=replace(finding(),detected_hazard_id=2)
        a=assessment(h=first);b=assessment(5,2,1,second)
        self.assertEqual(match_risk_inputs([first,second],[b,a]),[a,b])

    def test_incorrect_or_missing_persisted_id_rejected(self):
        h=replace(finding(),detected_hazard_id=1)
        self.assertInvalid([h],[assessment()])
        self.assertInvalid([h],[replace(assessment(),detected_hazard_id=2)])

    def test_duplicate_persisted_finding_id_rejected(self):
        h=replace(finding(),detected_hazard_id=1)
        self.assertInvalid([h,h],[assessment(h=h),assessment(h=h)])

    def test_new_observation_cannot_reassign_persisted_id(self):
        h=replace(finding(),detected_hazard_id=1)
        with self.assertRaises(RiskInputError):
            build_observation_bundle("A",NOW,"synthetic",detected_hazards=[h],assessments=[assessment(h=h)])

    def test_read_rejects_wrong_foreign_key_without_mutation(self):
        h=record(assessment());h.detected_hazard_id=1
        h.assessments[0].detected_hazard_id=2
        self.assertEqual(latest_assessment_result(h)["status"],"incomplete")
        self.assertEqual(h.assessments[0].detected_hazard_id,2)

    def test_contradictory_pending_record_is_incomplete(self):
        h=record(assessment());h.assessments[0].status="pending"
        self.assertEqual(latest_assessment_result(h)["status"],"incomplete")

    def test_api_validation_failure_rolls_back_and_returns_422(self):
        from unittest.mock import patch
        from fastapi import HTTPException
        from app.main import create_assessments, ObservationRequest
        request=ObservationRequest(observation_id="A",timestamp=NOW,source="synthetic",
            labels=["no_helmet"],people_count=1,duration_minutes=1,repeated_count=0,detection_confidence=.9)
        session=MagicMock()
        with patch("app.main.agent.assess_hazard",return_value=replace(assessment(),observation_id="B")):
            with self.assertRaises(HTTPException) as caught:create_assessments(request,db=session)
        self.assertEqual(caught.exception.status_code,422)
        session.rollback.assert_called_once()
        session.get.assert_not_called();session.add.assert_not_called();session.flush.assert_not_called()

if __name__ == "__main__":unittest.main()
