"""Standalone, deterministic insurance-assessment foundation.

This educational module accepts explicit incident facts and recorded or clearly
hypothetical cost inputs. It does not infer injury or coverage from PPE findings,
does not access persistence, and never makes claim approval/fraud decisions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, localcontext
from typing import Literal


InsuranceSeverity = Literal["none_reported", "minor", "moderate", "serious", "fatal", "unknown"]
ValueBasis = Literal["recorded", "hypothetical"]
SeverityStatus = Literal["verified", "reported_unverified", "conflicting", "unknown"]
ExposureStatus = Literal["complete", "partial", "missing"]

SEVERITY_RULE_VERSION = "insurance-severity-v1"
EXPOSURE_RULE_VERSION = "insurance-exposure-v1"
REPORT_SCHEMA_VERSION = "insurance-incident-report-v1"

_ALLOWED_SEVERITIES = {"none_reported", "minor", "moderate", "serious", "fatal", "unknown"}
_COST_FIELDS = (
    ("medical", "medical_cost"),
    ("property_damage", "property_damage_cost"),
    ("business_interruption", "business_interruption_cost"),
    ("other", "other_cost"),
)


@dataclass(frozen=True)
class SeverityEvidence:
    """One attributed statement about injury severity, not a medical record."""

    reference: str
    reported_severity: InsuranceSeverity
    verified: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.reference, str) or not self.reference.strip():
            raise ValueError("severity evidence requires a non-empty source reference")
        if not isinstance(self.reported_severity, str) or self.reported_severity not in _ALLOWED_SEVERITIES:
            raise ValueError("unsupported reported injury severity")
        if type(self.verified) is not bool:
            raise ValueError("verified must be a boolean assertion")


@dataclass(frozen=True)
class FinancialInputs:
    """Explicit incident cost components; absent amounts remain missing."""

    currency: str = "USD"
    basis: ValueBasis | None = None
    source_reference: str | None = None
    medical_cost: Decimal | None = None
    property_damage_cost: Decimal | None = None
    business_interruption_cost: Decimal | None = None
    other_cost: Decimal | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.currency, str) or len(self.currency) != 3 or not self.currency.isascii() or not self.currency.isalpha() or self.currency.upper() != self.currency:
            raise ValueError("currency must be a three-letter uppercase code")
        if self.basis is not None and self.basis not in ("recorded", "hypothetical"):
            raise ValueError("basis must be recorded or hypothetical")
        has_amount = False
        for _name, attribute in _COST_FIELDS:
            value = getattr(self, attribute)
            if value is None:
                continue
            has_amount = True
            if not isinstance(value, Decimal) or not value.is_finite():
                raise ValueError(f"{attribute} must be a finite Decimal amount or None")
            if value < 0:
                raise ValueError(f"{attribute} cannot be negative")
        if has_amount and self.basis is None:
            raise ValueError("cost values must be labeled recorded or hypothetical")
        if has_amount and (not isinstance(self.source_reference, str) or not self.source_reference.strip()):
            raise ValueError("cost values require a source reference")


@dataclass(frozen=True)
class InsuranceIncident:
    """Transient input contract; IDs reference existing records without copying them."""

    incident_id: str
    observation_id: str | None = None
    alert_ids: tuple[int, ...] = ()
    compliance_evaluation_id: str | None = None
    evidence_references: tuple[str, ...] = ()
    occurred_at: datetime | None = None
    severity_evidence: tuple[SeverityEvidence, ...] = ()
    financials: FinancialInputs = field(default_factory=FinancialInputs)

    def __post_init__(self) -> None:
        if not isinstance(self.incident_id, str) or not self.incident_id.strip():
            raise ValueError("incident_id must be a stable non-empty identifier")
        for field_name in ("observation_id", "compliance_evaluation_id"):
            value = getattr(self, field_name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{field_name} must be a non-empty identifier or None")
        if not isinstance(self.alert_ids, tuple):
            raise ValueError("alert_ids must be a tuple of identifiers")
        if any(type(alert_id) is not int or alert_id < 1 for alert_id in self.alert_ids):
            raise ValueError("alert_ids must contain positive integer identifiers")
        if len(set(self.alert_ids)) != len(self.alert_ids):
            raise ValueError("alert_ids must not contain duplicates")
        if not isinstance(self.evidence_references, tuple) or not isinstance(self.severity_evidence, tuple):
            raise ValueError("evidence references and severity evidence must be tuples")
        if any(not isinstance(item, SeverityEvidence) for item in self.severity_evidence):
            raise ValueError("severity_evidence must contain SeverityEvidence values")
        if any(not isinstance(reference, str) or not reference.strip() for reference in self.evidence_references):
            raise ValueError("evidence_references must contain non-empty references")
        if self.occurred_at is not None and (
            not isinstance(self.occurred_at, datetime)
            or self.occurred_at.tzinfo is None
            or self.occurred_at.utcoffset() is None
        ):
            raise ValueError("occurred_at must be timezone-aware")
        if not isinstance(self.financials, FinancialInputs):
            raise ValueError("financials must be FinancialInputs")


@dataclass(frozen=True)
class SeverityAssessment:
    severity: InsuranceSeverity
    status: SeverityStatus
    review_required: bool
    evidence_references: tuple[str, ...]
    rule_version: str
    explanation: str


@dataclass(frozen=True)
class CostComponent:
    name: str
    amount: Decimal | None


@dataclass(frozen=True)
class ExposureAssessment:
    currency: str
    basis: ValueBasis | None
    source_reference: str | None
    components: tuple[CostComponent, ...]
    known_subtotal: Decimal | None
    total_exposure: Decimal | None
    missing_components: tuple[str, ...]
    status: ExposureStatus
    review_required: bool
    rule_version: str
    explanation: str


@dataclass(frozen=True)
class InsuranceIncidentReport:
    schema_version: str
    incident_id: str
    occurred_at: datetime | None
    observation_id: str | None
    alert_ids: tuple[int, ...]
    compliance_evaluation_id: str | None
    evidence_references: tuple[str, ...]
    severity: SeverityAssessment
    exposure: ExposureAssessment
    review_required: bool
    human_review_before_external_use: bool
    claim_decision: None
    explanation: str


def classify_severity(incident: InsuranceIncident) -> SeverityAssessment:
    """Resolve explicit injury statements; disagreements and missing verification stay reviewable."""

    evidence = incident.severity_evidence
    references = tuple(sorted({item.reference.strip() for item in evidence}))
    reported = {item.reported_severity for item in evidence if item.reported_severity != "unknown"}
    if len(reported) > 1:
        return SeverityAssessment(
            "unknown", "conflicting", True, references, SEVERITY_RULE_VERSION,
            "Explicit injury-severity sources conflict; severity remains unknown pending human review.",
        )
    if not reported:
        return SeverityAssessment(
            "unknown", "unknown", True, references, SEVERITY_RULE_VERSION,
            "No explicit injury-severity evidence was supplied; no injury level is inferred.",
        )

    severity = next(iter(reported))
    has_unknown_source = any(item.reported_severity == "unknown" for item in evidence)
    verified = any(item.verified and item.reported_severity == severity for item in evidence)
    if has_unknown_source:
        status: SeverityStatus = "reported_unverified"
        explanation = "A severity was reported, but another source is incomplete; human reconciliation is required."
    elif verified:
        status = "verified"
        explanation = f"The explicit {severity.replace('_', ' ')} severity is supported by attributed verified evidence."
    else:
        status = "reported_unverified"
        explanation = f"The explicit {severity.replace('_', ' ')} severity is reported but not verified."
    return SeverityAssessment(
        severity, status, status != "verified", references, SEVERITY_RULE_VERSION, explanation,
    )


def calculate_exposure(incident: InsuranceIncident) -> ExposureAssessment:
    """Sum supplied Decimal costs; do not turn absent components into zero or a final total."""

    values = [(name, getattr(incident.financials, attribute)) for name, attribute in _COST_FIELDS]
    supplied = [(name, value) for name, value in values if value is not None]
    missing = tuple(name for name, value in values if value is None)
    known_subtotal = None
    if supplied:
        operands = [value for _name, value in supplied]
        # Align every coefficient at the finest supplied exponent, with enough
        # extra places for a carry from adding all nonnegative components.
        # Use a local context so caller precision and flags remain unchanged.
        finest = min(value.as_tuple().exponent for value in operands)
        highest = max(value.adjusted() for value in operands)
        carry = len(str(len(operands)))
        with localcontext() as context:
            context.prec = max(1, highest - finest + 1 + carry)
            context.Emax = max(context.Emax, highest + carry)
            context.Emin = min(context.Emin, finest)
            known_subtotal = sum(operands, Decimal("0"))
    complete = not missing
    total = known_subtotal if complete else None
    if not supplied:
        status: ExposureStatus = "missing"
        explanation = "No financial components were supplied; exposure is unknown, not zero."
    elif missing:
        status = "partial"
        explanation = f"Known components form a partial subtotal; missing components: {', '.join(missing)}. No total is asserted."
    else:
        status = "complete"
        explanation = "All configured cost components were supplied and summed using Decimal arithmetic; this is not a liability or coverage determination."
    return ExposureAssessment(
        currency=incident.financials.currency,
        basis=incident.financials.basis,
        source_reference=incident.financials.source_reference.strip() if incident.financials.source_reference else None,
        components=tuple(CostComponent(name, value) for name, value in values),
        known_subtotal=known_subtotal,
        total_exposure=total,
        missing_components=missing,
        status=status,
        review_required=(not complete or incident.financials.basis == "hypothetical"),
        rule_version=EXPOSURE_RULE_VERSION,
        explanation=explanation,
    )


def generate_report(incident: InsuranceIncident) -> InsuranceIncidentReport:
    """Generate a deterministic report draft without persistence or claim decisions."""

    severity = classify_severity(incident)
    exposure = calculate_exposure(incident)
    review_required = severity.review_required or exposure.review_required
    explanations = (severity.explanation, exposure.explanation)
    return InsuranceIncidentReport(
        schema_version=REPORT_SCHEMA_VERSION,
        incident_id=incident.incident_id.strip(),
        occurred_at=incident.occurred_at,
        observation_id=incident.observation_id.strip() if incident.observation_id else None,
        alert_ids=incident.alert_ids,
        compliance_evaluation_id=incident.compliance_evaluation_id.strip() if incident.compliance_evaluation_id else None,
        evidence_references=tuple(sorted(set(reference.strip() for reference in incident.evidence_references))),
        severity=severity,
        exposure=exposure,
        review_required=review_required,
        human_review_before_external_use=True,
        claim_decision=None,
        explanation=" ".join(explanations),
    )
