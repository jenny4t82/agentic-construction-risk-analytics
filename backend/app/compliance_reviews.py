"""Canonical saved Compliance review decoding and effective outcomes."""

import json
from typing import Any

from .db_models import ComplianceReview


INSPECTION_NOTE_PREFIX = "SAFE_SITE_INSPECTION_V1:"


def compliance_review_payload(review: ComplianceReview) -> dict[str, Any]:
    review_kind = "decision"
    inspection_result = None
    inspection_context = None
    compliance_status = None
    note = review.note
    if isinstance(note, str) and note.startswith(INSPECTION_NOTE_PREFIX):
        try:
            record = json.loads(note[len(INSPECTION_NOTE_PREFIX):])
            if isinstance(record, dict) and record.get("kind") in {"positive_inspection", "manual_assessment"}:
                review_kind = record["kind"]
                inspection_result = record.get("inspection_result")
                compliance_status = record.get("compliance_status")
                inspection_context = {key: record.get(key) for key in ("observation_id", "work_area", "rule_id", "policy_version")}
                note = record.get("note", "")
        except (TypeError, ValueError):
            pass
    return {
        "review_id": review.review_id, "evaluation_result_id": review.evaluation_result_id,
        "reviewer_user_id": review.reviewer_user_id, "decision": review.decision,
        "review_kind": review_kind, "inspection_result": inspection_result,
        "compliance_status": compliance_status,
        "inspection_context": inspection_context, "note": note,
        "evidence_reference": review.evidence_reference, "created_at": review.created_at,
    }


def effective_compliance_outcome(snapshot: Any, history: list[dict[str, Any]]) -> str:
    original = snapshot.get("outcome", "UNCERTAIN") if isinstance(snapshot, dict) else "UNCERTAIN"
    if not history:
        return original
    latest = history[-1]
    if latest.get("review_kind") == "positive_inspection":
        if latest.get("inspection_result") == "observed_absent":
            return "NON_COMPLIANT" if isinstance(snapshot, dict) and snapshot.get("applicability") == "verified_applicable" else "UNCERTAIN"
        if latest.get("inspection_result") == "confirmed_present":
            supported = (
                isinstance(snapshot, dict)
                and snapshot.get("applicability") == "verified_applicable"
                and bool(latest.get("evidence_reference"))
            )
            return "COMPLIANT" if supported else "UNCERTAIN"
        return "UNCERTAIN"
    if latest.get("decision") == "approved":
        return "NON_COMPLIANT"
    return "UNCERTAIN"
