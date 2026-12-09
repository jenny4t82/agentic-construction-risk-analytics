"""SQLAlchemy ORM models for the PostgreSQL persistence layer.

These classes are deliberately separate from the API dataclasses and Pydantic
models. They describe database storage and relationships only; Alembic owns
schema creation and the application does not call ``create_all()`` at startup.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID as PostgreSQLUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base class for all PostgreSQL ORM models."""


class UserAccount(Base):
    """Login identity; public signup may only assign the regular user role."""

    __tablename__ = "user_accounts"
    __table_args__ = (
        CheckConstraint(
            "role IN ('user', 'safety_officer', 'admin')",
            name="ck_user_accounts_role",
        ),
    )

    user_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, server_default="user")
    is_active: Mapped[bool] = mapped_column(nullable=False, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Observation(Base):
    """Persisted input observation, including nullable risk inputs."""

    __tablename__ = "observations"
    __table_args__ = (
        CheckConstraint(
            "people_count IS NULL OR people_count >= 1",
            name="ck_observations_people_count",
        ),
        CheckConstraint(
            "duration_minutes IS NULL OR duration_minutes >= 1",
            name="ck_observations_duration_minutes",
        ),
        CheckConstraint(
            "repeated_count IS NULL OR repeated_count >= 0",
            name="ck_observations_repeated_count",
        ),
        CheckConstraint(
            "detection_confidence IS NULL OR "
            "(detection_confidence >= 0 AND detection_confidence <= 1)",
            name="ck_observations_detection_confidence",
        ),
    )

    observation_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(Text, nullable=False)
    work_area: Mapped[str | None] = mapped_column(Text, nullable=True)
    people_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    repeated_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detection_confidence: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 4), nullable=True
    )
    raw_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    detected_hazards: Mapped[list["DetectedHazardRecord"]] = relationship(
        back_populates="observation"
    )
    workflow_runs: Mapped[list["AgentWorkflowRun"]] = relationship(
        back_populates="observation"
    )
    alerts: Mapped[list["Alert"]] = relationship(back_populates="observation")


class AgentWorkflowRun(Base):
    """Audit row for one role execution within a logical workflow."""

    __tablename__ = "agent_workflow_runs"
    __table_args__ = (
        CheckConstraint(
            "agent_role IN ("
            "'hazard_detection', 'risk_assessment', "
            "'safety_response', 'reporting_alerts')",
            name="ck_workflow_runs_agent_role",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed')",
            name="ck_workflow_runs_status",
        ),
    )

    workflow_run_id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    workflow_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=uuid4, index=True
    )
    observation_id: Mapped[str | None] = mapped_column(
        ForeignKey("observations.observation_id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    agent_role: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default="pending"
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    input_summary: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    output_summary: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    observation: Mapped[Observation | None] = relationship(
        back_populates="workflow_runs"
    )
    recommendations: Mapped[list["SafetyRecommendation"]] = relationship(
        back_populates="created_by_workflow_run"
    )


class DetectedHazardRecord(Base):
    """A persisted hazard detection, independent of risk scoring."""

    __tablename__ = "detected_hazards"
    __table_args__ = (
        CheckConstraint(
            "detection_confidence IS NULL OR "
            "(detection_confidence >= 0 AND detection_confidence <= 1)",
            name="ck_detected_hazards_detection_confidence",
        ),
    )

    detected_hazard_id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    observation_id: Mapped[str] = mapped_column(
        ForeignKey("observations.observation_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    hazard_type: Mapped[str] = mapped_column(String(128), nullable=False)
    source_label: Mapped[str] = mapped_column(String(128), nullable=False)
    detection_confidence: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 4), nullable=True
    )
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    detector_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    detector_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    observation: Mapped[Observation] = relationship(back_populates="detected_hazards")
    assessments: Mapped[list["RiskAssessment"]] = relationship(
        back_populates="detected_hazard"
    )
    recommendations: Mapped[list["SafetyRecommendation"]] = relationship(
        back_populates="detected_hazard"
    )
    alerts: Mapped[list["Alert"]] = relationship(back_populates="detected_hazard")


class RiskAssessment(Base):
    """A versioned pending or completed assessment for one detection."""

    __tablename__ = "risk_assessments"
    __table_args__ = (
        UniqueConstraint(
            "detected_hazard_id",
            "assessment_version",
            name="uq_risk_assessments_detection_version",
        ),
        CheckConstraint(
            "status IN ('pending', 'completed')",
            name="ck_risk_assessments_status",
        ),
        CheckConstraint(
            "assessment_version >= 1",
            name="ck_risk_assessments_version",
        ),
        CheckConstraint(
            "severity IS NULL OR (severity >= 1 AND severity <= 5)",
            name="ck_risk_assessments_severity",
        ),
        CheckConstraint(
            "likelihood IS NULL OR (likelihood >= 1 AND likelihood <= 5)",
            name="ck_risk_assessments_likelihood",
        ),
        CheckConstraint(
            "exposure IS NULL OR (exposure >= 1 AND exposure <= 4)",
            name="ck_risk_assessments_exposure",
        ),
        CheckConstraint(
            "risk_score IS NULL OR (risk_score >= 1 AND risk_score <= 100)",
            name="ck_risk_assessments_score",
        ),
        CheckConstraint(
            "risk_band IS NULL OR risk_band IN "
            "('Low', 'Moderate', 'High', 'Critical')",
            name="ck_risk_assessments_band",
        ),
        CheckConstraint(
            "(status = 'pending' AND risk_score IS NULL AND risk_band IS NULL) "
            "OR (status = 'completed' AND severity IS NOT NULL "
            "AND likelihood IS NOT NULL AND exposure IS NOT NULL "
            "AND risk_score IS NOT NULL AND risk_band IS NOT NULL "
            "AND assessed_at IS NOT NULL)",
            name="ck_risk_assessments_completion_fields",
        ),
    )

    assessment_id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    detected_hazard_id: Mapped[int] = mapped_column(
        ForeignKey("detected_hazards.detected_hazard_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assessment_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default="pending"
    )
    severity: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    likelihood: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    exposure: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    risk_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    risk_band: Mapped[str | None] = mapped_column(String(32), nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    missing_inputs: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text), nullable=True
    )
    scoring_rule_version: Mapped[str] = mapped_column(
        String(64), nullable=False, server_default="milestone1-v1"
    )
    assessed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    detected_hazard: Mapped[DetectedHazardRecord] = relationship(
        back_populates="assessments"
    )
    recommendations: Mapped[list["SafetyRecommendation"]] = relationship(
        back_populates="assessment"
    )
    alerts: Mapped[list["Alert"]] = relationship(back_populates="assessment")


class SafetyRecommendation(Base):
    """A response action associated with a detected hazard."""

    __tablename__ = "safety_recommendations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('proposed', 'acknowledged', 'completed', 'dismissed')",
            name="ck_recommendations_status",
        ),
    )

    recommendation_id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    detected_hazard_id: Mapped[int] = mapped_column(
        ForeignKey("detected_hazards.detected_hazard_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assessment_id: Mapped[int | None] = mapped_column(
        ForeignKey("risk_assessments.assessment_id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    created_by_workflow_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("agent_workflow_runs.workflow_run_id", ondelete="RESTRICT"),
        nullable=True,
    )
    recommendation_text: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default="proposed"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    due_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )

    detected_hazard: Mapped[DetectedHazardRecord] = relationship(
        back_populates="recommendations"
    )
    assessment: Mapped[RiskAssessment | None] = relationship(
        back_populates="recommendations"
    )
    created_by_workflow_run: Mapped[AgentWorkflowRun | None] = relationship(
        back_populates="recommendations"
    )
    alerts: Mapped[list["Alert"]] = relationship(back_populates="recommendation")


class Alert(Base):
    """A notification or escalation event."""

    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('open', 'acknowledged', 'resolved', 'dismissed')",
            name="ck_alerts_status",
        ),
        CheckConstraint(
            "risk_band IS NULL OR risk_band IN "
            "('Low', 'Moderate', 'High', 'Critical')",
            name="ck_alerts_band",
        ),
        CheckConstraint(
            "detected_hazard_id IS NOT NULL OR assessment_id IS NOT NULL "
            "OR recommendation_id IS NOT NULL",
            name="ck_alerts_source_reference",
        ),
    )

    alert_id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    observation_id: Mapped[str] = mapped_column(
        ForeignKey("observations.observation_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    detected_hazard_id: Mapped[int | None] = mapped_column(
        ForeignKey("detected_hazards.detected_hazard_id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    assessment_id: Mapped[int | None] = mapped_column(
        ForeignKey("risk_assessments.assessment_id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    recommendation_id: Mapped[int | None] = mapped_column(
        ForeignKey("safety_recommendations.recommendation_id", ondelete="RESTRICT"),
        nullable=True,
    )
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    risk_band: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default="open"
    )
    recipient: Mapped[str | None] = mapped_column(String(255), nullable=True)
    deduplication_key: Mapped[str | None] = mapped_column(
        String(255), nullable=True, unique=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    dismissed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    observation: Mapped[Observation] = relationship(back_populates="alerts")
    detected_hazard: Mapped[DetectedHazardRecord | None] = relationship(
        back_populates="alerts"
    )
    assessment: Mapped[RiskAssessment | None] = relationship(
        back_populates="alerts"
    )
    recommendation: Mapped[SafetyRecommendation | None] = relationship(
        back_populates="alerts"
    )


class WorkAreaPolicyAssignment(Base):
    """Append-only, versioned policy applicability configuration for a named area."""

    __tablename__ = "work_area_policy_assignments"
    __table_args__ = (
        CheckConstraint("applicability IN ('applicable', 'not_applicable')", name="ck_work_area_policy_applicability"),
        CheckConstraint("verification_state IN ('unverified', 'verified')", name="ck_work_area_policy_verification"),
        CheckConstraint("revision >= 1", name="ck_work_area_policy_revision"),
        UniqueConstraint("work_area_key", "rule_id", "policy_version", "revision", name="uq_work_area_policy_revision"),
    )

    assignment_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    work_area: Mapped[str] = mapped_column(Text, nullable=False)
    work_area_key: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    rule_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False)
    applicability: Mapped[str] = mapped_column(String(24), nullable=False)
    source_reference: Mapped[str] = mapped_column(Text, nullable=False)
    required_components: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    supersedes_assignment_id: Mapped[int | None] = mapped_column(ForeignKey("work_area_policy_assignments.assignment_id", ondelete="RESTRICT"), nullable=True)
    configured_by_user_id: Mapped[str] = mapped_column(ForeignKey("user_accounts.user_id", ondelete="RESTRICT"), nullable=False)
    configured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    verification_state: Mapped[str] = mapped_column(String(24), nullable=False, server_default="unverified")
    verified_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("user_accounts.user_id", ondelete="RESTRICT"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ComplianceEvaluation(Base):
    """Immutable saved snapshot of one evaluation request."""

    __tablename__ = "compliance_evaluations"
    __table_args__ = (
        UniqueConstraint("created_by_user_id", "idempotency_key", name="uq_compliance_eval_actor_idempotency"),
        UniqueConstraint("evaluation_id", "observation_id", name="uq_compliance_eval_observation"),
        CheckConstraint("evaluation_status IN ('completed', 'needs_review')", name="ck_compliance_evaluation_status"),
    )

    evaluation_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    observation_id: Mapped[str] = mapped_column(ForeignKey("observations.observation_id", ondelete="RESTRICT"), nullable=False, index=True)
    work_area: Mapped[str | None] = mapped_column(Text, nullable=True)
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False)
    evaluation_status: Mapped[str] = mapped_column(String(24), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("user_accounts.user_id", ondelete="RESTRICT"), nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    event_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class ComplianceEvaluationResult(Base):
    """Frozen per-policy result; reviewer decisions are stored separately."""

    __tablename__ = "compliance_evaluation_results"
    __table_args__ = (
        CheckConstraint("result IN ('Pass', 'Violation', 'Needs Review', 'Not Applicable')", name="ck_compliance_result_value"),
        UniqueConstraint("evaluation_id", "check_id", name="uq_compliance_eval_check"),
    )

    evaluation_result_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    evaluation_id: Mapped[UUID] = mapped_column(ForeignKey("compliance_evaluations.evaluation_id", ondelete="RESTRICT"), nullable=False, index=True)
    rule_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False)
    check_id: Mapped[str] = mapped_column(String(64), nullable=False)
    result: Mapped[str] = mapped_column(String(24), nullable=False)
    review_required: Mapped[bool] = mapped_column(nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class ComplianceReview(Base):
    """Append-only reviewer action, separate from the original evaluator result."""

    __tablename__ = "compliance_reviews"
    __table_args__ = (
        CheckConstraint("decision IN ('approved', 'rejected', 'more_evidence')", name="ck_compliance_review_decision"),
        UniqueConstraint("reviewer_user_id", "idempotency_key", name="uq_compliance_review_actor_idempotency"),
    )

    review_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    evaluation_result_id: Mapped[int] = mapped_column(ForeignKey("compliance_evaluation_results.evaluation_result_id", ondelete="RESTRICT"), nullable=False, index=True)
    reviewer_user_id: Mapped[str] = mapped_column(ForeignKey("user_accounts.user_id", ondelete="RESTRICT"), nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class InsuranceIncidentDraft(Base):
    """Editable current draft; prior submitted revisions are separately retained."""

    __tablename__ = "insurance_incident_drafts"
    __table_args__ = (
        CheckConstraint("draft_revision >= 1", name="ck_insurance_draft_revision"),
    )

    incident_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    observation_id: Mapped[str | None] = mapped_column(
        ForeignKey("observations.observation_id", ondelete="RESTRICT"), nullable=True, index=True,
    )
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft_revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    severity_evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    financial_inputs: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("user_accounts.user_id", ondelete="RESTRICT"), nullable=False,
    )
    updated_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("user_accounts.user_id", ondelete="RESTRICT"), nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )


class InsuranceIncidentDraftRevision(Base):
    """Append-only, idempotent audit snapshot for each accepted draft change."""

    __tablename__ = "insurance_incident_draft_revisions"
    __table_args__ = (
        CheckConstraint("revision_number >= 1", name="ck_insurance_draft_revision_number"),
        CheckConstraint("mutation_type IN ('created', 'updated')", name="ck_insurance_draft_mutation_type"),
        UniqueConstraint("incident_id", "revision_number", name="uq_insurance_draft_revision"),
        UniqueConstraint("actor_user_id", "idempotency_key", name="uq_insurance_draft_actor_idempotency"),
    )

    draft_revision_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("insurance_incident_drafts.incident_id", ondelete="RESTRICT"), nullable=False, index=True,
    )
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    mutation_type: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_user_id: Mapped[str] = mapped_column(
        ForeignKey("user_accounts.user_id", ondelete="RESTRICT"), nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    draft_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )


class InsuranceAssessmentSnapshot(Base):
    """Immutable versioned report snapshot derived from an incident draft."""

    __tablename__ = "insurance_assessment_snapshots"
    __table_args__ = (
        CheckConstraint("assessment_version >= 1", name="ck_insurance_assessment_version"),
        UniqueConstraint("incident_id", "assessment_version", name="uq_insurance_assessment_version"),
        UniqueConstraint("created_by_user_id", "idempotency_key", name="uq_insurance_assessment_actor_idempotency"),
        CheckConstraint("compliance_evaluation_id IS NULL OR observation_id IS NOT NULL", name="ck_insurance_compliance_observation"),
        CheckConstraint("draft_revision_number >= 1", name="ck_insurance_assessment_draft_revision"),
        ForeignKeyConstraint(
            ["compliance_evaluation_id", "observation_id"],
            ["compliance_evaluations.evaluation_id", "compliance_evaluations.observation_id"],
            name="fk_insurance_compliance_observation", ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["incident_id", "draft_revision_number"],
            ["insurance_incident_draft_revisions.incident_id", "insurance_incident_draft_revisions.revision_number"],
            name="fk_insurance_assessment_draft_revision", ondelete="RESTRICT",
        ),
    )

    assessment_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    incident_id: Mapped[str] = mapped_column(
        ForeignKey("insurance_incident_drafts.incident_id", ondelete="RESTRICT"), nullable=False, index=True,
    )
    assessment_version: Mapped[int] = mapped_column(Integer, nullable=False)
    draft_revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    observation_id: Mapped[str | None] = mapped_column(
        ForeignKey("observations.observation_id", ondelete="RESTRICT"), nullable=True, index=True,
    )
    compliance_evaluation_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("compliance_evaluations.evaluation_id", ondelete="RESTRICT"), nullable=True, index=True,
    )
    report_schema_version: Mapped[str] = mapped_column(String(64), nullable=False)
    severity_rule_version: Mapped[str] = mapped_column(String(64), nullable=False)
    exposure_rule_version: Mapped[str] = mapped_column(String(64), nullable=False)
    input_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    report_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    source_references: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    created_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("user_accounts.user_id", ondelete="RESTRICT"), nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )


class InsuranceHumanReview(Base):
    """Append-only review action; it never modifies its assessment snapshot."""

    __tablename__ = "insurance_human_reviews"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('reviewed', 'more_information_required')",
            name="ck_insurance_human_review_decision",
        ),
        UniqueConstraint("reviewer_user_id", "idempotency_key", name="uq_insurance_review_actor_idempotency"),
    )

    review_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    assessment_id: Mapped[UUID] = mapped_column(
        ForeignKey("insurance_assessment_snapshots.assessment_id", ondelete="RESTRICT"), nullable=False, index=True,
    )
    reviewer_user_id: Mapped[str] = mapped_column(
        ForeignKey("user_accounts.user_id", ondelete="RESTRICT"), nullable=False,
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )


FEEDBACK_CATEGORIES = ("satisfied", "area_to_improve", "not_satisfied", "problem_not_addressed")
FEEDBACK_TARGETS = (
    "overview", "safety_agent", "observations", "cases_and_alerts", "work_areas", "recurrence",
    "compliance", "insurance", "reporting", "profile", "settings", "admin",
)


class UserFeedback(Base):
    """Append-only user feedback about one agent dashboard or page. No update or delete API exists."""

    __tablename__ = "user_feedback"
    __table_args__ = (
        CheckConstraint(
            "category IN ('satisfied', 'area_to_improve', 'not_satisfied', 'problem_not_addressed')",
            name="ck_user_feedback_category",
        ),
        CheckConstraint(
            "target IN ('overview', 'safety_agent', 'observations', 'cases_and_alerts', 'work_areas', 'recurrence', 'compliance', 'insurance', 'reporting', 'profile', 'settings', 'admin')",
            name="ck_user_feedback_target",
        ),
        CheckConstraint("comment IS NULL OR length(comment) <= 500", name="ck_user_feedback_comment_length"),
    )

    feedback_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), Identity(always=True), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("user_accounts.user_id", ondelete="RESTRICT"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    target: Mapped[str] = mapped_column(String(32), nullable=False)
    comment: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
