"""Read-only assembly of saved SafeSite records for an insurance preview."""

from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal
from typing import Any, Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .assessment_queries import latest_assessment_result, overall_risk_summary
from .compliance import AUTOMATIC_PPE_RULE_IDS, AUTOMATIC_PPE_RULE_VERSION
from .compliance_catalogue import CATALOGUE_VERSION, catalogue_fields
from .compliance_reviews import compliance_review_payload, effective_compliance_outcome
from .db_models import (
    Alert,
    ComplianceEvaluation,
    ComplianceEvaluationResult,
    ComplianceReview,
    DetectedHazardRecord,
    Observation,
)
from .insurance_agent import (
    FinancialInputs,
    InsuranceIncident,
    SeverityEvidence,
    generate_report,
)
from .image_storage import get_observation_image_path
from .safety_cases import case_status


def _review_payload(review: ComplianceReview) -> dict[str, Any]:
    return {
        "review_id": review.review_id,
        "reviewer_user_id": review.reviewer_user_id,
        "decision": review.decision,
        "note": review.note,
        "evidence_reference": review.evidence_reference,
        "created_at": review.created_at,
    }


def _evidence_availability(observation: Observation) -> dict[str, bool]:
    raw_metadata = observation.raw_metadata if isinstance(observation.raw_metadata, dict) else {}
    metadata = raw_metadata.get("image")
    availability: dict[str, bool] = {}
    for variant in ("original", "annotated"):
        try:
            get_observation_image_path(observation.observation_id, variant, metadata)
            availability[f"{variant}_available"] = True
        except (OSError, ValueError):
            availability[f"{variant}_available"] = False
    return availability


def _alert_requires_review(observation: Observation, alert: Alert) -> bool:
    metadata = observation.raw_metadata if isinstance(observation.raw_metadata, dict) else {}
    correction_snapshots = metadata.get("alert_correction_snapshots")
    reconciliation = metadata.get("assessment_reconciliation")
    correction_snapshots = correction_snapshots if isinstance(correction_snapshots, dict) else {}
    reconciliation = reconciliation if isinstance(reconciliation, dict) else {}
    assessment_state = reconciliation.get(str(alert.assessment_id))
    assessment_state = assessment_state if isinstance(assessment_state, dict) else {}
    return bool(correction_snapshots.get(str(alert.alert_id)) or assessment_state.get("review_required", False))


def validate_compliance_evaluation_link(session: Session, observation_id: str | None, evaluation_id: Any) -> ComplianceEvaluation:
    """Validate both anchors; independent database FKs do not enforce this pair."""
    from uuid import UUID

    evaluation = session.get(ComplianceEvaluation, UUID(str(evaluation_id)))
    if evaluation is None or observation_id is None or evaluation.observation_id != observation_id:
        raise ValueError("Compliance evaluation must belong to the Insurance observation")
    return evaluation


def _saved_compliance(session: Session, observation_id: str, evaluation_id: Any = None, *, selected_only: bool = False) -> dict[str, Any]:
    selected = validate_compliance_evaluation_link(session, observation_id, evaluation_id) if evaluation_id is not None else None
    evaluation_query = (select(ComplianceEvaluation)
        .where(ComplianceEvaluation.observation_id == observation_id)
        .order_by(ComplianceEvaluation.evaluated_at.desc(), ComplianceEvaluation.evaluation_id.desc())
        .execution_options(autoflush=False))
    evaluations = session.execute(evaluation_query.limit(1) if selected_only else evaluation_query).scalars().all()
    if not evaluations:
        return {
            "availability": "unavailable",
            "review_status": "unavailable",
            "review_required": True,
            "message": "No saved compliance evaluation exists. No Pass result is inferred.",
            "evaluation_count": 0,
            "latest_evaluation": None,
        }

    evaluation = selected if selected is not None else evaluations[0]
    validate_compliance_evaluation_link(session, observation_id, evaluation.evaluation_id)
    results = session.execute(
        select(ComplianceEvaluationResult)
        .where(ComplianceEvaluationResult.evaluation_id == evaluation.evaluation_id)
        .order_by(ComplianceEvaluationResult.evaluation_result_id)
        .execution_options(autoflush=False)
    ).scalars().all()
    result_ids = [row.evaluation_result_id for row in results]
    reviews = session.execute(
        select(ComplianceReview)
        .where(ComplianceReview.evaluation_result_id.in_(result_ids))
        .order_by(ComplianceReview.created_at, ComplianceReview.review_id)
        .execution_options(autoflush=False)
    ).scalars().all() if result_ids else []
    reviews_by_result: dict[int, list[ComplianceReview]] = {}
    for review in reviews:
        reviews_by_result.setdefault(review.evaluation_result_id, []).append(review)

    result_payload = []
    has_pending_review = False
    for row in results:
        row_reviews = reviews_by_result.get(row.evaluation_result_id, [])
        decoded_history = [compliance_review_payload(item) for item in row_reviews]
        supported = (row.policy_version == AUTOMATIC_PPE_RULE_VERSION and row.rule_id in AUTOMATIC_PPE_RULE_IDS) or row.policy_version == CATALOGUE_VERSION
        snapshot = row.snapshot if isinstance(row.snapshot, dict) else {}
        has_pending_review = has_pending_review or row.review_required
        # Keep the frozen evaluator snapshot; human review remains a separate
        # append-only history and never rewrites this result.
        result_payload.append({
            "evaluation_result_id": row.evaluation_result_id,
            "evaluation_id": str(evaluation.evaluation_id),
            "rule_id": row.rule_id,
            "policy_version": row.policy_version,
            "check_id": row.check_id,
            "result": row.result,
            "review_required": row.review_required,
            "snapshot": row.snapshot,
            "review_history": [_review_payload(item) for item in row_reviews],
            "decoded_review_history": decoded_history,
            "original_automated_outcome": (None if row.policy_version == CATALOGUE_VERSION and not snapshot.get("automatic_assessment_supported")
                                           else snapshot.get("outcome", "UNCERTAIN") if supported else row.result),
            "effective_outcome": (catalogue_fields(snapshot, decoded_history)["effective_outcome"] if row.policy_version == CATALOGUE_VERSION
                                  else effective_compliance_outcome(row.snapshot, decoded_history) if supported else None),
            "interpretation_supported": supported,
            "policy_context": {
                "rule_id": row.rule_id, "policy_version": row.policy_version,
                "work_area": evaluation.work_area, "applicability": snapshot.get("applicability", "unknown"),
            },
            "original_evidence_references": snapshot.get("evidence_references", []),
            "latest_review": decoded_history[-1] if decoded_history else None,
        })

    has_reviews = bool(reviews)
    unreviewed_flagged_result = any(
        row.review_required and not reviews_by_result.get(row.evaluation_result_id)
        for row in results
    )
    more_evidence_requested = any(
        (bool(item["review_history"]) and item["effective_outcome"] == "UNCERTAIN" if item["interpretation_supported"] else
         bool(item["review_history"]) and item["review_history"][-1]["decision"] == "more_evidence")
        for item in result_payload
    )
    unresolved_supported_result = any(item["effective_outcome"] == "UNCERTAIN" for item in result_payload)
    return {
        "availability": "saved_with_human_reviews" if has_reviews else "saved_unreviewed",
        "review_required": unresolved_supported_result or unreviewed_flagged_result or more_evidence_requested or (
            evaluation.evaluation_status == "needs_review" and not has_reviews
        ),
        "evaluator_flagged_review_required": has_pending_review,
        "review_status": "more_evidence_requested" if more_evidence_requested else (
            "recorded" if has_reviews else "required" if has_pending_review else "not_required"
        ),
        "message": (
            "Saved evaluator results are shown unchanged; reviewer decisions are separate history, not a replacement result."
        ),
        "evaluation_count": session.scalar(select(func.count()).select_from(ComplianceEvaluation).where(
            ComplianceEvaluation.observation_id == observation_id)) if selected_only else len(evaluations),
        "latest_evaluation": {
            "evaluation_id": str(evaluation.evaluation_id),
            "observation_id": evaluation.observation_id,
            "work_area": evaluation.work_area,
            "policy_version": evaluation.policy_version,
            "evaluation_status": evaluation.evaluation_status,
            "evaluated_at": evaluation.evaluated_at,
            "created_by_user_id": evaluation.created_by_user_id,
            "event_snapshot": evaluation.event_snapshot,
            "results": result_payload,
        },
    }


def read_saved_compliance(session: Session, observation_id: str, evaluation_id: Any = None) -> dict[str, Any]:
    """Shared read-only saved interpretation; never create an Insurance preview."""
    return _saved_compliance(session, observation_id, evaluation_id, selected_only=True)


def _hazard_payload(hazard: DetectedHazardRecord) -> dict[str, Any]:
    assessments = sorted(hazard.assessments or [], key=lambda item: (item.assessment_version, item.assessment_id))
    latest = max(assessments, key=lambda item: item.assessment_version, default=None)
    effective = latest_assessment_result(hazard)
    return {
        "detected_hazard_id": hazard.detected_hazard_id,
        "observation_id": hazard.observation_id,
        "hazard_type": hazard.hazard_type,
        "source_label": hazard.source_label,
        "detection_confidence": float(hazard.detection_confidence) if hazard.detection_confidence is not None else None,
        "detected_at": hazard.detected_at,
        "detector_name": hazard.detector_name,
        "detector_version": hazard.detector_version,
        "evidence_reference": {
            "kind": "detected_hazard",
            "observation_id": hazard.observation_id,
            "detected_hazard_id": hazard.detected_hazard_id,
            "evidence_available": isinstance(hazard.evidence, dict) and bool(hazard.evidence),
        },
        "assessment_history": [
            {
                "assessment_id": item.assessment_id,
                "assessment_version": item.assessment_version,
                "status": item.status,
                "severity": item.severity,
                "likelihood": item.likelihood,
                "exposure": item.exposure,
                "risk_score": item.risk_score,
                "stored_risk_band": item.risk_band,
                "scoring_rule_version": item.scoring_rule_version,
                "assessed_at": item.assessed_at,
                "is_latest": item is latest,
            }
            for item in assessments
        ],
        "latest_effective_assessment": {
            "status": effective["status"],
            "risk_score": effective["risk_score"],
            "risk_band": effective["risk_band"],
            "completed_status": effective["completed_status"],
        },
    }


def build_insurance_observation_preview(
    session: Session,
    *,
    observation_id: str,
    incident_id: str,
    severity_evidence: Iterable[SeverityEvidence],
    financials: FinancialInputs,
    incident_occurred_at: Any = None,
    evidence_availability: dict[str, bool] | None = None,
    compliance_evaluation_id: Any = None,
) -> dict[str, Any] | None:
    """Read saved context and return a transient, non-persistent report preview."""

    observation = session.execute(
        select(Observation)
        .where(Observation.observation_id == observation_id)
        .options(selectinload(Observation.detected_hazards).selectinload(DetectedHazardRecord.assessments))
        .execution_options(autoflush=False)
    ).scalar_one_or_none()
    if observation is None:
        return None
    if evidence_availability is None:
        evidence_availability = _evidence_availability(observation)

    alerts = session.execute(
        select(Alert).where(Alert.observation_id == observation_id).order_by(Alert.alert_id)
        .execution_options(autoflush=False)
    ).scalars().all()
    compliance_selection = "explicit_evaluation" if compliance_evaluation_id is not None else "latest_saved_evaluation"
    saved_compliance = _saved_compliance(session, observation_id, compliance_evaluation_id)
    latest_evaluation = saved_compliance["latest_evaluation"]
    compliance_evaluation_id = latest_evaluation["evaluation_id"] if latest_evaluation else None
    source_references: list[dict[str, Any]] = [
        {"kind": "observation", "observation_id": observation.observation_id},
        {
            "kind": "image_evidence",
            "observation_id": observation.observation_id,
            "original_available": bool((evidence_availability or {}).get("original_available")),
            "annotated_available": bool((evidence_availability or {}).get("annotated_available")),
        },
    ]
    findings = [_hazard_payload(hazard) for hazard in observation.detected_hazards]
    for finding in findings:
        source_references.append(finding["evidence_reference"])
        for assessment in finding["assessment_history"]:
            source_references.append({
                "kind": "risk_assessment",
                "observation_id": observation.observation_id,
                "detected_hazard_id": finding["detected_hazard_id"],
                "assessment_id": assessment["assessment_id"],
                "assessment_version": assessment["assessment_version"],
            })

    alert_payload = [
        {
            "alert_id": alert.alert_id,
            "observation_id": alert.observation_id,
            "detected_hazard_id": alert.detected_hazard_id,
            "assessment_id": alert.assessment_id,
            "recommendation_id": alert.recommendation_id,
            "alert_type": alert.alert_type,
            "risk_band": alert.risk_band,
            "status": alert.status,
            "created_at": alert.created_at,
            "acknowledged_at": alert.acknowledged_at,
            "resolved_at": alert.resolved_at,
            "dismissed_at": alert.dismissed_at,
            "review_required": _alert_requires_review(observation, alert),
        }
        for alert in alerts
    ]
    for alert in alert_payload:
        source_references.append({
            "kind": "alert",
            "observation_id": alert["observation_id"],
            "alert_id": alert["alert_id"],
        })

    if latest_evaluation:
        source_references.append({
            "kind": "saved_compliance_evaluation",
            "observation_id": observation.observation_id,
            "evaluation_id": latest_evaluation["evaluation_id"],
            "policy_version": latest_evaluation["policy_version"],
        })
        for result in latest_evaluation["results"]:
            source_references.append({
                "kind": "saved_compliance_result",
                "evaluation_id": latest_evaluation["evaluation_id"],
                "evaluation_result_id": result["evaluation_result_id"],
                "rule_id": result["rule_id"],
                "policy_version": result["policy_version"],
            })
            for review in result["review_history"]:
                source_references.append({
                    "kind": "saved_compliance_review",
                    "evaluation_result_id": result["evaluation_result_id"],
                    "review_id": review["review_id"],
                    "evidence_reference": review["evidence_reference"],
                })

    severity_items = tuple(severity_evidence)
    for item in severity_items:
        source_references.append({"kind": "caller_injury_statement", "source_reference": item.reference})
    if financials.source_reference:
        source_references.append({
            "kind": "caller_financial_input",
            "source_reference": financials.source_reference,
            "basis": financials.basis,
            "currency": financials.currency,
        })

    incident = InsuranceIncident(
        incident_id=incident_id,
        observation_id=observation.observation_id,
        alert_ids=tuple(alert.alert_id for alert in alerts),
        compliance_evaluation_id=compliance_evaluation_id,
        evidence_references=tuple(
            f"{reference['kind']}:{reference.get('observation_id') or reference.get('evaluation_id')}:{reference.get('alert_id') or reference.get('detected_hazard_id') or reference.get('assessment_id') or reference.get('evaluation_result_id') or ''}"
            for reference in source_references
        ),
        occurred_at=incident_occurred_at,
        severity_evidence=severity_items,
        financials=financials,
    )
    report = asdict(generate_report(incident))
    risk_summary = overall_risk_summary(observation)
    case = None
    if alerts:
        case = {
            "case_id": f"observation:{observation.observation_id}",
            "observation_id": observation.observation_id,
            "case_status": case_status(alerts),
            "alert_count": len(alerts),
            "unresolved_alert_count": sum(item.status in {"open", "acknowledged"} for item in alerts),
        }

    return {
        "preview_only": True,
        "persisted": False,
        "observation": {
            "observation_id": observation.observation_id,
            "observed_at": observation.observed_at,
            "work_area": observation.work_area,
            "overall_risk": risk_summary,
            "findings": findings,
        },
        "alerts": alert_payload,
        "safety_case": case,
        "evidence": {
            "original_available": bool((evidence_availability or {}).get("original_available")),
            "annotated_available": bool((evidence_availability or {}).get("annotated_available")),
            "references": [item for item in source_references if item["kind"] == "image_evidence"],
        },
        "compliance": saved_compliance,
        "insurance_report": report,
        "source_references": source_references,
        "provenance": {
            "incident_id_source": "explicit_request_input",
            "incident_timestamp_source": "explicit_request_input" if incident_occurred_at else "not_supplied",
            "injury_severity_source": "explicit_request_evidence_unverified",
            "financial_input_source": financials.source_reference,
            "financial_basis": financials.basis,
            "saved_compliance_is_recomputed": False,
            "compliance_interpretation_version": "saved-compliance-review-v1",
            "compliance_selection": compliance_selection,
            "compliance_context": "source_state_at_assembly",
            "database_writes_performed": False,
        },
    }


def decimal_to_string(value: Any) -> Any:
    """Convert money values to exact JSON strings without float rounding."""
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dict):
        return {key: decimal_to_string(item) for key, item in value.items()}
    if isinstance(value, list):
        return [decimal_to_string(item) for item in value]
    if isinstance(value, tuple):
        return [decimal_to_string(item) for item in value]
    return value


def build_unlinked_insurance_draft_preview(
    *,
    incident_id: str,
    severity_evidence: Iterable[SeverityEvidence],
    financials: FinancialInputs,
    incident_occurred_at: Any = None,
) -> dict[str, Any]:
    """Preview explicit draft facts when there is no saved observation anchor."""

    severity_items = tuple(severity_evidence)
    source_references: list[dict[str, Any]] = [
        {"kind": "caller_injury_statement", "source_reference": item.reference}
        for item in severity_items
    ]
    if financials.source_reference:
        source_references.append({
            "kind": "caller_financial_input",
            "source_reference": financials.source_reference,
            "basis": financials.basis,
            "currency": financials.currency,
        })
    incident = InsuranceIncident(
        incident_id=incident_id,
        occurred_at=incident_occurred_at,
        severity_evidence=severity_items,
        financials=financials,
    )
    return {
        "preview_only": True,
        "persisted": False,
        "observation": None,
        "alerts": [],
        "safety_case": None,
        "evidence": {"original_available": False, "annotated_available": False, "references": []},
        "compliance": {
            "availability": "unavailable",
            "review_status": "unavailable",
            "review_required": True,
            "message": "No linked observation exists; safety and compliance evidence is unavailable.",
            "evaluation_count": 0,
            "latest_evaluation": None,
        },
        "insurance_report": decimal_to_string(asdict(generate_report(incident))),
        "source_references": source_references,
        "provenance": {
            "incident_id_source": "persisted_draft_identifier",
            "incident_timestamp_source": "persisted_draft_input" if incident_occurred_at else "not_supplied",
            "injury_severity_source": "explicit_unverified_draft_input",
            "financial_input_source": financials.source_reference,
            "financial_basis": financials.basis,
            "saved_compliance_is_recomputed": False,
            "database_writes_performed": False,
        },
    }
