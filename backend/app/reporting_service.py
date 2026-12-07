"""Authorized saved-source assembly. No agent reasoning, writes or remote fetches."""
import copy
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from io import BytesIO
from uuid import UUID

from PIL import Image, ImageOps
from pydantic import ValidationError
from sqlalchemy import select, or_
from sqlalchemy.orm import Session, selectinload

from . import reporting_agent as m
from .assessment_queries import latest_assessment_result, overall_risk_summary
from .db_models import (
    Alert, ComplianceEvaluation, DetectedHazardRecord, InsuranceAssessmentSnapshot,
    InsuranceHumanReview, InsuranceIncidentDraft, InsuranceIncidentDraftRevision,
    Observation, UserAccount, SafetyRecommendation,
)
from .image_storage import get_observation_image_path
from .detector import normalize_detection_label
from .insurance_agent import REPORT_SCHEMA_VERSION
from .insurance_service import read_saved_compliance, decimal_to_string
from .risk_agent import LABEL_TO_HAZARD
from .safety_cases import case_status
from .compliance_catalogue import CATALOGUE_VERSION, catalogue_fields

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000


class ReportSourceError(Exception):
    def __init__(self, status: int, code: str):
        self.status, self.code = status, code
        super().__init__(code)


def _require(condition, code="inconsistent_source_linkage"):
    if not condition:
        raise ReportSourceError(409, code)


def _hash(value):
    return hashlib.sha256(json.dumps(decimal_to_string(value), sort_keys=True,
        separators=(",", ":"), default=lambda x: x.isoformat() if isinstance(x, datetime) else str(x),
        ensure_ascii=True, allow_nan=False).encode()).hexdigest()


def _row(record):
    return {column.key: getattr(record, column.key) for column in record.__table__.columns}


def _ref(kind, identifier, version=None):
    return m.SourceReference(kind=kind, identifier=str(identifier), version=str(version) if version is not None else None)


def _review(item):
    context = item.get("inspection_context") or {}
    return m.HumanReview(
        review_id=item["review_id"], reviewer_user_id=item["reviewer_user_id"],
        decision=item["decision"], note=item.get("note"), evidence_reference=item.get("evidence_reference"),
        created_at=item.get("created_at"), evaluation_result_id=item.get("evaluation_result_id"),
        review_kind=item.get("review_kind"), inspection_result=item.get("inspection_result"),
        compliance_status=item.get("compliance_status"),
        **{key: context.get(key) for key in ("observation_id", "work_area", "rule_id", "policy_version")},
    )


def _check_evidence_links(references, observation_id):
    for reference in references:
        if isinstance(reference, dict) and reference.get("observation_id") is not None:
            _require(reference["observation_id"] == observation_id)


def _compliance(payload, temporal, observation_id, expected_id=None):
    evaluation = payload.get("latest_evaluation") if isinstance(payload, dict) else None
    if not evaluation:
        _require(expected_id is None)
        return m.ComplianceSection(availability="unavailable", temporal_context=temporal,
            limitations=["No saved Compliance evaluation is available in this source context. No pass is inferred."])
    _require(evaluation.get("observation_id") == observation_id)
    if expected_id is not None:
        _require(str(evaluation.get("evaluation_id")) == str(expected_id))
    checks = []
    for row in evaluation.get("results", []):
        _require(str(row.get("evaluation_id", evaluation["evaluation_id"])) == str(evaluation["evaluation_id"]))
        snapshot = row.get("snapshot") or {}
        context = row.get("policy_context") or {}
        supported = row.get("interpretation_supported") is True
        effective = row.get("effective_outcome") if supported else None
        ids = snapshot.get("detected_hazard_ids", [])
        if not ids and snapshot.get("detected_hazard_id") is not None:
            ids = [snapshot["detected_hazard_id"]]
        # Decoder output carries inspection attribution; keep raw historical notes
        # separately in the fingerprint and never rewrite the stored review.
        history = row.get("decoded_review_history") or row.get("review_history") or []
        raw_notes = {x["review_id"]: x.get("note") for x in row.get("review_history", [])}
        decoded_reviews = [_review(item) for item in history]
        for review in decoded_reviews:
            review.original_note = raw_notes.get(review.review_id, review.note)
            _require(review.observation_id in (None, observation_id))
            _require(review.rule_id in (None, row["rule_id"]))
            _require(review.policy_version in (None, row["policy_version"]))
        _check_evidence_links(row.get("original_evidence_references", snapshot.get("evidence_references", [])), observation_id)
        checks.append(m.ComplianceCheck(
            **({key: value for key, value in catalogue_fields(snapshot, history).items()
                if key in {"compliance_status", "applicability_state"}} if row["policy_version"] == CATALOGUE_VERSION else {}),
            result_id=row["evaluation_result_id"], rule_id=row["rule_id"], policy_version=row["policy_version"],
            original_result=row.get("result"), original_automated_outcome=row.get("original_automated_outcome"),
            effective_outcome=effective, interpretation_supported=supported,
            applicability=context.get("applicability", snapshot.get("applicability")),
            original_automated_explanation=snapshot.get("reason"),
            evidence_references=[json.dumps(x, sort_keys=True, ensure_ascii=True) if isinstance(x, dict) else str(x)
                                 for x in row.get("original_evidence_references", snapshot.get("evidence_references", []))],
            finding_ids=ids, reviews=decoded_reviews,
            unresolved=(False if row["policy_version"] == CATALOGUE_VERSION and snapshot.get("applicability") == "not_applicable"
                        else (effective == "UNCERTAIN") if supported else None),
        ))
    supported = any(check.interpretation_supported for check in checks)
    section = m.ComplianceSection(
        availability="available" if supported else "legacy_unsupported", temporal_context=temporal,
        sources=[_ref("compliance_evaluation", evaluation["evaluation_id"], evaluation.get("policy_version"))],
        evaluation_id=evaluation["evaluation_id"], policy_version=evaluation.get("policy_version"),
        evaluated_at=evaluation.get("evaluated_at"), evaluator_user_id=evaluation.get("created_by_user_id"),
        evaluation_status=evaluation.get("evaluation_status"), checks=checks,
        limitations=["Original automated results and effective reviewed outcomes are separate. Legacy outcomes are not translated."],
    )
    if supported and (any(not x.interpretation_supported or x.unresolved for x in checks)):
        section.availability = "partial"
    return section


def _money(value):
    if value is None:
        return None
    _require(isinstance(value, (str, Decimal)) and not isinstance(value, bool), "invalid_saved_financial_data")
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise ReportSourceError(409, "invalid_saved_financial_data") from None
    _require(number.is_finite() and number >= 0, "invalid_saved_financial_data")
    return value if isinstance(value, str) else format(value, "f")


def _financials(payload):
    if not isinstance(payload, dict):
        return None
    currency = payload.get("currency")
    _require(currency is None or (isinstance(currency, str) and len(currency) == 3 and currency.isascii()
        and currency.isalpha() and currency.isupper()), "invalid_saved_financial_data")
    basis = payload.get("basis")
    _require(basis in (None, "recorded", "hypothetical"), "invalid_saved_financial_data")
    return m.FinancialInformation(
        currency=currency, basis=basis, source_reference=payload.get("source_reference"),
        components=[m.MoneyComponent(name=x["name"], amount=_money(x.get("amount"))) for x in payload.get("components", [])],
        known_subtotal=_money(payload.get("known_subtotal")), total_exposure=_money(payload.get("total_exposure")),
        completeness=payload.get("status"), missing_components=payload.get("missing_components", []),
        rule_version=payload.get("rule_version"), explanation=payload.get("explanation"),
    )


def _injury_statements(values):
    return [m.InjuryStatement(source_reference=x.get("source_reference", x.get("reference")),
        reported_severity=x["reported_severity"], verified=x.get("verified", False)) for x in values]


def _observation_sources(db, selection):
    observation = db.execute(select(Observation).where(Observation.observation_id == selection.observation_id)
        .options(selectinload(Observation.detected_hazards).selectinload(DetectedHazardRecord.assessments))
        .execution_options(autoflush=False)).scalar_one_or_none()
    if observation is None:
        raise ReportSourceError(404, "observation_not_found")
    if selection.compliance_evaluation_id:
        evaluation = db.get(ComplianceEvaluation, selection.compliance_evaluation_id)
        if evaluation is None:
            raise ReportSourceError(404, "compliance_evaluation_not_found")
        _require(evaluation.observation_id == observation.observation_id)
    compliance = read_saved_compliance(db, observation.observation_id, selection.compliance_evaluation_id)
    findings, assessments, effective = [], [], []
    raw = [_row(observation)]
    refs = [_ref("observation", observation.observation_id)]
    for hazard in sorted(observation.detected_hazards, key=lambda x: x.detected_hazard_id):
        _require(hazard.observation_id == observation.observation_id)
        detections = (hazard.evidence or {}).get("detections", [])
        for detection in detections:
            _require(normalize_detection_label(detection.get("class_name", "")) == hazard.source_label)
        findings.append(m.Finding(
            finding_id=hazard.detected_hazard_id, observation_id=hazard.observation_id,
            hazard_type=hazard.hazard_type, source_label=hazard.source_label,
            supported=LABEL_TO_HAZARD.get(hazard.source_label) == hazard.hazard_type,
            confidence=hazard.detection_confidence, detector_name=hazard.detector_name,
            detector_version=hazard.detector_version, detected_at=hazard.detected_at,
            evidence_reference=f"detected_hazard:{hazard.detected_hazard_id}" if hazard.evidence else None,
            evidence_available=bool(hazard.evidence), detection_evidence=[m.DetectionEvidence(**{
                key: x.get(key) for key in m.DetectionEvidence.model_fields}) for x in detections]))
        raw.append(_row(hazard))
        refs.append(_ref("detected_hazard", hazard.detected_hazard_id))
        latest = max(hazard.assessments, key=lambda x: x.assessment_version, default=None)
        for assessment in sorted(hazard.assessments, key=lambda x: (x.assessment_version, x.assessment_id)):
            _require(assessment.detected_hazard_id == hazard.detected_hazard_id)
            assessments.append(m.RiskAssessment(
                assessment_id=assessment.assessment_id, finding_id=hazard.detected_hazard_id,
                assessment_version=assessment.assessment_version, saved_status=assessment.status,
                severity=assessment.severity, likelihood=assessment.likelihood, exposure=assessment.exposure,
                saved_score=assessment.risk_score, stored_band=assessment.risk_band,
                scoring_rule_version=assessment.scoring_rule_version, assessed_at=assessment.assessed_at,
                is_latest=assessment is latest, explanation=assessment.explanation, missing_inputs=assessment.missing_inputs))
            raw.append(_row(assessment))
            refs.append(_ref("risk_assessment", assessment.assessment_id, assessment.assessment_version))
        result = latest_assessment_result(hazard)
        effective.append(m.FindingRisk(finding_id=hazard.detected_hazard_id, status=result["status"],
            validated_score=result["risk_score"], validated_band=result["risk_band"]))
    alerts = db.execute(select(Alert).where(Alert.observation_id == observation.observation_id).order_by(Alert.alert_id)).scalars().all()
    if selection.kind == "case" and not alerts:
        raise ReportSourceError(404, "case_not_found")
    if selection.kind == "case":
        refs.append(_ref("safety_case", "observation:" + observation.observation_id))
    finding_ids = {x.finding_id for x in findings}
    assessment_ids = {x.assessment_id for x in assessments}
    assessment_findings = {x.assessment_id: x.finding_id for x in assessments}
    for alert in alerts:
        _require(alert.detected_hazard_id is None or alert.detected_hazard_id in finding_ids)
        _require(alert.assessment_id is None or alert.assessment_id in assessment_ids)
        if alert.assessment_id is not None and alert.detected_hazard_id is not None:
            _require(assessment_findings[alert.assessment_id] == alert.detected_hazard_id)
    raw.extend(_row(x) for x in alerts)
    recommendations = db.execute(select(SafetyRecommendation).where(
        SafetyRecommendation.detected_hazard_id.in_(finding_ids)).order_by(SafetyRecommendation.recommendation_id)).scalars().all() if finding_ids else []
    for recommendation in recommendations:
        _require(recommendation.assessment_id is None or recommendation.assessment_id in assessment_ids)
        if recommendation.assessment_id is not None:
            _require(assessment_findings[recommendation.assessment_id] == recommendation.detected_hazard_id)
    raw.extend(_row(x) for x in recommendations)
    refs.extend(_ref("safety_recommendation", x.recommendation_id) for x in recommendations)
    # Counts of other evaluation versions are not the selected evaluation's
    # source content. A new unrelated version must not invalidate an exact ID.
    raw.append(compliance.get("latest_evaluation"))
    summary = overall_risk_summary(observation)
    decision = (observation.raw_metadata or {}).get("safety_decision") or {}
    safety = m.SafetySection(availability="available" if findings else "partial", temporal_context="current_read",
        recommendations=[{"recommendation_id": x.recommendation_id, "finding_id": x.detected_hazard_id,
                          "assessment_id": x.assessment_id, "text": x.recommendation_text,
                          "priority": x.priority, "status": x.status} for x in recommendations],
        sources=[x for x in refs if x.kind in ("observation", "detected_hazard")], findings=findings, saved_notification=decision.get("outcome"),
        notification_policy_version=decision.get("policy_version"),
        alerts=[m.AlertReference(alert_id=x.alert_id, observation_id=x.observation_id,
            finding_id=x.detected_hazard_id, assessment_id=x.assessment_id, status=x.status,
            risk_band=x.risk_band, created_at=x.created_at) for x in alerts],
        safety_case_id=f"observation:{observation.observation_id}" if alerts else None,
        safety_case_status=case_status(alerts) if alerts else None,
        limitations=["No supported finding does not establish safety. Detector observations are unverified."])
    risk = m.RiskSection(availability="available" if summary["overall_risk_status"] == "assessed" else "partial",
        temporal_context="current_read", sources=[x for x in refs if x.kind == "risk_assessment"],
        assessments=assessments, latest_findings=effective, overall_status=summary["overall_risk_status"],
        overall_score=summary["overall_risk_score"], overall_band=summary["overall_risk_band"],
        provisional=summary["overall_risk_provisional"], limitations=["Invalid saved values remain qualified historical values; they are never repaired or used as validated risk."])
    comp = _compliance(compliance, "current_read", observation.observation_id, selection.compliance_evaluation_id)
    for check in comp.checks:
        _require(set(check.finding_ids).issubset(finding_ids))
    return (m.Identity(observation_id=observation.observation_id, observed_at=observation.observed_at,
            work_area=observation.work_area), safety, risk, comp,
        m.InsuranceSection(availability="not_included", temporal_context="current_read",
            limitations=["No accessible associated Insurance source. Insurance section omitted; this is not a coverage conclusion."]),
        raw, refs, {"compliance_interpretation_version": "saved-compliance-review-v1"}, observation)


def _frozen_safety(snapshot, observation_id):
    temporal = "captured_at_insurance_assessment"
    observation = snapshot.get("observation") or {}
    findings, assessments, latest = [], [], []
    _require(observation.get("observation_id") in (None, observation_id))
    for hazard in observation.get("findings", []):
        _require(hazard.get("observation_id") == observation_id)
        finding_id = hazard["detected_hazard_id"]
        findings.append(m.Finding(finding_id=finding_id, observation_id=observation_id,
            hazard_type=hazard["hazard_type"], source_label=hazard["source_label"],
            supported=hazard.get("supported"),
            confidence=hazard.get("detection_confidence"), detector_name=hazard.get("detector_name"),
            detector_version=hazard.get("detector_version"), detected_at=hazard.get("detected_at"),
            evidence_reference=f"detected_hazard:{finding_id}",
            evidence_available=(hazard.get("evidence_reference") or {}).get("evidence_available")))
        for row in hazard.get("assessment_history", []):
            assessments.append(m.RiskAssessment(assessment_id=row["assessment_id"], finding_id=finding_id,
                assessment_version=row["assessment_version"], saved_status=row["status"],
                severity=row.get("severity"), likelihood=row.get("likelihood"), exposure=row.get("exposure"),
                saved_score=row.get("risk_score"), stored_band=row.get("stored_risk_band"),
                scoring_rule_version=row.get("scoring_rule_version"), assessed_at=row.get("assessed_at"), is_latest=row.get("is_latest", False)))
        result = hazard.get("latest_effective_assessment") or {}
        latest.append(m.FindingRisk(finding_id=finding_id, status=result.get("status", "unavailable"),
            validated_score=result.get("risk_score"), validated_band=result.get("risk_band")))
    alerts = []
    assessment_findings = {x.assessment_id: x.finding_id for x in assessments}
    for row in snapshot.get("alerts", []):
        _require(row.get("observation_id") == observation_id)
        _require(row.get("detected_hazard_id") is None or row["detected_hazard_id"] in {x.finding_id for x in findings})
        if row.get("assessment_id") is not None:
            _require(row["assessment_id"] in assessment_findings)
            _require(row.get("detected_hazard_id") in (None, assessment_findings[row["assessment_id"]]))
        alerts.append(m.AlertReference(alert_id=row["alert_id"], observation_id=observation_id,
            finding_id=row.get("detected_hazard_id"), assessment_id=row.get("assessment_id"),
            status=row.get("status"), risk_band=row.get("risk_band"), created_at=row.get("created_at")))
    case = snapshot.get("safety_case") or {}
    if case:
        _require(case.get("observation_id") == observation_id)
    summary = observation.get("overall_risk") or {}
    limitations = ["Captured Insurance assessment-time context; not refreshed from current Safety records.",
                  "Legacy fields absent from the snapshot remain unavailable."]
    limitations.append("Raw detection boxes and original risk explanations are not reconstructed when absent from this frozen snapshot.")
    finding_refs = [_ref("detected_hazard", x.finding_id) for x in findings]
    risk_refs = [_ref("risk_assessment", x.assessment_id, x.assessment_version) for x in assessments]
    return (m.SafetySection(availability="available" if observation else "unavailable", temporal_context=temporal,
        sources=([_ref("observation", observation_id)] if observation_id else []) + finding_refs,
        findings=findings, alerts=alerts, safety_case_id=case.get("case_id"), safety_case_status=case.get("case_status"),
        limitations=limitations),
        m.RiskSection(availability="partial" if observation else "unavailable", temporal_context=temporal,
            sources=risk_refs,
            assessments=assessments, latest_findings=latest, overall_status=summary.get("overall_risk_status"),
            overall_score=summary.get("overall_risk_score"), overall_band=summary.get("overall_risk_band"),
            provisional=summary.get("overall_risk_provisional"), limitations=limitations))


def _incident_sources(db, actor, selection, now):
    draft = db.get(InsuranceIncidentDraft, selection.incident_id)
    if draft is None:
        raise ReportSourceError(404, "incident_not_found")
    if actor.role != "admin" and draft.created_by_user_id != actor.user_id:
        raise ReportSourceError(403, "incident_access_denied")
    if selection.insurance_assessment_id:
        assessment = db.get(InsuranceAssessmentSnapshot, selection.insurance_assessment_id)
        if assessment is None:
            raise ReportSourceError(404, "insurance_assessment_not_found")
        _require(assessment.incident_id == draft.incident_id)
    else:
        assessment = db.execute(select(InsuranceAssessmentSnapshot).where(
            InsuranceAssessmentSnapshot.incident_id == draft.incident_id).order_by(
                InsuranceAssessmentSnapshot.assessment_version.desc(), InsuranceAssessmentSnapshot.created_at.desc(),
                InsuranceAssessmentSnapshot.assessment_id.desc()).limit(1)).scalar_one_or_none()
    if assessment is None:
        identity = m.Identity(incident_id=draft.incident_id, observation_id=draft.observation_id, occurred_at=draft.occurred_at)
        empty = dict(availability="unavailable", temporal_context="current_read", limitations=["Saved draft only: no Insurance assessment/source snapshot exists. No assessment was generated."])
        financial = copy.deepcopy(draft.financial_inputs or {})
        components = [{"name": key.removesuffix("_cost"), "amount": financial.get(key)}
            for key in ("medical_cost", "property_damage_cost", "business_interruption_cost", "other_cost")]
        draft_financial = _financials({**financial, "components": components})
        insurance = m.InsuranceSection(**empty, draft_revision=draft.draft_revision,
            sources=[_ref("incident_draft", draft.incident_id, draft.draft_revision)],
            injury_statements=_injury_statements(draft.severity_evidence or []), financials=draft_financial)
        return identity, m.SafetySection(**empty), m.RiskSection(**empty), m.ComplianceSection(**empty), insurance, [_row(draft)], insurance.sources, {}, None
    snapshot = copy.deepcopy(assessment.report_snapshot)
    _require(isinstance(snapshot, dict), "invalid_saved_snapshot")
    revision = db.execute(select(InsuranceIncidentDraftRevision).where(
        InsuranceIncidentDraftRevision.incident_id == draft.incident_id,
        InsuranceIncidentDraftRevision.revision_number == assessment.draft_revision_number)).scalar_one_or_none()
    _require(revision is not None)
    _require(assessment.input_snapshot.get("draft_revision") == assessment.draft_revision_number)
    _require(revision.draft_snapshot == {k: v for k, v in assessment.input_snapshot.items() if k != "draft_revision"})
    obs_id = assessment.observation_id
    evaluation_id = assessment.compliance_evaluation_id
    _require(assessment.input_snapshot.get("observation_id") == obs_id)
    # Verify original reference integrity without reading newer decisions.
    if evaluation_id:
        evaluation = db.get(ComplianceEvaluation, evaluation_id)
        _require(evaluation is not None and evaluation.observation_id == obs_id)
    report = snapshot.get("insurance_report") or {}
    _require(report.get("incident_id") in (None, draft.incident_id))
    _require(report.get("observation_id") in (None, obs_id))
    _require(report.get("compliance_evaluation_id") in (None, str(evaluation_id) if evaluation_id else None))
    observation_payload = snapshot.get("observation") or {}
    _require(observation_payload.get("observation_id") in (None, obs_id))
    _check_evidence_links(snapshot.get("source_references", []), obs_id)
    identity = m.Identity(incident_id=draft.incident_id, observation_id=obs_id,
        observed_at=observation_payload.get("observed_at"), occurred_at=assessment.input_snapshot.get("incident_occurred_at", report.get("occurred_at")),
        work_area=observation_payload.get("work_area"))
    temporal = "captured_at_insurance_assessment"
    refs = [_ref("insurance_assessment", assessment.assessment_id, assessment.assessment_version),
            _ref("incident_revision", draft.incident_id, assessment.draft_revision_number)]
    supported = assessment.report_schema_version == REPORT_SCHEMA_VERSION and report.get("schema_version") == REPORT_SCHEMA_VERSION
    if supported:
        safety, risk = _frozen_safety(snapshot, obs_id)
        comp = _compliance(snapshot.get("compliance"), temporal, obs_id, evaluation_id)
        finding_ids = {x.finding_id for x in safety.findings}
        for check in comp.checks:
            _require(set(check.finding_ids).issubset(finding_ids))
    else:
        unavailable = dict(availability="legacy_unsupported", temporal_context=temporal,
            limitations=["Unsupported saved report schema; historical source content has not been reinterpreted."])
        safety, risk, comp = m.SafetySection(**unavailable), m.RiskSection(**unavailable), m.ComplianceSection(**unavailable)
    reviews = db.execute(select(InsuranceHumanReview).where(InsuranceHumanReview.assessment_id == assessment.assessment_id)
        .order_by(InsuranceHumanReview.created_at, InsuranceHumanReview.review_id)).scalars().all()
    severity = report.get("severity") or {} if supported else {}
    insurance = m.InsuranceSection(availability="available" if supported else "legacy_unsupported", temporal_context=temporal,
        sources=refs, assessment_id=assessment.assessment_id, assessment_version=assessment.assessment_version,
        draft_revision=assessment.draft_revision_number, assessment_created_at=assessment.created_at,
        assessment_creator=assessment.created_by_user_id, report_schema_version=assessment.report_schema_version,
        severity=severity.get("severity"), severity_evidence_status=severity.get("status"),
        severity_rule_version=assessment.severity_rule_version, severity_explanation=severity.get("explanation"),
        injury_statements=_injury_statements(assessment.input_snapshot.get("severity_evidence", [])) if supported else [],
        financials=_financials(report.get("exposure")) if supported else None,
        reviews=[_review(_row(x)) for x in reviews], review_history_as_of=now,
        limitations=["Assessment facts are frozen. Insurance reviews below are separate read-time history, not claim decisions."])
    # Only current image metadata may be read; it is never historical Safety context.
    image_observation = db.get(Observation, obs_id) if obs_id else None
    _require(not obs_id or image_observation is not None)
    return identity, safety, risk, comp, insurance, [_row(assessment), _row(revision), *[_row(x) for x in reviews]], refs, snapshot.get("provenance") or {}, image_observation


@dataclass(frozen=True)
class LoadedReport:
    report: m.ConsolidatedReport
    images: tuple[tuple[str, bytes], ...]


def _evidence(observation):
    refs, images = [], []
    if observation is None:
        return refs, images
    metadata = observation.raw_metadata if isinstance(observation.raw_metadata, dict) else {}
    for variant in ("original", "annotated"):
        status, data, digest, size = "unavailable", None, None, None
        try:
            path, _ = get_observation_image_path(observation.observation_id, variant, metadata.get("image"))
            with path.open("rb") as stream:
                data = stream.read(MAX_IMAGE_BYTES + 1)
            size = len(data)
            if size > MAX_IMAGE_BYTES:
                # Only a bounded prefix was read. Never label its size/hash as
                # the size/hash of the entire excluded file.
                status, digest, size = "too_large", None, None
            else:
                digest = hashlib.sha256(data).hexdigest()
                status = "unreadable"
                with Image.open(BytesIO(data)) as image:
                    if image.width * image.height <= MAX_IMAGE_PIXELS and image.format in ("JPEG", "PNG", "WEBP"):
                        image.verify()
                        status = "available"
                if status == "available":
                    with Image.open(BytesIO(data)) as image:
                        display = ImageOps.exif_transpose(image).convert("RGB")
                        display.thumbnail((1280, 960))
                        output = BytesIO()
                        display.save(output, format="JPEG", quality=80)
                        images.append((variant, output.getvalue()))
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            if status == "available":
                status = "unreadable"
        refs.append(m.EvidenceReference(observation_id=observation.observation_id, variant=variant,
            availability=status, sha256=digest, byte_count=size))
    return refs, images


def load_authorized_report(db: Session, actor: UserAccount, selection: m.ReportSelection, *, consistency="fixture_transaction") -> LoadedReport:
    """Caller supplies one authorized, consistent read session, never client facts."""
    if not actor.is_active:
        raise ReportSourceError(401, "invalid_session")
    if actor.role not in ("admin", "safety_officer"):
        raise ReportSourceError(403, "manager_role_required")
    now = datetime.now(timezone.utc)
    try:
        identity, safety, risk, compliance, insurance, raw, refs, provenance, observation = (
            _observation_sources(db, selection) if selection.kind in {"observation", "case"} else _incident_sources(db, actor, selection, now))
        associated = []
        if selection.kind in {"observation", "case"}:
            matching_assessments = select(InsuranceAssessmentSnapshot.assessment_id).where(
                InsuranceAssessmentSnapshot.incident_id == InsuranceIncidentDraft.incident_id,
                InsuranceAssessmentSnapshot.observation_id == identity.observation_id).exists()
            query = select(InsuranceIncidentDraft).where(or_(
                InsuranceIncidentDraft.observation_id == identity.observation_id, matching_assessments))
            if actor.role != "admin":
                query = query.where(InsuranceIncidentDraft.created_by_user_id == actor.user_id)
            drafts = db.execute(query.order_by(InsuranceIncidentDraft.incident_id)).scalars().all()
            for draft in drafts:
                raw.append(_row(draft))
                try:
                    selected_assessment = db.execute(select(InsuranceAssessmentSnapshot.assessment_id).where(
                        InsuranceAssessmentSnapshot.incident_id == draft.incident_id,
                        InsuranceAssessmentSnapshot.observation_id == identity.observation_id).order_by(
                            InsuranceAssessmentSnapshot.assessment_version.desc(), InsuranceAssessmentSnapshot.assessment_id.desc()).limit(1)).scalar_one_or_none()
                    linked = _incident_sources(db, actor, m.IncidentSelection(kind="incident", incident_id=draft.incident_id,
                        insurance_assessment_id=selected_assessment), now)
                    _require(linked[0].observation_id == identity.observation_id)
                    section = linked[4]
                    raw.extend(linked[5]); refs.extend(linked[6])
                except ReportSourceError as error:
                    section = m.InsuranceSection(availability="unavailable", temporal_context="current_read",
                        sources=[_ref("incident_draft", draft.incident_id)],
                        limitations=["Associated saved source unavailable or inconsistent: " + error.code])
                    raw.append({"incident_id": draft.incident_id, "source_error": error.code})
                section.incident_id = draft.incident_id
                associated.append(section)
            if associated:
                insurance = associated[0]  # Backwards-compatible first section, list contains ALL linked incidents.
        evidence_refs, images = _evidence(observation)
        evidence = m.EvidenceSection(availability="available" if evidence_refs and all(x.availability == "available" for x in evidence_refs) else "partial" if images else "unavailable",
            temporal_context="current_read", items=evidence_refs,
            limitations=["Optional retained image bytes are read at generation; they are not frozen in Insurance snapshots.",
                "At most two images, each up to 10 MiB and 20 million pixels. Missing/unreadable/oversized evidence remains explicit."])
        report = m.ConsolidatedReport(generated_at=now, generated_by_user_id=actor.user_id, generated_by_role=actor.role,
            selection=selection, identity=identity, safety=safety, site_risk=risk, compliance=compliance, insurance=insurance,
            associated_insurance=associated,
            evidence=evidence, narrative=m.report_narrative(identity, safety, risk, compliance, insurance),
            provenance=m.Provenance(source_read_consistency=consistency,
                compliance_interpretation_version=provenance.get("compliance_interpretation_version"),
                compliance_captured_at=provenance.get("compliance_captured_at"), sources=refs + safety.sources + risk.sources + compliance.sources,
                source_record_fingerprint=_hash(raw)))
        stable = report.model_dump(mode="json", exclude={"generated_at", "generation_id", "source_fingerprint"})
        stable["insurance"].pop("review_history_as_of", None)
        for section in stable["associated_insurance"]:
            section.pop("review_history_as_of", None)
        report.source_fingerprint = _hash(stable)
        return LoadedReport(report, tuple(images))
    except ReportSourceError:
        raise
    except (ValidationError, ValueError, TypeError, KeyError, AttributeError) as error:
        raise ReportSourceError(409, "invalid_saved_source") from error
