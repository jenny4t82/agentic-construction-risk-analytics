"""Focused tests for persisted zone-level safety analytics."""

import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1]))
os.environ["DATABASE_URL"] = ""

from app.analytics import get_finding_observation_page, get_safety_analytics, summarize_violation_records
from app.analytics import validate_recurrence_window
from app.database import get_db
from app.db_models import Alert, DetectedHazardRecord, Observation, RiskAssessment
from app.main import app
from app.auth import get_current_user
from app.scoring import calculate_risk_score, risk_band
from app.assessment_queries import latest_assessment_result
from sqlalchemy.dialects import postgresql


NOW = datetime(2026, 3, 15, tzinfo=timezone.utc)


def make_record(
    hazard_id: int,
    observation_id: str,
    work_area: str | None,
    source_label: str,
    risk_band: str | None,
    alert_status: str,
) -> DetectedHazardRecord:
    observation = Observation(
        observation_id=observation_id,
        observed_at=NOW,
        source="analytics_test",
        work_area=work_area,
    )
    hazard = DetectedHazardRecord(
        detected_hazard_id=hazard_id,
        observation_id=observation_id,
        hazard_type={
            "no_helmet": "missing_safety_helmet",
            "no_vest": "missing_safety_vest",
            "no_mask": "missing_protective_mask",
            "no_boots": "missing_safety_boots",
        }[source_label],
        source_label=source_label,
        detected_at=NOW,
        observation=observation,
    )
    # Representative synthetic factor combinations, not hazard severity policy.
    factors_by_band = {
        "Low": (2, 2, 2),          # 8
        "Moderate": (3, 4, 2),     # 24
        "High": (5, 4, 3),         # 60
        "Critical": (5, 5, 4),     # 100
    }
    assessment = (
        completed_assessment(hazard, factors_by_band[risk_band], assessment_id=hazard_id + 100)
        if risk_band else RiskAssessment(
            assessment_id=hazard_id + 100, detected_hazard_id=hazard_id,
            assessment_version=1, status="pending", risk_score=None, risk_band=None,
        )
    )
    alert = Alert(
        alert_id=hazard_id + 200,
        observation_id=observation_id,
        detected_hazard_id=hazard_id,
        alert_type=hazard.hazard_type,
        message="analytics test alert",
        status=alert_status,
    )
    hazard.assessments = [assessment]
    hazard.alerts = [alert]
    return hazard


def completed_assessment(
    record: DetectedHazardRecord,
    factors: tuple[int, int, int],
    *,
    version: int = 1,
    assessment_id: int | None = None,
) -> RiskAssessment:
    """Construct valid synthetic values; never guess factors from a desired score."""
    severity, likelihood, exposure = factors
    score = calculate_risk_score(severity, likelihood, exposure)
    return RiskAssessment(
        assessment_id=assessment_id if assessment_id is not None else record.detected_hazard_id + 1000,
        detected_hazard_id=record.detected_hazard_id,
        assessment_version=version, status="completed",
        severity=severity, likelihood=likelihood, exposure=exposure,
        risk_score=score, risk_band=risk_band(score),
    )


def set_completed_factors(record: DetectedHazardRecord, factors: tuple[int, int, int]) -> None:
    record.assessments = [completed_assessment(record, factors)]


class ZoneAnalyticsTests(unittest.TestCase):
    def test_severity_summary_is_distinct_from_frequency_and_uses_observation_risk(self) -> None:
        zone_a_records = [
            make_record(101, "a-1", "Zone A", "no_helmet", "Low", "open"),
            make_record(102, "a-1", "Zone A", "no_vest", "Low", "open"),
            make_record(103, "a-2", "Zone A", "no_helmet", "Low", "open"),
            make_record(104, "a-3", "Zone A", "no_vest", "Low", "open"),
        ]
        shared_observation = Observation(
            observation_id="a-1", observed_at=NOW, source="test", work_area="Zone A",
        )
        shared_observation.detected_hazards = zone_a_records[:2]
        for record in zone_a_records[:2]:
            record.observation = shared_observation
            set_completed_factors(record, (3, 2, 2) if record.detected_hazard_id == 101 else (3, 3, 2))
        set_completed_factors(zone_a_records[2], (3, 5, 1))
        set_completed_factors(zone_a_records[3], (2, 2, 2))

        zone_b = make_record(201, "b-1", "Zone B", "no_helmet", "Critical", "open")
        set_completed_factors(zone_b, (5, 4, 4))

        result = summarize_violation_records([*zone_a_records, zone_b])
        areas = {area.work_area: area for area in result.violations_by_work_area}

        self.assertEqual(result.highest_violation_area.work_area, "Zone A")
        self.assertEqual(areas["Zone A"].violation_count, 4)
        self.assertEqual(areas["Zone A"].observation_count, 3)
        self.assertEqual(areas["Zone A"].overall_observation_risk_distribution["Low"], 3)
        self.assertEqual(areas["Zone A"].highest_observation_risk_band, "Low")
        self.assertEqual(areas["Zone A"].highest_observation_risk_score, 18)
        self.assertEqual(areas["Zone A"].highest_risk_observation_ids, ("a-1",))
        self.assertEqual(areas["Zone B"].observation_count, 1)
        self.assertEqual(areas["Zone B"].highest_observation_risk_band, "Critical")
        self.assertEqual(areas["Zone B"].highest_observation_risk_score, 80)
        self.assertEqual(areas["Zone B"].highest_risk_observation_ids, ("b-1",))
        self.assertEqual(result.zone_risk_summary_version, "zone-risk-summary-v1")
        self.assertIn("Frequency is reported separately", result.zone_risk_summary_methodology)

    def test_zone_risk_summary_handles_pending_incomplete_unknown_and_ties_deterministically(self) -> None:
        pending = make_record(301, "pending-1", None, "no_helmet", None, "open")
        incomplete = make_record(302, "incomplete-1", "UNKNOWN", "no_vest", "High", "open")
        incomplete.assessments = [RiskAssessment(
            assessment_id=1302, assessment_version=1, status="completed", risk_score=None, risk_band="High",
        )]
        tie_a = make_record(303, "tie-a", "Zone T", "no_helmet", "High", "open")
        tie_b = make_record(304, "tie-b", "Zone T", "no_mask", "High", "open")
        set_completed_factors(tie_a, (5, 4, 3))
        set_completed_factors(tie_b, (5, 4, 3))

        forward = summarize_violation_records([pending, incomplete, tie_a, tie_b])
        reverse = summarize_violation_records([tie_b, tie_a, incomplete, pending])
        areas = {area.work_area: area for area in forward.violations_by_work_area}
        reversed_areas = {area.work_area: area for area in reverse.violations_by_work_area}

        self.assertIsNone(areas["Unspecified"].highest_observation_risk_score)
        self.assertIsNone(areas["Unspecified"].highest_observation_risk_band)
        self.assertEqual(areas["Unspecified"].observation_count, 2)
        self.assertEqual(areas["Unspecified"].overall_observation_risk_distribution["pending"], 1)
        self.assertEqual(areas["Unspecified"].overall_observation_risk_distribution["incomplete"], 1)
        self.assertEqual(areas["Zone T"].highest_risk_observation_ids, ("tie-a", "tie-b"))
        self.assertEqual(areas["Zone T"].highest_observation_risk_score, 60)
        self.assertEqual(areas["Zone T"].highest_observation_risk_band, "High")
        self.assertEqual(forward.pending_latest_assessment_count, 1)
        self.assertEqual(forward.incomplete_latest_assessment_count, 1)
        self.assertEqual(
            areas["Zone T"].highest_risk_observation_ids,
            reversed_areas["Zone T"].highest_risk_observation_ids,
        )

    def test_zone_risk_band_distribution_is_per_observation_and_max_is_canonical(self) -> None:
        low = make_record(401, "band-low", "Zone M", "no_helmet", "Low", "open")
        moderate = make_record(402, "band-moderate", "Zone M", "no_vest", "Moderate", "open")
        high = make_record(403, "band-high", "Zone M", "no_mask", "High", "open")
        # 19 and 69 are band boundaries, but are not attainable factor products.
        # Use the highest attainable Low/High products (18 and 64) here.
        set_completed_factors(low, (3, 3, 2))
        set_completed_factors(moderate, (5, 2, 2))
        set_completed_factors(high, (4, 4, 4))
        result = summarize_violation_records([high, moderate, low])
        area = result.violations_by_work_area[0]

        self.assertEqual(area.overall_observation_risk_distribution["Low"], 1)
        self.assertEqual(area.overall_observation_risk_distribution["Moderate"], 1)
        self.assertEqual(area.overall_observation_risk_distribution["High"], 1)
        self.assertEqual(area.highest_observation_risk_score, 64)
        self.assertEqual(area.highest_observation_risk_band, "High")
        self.assertEqual(area.highest_risk_observation_ids, ("band-high",))

    def test_distinct_observations_latest_assessments_and_alert_units(self) -> None:
        observation = Observation(observation_id="shared", observed_at=NOW, source="test", work_area="Zone A")
        helmet = make_record(10, "shared", "Zone A", "no_helmet", "High", "open")
        vest = make_record(11, "shared", "Zone A", "no_vest", None, "dismissed")
        helmet.observation = observation
        vest.observation = observation
        observation.detected_hazards = [helmet, vest]
        helmet.assessments = [
            # Deliberately reverse list order: version, not position, selects latest.
            completed_assessment(helmet, (5, 4, 3), version=2, assessment_id=1002),
            completed_assessment(helmet, (3, 4, 2), version=1, assessment_id=1001),
        ]
        result = summarize_violation_records([helmet, vest])
        area = result.violations_by_work_area[0]

        self.assertEqual(result.total_violations, 2)
        self.assertEqual(result.unique_observation_count, 1)
        self.assertEqual(area.observation_count, 1)
        self.assertEqual(result.valid_latest_completed_assessment_count, 1)
        self.assertEqual(result.pending_latest_assessment_count, 1)
        self.assertEqual(result.provisional_observation_count, 1)
        self.assertEqual(result.overall_observation_risk_distribution[risk_band(60)], 1)
        self.assertEqual(area.highest_observation_risk_band, risk_band(60))
        self.assertEqual(area.highest_observation_risk_score, 60)
        self.assertTrue(area.highest_observation_risk_provisional)
        self.assertEqual(area.highest_risk_observation_ids, ("shared",))
        self.assertEqual(result.individual_alert_count, 2)
        self.assertEqual(result.alert_status_counts["open"], 1)
        self.assertEqual(result.alert_status_counts["dismissed"], 1)
        self.assertEqual(result.safety_case_count, 1)
        self.assertEqual(len(area.violation_metrics), 2)

    def test_latest_missing_or_malformed_assessment_is_incomplete_not_a_score(self) -> None:
        record = make_record(20, "obs-invalid", "Zone A", "no_helmet", "High", "open")
        record.assessments = [
            completed_assessment(record, (5, 4, 4), version=1, assessment_id=2001),
            RiskAssessment(assessment_id=2002, assessment_version=2, status="completed", risk_score=None, risk_band="High"),
        ]
        result = summarize_violation_records([record])
        self.assertEqual(result.valid_latest_completed_assessment_count, 0)
        self.assertEqual(result.incomplete_latest_assessment_count, 1)
        self.assertEqual(result.overall_observation_risk_distribution["High"], 0)
        self.assertEqual(result.overall_observation_risk_distribution["Critical"], 0)
        self.assertEqual(result.overall_observation_risk_distribution["incomplete"], 1)
        self.assertIsNone(result.violations_by_work_area[0].highest_observation_risk_score)

    def test_valid_completed_factors_cover_all_canonical_zone_bands(self) -> None:
        for band, factors, expected_score in [
            ("Low", (2, 2, 2), 8), ("Moderate", (3, 4, 2), 24),
            ("High", (5, 4, 3), 60), ("Critical", (5, 5, 4), 100),
        ]:
            with self.subTest(band=band):
                record = make_record(501, "valid-bands", "Zone V", "no_helmet", band, "open")
                self.assertEqual(
                    (record.assessments[0].severity, record.assessments[0].likelihood, record.assessments[0].exposure),
                    factors,
                )
                result = summarize_violation_records([record])
                self.assertEqual(result.valid_latest_completed_assessment_count, 1)
                self.assertEqual(result.incomplete_latest_assessment_count, 0)
                self.assertEqual(result.overall_observation_risk_distribution[band], 1)
                self.assertEqual(result.violations_by_work_area[0].highest_observation_risk_score, expected_score)
                self.assertEqual(result.violations_by_work_area[0].highest_risk_observation_ids, ("valid-bands",))

    def test_invalid_completed_values_are_incomplete_without_repair(self) -> None:
        for field, value in [
            ("severity", None), ("likelihood", None), ("exposure", None),
            ("risk_score", 61), ("risk_band", "Low"),
            # Preserve contradictory legacy examples as explicit invalid inputs.
            ("risk_band", "incorrect historical band"),
            ("risk_band", "stored text is intentionally ignored"),
        ]:
            with self.subTest(field=field):
                record = make_record(502, "invalid-values", "Zone V", "no_helmet", "High", "open")
                assessment = record.assessments[0]
                setattr(assessment, field, value)
                fields = ("severity", "likelihood", "exposure", "risk_score", "risk_band", "status", "assessment_version")
                original = tuple(getattr(assessment, name) for name in fields)
                self.assertEqual(latest_assessment_result(record)["status"], "incomplete")
                result = summarize_violation_records([record])
                self.assertEqual(result.valid_latest_completed_assessment_count, 0)
                self.assertEqual(result.incomplete_latest_assessment_count, 1)
                self.assertEqual(result.pending_latest_assessment_count, 0)
                self.assertEqual(result.overall_observation_risk_distribution["incomplete"], 1)
                self.assertEqual(sum(result.overall_observation_risk_distribution[band] for band in ("Low", "Moderate", "High", "Critical")), 0)
                self.assertIsNone(result.violations_by_work_area[0].highest_observation_risk_score)
                self.assertIsNone(result.violations_by_work_area[0].highest_observation_risk_band)
                self.assertEqual(tuple(getattr(assessment, name) for name in fields), original)

    def test_missing_assessment_is_incomplete_in_zone_coverage(self) -> None:
        record = make_record(503, "missing-assessment", "Zone V", "no_helmet", None, "open")
        record.assessments = []
        self.assertEqual(latest_assessment_result(record)["status"], "missing")
        result = summarize_violation_records([record])
        self.assertEqual(result.valid_latest_completed_assessment_count, 0)
        self.assertEqual(result.pending_latest_assessment_count, 0)
        self.assertEqual(result.incomplete_latest_assessment_count, 1)
        self.assertEqual(result.overall_observation_risk_distribution["incomplete"], 1)
        self.assertEqual(result.overall_observation_risk_distribution["Low"], 0)
        self.assertIsNone(result.violations_by_work_area[0].highest_observation_risk_score)

    def test_zone_window_uses_timezone_aware_half_open_bounds(self) -> None:
        start = datetime(2026, 3, 15, 5, tzinfo=timezone.utc)
        end = datetime(2026, 3, 16, 5, tzinfo=timezone.utc)
        normalized = validate_recurrence_window(start, end)
        self.assertEqual(normalized, (start, end))
        with self.assertRaises(ValueError):
            validate_recurrence_window(datetime(2026, 3, 15), end)
        with self.assertRaises(ValueError):
            validate_recurrence_window(end, start)

    def test_supporting_observation_page_deduplicates_and_uses_stable_pagination(self) -> None:
        first = Observation(observation_id="obs-new", observed_at=NOW, source="test", work_area="Zone A")
        second = Observation(observation_id="obs-old", observed_at=NOW, source="test", work_area="Zone A")
        page_result = MagicMock()
        page_result.all.return_value = [MagicMock(observation_id="obs-new"), MagicMock(observation_id="obs-old")]
        detail_result = MagicMock()
        detail_result.scalars.return_value.all.return_value = [first, second]
        matches = MagicMock()
        matches.all.return_value = [("obs-new", 12), ("obs-new", 13), ("obs-old", 14)]
        session = MagicMock()
        session.scalar.side_effect = [2, 3]
        session.execute.side_effect = [page_result, detail_result, matches]

        result = get_finding_observation_page(
            session, work_area="Zone A", hazard_type="missing_safety_helmet",
            start=NOW, end=NOW.replace(day=16), sort="newest", limit=2, offset=4,
        )
        page_compiled = session.execute.call_args_list[0].args[0].compile(dialect=postgresql.dialect())
        page_sql = str(page_compiled)
        self.assertEqual(result["total_observations"], 2)
        self.assertEqual(result["total_matching_findings"], 3)
        self.assertEqual([item[0].observation_id for item in result["items"]], ["obs-new", "obs-old"])
        self.assertEqual(result["items"][0][1], [12, 13])
        self.assertIn("OFFSET", page_sql.upper())
        self.assertIn("LIMIT", page_sql.upper())
        self.assertIn("missing_safety_helmet", page_compiled.params.values())
        self.assertIn("no_helmet", page_compiled.params.values())
        self.assertIn("Zone A", page_compiled.params.values())
        self.assertIn(NOW, page_compiled.params.values())
        self.assertIn(NOW.replace(day=16), page_compiled.params.values())
        self.assertIn(" DESC", page_sql.upper())
        self.assertEqual(session.execute.call_count, 3)

    def test_recurrence_supporting_page_uses_same_named_area_exclusions(self) -> None:
        observation = Observation(observation_id="obs-recurrence", observed_at=NOW, source="test", work_area="Zone A")
        page_result = MagicMock()
        page_result.all.return_value = [MagicMock(observation_id="obs-recurrence")]
        detail_result = MagicMock()
        detail_result.scalars.return_value.all.return_value = [observation]
        matches = MagicMock()
        matches.all.return_value = [("obs-recurrence", 12)]
        session = MagicMock()
        session.scalar.side_effect = [1, 1]
        session.execute.side_effect = [page_result, detail_result, matches]

        result = get_finding_observation_page(
            session, work_area="Zone A", hazard_type="missing_safety_helmet",
            start=NOW, end=NOW.replace(day=16), area_mode="recurrence", sort="oldest", limit=10, offset=0,
        )
        page_query = session.execute.call_args_list[0].args[0]
        compiled = page_query.compile(dialect=postgresql.dialect())
        sql = str(compiled).lower()

        self.assertEqual(result["total_observations"], 1)
        self.assertEqual([item.observation_id for item, _ in result["items"]], ["obs-recurrence"])
        self.assertIn("not (observations.work_area is null", sql)
        self.assertIn("lower(trim(observations.work_area)) in", sql)
        self.assertIn("trim(observations.work_area) =", sql)
        parameters = [value for item in compiled.params.values() for value in (item if isinstance(item, list) else [item])]
        self.assertIn("Zone A", parameters)
        self.assertIn("unspecified", parameters)
        self.assertIn("unknown", parameters)
        self.assertIn("unassigned work area", parameters)

    def test_analytics_and_supporting_observation_endpoints_are_authenticated(self) -> None:
        client = TestClient(app)
        self.assertEqual(client.get("/analytics/zones").status_code, 401)
        self.assertEqual(client.get("/analytics/finding-observations").status_code, 401)

    @patch("app.main.get_finding_observation_page")
    def test_supporting_observation_api_forwards_filters_and_returns_empty_totals(self, query: MagicMock) -> None:
        query.return_value = {"items": [], "total_observations": 0, "total_matching_findings": 0, "limit": 5, "offset": 10}
        app.dependency_overrides[get_db] = lambda: MagicMock()
        app.dependency_overrides[get_current_user] = lambda: object()
        try:
            response = TestClient(app).get(
                "/analytics/finding-observations?work_area=Zone%20A&hazard_type=missing_safety_helmet&start=2026-03-15T00:00:00Z&end=2026-03-16T00:00:00Z&area_mode=recurrence&sort=oldest&limit=5&offset=10"
            )
            invalid_category = TestClient(app).get("/analytics/finding-observations?hazard_type=unknown")
        finally:
            app.dependency_overrides.clear()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total_observations"], 0)
        self.assertEqual(response.json()["items"], [])
        self.assertEqual(invalid_category.status_code, 422)
        query.assert_called_once()
        self.assertEqual(query.call_args.kwargs["work_area"], "Zone A")
        self.assertEqual(query.call_args.kwargs["hazard_type"], "missing_safety_helmet")
        self.assertEqual(query.call_args.kwargs["area_mode"], "recurrence")
        self.assertEqual(query.call_args.kwargs["sort"], "oldest")
        self.assertEqual(query.call_args.kwargs["limit"], 5)
        self.assertEqual(query.call_args.kwargs["offset"], 10)

    def test_multiple_areas_highest_lowest_and_common_violations(self) -> None:
        records = [
            make_record(1, "obs-1", "Zone A", "no_helmet", "High", "open"),
            make_record(2, "obs-2", "Zone A", "no_vest", "Moderate", "resolved"),
            make_record(3, "obs-3", "Zone B", "no_helmet", None, "acknowledged"),
            make_record(4, "obs-4", "Zone B", "no_mask", "Critical", "open"),
            make_record(5, "obs-5", "Zone C", "no_boots", "Low", "resolved"),
        ]

        result = summarize_violation_records(records)

        self.assertEqual(result.total_violations, 5)
        self.assertEqual([area.work_area for area in result.violations_by_work_area], ["Zone A", "Zone B", "Zone C"])
        self.assertEqual(result.highest_violation_area.work_area, "Zone A")
        self.assertEqual(result.lowest_violation_area.work_area, "Zone C")
        self.assertEqual(result.most_common_violation.violation_type, "missing_safety_helmet")
        self.assertEqual(result.most_common_violation.count, 2)
        self.assertEqual(result.violations_by_work_area[0].most_common_violation.violation_type, "missing_safety_helmet")
        self.assertEqual(result.violations_by_work_area[1].most_common_violation.violation_type, "missing_protective_mask")

    def test_risk_distribution_and_open_resolved_alert_counts(self) -> None:
        records = [
            make_record(1, "obs-1", "A", "no_helmet", "High", "open"),
            make_record(2, "obs-2", "A", "no_vest", "Moderate", "resolved"),
            make_record(3, "obs-3", "B", "no_helmet", None, "acknowledged"),
            make_record(4, "obs-4", "B", "no_mask", "Critical", "open"),
            make_record(5, "obs-5", "C", "no_boots", "Low", "resolved"),
        ]

        result = summarize_violation_records(records)

        self.assertEqual(
            result.risk_level_distribution,
            {"Low": 1, "Moderate": 1, "High": 1, "Critical": 1, "pending": 1},
        )
        self.assertEqual(result.open_alert_count, 2)
        self.assertEqual(result.unresolved_alert_count, 3)
        self.assertEqual(result.resolved_alert_count, 2)
        self.assertEqual(result.alert_status_counts, {"open": 2, "acknowledged": 1, "resolved": 2, "dismissed": 0})

    def test_empty_database_returns_safe_empty_snapshot(self) -> None:
        result = summarize_violation_records([])

        self.assertEqual(result.total_violations, 0)
        self.assertEqual(result.violations_by_work_area, ())
        self.assertIsNone(result.highest_violation_area)
        self.assertIsNone(result.lowest_violation_area)
        self.assertIsNone(result.most_common_violation)
        self.assertEqual(result.risk_level_distribution, {level: 0 for level in ("Low", "Moderate", "High", "Critical", "pending")})
        self.assertEqual(result.unresolved_alert_count, 0)
        self.assertEqual(result.zone_risk_summary_version, "zone-risk-summary-v1")

    def test_unknown_work_areas_stay_in_the_explicit_unspecified_bucket(self) -> None:
        result = summarize_violation_records([
            make_record(30, "unknown-1", None, "no_helmet", None, "open"),
            make_record(31, "unknown-2", "  ", "no_vest", None, "resolved"),
            make_record(32, "unknown-3", " UNKNOWN ", "no_mask", None, "dismissed"),
            make_record(33, "named-1", "Zone A", "no_boots", None, "acknowledged"),
        ])
        areas = {item.work_area: item for item in result.violations_by_work_area}
        self.assertEqual(areas["Unspecified"].observation_count, 3)
        self.assertEqual(areas["Unspecified"].violation_count, 3)
        self.assertEqual(areas["Zone A"].observation_count, 1)

    def test_database_query_path_loads_records_before_summarizing(self) -> None:
        record = make_record(1, "obs-1", "Zone A", "no_helmet", "High", "open")
        scalar_result = MagicMock()
        scalar_result.scalars.return_value.all.return_value = [record]
        session = MagicMock()
        session.execute.return_value = scalar_result

        result = get_safety_analytics(session)

        self.assertEqual(result.total_violations, 1)
        session.execute.assert_called_once()

    @patch("app.main.get_safety_analytics")
    def test_zone_analytics_endpoint_returns_lineage(self, get_analytics: MagicMock) -> None:
        record = make_record(1, "obs-1", "Zone A", "no_helmet", "High", "open")
        get_analytics.return_value = summarize_violation_records([record])
        app.dependency_overrides[get_db] = lambda: MagicMock()
        app.dependency_overrides[get_current_user] = lambda: object()
        try:
            response = TestClient(app).get("/analytics/zones")
        finally:
            app.dependency_overrides.clear()

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["total_violations"], 1)
        self.assertEqual(payload["violations_by_work_area"][0]["observation_ids"], ["obs-1"])
        self.assertEqual(payload["violations_by_work_area"][0]["highest_observation_risk_band"], "High")
        self.assertFalse(payload["violations_by_work_area"][0]["highest_observation_risk_provisional"])
        self.assertEqual(payload["violations_by_work_area"][0]["highest_risk_observation_ids"], ["obs-1"])
        self.assertEqual(payload["zone_risk_summary_version"], "zone-risk-summary-v1")
        self.assertFalse(payload["zone_identifier_is_validated_entity"])


if __name__ == "__main__":
    unittest.main()
