"""Typed contract / pure projection tests using actual assembled fixture data."""
from datetime import timedelta
from decimal import Decimal

import pytest

from app.reporting_agent import report_narrative
from app.reporting_service import _hash, _financials
from app.consolidated_report_pdf import safe_report_filename

pytestmark = pytest.mark.unit


def test_report_identity_preserves_selected_observation(sample_consolidated_report, sample_observation):
    assert sample_consolidated_report.identity.observation_id == sample_observation.observation_id


def test_work_area_and_observation_timestamp_are_not_incident_time(sample_consolidated_report, fixed_generation_time):
    identity = sample_consolidated_report.identity
    assert identity.work_area == "R003 Synthetic Zone A"
    assert identity.observed_at == fixed_generation_time
    assert identity.occurred_at is None


def test_saved_finding_class_confidence_and_boxes_preserved(sample_consolidated_report):
    finding = sample_consolidated_report.safety.findings[0]
    assert finding.hazard_type == "missing_safety_helmet"
    assert finding.source_label == "no_helmet"
    assert finding.confidence == pytest.approx(0.81)
    assert finding.detection_evidence[0].x_max == 31.0


def test_saved_risk_factors_product_band_and_version_preserved(sample_consolidated_report):
    risk = sample_consolidated_report.site_risk.assessments[0]
    assert (risk.severity, risk.likelihood, risk.exposure) == (5, 4, 3)
    assert (risk.saved_score, risk.stored_band, risk.assessment_version) == (60, "High", 1)
    assert risk.scoring_rule_version == "milestone1-v1"


def test_original_and_effective_compliance_fields_have_separate_meanings(sample_consolidated_report):
    check = sample_consolidated_report.compliance.checks[0]
    assert check.original_automated_outcome == "UNCERTAIN"
    assert check.effective_outcome == "COMPLIANT"
    assert check.original_automated_explanation == "Original saved AI uncertainty"
    assert check.reviews[0].inspection_result == "confirmed_present"
    assert check.reviews[0].evidence_reference == "r003-inspection-document"


def test_current_sections_have_sources_and_temporal_context(sample_consolidated_report):
    for section in (sample_consolidated_report.safety, sample_consolidated_report.site_risk,
                    sample_consolidated_report.compliance):
        assert section.temporal_context == "current_read"
        assert section.sources
    assert sample_consolidated_report.insurance.availability == "not_included"
    assert sample_consolidated_report.provenance.source_read_consistency == "fixture_transaction"


def test_narrative_is_deterministic_and_qualified(sample_consolidated_report):
    r = sample_consolidated_report
    first = report_narrative(r.identity, r.safety, r.site_risk, r.compliance, r.insurance)
    assert first == report_narrative(r.identity, r.safety, r.site_risk, r.compliance, r.insurance)
    assert "no_helmet" in " ".join(first)
    assert "no saved assessment" in " ".join(first)
    assert "score 60" in " ".join(first)


@pytest.mark.parametrize("amount", ["0.00", "123456789.1200", None])
def test_financial_projection_preserves_exact_strings_and_null(amount):
    result = _financials({"currency":"INR", "basis":"recorded", "source_reference":"synthetic",
        "components":[{"name":"medical", "amount":amount}], "total_exposure":None})
    assert result.components[0].amount == amount
    assert result.total_exposure is None
    assert result.currency == "INR"


def test_hash_preserves_decimal_precision_and_stable_key_order():
    assert _hash({"a":Decimal("0.00"), "b":None}) == _hash({"b":None, "a":"0.00"})
    assert _hash({"a":"0.00"}) != _hash({"a":None})


def test_safe_filename_is_bounded_ascii_not_a_path(sample_consolidated_report):
    sample_consolidated_report.identity.observation_id = "../../unsafe\r\nContent-Type: text/html/" + "x"*300
    name = safe_report_filename(sample_consolidated_report)
    assert name.isascii() and len(name) < 150
    assert not any(char in name for char in ("/", "\\", "\r", "\n"))
    assert name.startswith("SafeSite_Consolidated_observation_") and name.endswith(".pdf")


def test_generation_time_is_not_an_incident_timestamp(sample_consolidated_report, fixed_generation_time):
    sample_consolidated_report.generated_at = fixed_generation_time + timedelta(days=1)
    assert sample_consolidated_report.identity.observed_at == fixed_generation_time
    assert sample_consolidated_report.identity.occurred_at is None
