"""Expected errors PASS when the actual source/API rejects them safely."""
import copy
from uuid import UUID

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app import reporting_api
from app.auth import issue_access_token
from app.db_models import Observation, InsuranceAssessmentSnapshot
from app.reporting_agent import ObservationSelection, IncidentSelection
from app.reporting_service import ReportSourceError, load_authorized_report, _financials
from .support import observation_selection, incident_selection, preview, download

pytestmark = pytest.mark.negative


@pytest.mark.parametrize("identifier", ["", " ", " leading", "trailing ", "bad\nidentifier"])
def test_empty_or_malformed_observation_selector_raises_validation_error(identifier):
    with pytest.raises(ValidationError):
        ObservationSelection(kind="observation", observation_id=identifier)


def test_malformed_evaluation_uuid_is_rejected(sample_invalid_identifiers):
    with pytest.raises(ValidationError):
        ObservationSelection(kind="observation", observation_id="synthetic",
            compliance_evaluation_id=sample_invalid_identifiers["malformed_uuid"])


@pytest.mark.parametrize("kind", ["observation", "incident"])
def test_nonexistent_selected_source_is_404(isolated_test_session, sample_officer_a, sample_invalid_identifiers, kind):
    selection = (ObservationSelection(kind=kind, observation_id=sample_invalid_identifiers["missing_observation"])
        if kind == "observation" else IncidentSelection(kind=kind, incident_id=sample_invalid_identifiers["missing_incident"]))
    with pytest.raises(ReportSourceError) as error:
        load_authorized_report(isolated_test_session, sample_officer_a, selection)
    assert error.value.status == 404


def test_wrong_compliance_evaluation_for_observation_fails_link_validation(isolated_test_session,
        fixed_generation_time, sample_compliance_evaluation, sample_officer_a):
    other = Observation(observation_id="r003-other-observation", observed_at=fixed_generation_time, source="synthetic")
    isolated_test_session.add(other)
    isolated_test_session.commit()
    with pytest.raises(ReportSourceError) as error:
        load_authorized_report(isolated_test_session, sample_officer_a, ObservationSelection(
            kind="observation", observation_id=other.observation_id, compliance_evaluation_id=sample_compliance_evaluation.evaluation_id))
    assert error.value.status == 409


def test_wrong_assessment_for_incident_is_rejected(authenticated_test_client, sample_insurance_assessment,
        incident_factory):
    another = incident_factory("r003-other-incident")
    response = authenticated_test_client.post("/reports/consolidated/preview", json=incident_selection(another, sample_insurance_assessment))
    assert response.status_code == 409
    assert sample_insurance_assessment["assessment_id"] not in response.text


def test_other_officer_cannot_preview_or_download_owned_incident(client_for, sample_officer_b,
        authenticated_test_client, sample_insurance_incident, sample_insurance_assessment):
    report = preview(authenticated_test_client, incident_selection(sample_insurance_incident, sample_insurance_assessment))
    other_client = client_for(sample_officer_b)
    denied = other_client.post("/reports/consolidated/preview", json=report["selection"])
    assert denied.status_code == 403
    assert download(other_client, report).status_code == 403
    assert "123.45" not in denied.text and sample_insurance_assessment["assessment_id"] not in denied.text


def test_ordinary_user_cannot_generate_consolidated_report(client_for, sample_ordinary_user, sample_observation):
    response = client_for(sample_ordinary_user).post("/reports/consolidated/preview", json=observation_selection(sample_observation))
    assert response.status_code == 403


@pytest.mark.parametrize("token_state", ["missing", "invalid", "expired"])
def test_invalid_authentication_is_401(client_for, sample_officer_a, sample_observation, monkeypatch, token_state):
    client = client_for()
    if token_state == "expired":
        with monkeypatch.context() as context:
            context.setattr("app.auth.time.time", lambda: 1)
            token = issue_access_token(sample_officer_a.user_id)
        client.headers["Authorization"] = "Bearer " + token
    elif token_state == "invalid":
        client.headers["Authorization"] = "Bearer invalid-token"
    response = client.post("/reports/consolidated/preview", json=observation_selection(sample_observation))
    assert response.status_code == 401
    assert "invalid-token" not in response.text


@pytest.mark.parametrize("field,value", [("risk_score", 0), ("risk_score", 61), ("risk_band", "Low")])
def test_invalid_saved_risk_is_incomplete_not_repaired(authenticated_test_client, isolated_test_session,
        sample_observation, sample_risk_assessment, sample_officer_a, field, value):
    setattr(sample_risk_assessment, field, value)
    # Flush valid DB-column values where constraints permit. The zero-score
    # contract is tested without flushing a deliberately impossible SQL row.
    with isolated_test_session.no_autoflush:
        report = load_authorized_report(isolated_test_session,
            sample_officer_a,
            ObservationSelection(**observation_selection(sample_observation))).report
    assert report.site_risk.overall_score is None
    assert report.site_risk.latest_findings[0].status == "incomplete"
    assert getattr(sample_risk_assessment, field) == value


@pytest.mark.parametrize("amount", ["-1.00", "NaN", "Infinity", "bad", 1.25])
def test_invalid_monetary_values_raise_controlled_error(amount):
    with pytest.raises(ReportSourceError) as error:
        _financials({"currency":"INR", "basis":"recorded", "components":[{"name":"medical", "amount":amount}]})
    assert error.value.status == 409


def test_missing_retained_image_is_explicit_not_another_observation_fallback(authenticated_test_client,
        sample_observation, isolated_test_session):
    sample_observation.raw_metadata = {"image":{"storage_key":"wrong-observation-storage-key", "original_filename":"original.png"}}
    isolated_test_session.commit()
    report = preview(authenticated_test_client, observation_selection(sample_observation))
    assert report["evidence"]["availability"] == "unavailable"
    assert all(item["availability"] == "unavailable" for item in report["evidence"]["items"])


def test_unsupported_snapshot_is_legacy_not_reconstructed(authenticated_test_client, isolated_test_session,
        sample_insurance_incident, sample_insurance_assessment):
    source = isolated_test_session.get(InsuranceAssessmentSnapshot, UUID(sample_insurance_assessment["assessment_id"]))
    source.report_schema_version = "unsupported-r003-fixture"
    isolated_test_session.commit()  # New SQLite fixture only; not historical data.
    report = preview(authenticated_test_client, incident_selection(sample_insurance_incident, sample_insurance_assessment))
    assert report["insurance"]["availability"] == "legacy_unsupported"
    assert report["compliance"]["checks"] == [] and report["site_risk"]["overall_score"] is None


def test_corrupt_snapshot_reference_fails_closed(authenticated_test_client, isolated_test_session,
        sample_insurance_incident, sample_insurance_assessment):
    source = isolated_test_session.get(InsuranceAssessmentSnapshot, UUID(sample_insurance_assessment["assessment_id"]))
    snapshot = copy.deepcopy(source.report_snapshot)
    snapshot["observation"]["observation_id"] = "r003-unrelated"
    source.report_snapshot = snapshot
    isolated_test_session.commit()
    response = authenticated_test_client.post("/reports/consolidated/preview", json=incident_selection(sample_insurance_incident, sample_insurance_assessment))
    assert response.status_code == 409


def test_render_failure_is_sanitized_not_a_pdf(authenticated_test_client, sample_observation, monkeypatch):
    report = preview(authenticated_test_client, observation_selection(sample_observation))

    def fail(*args):
        raise RuntimeError("secret /private/local/path")

    monkeypatch.setattr(reporting_api, "render_consolidated_report_pdf", fail)
    response = download(authenticated_test_client, report)
    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "pdf_generation_failed"
    assert "secret" not in response.text and "/private" not in response.text


def test_query_failure_is_not_empty_success(authenticated_test_client, sample_observation, monkeypatch):
    def fail(*args, **kwargs):
        raise SQLAlchemyError("private SQL credential-bearing statement")

    monkeypatch.setattr(reporting_api, "load_authorized_report", fail)
    response = authenticated_test_client.post("/reports/consolidated/preview", json=observation_selection(sample_observation))
    assert response.status_code == 500
    assert "SQL" not in response.text and "credential" not in response.text


def test_wrong_fingerprint_cannot_return_pdf(authenticated_test_client, sample_observation):
    report = preview(authenticated_test_client, observation_selection(sample_observation))
    report["source_fingerprint"] = "0" * 64
    response = download(authenticated_test_client, report)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "source_changed"
    assert not response.content.startswith(b"%PDF-")
