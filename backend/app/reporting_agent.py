"""Typed, read-only consolidated Reporting Agent contract (no inference or I/O)."""
from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ReportModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ObservationSelection(ReportModel):
    kind: Literal["observation"]
    observation_id: str = Field(min_length=1, max_length=255)
    compliance_evaluation_id: UUID | None = None

    @field_validator("observation_id")
    @classmethod
    def nonblank(cls, value):
        if not value.strip() or value != value.strip() or any(ord(c) < 32 for c in value):
            raise ValueError("A saved observation identifier is required")
        return value


class CaseSelection(ObservationSelection):
    # Existing Safety Cases are read-time alert groups keyed by observation.
    kind: Literal["case"]


class IncidentSelection(ReportModel):
    kind: Literal["incident"]
    incident_id: str = Field(min_length=1, max_length=128)
    insurance_assessment_id: UUID | None = None

    @field_validator("incident_id")
    @classmethod
    def nonblank(cls, value):
        return ObservationSelection.nonblank(value)


ReportSelection = Annotated[ObservationSelection | CaseSelection | IncidentSelection, Field(discriminator="kind")]


class DownloadRequest(ReportModel):
    selection: ReportSelection
    expected_source_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")


class SourceReference(ReportModel):
    kind: str
    identifier: str
    version: str | None = None


class Section(ReportModel):
    availability: Literal["available", "partial", "unavailable", "not_included", "legacy_unsupported"]
    temporal_context: Literal["current_read", "captured_at_insurance_assessment"]
    sources: list[SourceReference] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class Identity(ReportModel):
    observation_id: str | None = None
    incident_id: str | None = None
    observed_at: datetime | None = None
    occurred_at: datetime | None = None
    work_area: str | None = None


class DetectionEvidence(ReportModel):
    class_name: str
    class_id: int | None = None
    confidence: float | None = None
    x_min: float | None = None
    y_min: float | None = None
    x_max: float | None = None
    y_max: float | None = None


class Finding(ReportModel):
    finding_id: int
    observation_id: str
    hazard_type: str
    source_label: str
    supported: bool | None
    confidence: float | None = None
    detector_name: str | None = None
    detector_version: str | None = None
    detected_at: datetime | None = None
    evidence_reference: str | None = None
    evidence_available: bool | None = None
    detection_evidence: list[DetectionEvidence] = Field(default_factory=list)


class SafetySection(Section):
    recommendations: list[dict] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    saved_notification: str | None = None
    notification_policy_version: str | None = None
    alerts: list["AlertReference"] = Field(default_factory=list)
    safety_case_id: str | None = None
    safety_case_status: str | None = None


class AlertReference(ReportModel):
    alert_id: int
    observation_id: str
    finding_id: int | None = None
    assessment_id: int | None = None
    status: str | None = None
    risk_band: str | None = None
    created_at: datetime | None = None


class RiskAssessment(ReportModel):
    assessment_id: int
    finding_id: int
    assessment_version: int
    saved_status: str
    severity: int | None = None
    likelihood: int | None = None
    exposure: int | None = None
    saved_score: int | None = None
    stored_band: str | None = None
    scoring_rule_version: str | None = None
    assessed_at: datetime | None = None
    is_latest: bool
    explanation: str | None = None
    missing_inputs: list[str] | None = None


class FindingRisk(ReportModel):
    finding_id: int
    status: str
    validated_score: int | None = None
    validated_band: str | None = None


class RiskSection(Section):
    assessments: list[RiskAssessment] = Field(default_factory=list)
    latest_findings: list[FindingRisk] = Field(default_factory=list)
    overall_status: str | None = None
    overall_score: int | None = None
    overall_band: str | None = None
    provisional: bool | None = None


class HumanReview(ReportModel):
    compliance_status: str | None = None
    review_id: int
    reviewer_user_id: str
    decision: str
    note: str | None = None
    original_note: str | None = None
    evidence_reference: str | None = None
    created_at: datetime | None = None
    evaluation_result_id: int | None = None
    review_kind: str | None = None
    inspection_result: str | None = None
    observation_id: str | None = None
    work_area: str | None = None
    rule_id: str | None = None
    policy_version: str | None = None


class ComplianceCheck(ReportModel):
    compliance_status: str | None = None
    applicability_state: str | None = None
    result_id: int
    rule_id: str
    policy_version: str
    original_result: str | None = None
    original_automated_outcome: str | None = None
    effective_outcome: Literal["COMPLIANT", "NON_COMPLIANT", "UNCERTAIN"] | None = None
    interpretation_supported: bool
    applicability: str | None = None
    original_automated_explanation: str | None = None
    evidence_references: list[str] = Field(default_factory=list)
    finding_ids: list[int] = Field(default_factory=list)
    reviews: list[HumanReview] = Field(default_factory=list)
    unresolved: bool | None = None


class ComplianceSection(Section):
    evaluation_id: UUID | None = None
    policy_version: str | None = None
    evaluated_at: datetime | None = None
    evaluator_user_id: str | None = None
    evaluation_status: str | None = None
    checks: list[ComplianceCheck] = Field(default_factory=list)


class MoneyComponent(ReportModel):
    name: str
    amount: str | None = None


class FinancialInformation(ReportModel):
    currency: str | None = None
    basis: str | None = None
    source_reference: str | None = None
    components: list[MoneyComponent] = Field(default_factory=list)
    known_subtotal: str | None = None
    total_exposure: str | None = None
    completeness: str | None = None
    missing_components: list[str] = Field(default_factory=list)
    rule_version: str | None = None
    explanation: str | None = None


class InjuryStatement(ReportModel):
    source_reference: str
    reported_severity: str
    verified: bool


class InsuranceSection(Section):
    incident_id: str | None = None
    assessment_id: UUID | None = None
    assessment_version: int | None = None
    draft_revision: int | None = None
    assessment_created_at: datetime | None = None
    assessment_creator: str | None = None
    report_schema_version: str | None = None
    severity: str | None = None
    severity_evidence_status: str | None = None
    severity_rule_version: str | None = None
    severity_explanation: str | None = None
    injury_statements: list[InjuryStatement] = Field(default_factory=list)
    financials: FinancialInformation | None = None
    reviews: list[HumanReview] = Field(default_factory=list)
    review_history_as_of: datetime | None = None


class EvidenceReference(ReportModel):
    observation_id: str
    variant: Literal["original", "annotated"]
    availability: Literal["available", "unavailable", "unreadable", "too_large"]
    sha256: str | None = None
    byte_count: int | None = None
    temporal_context: Literal["current_retained_bytes"] = "current_retained_bytes"


class EvidenceSection(Section):
    items: list[EvidenceReference] = Field(default_factory=list)


class Provenance(ReportModel):
    source_read_consistency: Literal["postgresql_repeatable_read", "fixture_transaction"]
    compliance_interpretation_version: str | None = None
    compliance_captured_at: datetime | None = None
    sources: list[SourceReference] = Field(default_factory=list)
    source_record_fingerprint: str


class ConsolidatedReport(ReportModel):
    associated_insurance: list[InsuranceSection] = Field(default_factory=list)
    schema_version: Literal["consolidated-report-v1"] = "consolidated-report-v1"
    renderer_version: Literal["consolidated-pdf-v1"] = "consolidated-pdf-v1"
    generation_id: UUID = Field(default_factory=uuid4)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    generated_by_user_id: str
    generated_by_role: str
    selection: ReportSelection
    identity: Identity
    narrative: list[str]
    safety: SafetySection
    site_risk: RiskSection
    compliance: ComplianceSection
    insurance: InsuranceSection
    evidence: EvidenceSection
    provenance: Provenance
    source_fingerprint: str = ""
    limitations: list[str] = Field(default_factory=lambda: [
        "Internal draft summary; not a safety or regulatory certification.",
        "PPE findings do not establish injury, causation, coverage, liability or a claim settlement.",
        "Risk scores are project heuristics, not probabilities of injury.",
        "On-demand document; no consolidated report entity is saved on the server.",
    ])


def report_narrative(identity, safety, risk, compliance, insurance):
    """Only qualified statements from saved facts; no speculative causal narrative."""
    return [
        f"Saved {'incident ' + identity.incident_id if identity.incident_id else 'observation ' + str(identity.observation_id)} is summarized below.",
        f"Safety information: {safety.availability}; {len(safety.findings)} recorded findings" +
        (" (" + ", ".join(sorted({x.source_label for x in safety.findings})) + ")." if safety.findings else ". Detection absence does not establish safety."),
        f"Site Risk: {risk.overall_status or 'unavailable'}; {len(risk.assessments)} saved assessment versions. " +
        (f"Recorded overall risk is {risk.overall_band}, score {risk.overall_score}; provisional={risk.provisional}. " if risk.overall_score is not None else "No validated overall score is supplied. ") +
        "Pending or incomplete findings remain unscored.",
        f"Compliance: {compliance.availability}; {len(compliance.checks)} saved checks. Original and effective results are separate.",
        f"Insurance: {insurance.availability}; " + (f"saved assessment version {insurance.assessment_version}." if insurance.assessment_id else "no saved assessment is included."),
        "See section limitations for unavailable, legacy, unverified and historical information.",
    ]
