"""Period-report service and PDF checks using mocked read-only analytics."""
from datetime import datetime, timedelta, timezone
from io import BytesIO
import re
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
                         "Automatic PPE policy checks by outcome", "Latest saved injury severity"):
            self.assertIn(expected.casefold(), text.casefold())
        self.assertTrue(data.startswith(b"%PDF-"))


# Fill colours (RGB 0-255) used by the period PDF.
STATUS_COLOURS = {(184, 63, 56), (194, 135, 37)}  # red (#B83F38) and amber (#C28725): meaning only, never striping
NEUTRAL_ROW_FILLS = {(255, 255, 255), (244, 245, 244), (222, 232, 224)}  # white, neutral stripe, table heading
_PDF_TOKEN = re.compile(r"\((?:[^()\\]|\\.)*\)|<[0-9A-Fa-f]*>|\[|\]|/[^\s/\[\]()<>]+|[-\d.]+|[A-Za-z'\"*]+")


def _filled_shapes(page):
    """(fill RGB, 'bar' | 'row') for every filled rectangle, tracking q/Q graphics-state save and restore."""
    data = page.get_contents().get_data().decode("latin-1")
    stack, fill, numbers, rect, shapes = [], None, [], None, []
    for token in _PDF_TOKEN.findall(data):
        if re.fullmatch(r"[-\d.]+", token):
            numbers.append(float(token))
            continue
        if token == "q":
            stack.append(fill)
        elif token == "Q":
            fill = stack.pop()
        elif token == "rg":
            fill = tuple(round(value * 255) for value in numbers[-3:])
        elif token == "re":
            rect = numbers[-4:]
        elif token == "f" and rect is not None:
            # Chart bars are 4 mm (~11 pt) tall; table rows and summary cards are taller.
            shapes.append((fill, "bar" if abs(rect[3]) < 12 else "row"))
        numbers = []
    return shapes


def _summary_tile_rects(page):
    """(x, top, height) in points for every summary-tile cell filled with PALE (#EDF3ED), label and value cells alike."""
    data = page.get_contents().get_data().decode("latin-1")
    stack, fill, numbers, rects = [], None, [], []
    for token in _PDF_TOKEN.findall(data):
        if re.fullmatch(r"[-\d.]+", token):
            numbers.append(float(token))
            continue
        if token == "q":
            stack.append(fill)
        elif token == "Q":
            fill = stack.pop()
        elif token == "rg":
            fill = tuple(round(value * 255) for value in numbers[-3:])
        elif token == "re" and fill == (237, 243, 237):
            x, y, w, h = numbers[-4:]
            # fpdf2 draws cells upwards from y with a negative height: the top edge is the larger y.
            rects.append((round(x, 2), round(max(y, y + h), 2), round(abs(h), 2)))
        numbers = []
    return rects


class PeriodPdfLayoutTests(unittest.TestCase):
    """Cosmetic PDF fixes must not change any figure: same mocked analytics in, same numbers out."""

    setUp = PeriodReportTests.setUp

    def _report_and_pdf(self, scope="consolidated", start=None, end=None):
        self.compliance["catalogue_statuses"] = {"COMPLIANT": 20, "NON_COMPLIANT": 6, "UNCERTAIN": 12, "NOT_CHECKED": 4, "NOT_APPLICABLE": 9}
        self.compliance["rules"] = {"C001": {"COMPLIANT": 8, "NON_COMPLIANT": 2, "UNCERTAIN": 3}}
        with patch("backend.app.reporting_api.get_safety_analytics", return_value=self.safety), \
             patch("backend.app.reporting_api.compliance_analytics", return_value=self.compliance), \
             patch("backend.app.reporting_api.insurance_analytics", return_value=self.insurance):
            report = reporting_api._period_report(object(), self.actor, start or self.start, end or self.end, scope)
        return report, PdfReader(BytesIO(reporting_api._period_pdf(report)))

    def test_pdf_generates_for_the_current_period_in_every_scope(self):
        now = datetime.now(timezone.utc)
        start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
        end = datetime(now.year, now.month, now.day, tzinfo=timezone.utc) + timedelta(days=1)
        for scope in ("consolidated", "safety", "compliance", "insurance"):
            report, reader = self._report_and_pdf(scope, start, end)
            self.assertGreaterEqual(len(reader.pages), 2, scope)
            self.assertEqual(report["period"]["end_exclusive"], end.isoformat())

    def test_headline_numbers_are_unchanged(self):
        report, reader = self._report_and_pdf()
        # The report data is exactly what analytics returned: nothing was recalculated or relabelled in the data.
        self.assertEqual(report["compliance"], self.compliance)
        self.assertEqual(report["insurance"], self.insurance)
        self.assertEqual((report["safety"]["observations"], report["safety"]["findings"], report["safety"]["alerts"]), (4, 7, 3))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        for expected in ("Observations\n4", "Safety findings\n7", "Alerts\n3", "71.4% (20/28)",
                         "Observations 4", "Supported findings 7", "Individual alerts 3",
                         "Uncertain checks (incl. not checked) 8",
                         "Catalogue policy checks (C001-C012) UNCERTAIN 12",
                         "Catalogue policy checks (C001-C012) NOT CHECKED 4",
                         "Automatic PPE checks UNCERTAIN (incl. not checked) 8",
                         "UNCERTAIN (incl. not checked) 5",
                         "Automatic PPE checks, policy C001 Uncertain (incl. not checked) 3",
                         "INR / hypothetical", "USD / recorded", "1340.00"):
            self.assertIn(expected, text)

    def test_compliance_tables_say_what_is_counted(self):
        _, reader = self._report_and_pdf("compliance")
        text = " ".join((page.extract_text() or "").replace("\n", " ") for page in reader.pages)
        for expected in ("Automatic PPE policy checks by outcome (C001, C003, C004)", "Population Status / measure Policy checks",
                         "policy checks in each observation's latest saved evaluation, not observations",
                         "the two Uncertain figures measure different things"):
            self.assertIn(expected, text)
        for removed in ("Saved policy status", "Supported outcome distribution", "Applicability outcomes", "Status / measure Rows"):
            self.assertNotIn(removed, text)

    def test_title_does_not_overlap_scope_line(self):
        _, reader = self._report_and_pdf()
        baselines = {}

        def visit(text, _cm, tm, _font, size):
            for key in ("Period analytics report", "Scope:"):
                if text.strip().startswith(key):
                    baselines[key] = (tm[5], size * tm[0])
        reader.pages[0].extract_text(visitor_text=visit)
        (title_y, title_size), (scope_y, scope_size) = baselines["Period analytics report"], baselines["Scope:"]
        self.assertEqual(title_size, 23)
        # Title descenders (~0.25 em) must clear the Scope line's ascenders (~0.8 em). Before the fix the gap was ~10 pt.
        self.assertGreaterEqual(title_y - scope_y, title_size * 0.25 + scope_size * 0.8 + 1)

    def test_summary_tiles_form_an_aligned_two_column_grid(self):
        _, reader = self._report_and_pdf()
        page = reader.pages[0]
        labels = ["Observations", "Safety findings", "Alerts", "Compliance observations", "Saved evaluations",
                  "Verified-applicable rate", "Insurance incidents", "Assessed incidents"]
        baselines = {}

        def visit(text, _cm, tm, _font, _size):
            if text.strip() in labels:
                baselines[text.strip()] = (round(tm[4], 2), round(tm[5], 2))
        page.extract_text(visitor_text=visit)
        self.assertEqual(sorted(baselines), sorted(labels))
        rows = [labels[i:i + 2] for i in range(0, len(labels), 2)]
        for left, right in rows:
            self.assertEqual(baselines[left][1], baselines[right][1], f"{left} / {right}: labels start at different heights")
            self.assertLess(baselines[left][0], baselines[right][0])
        # Each row sits fully below the previous one.
        row_baselines = [baselines[left][1] for left, _ in rows]
        self.assertEqual(row_baselines, sorted(row_baselines, reverse=True))
        # Tile cells: in each row, the left and right label cells share one top y and one height, and so do the value cells.
        tops = {}
        for x, top, height in _summary_tile_rects(page):
            tops.setdefault(top, []).append((x, height))
        cell_rows = [cells for _, cells in sorted(tops.items(), reverse=True)]
        self.assertEqual(len(cell_rows), 8)  # 4 tile rows x (label cells, value cells)
        for cells in cell_rows:
            self.assertEqual(len(cells), 2, f"cells not paired at one top y: {cells}")
            self.assertEqual(cells[0][1], cells[1][1])
            self.assertNotEqual(cells[0][0], cells[1][0])

    def test_table_rows_are_neutral_and_status_colours_only_mark_bars(self):
        _, reader = self._report_and_pdf()
        bar_colours = set()
        for number, page in enumerate(reader.pages, 1):
            for fill, kind in _filled_shapes(page):
                if kind == "bar":
                    bar_colours.add(fill)
                    continue
                self.assertNotIn(fill, STATUS_COLOURS, f"page {number}: a table row is filled with a status colour")
                if number > 1:
                    self.assertIn(fill, NEUTRAL_ROW_FILLS, f"page {number}: unexpected row fill {fill}")
        # Status colours are still used where they carry meaning (Non-compliant / High bars, Uncertain / Moderate bars).
        self.assertTrue(STATUS_COLOURS <= bar_colours)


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
