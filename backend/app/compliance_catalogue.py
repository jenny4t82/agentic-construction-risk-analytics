"""Versioned twelve-policy checks. No persistence or inference side effects."""
from .compliance import POLICY_CATALOG, POLICY_VERSION, evaluate_automatic_ppe, policy_catalog

CATALOGUE_VERSION = "safesite-catalogue-check-v1"
STATUS_LABELS = {"COMPLIANT": "Compliant", "NON_COMPLIANT": "Non-compliant",
                 "UNCERTAIN": "Needs verification", "NOT_CHECKED": "Not checked"}


def compliance_statistics(checks):
    """Summarize effective, current checks supplied by the caller; never mutate snapshots."""
    outcomes = dict.fromkeys(STATUS_LABELS, 0)
    applicability = dict(verified_applicable=0, not_applicable=0, unverified=0)
    resolved = compliant = 0
    for applies, status in checks:
        if applies == 'not_applicable':
            applicability['not_applicable'] += 1
            continue
        if applies != 'verified_applicable':
            applicability['unverified'] += 1
            outcomes['UNCERTAIN'] += 1
            continue
        applicability['verified_applicable'] += 1
        status = status if status in STATUS_LABELS else 'UNCERTAIN'
        outcomes[status] += 1
        if status in {'COMPLIANT', 'NON_COMPLIANT'}:
            resolved += 1
            compliant += int(status == 'COMPLIANT')
    applicable = applicability['verified_applicable']
    return dict(outcomes=outcomes, applicability=applicability,
                resolved_applicable=resolved, awaiting_assessment=applicable - resolved,
                compliance_rate=round(100 * compliant / resolved, 2) if resolved else None,
                verification_coverage=round(100 * resolved / applicable, 2) if applicable else None)


def evaluate_catalogue(event, assignments, *, checked_at=None):
    current = {a.rule_id: a for a in assignments if a.policy_version == POLICY_VERSION}
    applicable = [key for key, a in current.items()
                  if a.verification_state == "verified" and a.applicability == "applicable"]
    automatic = evaluate_automatic_ppe(event, applicable_rule_ids=applicable, checked_at=checked_at)
    automatic_rows = {r["rule_id"]: r for r in automatic["results"]}
    rows = []
    for policy in POLICY_CATALOG:
        assignment = current.get(policy.rule_id)
        applicability = ("unknown" if assignment is None or assignment.verification_state != "verified"
                         else "verified_applicable" if assignment.applicability == "applicable" else "not_applicable")
        row = dict(automatic_rows.get(policy.rule_id) or {
            "check_id": policy.rule_id + ":observation", "rule_id": policy.rule_id,
            "outcome": "UNCERTAIN", "reason": "Manual verification required; no automatic detector supports this policy.",
            "screening_confidence": None, "evidence_references": [], "detected_hazard_ids": [],
        })
        original_status = ("NOT_CHECKED" if not policy.automatic_assessment_supported else row["outcome"])
        if applicability != "verified_applicable":
            row["outcome"] = "UNCERTAIN"
            original_status = "NOT_CHECKED" if applicability == "not_applicable" else "UNCERTAIN"
        row.update(policy_version=CATALOGUE_VERSION, rule_version=CATALOGUE_VERSION,
                   applicability=applicability, original_status=original_status,
                   automatic_assessment_supported=policy.automatic_assessment_supported,
                   required_components=assignment.required_components if assignment else None,
                   review_required=applicability != "not_applicable")
        if assignment:
            row["evidence_references"] = [*row["evidence_references"], {
                "kind": "policy_assignment", "assignment_id": assignment.assignment_id,
                "source_reference": assignment.source_reference, "verification_state": assignment.verification_state,
            }]
        if applicability == "not_applicable":
            row["reason"] = "Verified work-area configuration marks this policy non-applicable. N/A is not compliant."
        elif applicability == "unknown":
            row["reason"] = "Applicability is unverified. Configure and verify the policy before a definitive compliance decision. " + row["reason"]
        row.update(catalogue_fields(row, []))
        rows.append(row)
    codes = [catalogue_status(row, []) for row in rows if row["applicability"] != "not_applicable"]
    compliant, noncompliant = codes.count("COMPLIANT"), codes.count("NON_COMPLIANT")
    denominator = compliant + noncompliant
    return {**automatic, "policy_version": CATALOGUE_VERSION, "results": rows,
            "overall_outcome": "NON_COMPLIANT" if noncompliant else "COMPLIANT" if codes and all(c == "COMPLIANT" for c in codes) else "UNCERTAIN",
            "metrics": {"compliant_checks": compliant, "non_compliant_checks": noncompliant,
                        "uncertain_checks": codes.count("UNCERTAIN"), "unassessed_checks": codes.count("NOT_CHECKED"),
                        "denominator": denominator, "compliance_rate": round(100 * compliant / denominator, 2) if denominator else None},
            "policy_definitions": policy_catalog()}


def catalogue_status(snapshot, history):
    """Canonical four statuses; N/A is applicability, never a compliant status."""
    if snapshot.get("applicability") == "not_applicable":
        return "NOT_CHECKED"
    if snapshot.get("applicability") != "verified_applicable":
        return "UNCERTAIN"
    if history:
        latest = history[-1]
        if latest.get("review_kind") == "manual_assessment":
            status = latest.get("compliance_status")
            if status in STATUS_LABELS:
                if status in {"COMPLIANT", "NON_COMPLIANT"} and not latest.get("evidence_reference"):
                    return "UNCERTAIN"
                return status
        from .compliance_reviews import effective_compliance_outcome
        return effective_compliance_outcome(snapshot, history)
    return snapshot.get("original_status", "UNCERTAIN")


def catalogue_fields(snapshot, history):
    status = catalogue_status(snapshot, history)
    return {"compliance_status": STATUS_LABELS[status], "status_code": status,
            "applicability_state": {"verified_applicable": "Applicable", "not_applicable": "Non-applicable"}.get(snapshot.get("applicability"), "Unverified"),
            "effective_outcome": status if status != "NOT_CHECKED" else "UNCERTAIN"}
