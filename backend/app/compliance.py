"""Read-only, explainable Milestone 3 policy checklist previews.

This module intentionally contains no persistence, inference, or network logic.
The policy examples are project-defined demonstrations, not regulatory advice.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from math import isfinite
from typing import Any, Literal, Mapping, Sequence


POLICY_VERSION = "milestone3-policy-demo-v3"
DEMO_PPE_VERSION = "project-demo-ppe-v1"
DEMO_PPE_RULE_IDS = ("C001", "C003", "C004")
DEMO_PPE_REVIEW_CONFIDENCE = 0.5
AUTOMATIC_PPE_RULE_IDS = ("C001", "C003", "C004")
AUTOMATIC_PPE_RULE_VERSION = "safesite-ppe-check-v1"
ChecklistResult = Literal["Pass", "Violation", "Needs Review", "Not Applicable"]


@dataclass(frozen=True)
class PolicyRule:
    rule_id: str
    name: str
    requirement: str
    related_hazard_type: str | None
    explicit_model_label: str | None
    required_components: tuple[str, ...] | None
    evaluation_method: str
    applicable_conditions: str = ""
    evidence_expectations: str = ""
    positive_inspection_field: str | None = None
    category: str = "PPE"
    automatic_assessment_supported: bool = False
    manual_inspection_required: bool = True


POLICY_CATALOG: tuple[PolicyRule, ...] = (
    PolicyRule(
        rule_id="C001",
        name="Helmet Requirement",
        requirement="Helmet required in designated work zones",
        related_hazard_type="missing_safety_helmet",
        explicit_model_label="no_helmet",
        required_components=None,
        evaluation_method="Explicit violation evidence plus verified policy applicability",
        applicable_conditions="A named work area must have an explicit C001 applicability entry in the supplied policy context.",
        evidence_expectations="Violation: an explicit no_helmet finding. Pass: an explicit authorized positive helmet inspection. Missing detection alone is not proof of compliance.",
        positive_inspection_field="helmet_present",
        category="Head protection",
        automatic_assessment_supported=True,
    ),
    PolicyRule(
        rule_id="C002",
        name="PPE Kit Requirement",
        requirement="PPE kit required in designated work zones",
        related_hazard_type=None,
        explicit_model_label=None,
        required_components=None,
        evaluation_method="Manual policy review; an explicit component list and component-level inspection are required",
        applicable_conditions="A named work area must have an explicit C002 applicability entry; policy requirements remain incomplete.",
        evidence_expectations="The required PPE kit components are undefined, so the evaluator requires human review when the rule applies or applicability is unknown.",
        category="PPE kit",
    ),
    PolicyRule(
        rule_id="C003",
        name="Safety Vest Requirement",
        requirement="High-visibility safety vest required in designated work zones",
        related_hazard_type="missing_safety_vest",
        explicit_model_label="no_vest",
        required_components=None,
        evaluation_method="Explicit normalized vest-violation finding plus verified policy applicability",
        applicable_conditions="A named work area must have an explicit C003 applicability entry in the supplied policy context.",
        evidence_expectations="Violation: an explicit no_vest finding. Pass: an explicit authorized positive vest inspection. Missing detection alone is not proof of compliance.",
        positive_inspection_field="safety_vest_present",
        category="High-visibility clothing",
        automatic_assessment_supported=True,
    ),
    PolicyRule(
        rule_id="C004",
        name="Face Mask Requirement",
        requirement="Protective face mask required in designated work zones",
        related_hazard_type="missing_protective_mask",
        explicit_model_label="no_mask",
        required_components=None,
        evaluation_method="Explicit normalized mask-violation finding plus verified policy applicability",
        applicable_conditions="A named work area must have an explicit C004 applicability entry in the supplied policy context.",
        evidence_expectations="Violation: an explicit no_mask finding. Pass: an explicit authorized positive face-mask inspection. Missing detection alone is not proof of compliance.",
        positive_inspection_field="face_mask_present",
        category="Respiratory protection",
        automatic_assessment_supported=True,
    ),
    PolicyRule("C005", "Eye Protection / Goggles", "Eye protection may be required for designated tasks or work areas", None, None, None, "Manual inspection required; no goggles class is produced by the configured detector", "Requires a verified work-area policy assignment and task-specific applicability.", "A competent human inspection and a referenced project policy are required; no detector output is available.", category="Eye protection"),
    PolicyRule("C006", "Protective Gloves", "Protective gloves may be required for designated tasks or work areas", None, None, None, "Manual inspection required; gloves are not produced by the configured detector", "Requires a verified work-area policy assignment and task-specific applicability.", "A competent human inspection and a referenced project policy are required; no detector output is available.", category="Hand protection"),
    PolicyRule("C007", "Safety Footwear", "Safety footwear may be required for designated tasks or work areas", None, None, None, "Manual inspection required; footwear is not produced by the configured detector", "Requires a verified work-area policy assignment and task-specific applicability.", "A competent human inspection and a referenced project policy are required; no detector output is available.", category="Foot protection"),
    PolicyRule("C008", "Fall Protection / Harness", "Fall-protection equipment may be required for designated work at height", None, None, None, "Manual inspection required; harness use is not assessed by the configured detector", "Requires a verified work-area/task policy assignment.", "A competent inspection of the work-at-height controls and referenced project policy are required.", category="Fall protection"),
    PolicyRule("C009", "Scaffolding and Platform Inspection", "Scaffolds and work platforms require a documented project inspection", None, None, None, "Manual inspection and inspection-record review required", "Applies only where the project identifies a scaffold or platform subject to inspection.", "Inspection record, inspection date, scope, and authorized inspector evidence are required.", category="Work equipment"),
    PolicyRule("C010", "Restricted Zone Access", "Access to designated restricted zones must follow the project access controls", None, None, None, "Manual access-control review required; no identity or access system is connected", "Requires a verified restricted-zone designation and project access policy.", "Current zone designation and access-control evidence are required; no worker identity is inferred.", category="Access control"),
    PolicyRule("C011", "Emergency Access Clearance", "Designated emergency routes and access points must remain clear", None, None, None, "Manual inspection required; obstruction recognition is not configured", "Requires a verified designation of emergency routes or access points.", "A dated human inspection of the designated route or access point is required.", category="Emergency readiness"),
    PolicyRule("C012", "Safety Procedures and Training", "Required project safety procedures and training must be documented", None, None, None, "Manual document review required; no worker identity or training system is connected", "Requires a verified project procedure and role/task-specific training requirement.", "Current approved procedure and attributable training records are required; no identity or legal certification is inferred.", category="Training and procedures"),
)
_RULES = {rule.rule_id: rule for rule in POLICY_CATALOG}


def policy_catalog() -> list[dict[str, Any]]:
    """Return JSON-safe policy definitions with the stable version attached."""
    return [
        {
            "rule_id": rule.rule_id,
            "name": rule.name,
            "category": rule.category,
            "requirement": rule.requirement,
            "related_hazard_type": rule.related_hazard_type,
            "explicit_model_label": rule.explicit_model_label,
            "required_components": list(rule.required_components) if rule.required_components else None,
            "evaluation_method": rule.evaluation_method,
            "applicable_conditions": rule.applicable_conditions,
            "evidence_expectations": rule.evidence_expectations,
            "automatic_assessment_supported": rule.automatic_assessment_supported,
            "manual_inspection_required": rule.manual_inspection_required,
            "policy_version": POLICY_VERSION,
            # Project examples are not regulatory advice. Applicability must be
            # configured and verified before it can influence a result.
            "operational": False,
        }
        for rule in POLICY_CATALOG
    ]


def observation_to_event(
    observation: Any,
    alerts: Sequence[Any] = (),
    *,
    evidence_availability: Mapping[str, bool] | None = None,
) -> dict[str, Any]:
    """Create the preview event from persisted ORM objects without image paths."""
    observation_id = getattr(observation, "observation_id", None)
    if not isinstance(observation_id, str) or not observation_id.strip():
        raise ValueError("event must contain a non-empty observation_id")

    alerts_by_hazard: dict[int, list[dict[str, Any]]] = {}
    assessment_to_hazard: dict[int, int] = {}
    for hazard in getattr(observation, "detected_hazards", ()) or ():
        hazard_id = getattr(hazard, "detected_hazard_id", None)
        if isinstance(hazard_id, int):
            for assessment in getattr(hazard, "assessments", ()) or ():
                assessment_id = getattr(assessment, "assessment_id", None)
                if isinstance(assessment_id, int):
                    assessment_to_hazard[assessment_id] = hazard_id
    for alert in alerts:
        hazard_id = getattr(alert, "detected_hazard_id", None)
        if not isinstance(hazard_id, int):
            hazard_id = assessment_to_hazard.get(getattr(alert, "assessment_id", None))
        if isinstance(hazard_id, int):
            alerts_by_hazard.setdefault(hazard_id, []).append(
                {"alert_id": getattr(alert, "alert_id", None), "status": getattr(alert, "status", None)}
            )

    findings: list[dict[str, Any]] = []
    for hazard in getattr(observation, "detected_hazards", ()) or ():
        findings.append(
            {
                "detected_hazard_id": getattr(hazard, "detected_hazard_id", None),
                "hazard_type": getattr(hazard, "hazard_type", None),
                "source_label": getattr(hazard, "source_label", None),
                "detection_confidence": getattr(hazard, "detection_confidence", None),
                "alerts": alerts_by_hazard.get(getattr(hazard, "detected_hazard_id", None), []),
                "assessments": [
                    {"assessment_id": getattr(assessment, "assessment_id", None),
                     "assessment_version": getattr(assessment, "assessment_version", None),
                     "status": getattr(assessment, "status", None)}
                    for assessment in (getattr(hazard, "assessments", ()) or ())
                    if isinstance(getattr(assessment, "assessment_id", None), int)
                ],
            }
        )
    return {
        "observation_id": observation_id,
        "observed_at": getattr(observation, "observed_at", None),
        "work_area": getattr(observation, "work_area", None),
        "findings": findings,
        "alerts": [
            {"alert_id": getattr(alert, "alert_id", None), "status": getattr(alert, "status", None)}
            for alert in alerts
        ],
        "evidence": {
            "original_available": bool((evidence_availability or {}).get("original_available", False)),
            "annotated_available": bool((evidence_availability or {}).get("annotated_available", False)),
        },
    }


def _normalize_alerts(alerts: Any, field_name: str) -> list[dict[str, Any]]:
    if not isinstance(alerts, list):
        raise ValueError(f"{field_name} must be a list")
    normalized: list[dict[str, Any]] = []
    seen: set[int] = set()
    for alert in alerts:
        if not isinstance(alert, Mapping):
            raise ValueError("each related alert must be an object")
        alert_id, status = alert.get("alert_id"), alert.get("status")
        if not isinstance(alert_id, int) or isinstance(alert_id, bool) or alert_id < 1:
            raise ValueError("each related alert requires a positive alert_id")
        if status not in {"open", "acknowledged", "resolved", "dismissed"}:
            raise ValueError("related alert has an unsupported lifecycle status")
        if alert_id not in seen:
            seen.add(alert_id)
            normalized.append({"alert_id": alert_id, "status": status})
    return sorted(normalized, key=lambda item: item["alert_id"])


def _validate_event(event: Mapping[str, Any]) -> tuple[str, str, str | None, list[dict[str, Any]], list[dict[str, Any]], dict[str, bool]]:
    if not isinstance(event, Mapping):
        raise ValueError("event must be an object")
    observation_id = event.get("observation_id")
    if not isinstance(observation_id, str) or not observation_id.strip():
        raise ValueError("event.observation_id must be a non-empty string")
    observed_at = event.get("observed_at")
    if isinstance(observed_at, datetime):
        timestamp = observed_at
    elif isinstance(observed_at, str):
        try:
            timestamp = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
        except ValueError as error:
            raise ValueError("event.observed_at must be an ISO timestamp") from error
    else:
        raise ValueError("event.observed_at must be a timezone-aware timestamp")
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("event.observed_at must include a timezone")
    work_area = event.get("work_area")
    if work_area is not None and not isinstance(work_area, str):
        raise ValueError("event.work_area must be a string or null")
    findings = event.get("findings", [])
    if not isinstance(findings, list):
        raise ValueError("event.findings must be a list")
    seen_ids: set[int] = set()
    normalized: list[dict[str, Any]] = []
    for finding in findings:
        if not isinstance(finding, Mapping):
            raise ValueError("each finding must be an object")
        hazard_id = finding.get("detected_hazard_id")
        hazard_type = finding.get("hazard_type")
        source_label = finding.get("source_label")
        if not isinstance(hazard_id, int) or isinstance(hazard_id, bool) or hazard_id < 1:
            raise ValueError("each finding requires a positive detected_hazard_id")
        if not isinstance(hazard_type, str) or not hazard_type.strip():
            raise ValueError("each finding requires a hazard_type")
        if not isinstance(source_label, str) or not source_label.strip():
            raise ValueError("each finding requires a source_label")
        if hazard_id in seen_ids:
            continue
        seen_ids.add(hazard_id)
        normalized.append({
            "detected_hazard_id": hazard_id,
            "hazard_type": hazard_type,
            "source_label": source_label,
            "alerts": _normalize_alerts(finding.get("alerts", []), "finding.alerts"),
            "assessments": _normalize_assessment_references(finding.get("assessments", [])),
        })
    related_alerts = _normalize_alerts(event.get("alerts", []), "event.alerts")
    evidence = event.get("evidence", {})
    if evidence is None:
        evidence = {}
    if not isinstance(evidence, Mapping):
        raise ValueError("event.evidence must be an object")
    return observation_id.strip(), timestamp.isoformat(), work_area.strip() if isinstance(work_area, str) else None, normalized, related_alerts, {
        "original_available": evidence.get("original_available") is True,
        "annotated_available": evidence.get("annotated_available") is True,
    }


def _normalize_assessment_references(assessments: Any) -> list[dict[str, Any]]:
    if not isinstance(assessments, list):
        raise ValueError("finding.assessments must be a list")
    normalized: list[dict[str, Any]] = []
    seen: set[int] = set()
    for assessment in assessments:
        if not isinstance(assessment, Mapping):
            raise ValueError("each assessment reference must be an object")
        assessment_id = assessment.get("assessment_id")
        version = assessment.get("assessment_version")
        status = assessment.get("status")
        if not isinstance(assessment_id, int) or isinstance(assessment_id, bool) or assessment_id < 1:
            raise ValueError("assessment reference requires a positive assessment_id")
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            raise ValueError("assessment reference requires a positive assessment_version")
        if status not in {"pending", "completed"}:
            raise ValueError("assessment reference has an unsupported status")
        if assessment_id not in seen:
            seen.add(assessment_id)
            normalized.append({"assessment_id": assessment_id, "assessment_version": version, "status": status})
    return sorted(normalized, key=lambda item: (item["assessment_version"], item["assessment_id"]))


def _applicability(rule_id: str, work_area: str | None, site_context: Mapping[str, Any] | None) -> str:
    """Resolve only an explicitly supplied area-to-rule policy mapping."""
    if not work_area or work_area.casefold() in {"unknown", "unspecified", "unassigned work area"}:
        return "unknown"
    if not isinstance(site_context, Mapping):
        return "unknown"
    verified = site_context.get("verified_assignments_by_work_area")
    if isinstance(verified, Mapping):
        normalized_area = " ".join(work_area.split()).casefold()
        assignments = next((value for key, value in verified.items()
                            if isinstance(key, str) and " ".join(key.split()).casefold() == normalized_area), None)
        if not isinstance(assignments, Mapping) or rule_id not in assignments:
            return "unknown"
        entry = assignments[rule_id]
        if not isinstance(entry, Mapping) or entry.get("applicability") not in {"applicable", "not_applicable"}:
            return "unknown"
        return str(entry["applicability"])
    area_rules = site_context.get("rules_by_work_area")
    if not isinstance(area_rules, Mapping):
        return "unknown"
    matching_key = next(
        (key for key in area_rules if isinstance(key, str) and key.strip().casefold() == work_area.casefold()),
        None,
    )
    if matching_key is None:
        return "unknown"
    rules = area_rules[matching_key]
    if not isinstance(rules, (list, tuple, set)) or any(not isinstance(item, str) for item in rules):
        raise ValueError("site_context.rules_by_work_area values must be collections of rule IDs")
    return "applicable" if rule_id in rules else "not_applicable"


def _result_id(observation_id: str, rule_id: str, hazard_id: int | None) -> str:
    identity = f"{POLICY_VERSION}\0{observation_id}\0{rule_id}\0{hazard_id or 'observation'}"
    return "preview:" + sha256(identity.encode("utf-8")).hexdigest()[:24]


def _has_attributed_positive_inspection(manual: Any, field_name: str | None) -> bool:
    return (
        isinstance(manual, Mapping)
        and manual.get("authorized") is True
        and field_name is not None
        and manual.get(field_name) is True
        and isinstance(manual.get("inspection_reference"), str)
        and bool(manual["inspection_reference"].strip())
    )


def check_compliance(
    event: Mapping[str, Any],
    policies: Sequence[PolicyRule] = POLICY_CATALOG,
    site_context: Mapping[str, Any] | None = None,
    *,
    checked_at: datetime | None = None,
    project_demo_ppe: bool = False,
) -> dict[str, Any]:
    """Evaluate checklist rules deterministically; results are never persisted.

    ``site_context`` and ``event.manual_inspection`` are intended for trusted,
    isolated evaluation fixtures. The public API does not accept caller-supplied
    applicability or inspection assertions.
    ``project_demo_ppe`` is an internal, explicit prototype assumption for the
    three PPE rules only. Persisted site-policy evaluations never enable it.
    """
    observation_id, observed_at, work_area, findings, related_alerts, image_evidence = _validate_event(event)
    selected_rules: list[PolicyRule] = []
    for rule in policies:
        if not isinstance(rule, PolicyRule) or rule.rule_id not in _RULES:
            raise ValueError("unsupported policy rule")
        if rule != _RULES[rule.rule_id]:
            raise ValueError("policy definition does not match the versioned catalog")
        selected_rules.append(rule)

    inspected_at = checked_at or datetime.now(timezone.utc)
    if inspected_at.tzinfo is None or inspected_at.utcoffset() is None:
        raise ValueError("checked_at must include a timezone")
    manual = event.get("manual_inspection")
    if manual is not None and not isinstance(manual, Mapping):
        raise ValueError("manual_inspection must be an object")
    results: list[dict[str, Any]] = []

    for rule in selected_rules:
        demo_applies = project_demo_ppe and rule.rule_id in DEMO_PPE_RULE_IDS
        applies = "applicable" if demo_applies else _applicability(rule.rule_id, work_area, site_context)
        assignment = None
        if isinstance(site_context, Mapping):
            verified = site_context.get("verified_assignments_by_work_area")
            if isinstance(verified, Mapping):
                area_key = next((key for key in verified if isinstance(key, str) and work_area
                                 and " ".join(key.split()).casefold() == " ".join(work_area.split()).casefold()), None)
                area_assignments = verified.get(area_key) if area_key is not None else None
                if isinstance(area_assignments, Mapping):
                    candidate = area_assignments.get(rule.rule_id)
                    if isinstance(candidate, Mapping):
                        assignment = candidate
        matching = [
            finding for finding in findings
            if rule.related_hazard_type is not None
            and finding["hazard_type"] == rule.related_hazard_type
            and finding["source_label"] == rule.explicit_model_label
        ]
        # Produce one result per matching supported finding, or one
        # observation-level result when there is no matching finding.
        instances: list[dict[str, Any] | None] = matching if matching else [None]
        if rule.rule_id == "C002":
            instances = [None]

        for finding in instances:
            hazard_id = finding["detected_hazard_id"] if finding else None
            references: list[dict[str, Any]] = [{
                "kind": "observation_evidence",
                "observation_id": observation_id,
                "original_available": image_evidence["original_available"],
                "annotated_available": image_evidence["annotated_available"],
            }]
            if demo_applies:
                references.append({"kind": "project_demo_policy", "policy_version": DEMO_PPE_VERSION,
                                   "assumption": "PPE required for prototype screening; no site or legal verification."})
            if assignment is not None:
                references.append({
                    "kind": "verified_policy_assignment",
                    "assignment_id": assignment.get("assignment_id"),
                    "rule_id": rule.rule_id,
                    "policy_version": rule_version if (rule_version := assignment.get("policy_version")) else POLICY_VERSION,
                    "source_reference": assignment.get("source_reference"),
                    "required_components": assignment.get("required_components"),
                })
            if finding is not None:
                references.append({
                    "kind": "detected_hazard",
                    "observation_id": observation_id,
                    "detected_hazard_id": hazard_id,
                    "hazard_type": finding["hazard_type"],
                    "source_label": finding["source_label"],
                })
                references.extend({
                    "kind": "alert", "observation_id": observation_id,
                    "detected_hazard_id": hazard_id,
                    "alert_id": alert["alert_id"], "status": alert["status"],
                } for alert in finding["alerts"])
                references.extend({
                    "kind": "risk_assessment", "observation_id": observation_id,
                    "detected_hazard_id": hazard_id,
                    "assessment_id": assessment["assessment_id"],
                    "assessment_version": assessment["assessment_version"],
                    "status": assessment["status"],
                } for assessment in finding["assessments"])

            if applies == "not_applicable":
                result: ChecklistResult = "Not Applicable"
                reason = f"The supplied site-policy context confirms {rule.rule_id} does not apply to {work_area}. This is not counted as a Pass."
            elif rule.rule_id == "C002":
                components_by_rule = site_context.get("required_components_by_rule", {}) if isinstance(site_context, Mapping) else {}
                components = assignment.get("required_components") if assignment is not None else (components_by_rule.get("C002") if isinstance(components_by_rule, Mapping) else None)
                inspected_components = manual.get("ppe_components_present") if isinstance(manual, Mapping) else None
                if not isinstance(components, (list, tuple)) or not components or not all(isinstance(item, str) and item.strip() for item in components):
                    result = "Needs Review"
                    reason = "The required PPE kit components have not been explicitly defined; a human policy review is required."
                elif not (isinstance(manual, Mapping) and manual.get("authorized") is True and isinstance(inspected_components, (list, tuple))):
                    result = "Needs Review"
                    reason = "A component-by-component authorized inspection is required for the configured PPE kit."
                else:
                    missing_components = [item for item in components if item not in inspected_components]
                    reference_id = manual.get("inspection_reference")
                    if not isinstance(reference_id, str) or not reference_id.strip():
                        result = "Needs Review"
                        reason = "The component inspection has no attributable inspection reference."
                    elif missing_components:
                        result = "Violation"
                        reason = "The authorized inspection reports missing required PPE components: " + ", ".join(missing_components) + "."
                        references.append({"kind": "manual_inspection_fixture", "reference": reference_id.strip()})
                    else:
                        result = "Pass"
                        reason = "The authorized inspection confirms every explicitly configured PPE kit component is present."
                        references.append({"kind": "manual_inspection_fixture", "reference": reference_id.strip()})
            elif applies != "applicable":
                result = "Needs Review"
                reason = "Policy applicability for this named work area is not established by an authoritative site-policy source."
            elif not rule.automatic_assessment_supported and rule.rule_id != "C002":
                result = "Needs Review"
                reason = "This policy requires a human inspection or document review; the configured detector does not assess it."
            elif finding is not None:
                positive_assertion = (
                    isinstance(manual, Mapping) and manual.get("authorized") is True
                    and rule.positive_inspection_field is not None
                    and manual.get(rule.positive_inspection_field) is True
                )
                if positive_assertion:
                    result = "Needs Review"
                    reason = "A detected violation conflicts with the positive human inspection; reconciliation is required."
                else:
                    result = "Violation"
                    reason = (
                        f"An explicit {rule.explicit_model_label} finding matches {rule.rule_id} under the Project Demo PPE Policy assumption; potential violation, not a verified site decision."
                        if demo_applies else
                        f"An explicit {rule.explicit_model_label} finding is linked to this observation "
                        f"and the supplied policy context confirms {rule.rule_id} applies."
                    )
            elif (
                _has_attributed_positive_inspection(manual, rule.positive_inspection_field)
            ):
                result = "Pass"
                reason = "An authorized positive manual inspection confirms the required PPE is present while the rule applies."
                reference_id = manual.get("inspection_reference")
                if isinstance(reference_id, str) and reference_id.strip():
                    references.append({"kind": "manual_inspection_fixture", "reference": reference_id.strip()})
            else:
                result = "Needs Review"
                reason = (
                    f"No explicit {rule.explicit_model_label or 'PPE'} violation finding was recorded, "
                    "but absence of a violation detection is not proof of compliance; positive inspection is missing."
                )

            review_required = result in {"Needs Review", "Violation"}
            results.append({
                "check_id": _result_id(observation_id, rule.rule_id, hazard_id),
                "observation_id": observation_id,
                "detected_hazard_id": hazard_id,
                "rule_id": rule.rule_id,
                "policy_version": POLICY_VERSION,
                "result": result,
                "applicability": applies,
                "reason": reason,
                "evidence_references": references,
                "checked_at": inspected_at.isoformat(),
                "review_required": review_required,
                "review_status": "required" if review_required else "not_required",
            })

    return {
        "observation_id": observation_id,
        "observed_at": observed_at,
        "policy_version": POLICY_VERSION,
        "preview_only": True,
        "checked_at": inspected_at.isoformat(),
        "related_alerts": related_alerts,
        "results": results,
    }


def screen_demo_ppe(event: Mapping[str, Any], *, checked_at: datetime | None = None) -> dict[str, Any]:
    """Aggregate existing evaluator results, one count per PPE requirement.

    The percentage denominator is requirements with sufficient evidence. Confidence
    is a demo review heuristic, never a detection or legal threshold.
    """
    rules = [rule for rule in POLICY_CATALOG if rule.rule_id in DEMO_PPE_RULE_IDS]
    preview = check_compliance(event, policies=rules, checked_at=checked_at, project_demo_ppe=True)
    # First occurrence matches the evaluator's duplicate-ID handling.
    findings: dict[int, Mapping[str, Any]] = {}
    for finding in event.get("findings", []):
        findings.setdefault(finding["detected_hazard_id"], finding)

    def confidence(value: Any) -> float | None:
        try:
            number = float(value) if value is not None and not isinstance(value, bool) else float("nan")
            return number if isfinite(number) and 0 <= number <= 1 else None
        except (ValueError, TypeError, OverflowError):
            return None

    image_available = any(event.get("evidence", {}).get(key) is True for key in ("original_available", "annotated_available")) if isinstance(event.get("evidence"), Mapping) else False
    results = []
    matched_ids: set[int] = set()
    for rule in rules:
        rows = [row for row in preview["results"] if row["rule_id"] == rule.rule_id]
        matched = [row for row in rows if row["detected_hazard_id"] is not None]
        sources = []
        missing = []
        for row in matched:
            hazard_id = row["detected_hazard_id"]
            matched_ids.add(hazard_id)
            finding = findings[hazard_id]
            recorded = confidence(finding.get("detection_confidence"))
            sources.append({"detected_hazard_id": hazard_id, "source_label": finding["source_label"],
                            "hazard_type": finding["hazard_type"], "confidence": recorded,
                            "evidence_references": row["evidence_references"]})
            if recorded is None or recorded < DEMO_PPE_REVIEW_CONFIDENCE:
                missing.append(f"Finding #{hazard_id}: confidence missing, invalid or below the 50% demo cutoff; inspect the original evidence.")
        if matched and not image_available:
            missing.append("Original or annotated image unavailable; supporting image evidence is needed.")
        if matched and any(row["result"] == "Needs Review" for row in rows):
            missing.append("Reconcile conflicting or incomplete inspection evidence.")
        supported_met = not matched and all(row["result"] == "Pass" for row in rows)
        sufficient = supported_met or bool(matched and not missing)
        if not matched and not supported_met:
            missing.append("No matched negative detection or attributable positive inspection. Absence of a detection does not establish compliance.")
        results.append({
            "rule_id": rule.rule_id, "name": rule.name, "requirement": rule.requirement,
            "result": "Supported as met" if supported_met else "Potential violation" if sufficient else "Needs Review",
            "potential_violation": bool(matched), "sufficient_evidence": sufficient,
            "human_review_required": True, "findings": sorted(sources, key=lambda item: item["detected_hazard_id"]),
            "reason": rows[0]["reason"], "missing_information": missing,
            "evidence_references": [reference for row in rows for reference in row["evidence_references"]],
        })
    assessed = sum(row["sufficient_evidence"] for row in results)
    met = sum(row["result"] == "Supported as met" for row in results)
    potential = sum(row["potential_violation"] for row in results)
    return {
        "name": "Project Demo PPE Policy", "rule_version": DEMO_PPE_VERSION, "policy_version": POLICY_VERSION,
        "provisional": True, "preview_only": True, "applicability_basis": "Explicit project assumption for all saved observations, including unassigned areas. Not verified site policy or legal compliance.",
        "policy_count": len(rules), "assessed_count": assessed, "potential_violation_count": potential,
        "supported_met_count": met, "uncertain_count": len(rules) - assessed,
        "unmatched_finding_count": len(set(findings) - matched_ids),
        "percentage_supported_met": round(100 * met / assessed, 2) if assessed else None,
        "percentage_denominator": assessed,
        "methodology": "When evidence is sufficient for at least one requirement, percentage = 100 × requirements supported as met / sufficiently assessed requirements. The denominator is shown separately from coverage (assessed / 3). Each rule counts once; low/missing confidence (<50%) or unavailable images remain uncertain. Potential-violation and uncertain counts can overlap. No missing detection is a Pass.",
        "confidence_review_cutoff": DEMO_PPE_REVIEW_CONFIDENCE,
        "status": "Potential violations — review required" if potential else "Supported as met — provisional" if assessed == len(rules) else "Insufficient evidence",
        "results": results,
    }


def evaluate_automatic_ppe(
    event: Mapping[str, Any], *, checked_at: datetime | None = None,
    applicable_rule_ids: Sequence[str] = (),
) -> dict[str, Any]:
    """Return the supported three-state PPE check, without asserting worker compliance.

    Applicable policy is an explicit demonstration assumption until a verified
    work-area assignment is available. A missing detection never constitutes a pass.
    """
    observation_id, observed_at, _work_area, _findings, _alerts, _evidence = _validate_event(event)
    evaluated_at = checked_at or datetime.now(timezone.utc)
    preview = screen_demo_ppe(event, checked_at=evaluated_at)
    rows = []
    for item in preview["results"]:
        findings = item["findings"]
        rule = _RULES[item["rule_id"]]
        inspections = event.get("positive_inspections")
        inspection = inspections.get(item["rule_id"]) if isinstance(inspections, Mapping) else None
        positive_evidence = (
            not findings
            and isinstance(inspection, Mapping)
            and inspection.get("authorized") is True
            and rule.positive_inspection_field is not None
            and inspection.get(rule.positive_inspection_field) is True
            and isinstance(inspection.get("inspection_reference"), str)
            and bool(inspection["inspection_reference"].strip())
        )
        if item["rule_id"] not in applicable_rule_ids:
            outcome = "UNCERTAIN"
        elif item["potential_violation"] and not item["sufficient_evidence"]:
            outcome = "UNCERTAIN"
        elif item["potential_violation"]:
            outcome = "NON_COMPLIANT"
        elif positive_evidence:
            outcome = "COMPLIANT"
        else:
            outcome = "UNCERTAIN"
        rows.append({
            "check_id": item["rule_id"] + ":" + ",".join(str(f["detected_hazard_id"]) for f in findings) if findings else item["rule_id"] + ":observation",
            "rule_id": item["rule_id"],
            "rule_version": AUTOMATIC_PPE_RULE_VERSION,
            "policy_version": AUTOMATIC_PPE_RULE_VERSION,
            "outcome": outcome,
            "reason": ("An authorized positive inspection confirms the requirement and is referenced in the saved evidence." if positive_evidence else item["reason"]) if outcome != "UNCERTAIN" else ("Applicability is not confirmed by a verified work-area policy. " if item["rule_id"] not in applicable_rule_ids else "Evidence is insufficient for a reliable conclusion. ") + item["reason"],
            "screening_confidence": min((f["confidence"] for f in findings if f["confidence"] is not None), default=None),
            "evidence_references": item["evidence_references"] + ([{"kind": "positive_inspection", "rule_id": item["rule_id"], "reference": inspection["inspection_reference"]}] if positive_evidence else []),
            "detected_hazard_ids": [f["detected_hazard_id"] for f in findings],
            "review_required": outcome != "COMPLIANT",
            "applicability": "verified_applicable" if item["rule_id"] in applicable_rule_ids else "unknown",
        })
    if any(row["outcome"] == "NON_COMPLIANT" for row in rows):
        overall = "NON_COMPLIANT"
    elif any(row["outcome"] == "UNCERTAIN" for row in rows):
        overall = "UNCERTAIN"
    elif len(rows) == len(AUTOMATIC_PPE_RULE_IDS) and all(row["outcome"] == "COMPLIANT" for row in rows):
        overall = "COMPLIANT"
    else:
        overall = "UNCERTAIN"
    compliant = sum(row["outcome"] == "COMPLIANT" for row in rows)
    non_compliant = sum(row["outcome"] == "NON_COMPLIANT" for row in rows)
    return {
        "observation_id": observation_id,
        "observed_at": observed_at,
        "policy_version": AUTOMATIC_PPE_RULE_VERSION,
        "evaluated_at": evaluated_at.isoformat(),
        "preview_only": True,
        "overall_outcome": overall,
        "results": rows,
        "metrics": {
            "compliance_rate": round(100 * compliant / (compliant + non_compliant), 2) if compliant + non_compliant else None,
            "compliant_checks": compliant,
            "non_compliant_checks": non_compliant,
            "uncertain_checks": sum(row["outcome"] == "UNCERTAIN" for row in rows),
            "unassessed_checks": 0,
            "denominator": compliant + non_compliant,
        },
    }
