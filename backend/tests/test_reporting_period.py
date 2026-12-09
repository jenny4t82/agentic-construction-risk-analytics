"""Period-report service and PDF checks using mocked read-only analytics."""
from datetime import datetime, timezone
from io import BytesIO
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from pypdf import PdfReader

from backend.app import reporting_api
from backend.tests import test_insurance_persistence as auth_fixtures
from app.db_models import UserAccount


class PeriodReportTests(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2026, 12, 1, tzinfo=timezone.utc)
        self.end = datetime(2026, 12, 10, tzinfo=timezone.utc)
        self.actor = SimpleNamespace(user_id="synthetic-officer", role="safety_officer")
        self.safety = SimpleNamespace(
            total_violations=7,
            unique_observation_count=4,
            individual_alert_count=3,
            risk_level_distribution={"High": 2, "Moderate": 5},
        )
        self.compliance = {
            "observations": {"total": 4, "evaluated": 3},
            "evaluations": {"latest": 3},
            "supported_results": {"total": 36, "unresolved": 8},
            "supported_outcomes": {"COMPLIANT": 20, "NON_COMPLIANT": 8, "UNCERTAIN": 8},
            "applicable_outcomes": {"COMPLIANT": 20, "NON_COMPLIANT": 8, "UNCERTAIN": 5},
            "compliance_rate": 71.4,
            "compliance_rate_numerator": 20,
            "compliance_rate_denominator": 28,
            "catalogue_statuses": {"COMPLIANT": 20, "NOT_CHECKED": 4},
            "rules": {"C001": {"COMPLIANT": 8, "NON_COMPLIANT": 2}},
        }
        self.insurance = {
            "incidents": {"total": 2, "with_assessment": 2, "without_assessment": 0},
            "assessments": {"latest": 2},
            "severity": {"minor": 1, "moderate": 1},
            "severity_evidence_status": {"verified": 1, "reported_unverified": 1},
            "reviews": {"reviewed": 1, "unreviewed": 1},
            "financial": {"complete": 1, "partial": 1},
            "currencies": [
                {"currency": "INR", "basis": "hypothetical", "assessed_incidents": 1,
                 "known_component_subtotal": "1340.00", "complete_exposure_total": "1340.00"},
                {"currency": "USD", "basis": "recorded", "assessed_incidents": 1,
                 "known_component_subtotal": "100.00", "complete_exposure_total": None},
            ],
        }

    @patch("backend.app.reporting_api.insurance_analytics")
    @patch("backend.app.reporting_api.compliance_analytics")
    @patch("backend.app.reporting_api.get_safety_analytics")
    def test_consolidated_report_calls_all_three_persisted_analytics(self, safety, compliance, insurance):
        safety.return_value = self.safety
        compliance.return_value = self.compliance
        insurance.return_value = self.insurance
        report = reporting_api._period_report(object(), self.actor, self.start, self.end, "consolidated")
        self.assertEqual(report["included_sections"], ["safety", "compliance", "insurance"])
        self.assertEqual(report["safety"]["findings"], 7)
        self.assertEqual(report["compliance"]["compliance_rate"], 71.4)
        self.assertEqual(report["insurance"]["incidents"]["total"], 2)
        self.assertEqual(len(report["insurance"]["currencies"]), 2)
        safety.assert_called_once()
        compliance.assert_called_once()
        insurance.assert_called_once_with(unittest.mock.ANY, self.actor, start=self.start, end=self.end)

    @patch("backend.app.reporting_api.insurance_analytics")
    @patch("backend.app.reporting_api.compliance_analytics")
    @patch("backend.app.reporting_api.get_safety_analytics")
    def test_agent_scope_includes_only_selected_agent_section(self, safety, compliance, insurance):
        safety.return_value = self.safety
        compliance.return_value = self.compliance
        insurance.return_value = self.insurance
        for scope in ("safety", "compliance", "insurance"):
            report = reporting_api._period_report(object(), self.actor, self.start, self.end, scope)
            self.assertEqual(report["included_sections"], [scope])

    def test_invalid_interval_and_scope_are_rejected(self):
        with self.assertRaises(HTTPException) as invalid_interval:
            reporting_api._period_report(object(), self.actor, self.end, self.start, "consolidated")
        self.assertEqual(invalid_interval.exception.status_code, 422)
        with self.assertRaises(HTTPException) as invalid_scope:
            reporting_api._period_report(object(), self.actor, self.start, self.end, "admin")
        self.assertEqual(invalid_scope.exception.status_code, 422)

    @patch("backend.app.reporting_api.insurance_analytics")
    @patch("backend.app.reporting_api.compliance_analytics")
    @patch("backend.app.reporting_api.get_safety_analytics")
    def test_pdf_has_structured_summaries_demo_notice_and_currency_separation(self, safety, compliance, insurance):
        safety.return_value = self.safety
        compliance.return_value = self.compliance
        insurance.return_value = self.insurance
        report = reporting_api._period_report(object(), self.actor, self.start, self.end, "consolidated")
        data = reporting_api._period_pdf(report)
        reader = PdfReader(BytesIO(data))
        self.assertGreaterEqual(len(reader.pages), 4)
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        for expected in ("SYNTHETIC DEMO DATA", "Executive summary", "Safety & Site Risk",
                         "Compliance", "Insurance", "INR / hypothetical", "USD / recorded",
                         "not claim adjudication", "Finding risk distribution",
                         "Supported outcome distribution", "Latest saved injury severity"):
            self.assertIn(expected.casefold(), text.casefold())
        self.assertTrue(data.startswith(b"%PDF-"))


class PeriodReportRoutePermissionTests(unittest.TestCase):
    observation_id = auth_fixtures.InsurancePersistenceApiTests.observation_id
    setUp = auth_fixtures.InsurancePersistenceApiTests.setUp
    tearDown = auth_fixtures.InsurancePersistenceApiTests.tearDown

    @patch("backend.app.reporting_api.insurance_analytics")
    @patch("backend.app.reporting_api.compliance_analytics")
    @patch("backend.app.reporting_api.get_safety_analytics")
    def test_officer_can_preview_and_download_read_only_period_report(self, safety, compliance, insurance):
        safety.return_value = SimpleNamespace(total_violations=0, unique_observation_count=0,
            individual_alert_count=0, risk_level_distribution={})
        compliance.return_value = {}
        insurance.return_value = {"incidents": {}, "currencies": []}
        params = {"start": "2026-12-01T00:00:00Z", "end": "2026-12-10T00:00:00Z"}
        preview = self.client.get("/reports/consolidated/period/preview", params=params)
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertEqual(preview.json()["included_sections"], ["safety", "compliance", "insurance"])
        download = self.client.get("/reports/consolidated/period/download", params=params)
        self.assertEqual(download.status_code, 200, download.text)
        self.assertEqual(download.headers["content-type"], "application/pdf")
        self.assertTrue(download.content.startswith(b"%PDF-"))

    def test_regular_user_cannot_preview_or_download_period_report(self):
        self.actor = self.regular
        params = {"start": "2026-12-01T00:00:00Z", "end": "2026-12-10T00:00:00Z"}
        self.assertEqual(self.client.get("/reports/consolidated/period/preview", params=params).status_code, 403)
        self.assertEqual(self.client.get("/reports/consolidated/period/download", params=params).status_code, 403)

    @patch("backend.app.reporting_api.insurance_analytics", return_value={"incidents": {}, "currencies": []})
    @patch("backend.app.reporting_api.compliance_analytics", return_value={})
    @patch("backend.app.reporting_api.get_safety_analytics", return_value=SimpleNamespace(
        total_violations=0, unique_observation_count=0, individual_alert_count=0, risk_level_distribution={}))
    def test_admin_is_authorized_for_consolidated_period_preview(self, _safety, _compliance, _insurance):
        admin = UserAccount(user_id="period-report-admin", email="admin@example.invalid",
            password_hash="test-only", role="admin", is_active=True)
        self.session.add(admin)
        self.session.commit()
        self.actor = admin
        response = self.client.get("/reports/consolidated/period/preview", params={
            "start": "2026-12-01T00:00:00Z", "end": "2026-12-10T00:00:00Z"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["generated_by"]["role"], "admin")


if __name__ == "__main__":
    unittest.main()
