"""Synthetic-only tests for the standalone insurance domain prototype."""

import sys
import unittest
from datetime import datetime, timezone
from decimal import Decimal, localcontext
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from app.insurance_agent import (
    FinancialInputs,
    InsuranceIncident,
    SeverityEvidence,
    calculate_exposure,
    classify_severity,
    generate_report,
)


class InsuranceSeverityTests(unittest.TestCase):
    def test_verified_severity_comes_from_attributed_evidence(self):
        incident = InsuranceIncident(
            incident_id="synthetic-incident-1",
            severity_evidence=(SeverityEvidence("fixture:inspection-1", "moderate", True),),
        )
        result = classify_severity(incident)
        self.assertEqual((result.severity, result.status, result.review_required), ("moderate", "verified", False))
        self.assertEqual(result.evidence_references, ("fixture:inspection-1",))

    def test_missing_injury_details_remain_unknown(self):
        result = classify_severity(InsuranceIncident("synthetic-incident-2"))
        self.assertEqual((result.severity, result.status, result.review_required), ("unknown", "unknown", True))

    def test_conflicting_evidence_keeps_severity_unknown(self):
        incident = InsuranceIncident(
            incident_id="synthetic-incident-3",
            severity_evidence=(
                SeverityEvidence("fixture:report-a", "minor", True),
                SeverityEvidence("fixture:report-b", "serious", False),
            ),
        )
        result = classify_severity(incident)
        self.assertEqual((result.severity, result.status), ("unknown", "conflicting"))
        self.assertTrue(result.review_required)

    def test_unverified_severity_is_reported_but_requires_review(self):
        result = classify_severity(InsuranceIncident(
            "synthetic-incident-4",
            severity_evidence=(SeverityEvidence("fixture:note", "serious"),),
        ))
        self.assertEqual(result.severity, "serious")
        self.assertEqual(result.status, "reported_unverified")
        self.assertTrue(result.review_required)

    def test_explicit_no_injury_reported_is_not_unknown_or_inferred(self):
        result = classify_severity(InsuranceIncident(
            "synthetic-incident-5",
            severity_evidence=(SeverityEvidence("fixture:inspection", "none_reported", True),),
        ))
        self.assertEqual(result.severity, "none_reported")
        self.assertEqual(result.status, "verified")


class InsuranceExposureTests(unittest.TestCase):
    def test_exposure_preserves_large_coefficients_and_mixed_scales(self):
        for amounts, expected in [
            (("123456789012345678901234567890.123456789", "0.000000001", "2.10", "0"),
             "123456789012345678901234567892.223456790"),
            (("1E+80", "1E-40", "0", "0"), "1" + "0" * 80 + "." + "0" * 39 + "1"),
            (("9999999999999999999999999999", "1", "0", "0"), "10000000000000000000000000000"),
        ]:
            with self.subTest(amounts=amounts), localcontext() as context:
                context.prec = 28
                result = calculate_exposure(InsuranceIncident("precision-regression", financials=FinancialInputs(
                    basis="recorded", source_reference="fixture:precision",
                    **dict(zip(("medical_cost", "property_damage_cost", "business_interruption_cost", "other_cost"), map(Decimal, amounts))),
                )))
                self.assertEqual(result.known_subtotal, Decimal(expected))
                self.assertEqual(result.total_exposure, Decimal(expected))
                self.assertEqual(format(result.total_exposure, "f"), expected)
                self.assertEqual(context.prec, 28)

    def test_partial_precision_is_independent_of_ambient_context(self):
        with localcontext() as context:
            context.prec = 6
            result = calculate_exposure(InsuranceIncident("partial-precision", financials=FinancialInputs(
                basis="hypothetical", source_reference="fixture:precision",
                medical_cost=Decimal("123456789012345678901234567890.123456789"),
                property_damage_cost=Decimal("0.000000001"), other_cost=Decimal("0"),
            )))
            self.assertEqual(result.known_subtotal, Decimal("123456789012345678901234567890.123456790"))
            self.assertIsNone(result.total_exposure)
            self.assertEqual(result.missing_components, ("business_interruption",))
            self.assertTrue(result.review_required)
            self.assertEqual(context.prec, 6)

    def test_complete_recorded_costs_use_decimal_and_currency(self):
        incident = InsuranceIncident(
            "synthetic-costs",
            financials=FinancialInputs(
                currency="INR", basis="recorded", source_reference="fixture:cost-sheet-1",
                medical_cost=Decimal("1250.25"), property_damage_cost=Decimal("80.10"),
                business_interruption_cost=Decimal("0"), other_cost=Decimal("9.65"),
            ),
        )
        result = calculate_exposure(incident)
        self.assertEqual(result.status, "complete")
        self.assertEqual(result.known_subtotal, Decimal("1340.00"))
        self.assertEqual(result.total_exposure, Decimal("1340.00"))
        self.assertEqual(
            tuple((item.name, item.amount) for item in result.components),
            (
                ("medical", Decimal("1250.25")),
                ("property_damage", Decimal("80.10")),
                ("business_interruption", Decimal("0")),
                ("other", Decimal("9.65")),
            ),
        )
        self.assertFalse(result.review_required)
        self.assertEqual(result.currency, "INR")

    def test_missing_cost_component_is_not_silently_zero(self):
        incident = InsuranceIncident(
            "synthetic-partial-costs",
            financials=FinancialInputs(
                basis="hypothetical", source_reference="fixture:scenario",
                medical_cost=Decimal("100.00"), property_damage_cost=Decimal("0"),
            ),
        )
        result = calculate_exposure(incident)
        self.assertEqual(result.status, "partial")
        self.assertEqual(result.known_subtotal, Decimal("100.00"))
        self.assertIsNone(result.total_exposure)
        self.assertEqual(result.missing_components, ("business_interruption", "other"))
        self.assertTrue(result.review_required)

    def test_no_cost_values_produce_unknown_exposure_not_zero(self):
        result = calculate_exposure(InsuranceIncident("synthetic-no-costs"))
        self.assertEqual(result.status, "missing")
        self.assertIsNone(result.known_subtotal)
        self.assertIsNone(result.total_exposure)
        self.assertEqual(len(result.missing_components), 4)

    def test_hypothetical_complete_costs_still_need_review(self):
        incident = InsuranceIncident(
            "synthetic-hypothetical",
            financials=FinancialInputs(
                basis="hypothetical", source_reference="fixture:scenario",
                medical_cost=Decimal("1"), property_damage_cost=Decimal("0"),
                business_interruption_cost=Decimal("0"), other_cost=Decimal("0"),
            ),
        )
        self.assertTrue(calculate_exposure(incident).review_required)

    def test_invalid_money_is_rejected(self):
        for amount in (Decimal("-0.01"), Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity"), 1.25):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                FinancialInputs(
                    basis="recorded", source_reference="fixture:source", medical_cost=amount,
                )

    def test_cost_values_require_explicit_basis_and_source(self):
        with self.assertRaises(ValueError):
            FinancialInputs(medical_cost=Decimal("10"))
        with self.assertRaises(ValueError):
            FinancialInputs(basis="recorded", medical_cost=Decimal("10"))


class InsuranceReportTests(unittest.TestCase):
    def test_complete_report_is_repeatable_and_keeps_references(self):
        incident = InsuranceIncident(
            incident_id="synthetic-complete",
            observation_id="synthetic-observation-1",
            alert_ids=(11, 12),
            compliance_evaluation_id="fixture-evaluation-1",
            evidence_references=("fixture:image-original", "fixture:injury-note"),
            occurred_at=datetime(2026, 11, 25, 8, 30, tzinfo=timezone.utc),
            severity_evidence=(SeverityEvidence("fixture:injury-note", "minor", True),),
            financials=FinancialInputs(
                basis="recorded", source_reference="fixture:ledger",
                medical_cost=Decimal("12"), property_damage_cost=Decimal("0"),
                business_interruption_cost=Decimal("0"), other_cost=Decimal("0"),
            ),
        )
        first, second = generate_report(incident), generate_report(incident)
        self.assertEqual(first, second)
        self.assertEqual(first.observation_id, "synthetic-observation-1")
        self.assertEqual(first.alert_ids, (11, 12))
        self.assertEqual(first.exposure.total_exposure, Decimal("12"))
        self.assertFalse(first.review_required)
        self.assertTrue(first.human_review_before_external_use)
        self.assertIsNone(first.claim_decision)

    def test_incomplete_report_is_marked_for_review_without_claim_decision(self):
        report = generate_report(InsuranceIncident("synthetic-incomplete"))
        self.assertTrue(report.review_required)
        self.assertEqual(report.severity.severity, "unknown")
        self.assertEqual(report.exposure.status, "missing")
        self.assertIsNone(report.claim_decision)
        self.assertIn("not zero", report.explanation)

    def test_incident_timestamp_must_be_timezone_aware(self):
        with self.assertRaises(ValueError):
            InsuranceIncident("synthetic-invalid-time", occurred_at=datetime(2026, 1, 1))


if __name__ == "__main__":
    unittest.main()
