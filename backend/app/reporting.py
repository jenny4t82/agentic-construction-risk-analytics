"""Read-only safety reports from persisted observations and existing analytics rules."""

from collections import Counter
from datetime import datetime, timezone
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .analytics import (
    RISK_LEVELS, SUPPORTED_VIOLATION_LABELS, _named_work_area,
    summarize_violation_records, summarize_work_area_recurrence,
    validate_recurrence_window,
)
from .assessment_queries import latest_assessment_result, overall_risk_summary
from .db_models import Alert, DetectedHazardRecord, Observation
from .image_storage import get_observation_image_path
from .risk_agent import LABEL_TO_HAZARD
from .safety_cases import case_status


REPORT_DISCLAIMER = (
    "This report summarizes recorded SafeSite observations and model-supported PPE "
    "findings. It does not certify regulatory compliance or establish overall site "
    "safety. Model-supported findings should be reviewed by a qualified safety professional."
)
UNASSIGNED = "Unassigned work area"


def available_work_areas(session: Session) -> list[str]:
    """List real named areas from persisted observations, preserving spelling and case."""
    values = session.execute(select(Observation.work_area)).scalars().all()
    return sorted({_named_work_area(value) for value in values} - {None})


def _latest_assessment(record: DetectedHazardRecord):
    return max(record.assessments, key=lambda item: item.assessment_version, default=None)


def _evidence_availability(observation: Observation) -> dict[str, bool]:
    """Return image availability without exposing paths or loading image bytes."""
    metadata = observation.raw_metadata if isinstance(observation.raw_metadata, dict) else {}
    image_metadata = metadata.get("image")
    availability = {}
    for variant in ("original", "annotated"):
        try:
            get_observation_image_path(observation.observation_id, variant, image_metadata)
            available = True
        except (FileNotFoundError, OSError, ValueError):
            available = False
        availability[f"{variant}_available"] = available
    return availability


def _alert_review_state(alert: Alert, observation: Observation) -> tuple[bool, str | None]:
    """Read existing reconciliation metadata without changing alert history."""
    metadata = observation.raw_metadata if isinstance(observation.raw_metadata, dict) else {}
    snapshots = metadata.get("alert_correction_snapshots", {})
    reconciliations = metadata.get("assessment_reconciliation", {})
    snapshots = snapshots if isinstance(snapshots, dict) else {}
    reconciliations = reconciliations if isinstance(reconciliations, dict) else {}
    snapshot = snapshots.get(str(alert.alert_id))
    reconciliation = reconciliations.get(str(alert.assessment_id), {})
    reconciliation = reconciliation if isinstance(reconciliation, dict) else {}
    review_required = bool(snapshot) or bool(reconciliation.get("review_required", False))
    reason = (
        "Assessment corrected; historical alert retained for explicit review"
        if snapshot
        else reconciliation.get("reason")
    )
    return review_required, reason if isinstance(reason, str) else None


def summarize_report(
    observations: Iterable[Observation], *, start: datetime | None = None,
    end: datetime | None = None, scope: str = "all",
    work_areas: Iterable[str] = (), include_unassigned: bool = False,
    generated_by: dict[str, str], generated_at: datetime | None = None,
) -> dict[str, Any]:
    """Build one deterministic, filter-scoped payload shared by JSON and PDF."""
    start, end = validate_recurrence_window(start, end)
    if scope not in {"all", "selected"}:
        raise ValueError("scope must be all or selected")
    names = tuple(sorted(set(work_areas)))
    if any(not name or len(name) > 255 or _named_work_area(name) != name for name in names):
        raise ValueError("work_area values must be trimmed named areas of at most 255 characters")
    if scope == "all" and (names or include_unassigned):
        raise ValueError("work_area and include_unassigned require scope=selected")
    if scope == "selected" and not names and not include_unassigned:
        raise ValueError("Select at least one named work area or include unassigned observations")

    selected = []
    for observation in observations:
        if start is not None and observation.observed_at < start:
            continue
        if end is not None and observation.observed_at >= end:
            continue
        area = _named_work_area(observation.work_area)
        if scope == "selected" and not (area in names or (area is None and include_unassigned)):
            continue
        selected.append(observation)
    selected.sort(key=lambda item: (item.observed_at, item.observation_id))

    hazards = [
        hazard for observation in selected for hazard in observation.detected_hazards
        if hazard.source_label in SUPPORTED_VIOLATION_LABELS
        and LABEL_TO_HAZARD.get(hazard.source_label) == hazard.hazard_type
        and hazard.observation_id == observation.observation_id
    ]
    hazards.sort(key=lambda item: item.detected_hazard_id)
    analytics = summarize_violation_records(hazards)
    recurrence = summarize_work_area_recurrence(hazards, start=start, end=end)
    observations_by_id = {item.observation_id: item for item in selected}
    hazards_by_id = {item.detected_hazard_id: item for observation in selected for item in observation.detected_hazards}
    # Alert rows can be reachable from both Observation.alerts and a finding's
    # alerts relationship. Deduplicate by persisted primary key before counting.
    alerts_by_id = {}
    for observation in selected:
        for alert in observation.alerts:
            if alert.observation_id == observation.observation_id:
                alerts_by_id[alert.alert_id] = alert
        for hazard in observation.detected_hazards:
            for alert in hazard.alerts:
                # Keep the report scoped by the alert's persisted observation
                # key even if a historical relationship is malformed.
                if alert.observation_id == observation.observation_id:
                    alerts_by_id[alert.alert_id] = alert
    alerts = [alerts_by_id[key] for key in sorted(alerts_by_id)]
    decisions = Counter()
    for observation in selected:
        metadata = observation.raw_metadata or {}
        snapshot = metadata.get("safety_decision") if isinstance(metadata, dict) else None
        outcome = snapshot.get("outcome") if isinstance(snapshot, dict) else None
        decisions[outcome if outcome in {"alert", "warning", "pending", "no_alert"} else "unavailable"] += 1

    findings = []
    assessment_status_counts = Counter()
    validated_finding_risk_distribution = {level: 0 for level in ("Low", "Moderate", "High", "Critical")}
    for hazard in hazards:
        assessment = _latest_assessment(hazard)
        assessment_result = latest_assessment_result(hazard)
        assessment_status = assessment_result["status"]
        assessment_status_counts[assessment_status] += 1
        if assessment_status == "completed":
            validated_finding_risk_distribution[assessment_result["risk_band"]] += 1
        related_alert_ids = {
            alert.alert_id for alert in hazard.alerts
            if alert.detected_hazard_id == hazard.detected_hazard_id
            and alert.observation_id == hazard.observation_id
        }
        related_alerts = [alerts_by_id[alert_id] for alert_id in sorted(related_alert_ids) if alert_id in alerts_by_id]
        metadata = hazard.observation.raw_metadata or {}
        snapshot = metadata.get("safety_decision") if isinstance(metadata, dict) else None
        related_alert_references = []
        for alert in related_alerts:
            review_required, reconciliation_reason = _alert_review_state(alert, hazard.observation)
            related_alert_references.append({
                "alert_id": alert.alert_id,
                "status": alert.status,
                "risk_band": alert.risk_band,
                "assessment_id": alert.assessment_id,
                "created_at": alert.created_at,
                "acknowledged_at": alert.acknowledged_at,
                "resolved_at": alert.resolved_at,
                "dismissed_at": alert.dismissed_at,
                "review_required": review_required,
                "reconciliation_reason": reconciliation_reason,
            })
        findings.append({
            "observation_id": hazard.observation_id,
            "observed_at": hazard.observation.observed_at,
            "work_area": _named_work_area(hazard.observation.work_area) or UNASSIGNED,
            "detected_hazard_id": hazard.detected_hazard_id,
            "hazard_type": hazard.hazard_type,
            "detection_confidence": float(hazard.detection_confidence) if hazard.detection_confidence is not None else None,
            "assessment_status": assessment_status,
            "latest_assessment_id": assessment.assessment_id if assessment else None,
            "latest_assessment_version": assessment.assessment_version if assessment else None,
            "risk_score": assessment_result["risk_score"],
            "risk_band": assessment_result["risk_band"],
            "safety_decision": snapshot.get("outcome") if isinstance(snapshot, dict) else "unavailable",
            "alert_status": related_alerts[0].status if related_alerts else None,
            "related_alerts": related_alert_references,
        })
    finding_counts = Counter(hazard.hazard_type for hazard in hazards)
    area_by_name = {
        _named_work_area(observation.work_area) or UNASSIGNED: {
            "work_area": _named_work_area(observation.work_area) or UNASSIGNED,
            "violation_count": 0, "most_common_violation": None,
        }
        for observation in selected
    }
    for area in analytics.violations_by_work_area:
        name = UNASSIGNED if area.work_area == "Unspecified" else area.work_area
        area_by_name[name] = {
            "work_area": name, "violation_count": area.violation_count,
            "most_common_violation": area.most_common_violation.violation_type if area.most_common_violation else None,
        }
    area_metrics = [area_by_name[name] for name in sorted(area_by_name)]
    highest_count = max(
        (area["violation_count"] for area in area_metrics if area["work_area"] != UNASSIGNED),
        default=0,
    )
    status_counts = Counter(alert.status for alert in alerts)
    alerts_by_observation: dict[str, list[Alert]] = {}
    for alert in alerts:
        alerts_by_observation.setdefault(alert.observation_id, []).append(alert)
    case_status_counts = Counter({state: 0 for state in ("open", "acknowledged", "resolved", "dismissed", "mixed_closed")})
    case_rows = []
    review_required_case_count = 0
    for observation_id, case_alerts in alerts_by_observation.items():
        case_observation = observations_by_id.get(observation_id)
        if case_observation is None:
            continue
        ordered_alerts = sorted(case_alerts, key=lambda item: (item.created_at, item.alert_id))
        derived_status = case_status(ordered_alerts)
        case_status_counts[derived_status] += 1
        unresolved_count = sum(alert.status in {"open", "acknowledged"} for alert in ordered_alerts)
        review_required = any(_alert_review_state(alert, case_observation)[0] for alert in ordered_alerts)
        review_required_case_count += int(review_required)
        case_rows.append({
            "case_id": f"observation:{observation_id}",
            "observation_id": observation_id,
            "observed_at": case_observation.observed_at,
            "work_area": _named_work_area(case_observation.work_area),
            "case_status": derived_status,
            "alert_count": len(ordered_alerts),
            "unresolved_alert_count": unresolved_count,
            "review_required": review_required,
            "alert_ids": [alert.alert_id for alert in ordered_alerts],
        })
    case_rows.sort(key=lambda item: (item["observed_at"], item["observation_id"]))
    unresolved_individual_alert_count = sum(alert.status in {"open", "acknowledged"} for alert in alerts)
    observation_risk_distribution = {key: 0 for key in (*validated_finding_risk_distribution, "pending", "incomplete", "no_supported_findings")}
    observation_risk_summaries = {}
    for observation in selected:
        risk_summary = overall_risk_summary(observation)
        if risk_summary["overall_risk_band"]:
            band = risk_summary["overall_risk_band"]
        else:
            band = risk_summary["overall_risk_status"]
        observation_risk_distribution[band] += 1
        observation_risk_summaries[observation.observation_id] = risk_summary
    alert_rows = [
        {
            "alert_id": alert.alert_id,
            "observation_id": alert.observation_id,
            "work_area": _named_work_area(observations_by_id[alert.observation_id].work_area) or UNASSIGNED,
            "detected_hazard_id": alert.detected_hazard_id,
            "assessment_id": alert.assessment_id,
            "hazard_type": hazards_by_id[alert.detected_hazard_id].hazard_type if alert.detected_hazard_id in hazards_by_id else None,
            "risk_band": alert.risk_band,
            "status": alert.status,
            "created_at": alert.created_at,
            "acknowledged_at": alert.acknowledged_at,
            "resolved_at": alert.resolved_at,
            "dismissed_at": alert.dismissed_at,
            "review_required": _alert_review_state(alert, observations_by_id[alert.observation_id])[0],
            "reconciliation_reason": _alert_review_state(alert, observations_by_id[alert.observation_id])[1],
        }
        for alert in alerts
    ]
    observation_references = [
        {
            "observation_id": observation.observation_id,
            "observed_at": observation.observed_at,
            "work_area": _named_work_area(observation.work_area) or UNASSIGNED,
            "overall_risk": observation_risk_summaries[observation.observation_id],
            "evidence": _evidence_availability(observation),
        }
        for observation in selected
    ]
    evidence_summary = {
        "observations_with_original_evidence": sum(item["evidence"]["original_available"] for item in observation_references),
        "observations_with_annotated_evidence": sum(item["evidence"]["annotated_available"] for item in observation_references),
    }
    area_rows = [{
        "work_area": area.work_area,
        "supported_hazard_finding_rows": area.violation_count,
        "distinct_observations": area.observation_count,
        "valid_latest_completed_assessments": area.valid_latest_completed_assessment_count,
        "pending_latest_assessments": area.pending_latest_assessment_count,
        "incomplete_latest_assessments": area.incomplete_latest_assessment_count,
        "overall_observation_risk_distribution": dict(area.overall_observation_risk_distribution),
        "provisional_observations": area.provisional_observation_count,
        "individual_alert_count": area.individual_alert_count,
        "alert_status_counts": dict(area.alert_status_counts),
        "unresolved_individual_alert_count": area.unresolved_individual_alert_count,
        "safety_case_count": area.safety_case_count,
    } for area in analytics.violations_by_work_area]
    return {
        "generated_at": generated_at or datetime.now(timezone.utc),
        "generated_by": generated_by,
        "scope": {
            "window_start": start, "window_end": end,
            "all_work_areas": scope == "all", "work_areas": list(names),
            "include_unassigned": scope == "all" or include_unassigned,
        },
        "summary": {
            "total_observations": len(selected),
            "supported_ppe_findings": len(hazards),
            # Retain the legacy key for compatibility. It has always counted
            # all alert rows; new clients should use the explicit names below.
            "actionable_alerts": len(alerts),
            "individual_alert_count": len(alerts),
            "unresolved_individual_alert_count": unresolved_individual_alert_count,
            "safety_case_count": len(case_rows),
            "unresolved_safety_case_count": sum(row["case_status"] in {"open", "acknowledged"} for row in case_rows),
            "warnings": decisions["warning"],
            "pending_assessments": sum(
                latest_assessment_result(hazard)["status"] == "pending" for hazard in hazards
            ),
            "incomplete_assessments": assessment_status_counts["incomplete"],
            "missing_assessments": assessment_status_counts["missing"],
            "provisional_observations": sum(item["overall_risk_provisional"] for item in observation_risk_summaries.values()),
            "resolved_alerts": status_counts["resolved"],
        },
        "decision_counts": {key: decisions[key] for key in ("alert", "warning", "pending", "no_alert", "unavailable")},
        "risk_distribution": {key: analytics.risk_level_distribution[key] for key in RISK_LEVELS},
        "validated_finding_risk_distribution": validated_finding_risk_distribution,
        "assessment_status_counts": {
            "completed": assessment_status_counts["completed"],
            "pending": assessment_status_counts["pending"],
            "incomplete": assessment_status_counts["incomplete"],
            "missing": assessment_status_counts["missing"],
        },
        "overall_observation_risk": {
            "risk_distribution": observation_risk_distribution,
            "provisional_observation_count": sum(item["overall_risk_provisional"] for item in observation_risk_summaries.values()),
            "observation_count": len(selected),
        },
        "observation_references": observation_references,
        "evidence_summary": evidence_summary,
        "safety_cases": {
            "unique_case_count": len(case_rows),
            "unresolved_case_count": sum(row["case_status"] in {"open", "acknowledged"} for row in case_rows),
            "review_required_case_count": review_required_case_count,
            "case_status_counts": dict(case_status_counts),
            "cases": case_rows,
        },
        "zone_analytics": {
            "supported_hazard_finding_rows": analytics.total_violations,
            "distinct_observations": analytics.unique_observation_count,
            "valid_latest_completed_assessments": analytics.valid_latest_completed_assessment_count,
            "pending_latest_assessments": analytics.pending_latest_assessment_count,
            "incomplete_latest_assessments": analytics.incomplete_latest_assessment_count,
            "legacy_finding_risk_distribution": dict(analytics.risk_level_distribution),
            "overall_observation_risk_distribution": dict(analytics.overall_observation_risk_distribution),
            "provisional_observations": analytics.provisional_observation_count,
            "individual_alert_count": analytics.individual_alert_count,
            "alert_status_counts": dict(analytics.alert_status_counts),
            "unresolved_individual_alert_count": analytics.all_unresolved_alert_count,
            "safety_case_count": analytics.safety_case_count,
            "work_areas": area_rows,
            "metric_units": {
                "supported_hazard_finding_rows": "detected hazard rows",
                "distinct_observations": "unique observations with supported findings",
                "assessments": "latest assessment per supported finding",
                "overall_observation_risk_distribution": "unique observations with supported findings",
                "individual_alert_count": "unique persisted alert IDs",
                "safety_case_count": "unique observation IDs with at least one alert",
            },
        },
        "violation_breakdown": [
            {"hazard_type": name, "count": count}
            for name, count in sorted(finding_counts.items(), key=lambda item: (-item[1], item[0]))
        ],
        "work_areas": area_metrics,
        "highest_violation_work_areas": sorted(
            area["work_area"] for area in area_metrics
            if area["work_area"] != UNASSIGNED and highest_count and area["violation_count"] == highest_count
        ),
        "recurrence": [
            {"work_area": group.work_area, "hazard_type": group.hazard_type,
             "observation_count": group.observation_count, "observation_ids": list(group.observation_ids)}
            for group in recurrence.groups if group.is_repeated
        ],
        "repeated_work_area_count": recurrence.repeated_work_area_count,
        "recurrence_analytics": {
            "window_start": recurrence.window_start,
            "window_end": recurrence.window_end,
            "informational_only": True,
            "counting_unit": "distinct persisted observation IDs per supported hazard category and named work area",
            "repeat_threshold_distinct_observations": 2,
            "groups": [
                {
                    "work_area": group.work_area,
                    "hazard_type": group.hazard_type,
                    "observation_count": group.observation_count,
                    "is_repeated": group.is_repeated,
                    "observation_ids": list(group.observation_ids),
                }
                for group in recurrence.groups
            ],
            "work_areas_by_observation_count": [
                {"work_area": item.work_area, "observation_count": item.observation_count,
                 "observation_ids": list(item.observation_ids)}
                for item in recurrence.work_areas_by_observation_count
            ],
            "repeated_work_area_count": recurrence.repeated_work_area_count,
        },
        "alert_status_counts": {key: status_counts[key] for key in ("open", "acknowledged", "resolved", "dismissed")},
        "alerts": alert_rows,
        "findings": findings,
        "disclaimer": REPORT_DISCLAIMER,
    }


def get_safety_report(session: Session, **options: Any) -> dict[str, Any]:
    """Load persisted lineage once and apply the same filters to every metric."""
    records = session.execute(
        select(Observation).order_by(Observation.observed_at, Observation.observation_id)
        .options(
            selectinload(Observation.detected_hazards).selectinload(DetectedHazardRecord.assessments),
            selectinload(Observation.detected_hazards).selectinload(DetectedHazardRecord.alerts),
            selectinload(Observation.alerts).selectinload(Alert.detected_hazard),
        )
    ).scalars().all()
    return summarize_report(records, **options)


def get_report_pdf_evidence(
    session: Session, report: dict[str, Any], *, max_images: int = 8,
) -> list[dict[str, Any]]:
    """Resolve a deterministic, bounded evidence selection for PDF rendering.

    The JSON contract contains only availability flags. Paths are resolved here
    from persisted observation IDs and metadata, never from request values.
    Newest eligible observations are selected first, at most four observations
    and eight images, preferring annotated evidence before original evidence.
    """
    if max_images <= 0:
        return []
    references = [
        item for item in report.get("observation_references", [])
        if item.get("evidence", {}).get("original_available")
        or item.get("evidence", {}).get("annotated_available")
    ]
    def selection_key(item: dict[str, Any]):
        observed_at = item.get("observed_at")
        if isinstance(observed_at, str):
            try:
                observed_at = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
            except ValueError:
                observed_at = None
        if not isinstance(observed_at, datetime):
            observed_at = datetime.min.replace(tzinfo=timezone.utc)
        elif observed_at.tzinfo is None:
            observed_at = observed_at.replace(tzinfo=timezone.utc)
        else:
            observed_at = observed_at.astimezone(timezone.utc)
        return observed_at, str(item.get("observation_id", ""))

    references.sort(
        key=selection_key,
        reverse=True,
    )
    selected = references[: min(4, max_images)]
    observation_ids = [item["observation_id"] for item in selected]
    if not observation_ids:
        return []
    records = session.execute(
        select(Observation).where(Observation.observation_id.in_(observation_ids))
    ).scalars().all()
    records_by_id = {record.observation_id: record for record in records}
    findings_by_observation: dict[str, list[str]] = {}
    for finding in report.get("findings", []):
        findings_by_observation.setdefault(finding["observation_id"], []).append(finding["hazard_type"])

    evidence: list[dict[str, Any]] = []
    for reference in selected:
        observation = records_by_id.get(reference["observation_id"])
        if observation is None:
            continue
        metadata = observation.raw_metadata if isinstance(observation.raw_metadata, dict) else {}
        image_metadata = metadata.get("image")
        for variant in ("annotated", "original"):
            if not reference["evidence"].get(f"{variant}_available"):
                continue
            try:
                path, _media_type = get_observation_image_path(
                    observation.observation_id, variant, image_metadata
                )
            except (FileNotFoundError, OSError, ValueError):
                continue
            evidence.append({
                "observation_id": observation.observation_id,
                "observed_at": observation.observed_at,
                "work_area": _named_work_area(observation.work_area) or UNASSIGNED,
                "variant": variant,
                "path": path,
                "hazard_types": sorted(set(findings_by_observation.get(observation.observation_id, []))),
                "overall_risk": reference.get("overall_risk", {}),
            })
            if len(evidence) >= max_images:
                return evidence
    return evidence
