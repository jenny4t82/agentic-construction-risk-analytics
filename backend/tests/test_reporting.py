"""Focused work-area correction and filtered report regression tests."""

import os
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1]))
os.environ["DATABASE_URL"] = ""

from app.auth import get_current_user, require_safety_manager
from app.database import get_db
from app.db_models import Alert, DetectedHazardRecord, Observation, RiskAssessment
from app.main import app
from app.report_pdf import _ReportPDF, _ensure_evidence_block_fits, _ensure_minimum_vertical_space, _image_jpeg, _set_table_body_colors, render_safety_report_pdf
from app.reporting import REPORT_DISCLAIMER, available_work_areas, get_report_pdf_evidence, summarize_report


NOW = datetime(2026, 11, 6, 10, tzinfo=timezone.utc)
USER = SimpleNamespace(user_id="officer-id", email="officer@safesite.local", role="safety_officer")


def pdf_page_count(content: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", content))


def observation(name, area, when, label="no_helmet", outcome="warning", hazard_id=1):
    record = Observation(
        observation_id=name, observed_at=when, source="api_test", work_area=area,
        raw_metadata={"safety_decision": {"outcome": outcome}},
    )
    if label:
        hazard = DetectedHazardRecord(
            detected_hazard_id=hazard_id, observation_id=name,
            hazard_type={"no_helmet": "missing_safety_helmet", "no_vest": "missing_safety_vest"}.get(label, "bad_type"),
            source_label=label, detection_confidence=0.72,
            detected_at=when,
        )
        hazard.assessments = [RiskAssessment(
            assessment_id=hazard_id + 100, assessment_version=1,
            status="pending" if outcome == "pending" else "completed",
            severity=None if outcome == "pending" else 3,
            likelihood=None if outcome == "pending" else 3,
            exposure=None if outcome == "pending" else 2,
            risk_band=None if outcome == "pending" else "Low",
            risk_score=None if outcome == "pending" else 18,
            scoring_rule_version="milestone1-v1",
        )]
        record.detected_hazards.append(hazard)
    return record


class ReportingTests(unittest.TestCase):
    def setUp(self):
        self.observations = [
            observation("a", "Zone A", NOW, hazard_id=1),
            observation("b", "Zone A", NOW + timedelta(hours=1), hazard_id=2),
            observation("c", "Zone B", NOW + timedelta(hours=2), "no_vest", "alert", 3),
            observation("d", "Zone C", NOW + timedelta(hours=3), "no_helmet", "pending", 4),
            observation("e", None, NOW + timedelta(hours=4), "no_helmet", "warning", 5),
            observation("f", "Zone A", NOW + timedelta(hours=5), "unsupported", "warning", 6),
        ]
        alert = Alert(
            alert_id=55, observation_id="c", detected_hazard_id=3,
            alert_type="PPE", message="Review", status="resolved", risk_band="High",
            created_at=NOW, acknowledged_at=NOW + timedelta(minutes=5),
            resolved_at=NOW + timedelta(minutes=10),
        )
        self.observations[2].alerts.append(alert)
        self.observations[2].detected_hazards[0].alerts.append(alert)

    def report(self, **kwargs):
        return summarize_report(
            self.observations, generated_by={"email": USER.email, "role": USER.role},
            generated_at=NOW, **kwargs,
        )

    def test_all_history_counts_scoped_persisted_evidence(self):
        result = self.report()
        self.assertEqual(result["summary"]["total_observations"], 6)
        self.assertEqual(result["summary"]["supported_ppe_findings"], 5)
        self.assertEqual(result["summary"]["actionable_alerts"], 1)  # legacy field
        self.assertEqual(result["summary"]["individual_alert_count"], 1)
        self.assertEqual(result["summary"]["warnings"], 4)
        self.assertEqual(result["summary"]["pending_assessments"], 1)
        self.assertEqual(result["summary"]["resolved_alerts"], 1)
        self.assertEqual(result["risk_distribution"]["pending"], 1)
        self.assertEqual(result["risk_distribution"]["Low"], 4)
        self.assertEqual(result["validated_finding_risk_distribution"]["Low"], 4)
        self.assertEqual(result["validated_finding_risk_distribution"]["Moderate"], 0)
        self.assertEqual(result["assessment_status_counts"], {
            "completed": 4, "pending": 1, "incomplete": 0, "missing": 0,
        })
        self.assertEqual(result["decision_counts"]["alert"], 1)
        self.assertEqual(result["alert_status_counts"]["resolved"], 1)
        self.assertEqual(result["recurrence"][0]["observation_ids"], ["a", "b"])
        self.assertEqual(result["recurrence_analytics"]["groups"][0]["observation_count"], 2)
        self.assertTrue(result["recurrence_analytics"]["groups"][0]["is_repeated"])
        self.assertEqual(result["recurrence_analytics"]["repeat_threshold_distinct_observations"], 2)
        self.assertEqual(result["zone_analytics"]["supported_hazard_finding_rows"], 5)
        self.assertEqual(result["zone_analytics"]["distinct_observations"], 5)
        self.assertEqual(result["safety_cases"]["unique_case_count"], 1)
        self.assertEqual(result["safety_cases"]["case_status_counts"]["resolved"], 1)
        self.assertTrue(all(not row["evidence"]["original_available"] for row in result["observation_references"]))
        self.assertEqual(result["disclaimer"], REPORT_DISCLAIMER)

    def test_stored_score_18_moderate_band_is_incomplete_not_repaired(self):
        original = self.observations[0].detected_hazards[0].assessments[0]
        original.risk_band = "Moderate"
        result = self.report()
        finding = next(row for row in result["findings"] if row["detected_hazard_id"] == 1)
        self.assertIsNone(finding["risk_score"])
        self.assertIsNone(finding["risk_band"])
        self.assertEqual(finding["assessment_status"], "incomplete")
        self.assertEqual((original.risk_score, original.risk_band), (18,"Moderate"))
        # Legacy distribution is retained for compatibility and remains clearly
        # separate from the validated distribution added for new consumers.
        self.assertEqual(result["risk_distribution"]["Moderate"], 1)
        self.assertEqual(result["validated_finding_risk_distribution"]["Low"], 3)

    def test_latest_assessment_version_and_invalid_scores_are_handled(self):
        hazard = self.observations[0].detected_hazards[0]
        hazard.assessments.append(RiskAssessment(
            assessment_id=901, detected_hazard_id=hazard.detected_hazard_id,
            assessment_version=2, status="completed", risk_score=20,
            severity=5, likelihood=2, exposure=2,
            risk_band="Moderate", scoring_rule_version="milestone1-v1",
        ))
        invalid = observation("invalid-score", "Zone X", NOW, hazard_id=90)
        invalid_hazard = invalid.detected_hazards[0]
        invalid_hazard.assessments[0].risk_score = 0
        invalid_hazard.assessments[0].risk_band = "Critical"
        self.observations.append(invalid)

        result = self.report()
        latest = next(row for row in result["findings"] if row["detected_hazard_id"] == 1)
        invalid_row = next(row for row in result["findings"] if row["detected_hazard_id"] == 90)
        self.assertEqual(latest["latest_assessment_version"], 2)
        self.assertEqual(latest["risk_score"], 20)
        self.assertEqual(latest["risk_band"], "Moderate")
        self.assertEqual(invalid_row["assessment_status"], "incomplete")
        self.assertIsNone(invalid_row["risk_score"])
        self.assertIsNone(invalid_row["risk_band"])
        self.assertEqual(result["assessment_status_counts"]["incomplete"], 1)

    def test_overall_risk_provisional_pending_incomplete_missing_and_no_findings(self):
        # One valid finding plus a Pending sibling produces a provisional max.
        second = observation("a", "Zone A", NOW, "no_vest", "pending", 11).detected_hazards[0]
        self.observations[0].detected_hazards.append(second)
        missing = observation("missing-assessment", "Zone M", NOW, hazard_id=91)
        missing.detected_hazards[0].assessments.clear()
        invalid = observation("incomplete-assessment", "Zone I", NOW, hazard_id=92)
        invalid.detected_hazards[0].assessments[0].risk_score = 0
        no_findings = observation("no-findings", "Zone N", NOW, label=None)
        self.observations.extend((missing, invalid, no_findings))

        result = self.report()
        by_id = {row["observation_id"]: row for row in result["observation_references"]}
        self.assertEqual(by_id["a"]["overall_risk"]["overall_risk_score"], 18)
        self.assertEqual(by_id["a"]["overall_risk"]["overall_risk_band"], "Low")
        self.assertTrue(by_id["a"]["overall_risk"]["overall_risk_provisional"])
        self.assertEqual(by_id["d"]["overall_risk"]["overall_risk_status"], "pending")
        self.assertIsNone(by_id["d"]["overall_risk"]["overall_risk_score"])
        self.assertFalse(by_id["d"]["overall_risk"]["overall_risk_provisional"])
        self.assertEqual(by_id["missing-assessment"]["overall_risk"]["overall_risk_status"], "incomplete")
        self.assertEqual(by_id["incomplete-assessment"]["overall_risk"]["overall_risk_status"], "incomplete")
        self.assertEqual(by_id["no-findings"]["overall_risk"]["overall_risk_status"], "no_supported_findings")
        self.assertEqual(result["assessment_status_counts"]["missing"], 1)
        self.assertEqual(result["assessment_status_counts"]["incomplete"], 1)

    def test_safety_cases_count_unique_observations_and_preserve_all_alerts(self):
        resolved = self.observations[2].alerts[0]
        self.observations[2].raw_metadata["alert_correction_snapshots"] = {
            "55": {"assessment": {"risk_score": 60}},
        }
        dismissed = Alert(
            alert_id=56, observation_id="c", detected_hazard_id=3,
            alert_type="PPE", message="Second child", status="dismissed",
            risk_band="High", created_at=NOW + timedelta(minutes=1),
            dismissed_at=NOW + timedelta(minutes=2),
        )
        opened = Alert(
            alert_id=57, observation_id="a", detected_hazard_id=1,
            alert_type="PPE", message="Open child", status="open",
            risk_band="High", created_at=NOW + timedelta(minutes=3),
        )
        # The same rows are linked through observation and finding relations;
        # report counts must deduplicate by persisted alert ID.
        self.observations[2].alerts.append(dismissed)
        self.observations[2].detected_hazards[0].alerts.append(dismissed)
        self.observations[0].alerts.append(opened)
        self.observations[0].detected_hazards[0].alerts.append(opened)

        result = self.report()
        self.assertEqual(result["summary"]["individual_alert_count"], 3)
        self.assertEqual(result["summary"]["unresolved_individual_alert_count"], 1)
        self.assertEqual(result["summary"]["safety_case_count"], 2)
        self.assertEqual(result["summary"]["unresolved_safety_case_count"], 1)
        self.assertEqual(result["alert_status_counts"], {
            "open": 1, "acknowledged": 0, "resolved": 1, "dismissed": 1,
        })
        cases = {case["observation_id"]: case for case in result["safety_cases"]["cases"]}
        self.assertEqual(cases["c"]["case_status"], "mixed_closed")
        self.assertEqual(cases["c"]["alert_ids"], [55, 56])
        self.assertEqual(cases["c"]["unresolved_alert_count"], 0)
        self.assertTrue(cases["c"]["review_required"])
        finding = next(row for row in result["findings"] if row["detected_hazard_id"] == 3)
        self.assertEqual([item["alert_id"] for item in finding["related_alerts"]], [55, 56])
        self.assertEqual(len(result["alerts"]), 3)

    def test_one_and_multiple_areas_are_exactly_filtered(self):
        one = self.report(scope="selected", work_areas=("Zone A",))
        two = self.report(scope="selected", work_areas=("Zone A", "Zone B"))
        self.assertEqual(one["summary"]["total_observations"], 3)
        self.assertEqual({row["observation_id"] for row in one["findings"]}, {"a", "b"})
        self.assertEqual(two["summary"]["total_observations"], 4)
        self.assertEqual({row["observation_id"] for row in two["findings"]}, {"a", "b", "c"})
        self.assertEqual(two["summary"]["actionable_alerts"], 1)
        self.assertEqual(two["highest_violation_work_areas"], ["Zone A"])
        self.assertIn({"work_area": "Zone B", "violation_count": 1, "most_common_violation": "missing_safety_vest"}, two["work_areas"])

    def test_named_area_without_findings_has_zero_area_metric(self):
        result = self.report(scope="selected", work_areas=("Zone C",))
        self.assertEqual(result["work_areas"][0]["work_area"], "Zone C")
        self.assertEqual(result["work_areas"][0]["violation_count"], 1)
        empty_finding = observation("plain", "Zone D", NOW, label=None, outcome="no_alert")
        self.observations.append(empty_finding)
        result = self.report(scope="selected", work_areas=("Zone D",))
        self.assertEqual(result["work_areas"], [{"work_area": "Zone D", "violation_count": 0, "most_common_violation": None}])

    def test_half_open_time_filter_and_empty_results(self):
        result = self.report(start=NOW + timedelta(hours=1), end=NOW + timedelta(hours=2))
        self.assertEqual(result["summary"]["total_observations"], 1)
        self.assertEqual(result["findings"][0]["observation_id"], "b")
        empty = self.report(start=NOW + timedelta(days=1))
        self.assertEqual(empty["summary"]["total_observations"], 0)
        self.assertEqual(empty["risk_distribution"]["pending"], 0)
        self.assertEqual(empty["safety_cases"]["unique_case_count"], 0)
        self.assertEqual(empty["zone_analytics"]["supported_hazard_finding_rows"], 0)

    def test_unassigned_and_area_correction_affect_scope_and_recurrence(self):
        before = self.report(scope="selected", work_areas=("Zone A",))
        self.assertEqual(before["recurrence"][0]["observation_count"], 2)
        unassigned = self.report(scope="selected", include_unassigned=True)
        self.assertEqual({row["observation_id"] for row in unassigned["findings"]}, {"e"})
        self.observations[4].work_area = "Zone A"
        after = self.report(scope="selected", work_areas=("Zone A",))
        self.assertEqual(after["recurrence"][0]["observation_count"], 3)
        self.assertEqual(after["recurrence"][0]["observation_ids"], ["a", "b", "e"])
        self.assertEqual(self.report(scope="selected", include_unassigned=True)["summary"]["total_observations"], 0)

    def test_duplicate_hazard_rows_count_once_for_recurrence(self):
        extra = observation("a", "Zone A", NOW, hazard_id=9).detected_hazards[0]
        self.observations[0].detected_hazards.append(extra)
        result = self.report(scope="selected", work_areas=("Zone A",))
        self.assertEqual(result["summary"]["supported_ppe_findings"], 3)
        self.assertEqual(result["recurrence"][0]["observation_count"], 2)
        self.assertEqual(result["recurrence_analytics"]["groups"][0]["observation_count"], 2)
        self.assertEqual(result["recurrence_analytics"]["groups"][0]["observation_ids"], ["a", "b"])

    def test_available_names_exclude_unassigned_and_keep_case(self):
        session = MagicMock()
        session.execute.return_value.scalars.return_value.all.return_value = [" Zone A ", "zone a", None, "Unspecified", "Unknown"]
        self.assertEqual(available_work_areas(session), ["Zone A", "zone a"])

    def test_pdf_is_valid_and_uses_selected_report_payload(self):
        content = render_safety_report_pdf(self.report(scope="selected", work_areas=("Zone B",)))
        self.assertTrue(content.startswith(b"%PDF-"))
        self.assertGreater(len(content), 1000)
        self.assertGreaterEqual(pdf_page_count(content), 1)
        self.assertIn(b"/Title (SafeSite Construction Safety Intelligence Report)", content)

    def test_pdf_table_body_colors_do_not_inherit_navy_section_fill(self):
        from fpdf import FPDF

        pdf = FPDF()
        pdf.set_fill_color(18, 48, 71)
        pdf.set_text_color(255, 255, 255)
        _set_table_body_colors(pdf)
        self.assertEqual((pdf.fill_color.r, pdf.fill_color.g, pdf.fill_color.b), (1, 1, 1))
        self.assertEqual(
            (pdf.text_color.r, pdf.text_color.g, pdf.text_color.b),
            (30 / 255, 41 / 255, 59 / 255),
        )

    def test_pdf_evidence_image_keeps_its_caption_on_the_same_page(self):
        pdf = _ReportPDF(format="A4")
        pdf.set_margins(16, 15, 16)
        pdf.set_auto_page_break(auto=True, margin=17)
        pdf.add_page()
        pdf.set_y(pdf.page_break_trigger - 50)
        _ensure_evidence_block_fits(pdf, image_height=40, prefix_height=20)
        self.assertEqual(pdf.page_no(), 2)
        self.assertEqual(pdf.get_y(), pdf.t_margin)

    def test_pdf_methodology_starts_together_when_page_has_insufficient_space(self):
        pdf = _ReportPDF(format="A4")
        pdf.set_margins(16, 15, 16)
        pdf.set_auto_page_break(auto=True, margin=17)
        pdf.add_page()
        pdf.set_y(pdf.page_break_trigger - 50)
        _ensure_minimum_vertical_space(pdf, 55)
        self.assertEqual(pdf.page_no(), 2)
        self.assertEqual(pdf.get_y(), pdf.t_margin)

    def test_pdf_handles_unicode_long_labels_and_multiple_pages(self):
        report = self.report()
        report["zone_analytics"]["work_areas"] = [
            {"work_area": f"Área 東京 North Section {index} " + ("Long work-area label " * 8),
             "supported_hazard_finding_rows": index + 1, "distinct_observations": index + 1,
             "valid_latest_completed_assessments": index, "pending_latest_assessments": 0,
             "incomplete_latest_assessments": 0, "individual_alert_count": 0, "safety_case_count": 0}
            for index in range(55)
        ]
        with patch("app.report_pdf._font_path", return_value=None):
            content = render_safety_report_pdf(report)
        self.assertGreater(pdf_page_count(content), 1)
        self.assertIn(b"/Title (SafeSite Construction Safety Intelligence Report)", content)

    def test_pdf_skips_missing_and_corrupt_optional_evidence(self):
        report = self.report(scope="selected", work_areas=("Zone B",))
        with tempfile.TemporaryDirectory() as directory:
            missing_path = Path(directory) / "missing.jpg"
            corrupt_path = Path(directory) / "corrupt.jpg"
            corrupt_path.write_bytes(b"not an image")
            evidence = [
                {"path": missing_path, "observation_id": "missing-evidence", "variant": "original"},
                {"path": corrupt_path, "observation_id": "corrupt-evidence", "variant": "annotated"},
            ]
            content = render_safety_report_pdf(report, evidence_items=evidence)
        self.assertTrue(content.startswith(b"%PDF-"))
        self.assertGreaterEqual(pdf_page_count(content), 1)

    def test_pdf_embeds_bounded_processed_image_without_changing_source(self):
        from PIL import Image

        report = self.report(scope="selected", work_areas=("Zone B",))
        with tempfile.TemporaryDirectory() as directory:
            image_path = Path(directory) / "source.png"
            Image.new("RGBA", (1800, 1200), (10, 100, 90, 255)).save(image_path)
            before = image_path.read_bytes()
            content = render_safety_report_pdf(report, evidence_items=[{
                "path": image_path, "observation_id": "c", "observed_at": NOW,
                "work_area": "Zone B", "variant": "annotated",
                "hazard_types": ["missing_safety_vest"], "overall_risk": {"overall_risk_band": "Low", "overall_risk_score": 18},
            }])
            self.assertEqual(image_path.read_bytes(), before)
        self.assertGreater(len(re.findall(rb"/Subtype\s*/Image\b", content)), 0)

    def test_pdf_image_processing_applies_orientation_and_dimension_cap(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "rotated.jpg"
            image = Image.new("RGB", (1800, 900), "teal")
            exif = Image.Exif()
            exif[274] = 6
            image.save(source, exif=exif)
            processed = _image_jpeg(source)
            with Image.open(processed) as result:
                self.assertEqual(result.size, (480, 960))
                self.assertLessEqual(max(result.size), 1280)

    def test_pdf_evidence_selection_is_deterministic_and_capped(self):
        report = self.report()
        report["observation_references"] = [
            {"observation_id": item.observation_id, "observed_at": item.observed_at,
             "evidence": {"original_available": True, "annotated_available": True}}
            for item in self.observations[:5]
        ]
        session = MagicMock()
        session.execute.return_value.scalars.return_value.all.return_value = self.observations[:5]
        with patch("app.reporting.get_observation_image_path", side_effect=lambda obs_id, variant, metadata: (Path(f"{obs_id}-{variant}.jpg"), "image/jpeg")):
            selected = get_report_pdf_evidence(session, report)
        self.assertEqual(len(selected), 8)
        self.assertEqual([item["observation_id"] for item in selected], ["e", "e", "d", "d", "c", "c", "b", "b"])
        self.assertEqual([item["variant"] for item in selected[:2]], ["annotated", "original"])


class ReportApiTests(unittest.TestCase):
    def setUp(self):
        app.dependency_overrides[get_db] = lambda: MagicMock()
        app.dependency_overrides[get_current_user] = lambda: USER
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    @patch("app.main.get_safety_report")
    def test_json_and_pdf_endpoints_require_auth_and_share_filters(self, get_report):
        result = summarize_report([], scope="selected", work_areas=("Zone A",), generated_by={"email": USER.email, "role": USER.role}, generated_at=NOW)
        get_report.return_value = result
        query = "?scope=selected&work_area=Zone+A"
        preview = self.client.get("/reports/safety" + query)
        pdf = self.client.get("/reports/safety.pdf" + query)
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.json()["scope"]["work_areas"], ["Zone A"])
        self.assertIn("validated_finding_risk_distribution", preview.json())
        self.assertIn("overall_observation_risk", preview.json())
        self.assertIn("safety_cases", preview.json())
        self.assertIn("zone_analytics", preview.json())
        self.assertIn("actionable_alerts", preview.json()["summary"])
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf.headers["content-type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF-"))
        self.assertEqual(get_report.call_count, 2)
        app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.client.get("/reports/safety").status_code, 401)
        self.assertEqual(self.client.get("/reports/safety.pdf").status_code, 401)

    @patch("app.main.get_observation_record")
    def test_work_area_patch_trims_and_preserves_other_fields(self, get_record):
        record = observation("edit-me", None, NOW)
        record.people_count = 2
        record.repeated_count = 4
        old_metadata = dict(record.raw_metadata)
        database = MagicMock()
        database.execute.return_value.scalar_one_or_none.return_value = record
        app.dependency_overrides[get_db] = lambda: database
        app.dependency_overrides[require_safety_manager] = lambda: USER
        get_record.return_value = record
        response = self.client.patch("/observations/edit-me/work-area", json={"work_area": "  Zone A  "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["work_area"], "Zone A")
        self.assertEqual(record.raw_metadata["work_area_changes"][0]["previous_work_area"], None)
        self.assertEqual(record.raw_metadata["work_area_changes"][0]["changed_by_email"], USER.email)
        self.assertEqual(record.raw_metadata["safety_decision"], old_metadata["safety_decision"])
        self.assertEqual(record.people_count, 2)
        self.assertEqual(record.repeated_count, 4)
        self.assertEqual(record.detected_hazards[0].assessments[0].risk_score, 18)
        database.commit.assert_called_once()
        self.assertEqual(self.client.patch("/observations/edit-me/work-area", json={"work_area": "  "}).status_code, 422)
        self.assertEqual(self.client.patch("/observations/edit-me/work-area", json={"work_area": "Unknown"}).status_code, 422)
        self.assertEqual(self.client.patch("/observations/edit-me/work-area", json={"work_area": "A" * 256}).status_code, 422)
        database.commit.assert_called_once()

    def test_patch_missing_and_regular_user_forbidden(self):
        database = MagicMock()
        database.execute.return_value.scalar_one_or_none.return_value = None
        app.dependency_overrides[get_db] = lambda: database
        app.dependency_overrides[require_safety_manager] = lambda: USER
        self.assertEqual(self.client.patch("/observations/missing/work-area", json={"work_area": "Zone A"}).status_code, 404)
        app.dependency_overrides.pop(require_safety_manager)
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(role="user")
        self.assertEqual(self.client.patch("/observations/missing/work-area", json={"work_area": "Zone A"}).status_code, 403)

    @patch("app.main.get_observation_record")
    def test_admin_can_update(self, get_record):
        record = observation("admin-edit", "Zone B", NOW)
        database = MagicMock()
        database.execute.return_value.scalar_one_or_none.return_value = record
        app.dependency_overrides[get_db] = lambda: database
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(user_id="admin", email="admin@safesite.local", role="admin")
        get_record.return_value = record
        response = self.client.patch("/observations/admin-edit/work-area", json={"work_area": "Zone C"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["work_area"], "Zone C")

    @patch("app.main.render_safety_report_pdf", side_effect=RuntimeError("private path must not escape"))
    @patch("app.main.get_safety_report")
    def test_pdf_failure_is_sanitized(self, get_report, _render):
        get_report.return_value = summarize_report(
            [], scope="all", generated_by={"email": USER.email, "role": USER.role}, generated_at=NOW,
        )
        response = self.client.get("/reports/safety.pdf")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["detail"], "Failed to generate safety report PDF")
        self.assertNotIn("private path", response.text)


if __name__ == "__main__":
    unittest.main()
