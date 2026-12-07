"""Real read services + related SQLite records + authenticated ASGI APIs."""
import copy
from datetime import timedelta
from uuid import UUID

import pytest
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.db_models import (InsuranceAssessmentSnapshot, UserAccount, ComplianceReview,
    ComplianceEvaluation, InsuranceIncidentDraft, InsuranceHumanReview, RiskAssessment, DetectedHazardRecord)
from app.reporting_agent import ObservationSelection
from app.reporting_service import load_authorized_report
from .support import observation_selection, incident_selection, preview, download

pytestmark = pytest.mark.integration


def test_related_safety_risk_and_compliance_join_with_correct_ids(authenticated_test_client,
        sample_observation, sample_risk_assessment, sample_reviewed_compliance):
    report = preview(authenticated_test_client, observation_selection(sample_observation))
    finding = report["safety"]["findings"][0]
    risk = report["site_risk"]["assessments"][0]
    assert risk["finding_id"] == finding["finding_id"] == sample_risk_assessment.detected_hazard_id
    assert report["compliance"]["evaluation_id"] == str(sample_reviewed_compliance.evaluation_id)
    assert report["compliance"]["checks"][0]["effective_outcome"] == "COMPLIANT"


def test_source_retrieval_works_in_fresh_session(isolated_test_session, sample_observation,
        sample_risk_assessment, sample_reviewed_compliance, sample_officer_a):
    with Session(isolated_test_session.get_bind()) as fresh:
        actor = fresh.get(UserAccount, sample_officer_a.user_id)
        report = load_authorized_report(fresh, actor, ObservationSelection(**observation_selection(sample_observation))).report
        assert report.site_risk.overall_score == 60
        assert report.compliance.evaluation_id == sample_reviewed_compliance.evaluation_id


def test_legacy_twelve_rule_evaluation_remains_untranslated(authenticated_test_client, sample_observation, evaluation_factory):
    legacy = evaluation_factory(legacy=True)
    report = preview(authenticated_test_client, observation_selection(sample_observation, legacy))
    assert report["compliance"]["availability"] == "legacy_unsupported"
    assert len(report["compliance"]["checks"]) == 12
    assert all(x["effective_outcome"] is None for x in report["compliance"]["checks"])


def test_saved_insurance_selection_preserves_exact_revision_and_context(authenticated_test_client, sample_insurance_incident,
        sample_insurance_assessment, sample_reviewed_compliance):
    report = preview(authenticated_test_client, incident_selection(sample_insurance_incident, sample_insurance_assessment))
    assert report["insurance"]["assessment_id"] == sample_insurance_assessment["assessment_id"]
    assert report["insurance"]["draft_revision"] == sample_insurance_assessment["draft_revision_number"]
    assert report["compliance"]["evaluation_id"] == str(sample_reviewed_compliance.evaluation_id)
    assert report["compliance"]["temporal_context"] == "captured_at_insurance_assessment"
    assert report["insurance"]["financials"]["components"][0]["amount"] == "0.00"
    assert report["insurance"]["financials"]["total_exposure"] is None


def test_later_compliance_review_cannot_rewrite_frozen_insurance(authenticated_test_client,
        sample_insurance_incident, sample_insurance_assessment, sample_reviewed_compliance, result_for, review_factory):
    selection = incident_selection(sample_insurance_incident, sample_insurance_assessment)
    before = preview(authenticated_test_client, selection)
    review_factory(result_for(sample_reviewed_compliance), decision="rejected")
    after = preview(authenticated_test_client, selection)
    assert before["source_fingerprint"] == after["source_fingerprint"]
    assert after["compliance"]["checks"][0]["effective_outcome"] == "COMPLIANT"


def test_latest_assessment_change_conflicts_but_exact_history_is_stable(authenticated_test_client,
        sample_insurance_incident, sample_insurance_assessment, assessment_factory):
    old_latest = preview(authenticated_test_client, incident_selection(sample_insurance_incident))
    exact = preview(authenticated_test_client, incident_selection(sample_insurance_incident, sample_insurance_assessment))
    newer = assessment_factory(sample_insurance_incident)
    conflict = download(authenticated_test_client, old_latest)
    assert conflict.status_code == 409 and conflict.json()["detail"]["code"] == "source_changed"
    assert not conflict.content.startswith(b"%PDF-")
    assert download(authenticated_test_client, exact).status_code == 200
    now = preview(authenticated_test_client, incident_selection(sample_insurance_incident))
    assert now["insurance"]["assessment_id"] == newer["assessment_id"]


def test_new_unrelated_records_do_not_invalidate_exact_selection(authenticated_test_client,
        sample_insurance_incident, sample_insurance_assessment, incident_factory, evaluation_factory):
    before = preview(authenticated_test_client, incident_selection(sample_insurance_incident, sample_insurance_assessment))
    incident_factory("r003-unrelated-incident")
    evaluation_factory(legacy=True)
    assert download(authenticated_test_client, before).status_code == 200


def test_download_rechecks_role_not_just_fingerprint(authenticated_test_client, sample_observation,
        sample_officer_a, isolated_test_session):
    report = preview(authenticated_test_client, observation_selection(sample_observation))
    sample_officer_a.role = "user"
    isolated_test_session.commit()
    assert download(authenticated_test_client, report).status_code == 403


def test_admin_can_access_other_officer_incident(client_for, sample_admin,
        sample_insurance_incident, sample_insurance_assessment):
    report = preview(client_for(sample_admin), incident_selection(sample_insurance_incident, sample_insurance_assessment))
    assert report["insurance"]["assessment_id"] == sample_insurance_assessment["assessment_id"]


def test_relevant_current_review_changes_source_and_prevents_pdf(authenticated_test_client,
        sample_observation, sample_compliance_evaluation, result_for, review_factory):
    report = preview(authenticated_test_client, observation_selection(sample_observation))
    review_factory(result_for(sample_compliance_evaluation), decision="approved")
    response = download(authenticated_test_client, report)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "source_changed"
    assert response.headers["content-type"].startswith("application/json")


def test_download_has_no_agent_record_writes(isolated_test_session, authenticated_test_client,
        sample_insurance_incident, sample_insurance_assessment):
    models = [ComplianceEvaluation, ComplianceReview, InsuranceIncidentDraft, InsuranceAssessmentSnapshot, InsuranceHumanReview]
    before = [isolated_test_session.scalar(select(func.count()).select_from(model)) for model in models]
    source = isolated_test_session.get(InsuranceAssessmentSnapshot, UUID(sample_insurance_assessment["assessment_id"]))
    snapshot = copy.deepcopy(source.report_snapshot)
    report = preview(authenticated_test_client, incident_selection(sample_insurance_incident, sample_insurance_assessment))
    assert download(authenticated_test_client, report).status_code == 200
    assert download(authenticated_test_client, report).status_code == 200
    after = [isolated_test_session.scalar(select(func.count()).select_from(model)) for model in models]
    assert before == after
    assert source.report_snapshot == snapshot


def test_no_saved_findings_or_evaluations_is_unavailable_not_safe(authenticated_test_client, sample_missing_information):
    report = preview(authenticated_test_client, observation_selection(sample_missing_information))
    assert report["site_risk"]["overall_score"] is None
    assert report["compliance"]["availability"] == "unavailable"
    assert report["insurance"]["availability"] == "not_included"
    assert "does not establish safety" in " ".join(report["narrative"])


@pytest.mark.parametrize("state", ["pending", "missing"])
def test_pending_and_missing_assessment_states_are_not_low_risk(authenticated_test_client, sample_observation,
        sample_risk_assessment, sample_safety_findings, isolated_test_session, state):
    if state == "pending":
        row = sample_risk_assessment
        row.status = "pending"
        row.severity = row.likelihood = row.exposure = row.risk_score = row.risk_band = row.assessed_at = None
        isolated_test_session.commit()
    else:
        isolated_test_session.delete(sample_risk_assessment)
        isolated_test_session.commit()
        isolated_test_session.expire(sample_safety_findings[0], ["assessments"])
    report = preview(authenticated_test_client, observation_selection(sample_observation))
    assert report["site_risk"]["latest_findings"][0]["status"] == state
    assert report["site_risk"]["overall_score"] is None


def test_completed_high_finding_with_pending_companion_is_provisional(authenticated_test_client,
        sample_observation, sample_risk_assessment, isolated_test_session):
    finding = DetectedHazardRecord(observation=sample_observation, source_label="no_vest",
        hazard_type="missing_safety_vest", detector_name="synthetic", detector_version="r003")
    isolated_test_session.add(finding)
    isolated_test_session.flush()
    isolated_test_session.add(RiskAssessment(detected_hazard=finding, assessment_version=1,
        status="pending", scoring_rule_version="milestone1-v1"))
    isolated_test_session.commit()
    isolated_test_session.expire(sample_observation, ["detected_hazards"])
    report = preview(authenticated_test_client, observation_selection(sample_observation))
    assert report["site_risk"]["overall_score"] == 60
    assert report["site_risk"]["overall_band"] == "High"
    assert report["site_risk"]["provisional"] is True
    assert sorted(x["status"] for x in report["site_risk"]["latest_findings"]) == ["completed", "pending"]


def test_latest_review_overrides_earlier_decision_without_erasing_history(authenticated_test_client,
        sample_observation, sample_compliance_evaluation, review_factory, result_for):
    target = result_for(sample_compliance_evaluation)
    first = review_factory(target, decision="approved")
    second = review_factory(target, decision="rejected", note="Later plain legacy note")
    report = preview(authenticated_test_client, observation_selection(sample_observation))
    check = report["compliance"]["checks"][0]
    assert check["effective_outcome"] == "UNCERTAIN"
    assert [x["review_id"] for x in check["reviews"]] == [first.review_id, second.review_id]
    assert check["reviews"][1]["original_note"] == "Later plain legacy note"


def test_latest_compliance_selection_does_not_count_old_versions_as_current(authenticated_test_client,
        sample_observation, evaluation_factory, isolated_test_session):
    old = evaluation_factory(legacy=True)
    new = evaluation_factory()
    new.evaluated_at = old.evaluated_at + timedelta(minutes=1)
    isolated_test_session.commit()
    report = preview(authenticated_test_client, observation_selection(sample_observation))
    assert report["compliance"]["evaluation_id"] == str(new.evaluation_id)
    assert len(report["compliance"]["checks"]) == 3


def test_unchanged_previews_have_stable_fingerprint_despite_generation_metadata(authenticated_test_client,
        sample_observation, sample_reviewed_compliance):
    selection = observation_selection(sample_observation)
    first = preview(authenticated_test_client, selection)
    second = preview(authenticated_test_client, selection)
    assert first["generation_id"] != second["generation_id"]
    assert first["source_fingerprint"] == second["source_fingerprint"]
    assert download(authenticated_test_client, first).status_code == 200
