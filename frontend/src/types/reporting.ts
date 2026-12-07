/** Mirrors backend/app/reporting_agent.py; values are saved server projections. */
export type ReportSelection =
  | { kind: 'observation' | 'case'; observation_id: string; compliance_evaluation_id?: string | null }
  | { kind: 'incident'; incident_id: string; insurance_assessment_id?: string | null };
export interface ReportSource { kind: string; identifier: string; version: string | null }
export interface ReportSection {
  availability: 'available' | 'partial' | 'unavailable' | 'not_included' | 'legacy_unsupported';
  temporal_context: 'current_read' | 'captured_at_insurance_assessment';
  sources: ReportSource[]; limitations: string[];
}
export interface ReportReview {
  compliance_status?: string | null;
  review_id: number; reviewer_user_id: string; decision: string; note: string | null;
  original_note: string | null; evidence_reference: string | null; created_at: string | null;
  evaluation_result_id: number | null; review_kind: string | null; inspection_result: string | null;
  observation_id: string | null; work_area: string | null; rule_id: string | null; policy_version: string | null;
}
export interface ConsolidatedReport {
  schema_version: 'consolidated-report-v1'; renderer_version: 'consolidated-pdf-v1';
  generation_id: string; generated_at: string; generated_by_user_id: string; generated_by_role: string;
  selection: ReportSelection; source_fingerprint: string; narrative: string[]; limitations: string[];
  identity: { observation_id: string | null; incident_id: string | null; observed_at: string | null; occurred_at: string | null; work_area: string | null };
  safety: ReportSection & {
    recommendations?: { recommendation_id: number; finding_id: number; assessment_id: number | null; text: string; priority: string | null; status: string }[];
    findings: { finding_id: number; observation_id: string; hazard_type: string; source_label: string;
      supported: boolean | null; confidence: number | null; detector_name: string | null; detector_version: string | null;
      detected_at: string | null; evidence_reference: string | null; evidence_available: boolean | null;
      detection_evidence: { class_name: string; class_id: number | null; confidence: number | null; x_min: number | null; y_min: number | null; x_max: number | null; y_max: number | null }[];
    }[];
    saved_notification: string | null; notification_policy_version: string | null;
    alerts: { alert_id: number; observation_id: string; finding_id: number | null; assessment_id: number | null; status: string | null; risk_band: string | null; created_at: string | null }[];
    safety_case_id: string | null; safety_case_status: string | null;
  };
  site_risk: ReportSection & {
    overall_status: string | null; overall_score: number | null; overall_band: string | null; provisional: boolean | null;
    latest_findings: { finding_id: number; status: string; validated_score: number | null; validated_band: string | null }[];
    assessments: { assessment_id: number; finding_id: number; assessment_version: number; saved_status: string;
      severity: number | null; likelihood: number | null; exposure: number | null; saved_score: number | null;
      stored_band: string | null; scoring_rule_version: string | null; assessed_at: string | null; is_latest: boolean;
      explanation: string | null; missing_inputs: string[] | null }[];
  };
  compliance: ReportSection & {
    evaluation_id: string | null; policy_version: string | null; evaluated_at: string | null;
    evaluator_user_id: string | null; evaluation_status: string | null;
    checks: { compliance_status?: string | null; applicability_state?: string | null; result_id: number; rule_id: string; policy_version: string; original_result: string | null;
      original_automated_outcome: string | null; effective_outcome: 'COMPLIANT' | 'NON_COMPLIANT' | 'UNCERTAIN' | null;
      interpretation_supported: boolean; applicability: string | null; original_automated_explanation: string | null;
      evidence_references: string[]; finding_ids: number[]; reviews: ReportReview[]; unresolved: boolean | null }[];
  };
  associated_insurance?: ConsolidatedReport['insurance'][];
  insurance: ReportSection & {
    incident_id?: string | null;
    assessment_id: string | null; assessment_version: number | null; draft_revision: number | null;
    assessment_created_at: string | null; assessment_creator: string | null; report_schema_version: string | null;
    severity: string | null; severity_evidence_status: string | null; severity_rule_version: string | null;
    severity_explanation: string | null; injury_statements: { source_reference: string; reported_severity: string; verified: boolean }[];
    financials: { currency: string | null; basis: string | null; source_reference: string | null;
      components: { name: string; amount: string | null }[]; known_subtotal: string | null; total_exposure: string | null;
      completeness: string | null; missing_components: string[]; rule_version: string | null; explanation: string | null } | null;
    reviews: ReportReview[]; review_history_as_of: string | null;
  };
  evidence: ReportSection & { items: { observation_id: string; variant: 'original' | 'annotated';
    availability: 'available' | 'unavailable' | 'unreadable' | 'too_large'; sha256: string | null; byte_count: number | null;
    temporal_context: 'current_retained_bytes' }[] };
  provenance: { source_read_consistency: 'postgresql_repeatable_read' | 'fixture_transaction';
    compliance_interpretation_version: string | null; compliance_captured_at: string | null;
    sources: ReportSource[]; source_record_fingerprint: string };
}
