export type RiskBand = 'Low' | 'Moderate' | 'High' | 'Critical';
export type UserRole = 'user' | 'safety_officer' | 'admin';

export interface AuthUser {
  user_id: string;
  email: string;
  role: UserRole;
}

export interface CompliancePolicy {
  rule_id: string;
  name: string;
  category: string;
  requirement: string;
  related_hazard_type: string | null;
  explicit_model_label: string | null;
  required_components: string[] | null;
  evaluation_method: string;
  applicable_conditions: string;
  evidence_expectations: string;
  automatic_assessment_supported: boolean;
  manual_inspection_required: boolean;
  policy_version: string;
  operational: boolean;
  configuration_status: 'verified' | 'unverified' | 'mixed' | 'not_configured' | 'unavailable';
  verified_assignment_count: number;
  unverified_assignment_count: number;
}

export interface WorkAreaPolicyAssignment {
  applicability_state?: 'Applicable' | 'Non-applicable' | 'Unverified';
  assignment_id: number;
  work_area: string;
  rule_id: string;
  policy_version: string;
  applicability: 'applicable' | 'not_applicable';
  source_reference: string;
  required_components: string[] | null;
  revision: number;
  supersedes_assignment_id: number | null;
  configured_by_user_id: string;
  configured_at: string;
  verification_state: 'unverified' | 'verified';
  verified_by_user_id: string | null;
  verified_at: string | null;
}

export interface ComplianceEvaluationListItem {
  evaluation_id: string;
  observation_id: string;
  work_area: string | null;
  policy_version: string;
  evaluation_status: 'completed' | 'needs_review';
  evaluated_at: string;
  created_by_user_id: string;
}

export interface ComplianceQueueFilters {
  observation_id?: string;
  work_area?: string;
  start?: string;
  end?: string;
  workflow?: 'all' | 'not_checked' | 'evaluated' | 'reviewed';
  limit?: number;
  offset?: number;
}
export interface ComplianceQueuePage {
  items: { observation: ObservationDetailResponse; latest_evaluation: ComplianceEvaluationListItem | null;
    workflow_status: 'not_checked' | 'evaluated' | 'reviewed' }[];
  total: number;
  limit: number;
  offset: number;
}

export interface ComplianceEvaluationResult {
  compliance_status?: 'Compliant' | 'Non-compliant' | 'Needs verification' | 'Not checked';
  status_code?: 'COMPLIANT' | 'NON_COMPLIANT' | 'UNCERTAIN' | 'NOT_CHECKED';
  applicability_state?: 'Applicable' | 'Non-applicable' | 'Unverified';
  evaluation_result_id: number;
  rule_id: string;
  policy_version: string;
  check_id: string;
  result: ComplianceChecklistResult['result'];
  review_required: boolean;
  snapshot: ComplianceChecklistResult;
  review_history: ComplianceReviewRecord[];
  effective_outcome?: AutomaticPpeCheck['outcome'];
}

export interface ComplianceReviewRecord {
  review_id: number;
  evaluation_result_id?: number;
  reviewer_user_id: string;
  decision: 'approved' | 'rejected' | 'more_evidence';
  review_kind?: 'decision' | 'positive_inspection' | 'manual_assessment';
  compliance_status?: 'COMPLIANT' | 'NON_COMPLIANT' | 'UNCERTAIN' | 'NOT_CHECKED' | null;
  inspection_result?: 'confirmed_present' | 'observed_absent' | 'inconclusive' | null;
  inspection_context?: { observation_id?: string | null; work_area?: string | null; rule_id?: string | null; policy_version?: string | null } | null;
  note: string;
  evidence_reference: string | null;
  created_at: string;
}

export interface ComplianceEvaluation extends ComplianceEvaluationListItem {
  results: ComplianceEvaluationResult[];
  event_snapshot?: Record<string, unknown>;
}

export interface InsurancePreviewRequest {
  incident_id: string;
  incident_occurred_at?: string;
  severity_evidence: { source_reference: string; reported_severity: 'none_reported' | 'minor' | 'moderate' | 'serious' | 'fatal' | 'unknown' }[];
  financials: {
    currency: string;
    basis: 'recorded' | 'hypothetical' | null;
    source_reference: string | null;
    medical_cost: string | null;
    property_damage_cost: string | null;
    business_interruption_cost: string | null;
    other_cost: string | null;
  };
}

export interface InsurancePreviewResponse {
  preview_only: true;
  persisted: false;
  observation: {
    observation_id: string;
    observed_at: string;
    work_area: string | null;
    overall_risk: { overall_risk_score: number | null; overall_risk_band: RiskBand | null; overall_risk_status: string; overall_risk_provisional: boolean; pending_assessment_count: number; incomplete_assessment_count: number };
    findings: {
      detected_hazard_id: number;
      hazard_type: string;
      source_label: string;
      detection_confidence: number | null;
      evidence_reference: Record<string, unknown>;
      assessment_history: Record<string, unknown>[];
      latest_effective_assessment: Record<string, unknown>;
    }[];
  };
  alerts: { alert_id: number; status: AlertStatus; created_at: string; review_required: boolean }[];
  safety_case: { case_id: string; case_status: SafetyCaseStatus; alert_count: number; unresolved_alert_count: number } | null;
  evidence: { original_available: boolean; annotated_available: boolean; references: Record<string, unknown>[] };
  compliance: {
    availability: string;
    review_status: string;
    review_required: boolean;
    message: string;
    evaluation_count: number;
    latest_evaluation: null | {
      evaluation_id: string;
      observation_id: string;
      policy_version: string;
      evaluation_status: string;
      evaluated_at: string;
      results: {
        evaluation_result_id: number;
        rule_id: string;
        result: ComplianceChecklistResult['result'];
        review_required: boolean;
        review_history: ComplianceReviewRecord[];
        original_automated_outcome?: string;
        effective_outcome?: AutomaticPpeCheck['outcome'] | null;
        interpretation_supported?: boolean;
        snapshot?: Record<string, unknown>;
        policy_context?: { applicability: string; work_area: string | null; policy_version: string; rule_id: string };
        decoded_review_history?: ComplianceReviewRecord[];
        latest_review?: ComplianceReviewRecord | null;
      }[];
    };
  };
  insurance_report: {
    schema_version: string;
    incident_id: string;
    occurred_at: string | null;
    observation_id: string | null;
    alert_ids: number[];
    compliance_evaluation_id: string | null;
    review_required: boolean;
    human_review_before_external_use: boolean;
    claim_decision: null;
    explanation: string;
    severity: { severity: string; status: string; review_required: boolean; evidence_references: string[]; rule_version: string; explanation: string };
    exposure: { currency: string; basis: string | null; source_reference: string | null; known_subtotal: string | null; total_exposure: string | null; missing_components: string[]; status: string; review_required: boolean; rule_version: string; explanation: string; components: { name: string; amount: string | null }[] };
  };
  source_references: Record<string, unknown>[];
  provenance: Record<string, unknown>;
}

export interface InsuranceDraftFields {
  observation_id: string | null;
  incident_occurred_at: string | null;
  severity_evidence: InsurancePreviewRequest['severity_evidence'];
  financials: InsurancePreviewRequest['financials'];
}

export interface InsuranceDraft extends InsuranceDraftFields {
  incident_id: string;
  draft_revision: number;
  created_by_user_id: string;
  updated_by_user_id: string;
  created_at: string;
  updated_at: string;
}

export interface InsuranceHistoryPage<T> { items: T[]; limit: number; has_more: boolean; next_before: number | null }
export type InsuranceAssessmentSummary = Omit<InsuranceAssessment, 'input_snapshot' | 'report_snapshot' | 'source_references' | 'review_history'> & { review_count: number };

export interface InsuranceDraftRevision {
  idempotency_key: string;
  draft_revision_id: number;
  incident_id: string;
  revision_number: number;
  mutation_type: 'created' | 'updated';
  actor_user_id: string;
  created_at: string;
  draft_snapshot: InsuranceDraftFields & { incident_id: string };
}

export interface InsuranceHumanReview {
  review_id: number;
  assessment_id: string;
  reviewer_user_id: string;
  decision: 'reviewed' | 'more_information_required';
  note: string;
  evidence_reference: string | null;
  created_at: string;
}

export type InsuranceReportSnapshot = Omit<InsurancePreviewResponse, 'preview_only' | 'persisted' | 'observation'> & {
  preview_only: boolean;
  persisted: boolean;
  observation: InsurancePreviewResponse['observation'] | null;
};

export interface InsuranceAssessment {
  assessment_id: string;
  incident_id: string;
  assessment_version: number;
  draft_revision_number: number;
  observation_id: string | null;
  compliance_evaluation_id: string | null;
  report_schema_version: string;
  severity_rule_version: string;
  exposure_rule_version: string;
  input_snapshot: InsuranceDraftFields & { incident_id: string; draft_revision: number };
  report_snapshot: InsuranceReportSnapshot;
  source_references: Record<string, unknown>[];
  created_by_user_id: string;
  created_at: string;
  review_history: InsuranceHumanReview[];
}

export interface InsurancePage<T> { items: T[]; total: number; limit?: number; offset?: number }
export type InsuranceCreateInput = InsuranceDraftFields & { incident_id: string };
export type InsuranceUpdateInput = InsuranceDraftFields & { expected_revision: number };
export type InsuranceReviewInput = Pick<InsuranceHumanReview, 'decision' | 'note' | 'evidence_reference'>;

export interface ComplianceOverview {
  verified_policy_assignment_count: number;
  saved_evaluation_count: number;
  violation_result_count: number;
  needs_review_result_count: number;
  reviewed_result_count: number;
  review_pending_result_count: number;
  counting_units: Record<string, string>;
}

export interface ComplianceChecklistResult {
  check_id: string;
  observation_id: string;
  detected_hazard_id: number | null;
  rule_id: string;
  policy_version: string;
  result: 'Pass' | 'Violation' | 'Needs Review' | 'Not Applicable';
  applicability: 'applicable' | 'not_applicable' | 'unknown';
  reason: string;
  evidence_references: Record<string, unknown>[];
  checked_at: string;
  review_required: boolean;
  review_status: 'required' | 'not_required';
}

export interface ComplianceChecklist {
  observation_id: string;
  observed_at: string;
  policy_version: string;
  preview_only: boolean;
  checked_at: string;
  related_alerts: { alert_id: number; status: 'open' | 'acknowledged' | 'resolved' | 'dismissed' }[];
  results: ComplianceChecklistResult[];
  demo_ppe_screening?: DemoPPEScreening | null;
  automatic_ppe_evaluation?: AutomaticPpeEvaluation | null;
  catalogue_evaluation?: { results: { rule_id: string; applicability_state: string; compliance_status: string; automatic_assessment_supported: boolean }[] } | null;
}

export interface AutomaticPpeCheck {
  check_id: string;
  rule_id: string;
  rule_version: string;
  outcome: 'COMPLIANT' | 'NON_COMPLIANT' | 'UNCERTAIN';
  reason: string;
  screening_confidence: number | null;
  evidence_references: Record<string, unknown>[];
  detected_hazard_ids: number[];
  review_required: boolean;
  applicability: string;
  evaluation_result_id?: number;
  review_history?: ComplianceReviewRecord[];
  effective_outcome?: 'COMPLIANT' | 'NON_COMPLIANT' | 'UNCERTAIN';
}

export interface AutomaticPpeEvaluation {
  observation_id: string;
  observed_at: string;
  policy_version: string;
  evaluated_at: string;
  preview_only: boolean;
  overall_outcome: 'COMPLIANT' | 'NON_COMPLIANT' | 'UNCERTAIN';
  results: AutomaticPpeCheck[];
  metrics: { compliance_rate: number | null; compliant_checks: number; non_compliant_checks: number; uncertain_checks: number; unassessed_checks: number; denominator: number };
}

export interface DemoPPEScreening {
  name: string;
  rule_version: string;
  policy_version: string;
  provisional: boolean;
  preview_only: boolean;
  applicability_basis: string;
  policy_count: number;
  assessed_count: number;
  potential_violation_count: number;
  supported_met_count: number;
  uncertain_count: number;
  unmatched_finding_count: number;
  percentage_supported_met: number | null;
  percentage_denominator: number;
  methodology: string;
  confidence_review_cutoff: number;
  status: string;
  results: {
    rule_id: string; name: string; requirement: string;
    result: 'Supported as met' | 'Potential violation' | 'Needs Review';
    potential_violation: boolean; sufficient_evidence: boolean; human_review_required: boolean;
    reason: string; missing_information: string[];
    evidence_references: Record<string, unknown>[];
    findings: { detected_hazard_id: number; source_label: string; hazard_type: string; confidence: number | null; evidence_references: Record<string, unknown>[] }[];
  }[];
}

export interface TokenResponse {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
}

export interface DetectedHazardResponse {
  observation_id: string;
  hazard_type: string;
  source_label: string;
  detection_confidence: number | null;
}

export interface AssessmentResponse {
  observation_id: string;
  hazard_type: string;
  source_label: string;
  severity: number;
  likelihood: number;
  exposure: number;
  risk_score: number;
  risk_band: RiskBand;
  detection_confidence: number | null;
  explanation: string;
}

export type SafetyDecisionOutcome = 'alert' | 'warning' | 'no_alert' | 'pending';

export interface DecisionEvidenceResponse {
  hazard_type: string;
  source_label: string;
  detection_confidence: number | null;
  risk_score: number | null;
  risk_band: RiskBand | null;
}

export interface SafetyDecisionResponse {
  outcome: SafetyDecisionOutcome;
  reason: string;
  risk_band: RiskBand | null;
  priority: string;
  supporting_evidence: DecisionEvidenceResponse[];
  policy_version: string;
}

export interface AssessmentsResponse {
  observation_id: string;
  detected_hazards: DetectedHazardResponse[];
  assessments: AssessmentResponse[];
  pending_hazards: DetectedHazardResponse[];
  safety_decision: SafetyDecisionResponse;
  annotated_image?: string | null;
}

export interface PersistedAssessmentResponse {
  assessment_id?: number | null;
  assessment_version: number;
  status: 'pending' | 'completed';
  severity?: number | null;
  likelihood?: number | null;
  exposure?: number | null;
  risk_score?: number | null;
  risk_band?: RiskBand | null;
  explanation?: string | null;
  missing_inputs?: string[] | null;
  scoring_rule_version: string;
  assessed_at?: string | null;
  created_at?: string | null;
}

export interface PendingAssessmentContext {
  people_count?: number;
  duration_minutes?: number;
  repeated_count?: number;
}

export type AssessmentFilter = 'All' | 'Pending' | RiskBand;
export type AssessmentCounts = Record<Exclude<AssessmentFilter, 'All'>, number>;
export interface ObservationFilters {
  risk?: AssessmentFilter;
  work_area?: string;
  start?: string;
  end?: string;
  observation_id?: string;
  sort?: 'newest' | 'oldest';
  limit?: number;
  offset?: number;
}
export interface ObservationQueryResponse {
  items: (ObservationDetailResponse & { assessment_counts: AssessmentCounts })[];
  total: number;
  limit: number;
  offset: number;
  assessment_counts: AssessmentCounts;
  observation_counts: AssessmentCounts;
  unfiltered_risk_total: number;
}
export interface AssessmentContextResponse {
  observation_id: string;
  detected_hazard_id: number;
  assessment_id: number;
  revision: number;
  context: { people_count: number | null; duration_minutes: number | null; repeated_count: number | null };
  assessment: PersistedAssessmentResponse;
  safety_decision: SafetyDecisionResponse;
  audit_history: AssessmentCorrectionAudit[];
  reconciliation: { review_required: boolean; alert_ids: number[]; reason: string | null; state: 'review_required' | 'linked' | 'deferred_pending' | 'unchanged' };
}
export interface AssessmentCorrectionAudit {
  assessment_id: number;
  revision: number;
  previous_values: AssessmentContextResponse['context'];
  updated_values: Required<PendingAssessmentContext>;
  previous_result: { status: string; risk_score: number | null; risk_band: RiskBand | null };
  updated_result: { status: string; risk_score: number; risk_band: RiskBand };
  previous_decision: SafetyDecisionResponse;
  updated_decision: SafetyDecisionResponse;
  previous_observation_decision: SafetyDecisionResponse | null;
  updated_observation_decision: SafetyDecisionResponse;
  changed_by_user_id: string;
  changed_at: string;
}

export interface AssessmentCompletionResponse {
  assessment_id: number;
  observation_id: string;
  hazard_type: string;
  source_label: string;
  people_count: number;
  duration_minutes: number;
  repeated_count: number;
  assessment: PersistedAssessmentResponse;
  safety_decision: SafetyDecisionResponse;
  alert_id: number | null;
  alert_ids: number[];
  completion_audit: {
    previous_status: 'pending';
    completed_at: string;
    completed_by_user_id: string;
    provided_context: PendingAssessmentContext;
    new_context: PendingAssessmentContext;
    resolved_context: Required<PendingAssessmentContext>;
  };
}

export interface PersistedHazardResponse {
  detected_hazard_id?: number | null;
  hazard_type: string;
  source_label: string;
  detection_confidence?: number | null;
  detected_at?: string | null;
  detector_name?: string | null;
  evidence?: Record<string, unknown> | null;
  assessments: PersistedAssessmentResponse[];
}

export interface ObservationDetailResponse {
  observation_id: string;
  observed_at: string;
  source: string;
  work_area?: string | null;
  people_count?: number | null;
  duration_minutes?: number | null;
  repeated_count?: number | null;
  detection_confidence?: number | null;
  raw_metadata?: Record<string, unknown> | null;
  created_at?: string | null;
  updated_at?: string | null;
  detected_hazards: PersistedHazardResponse[];
  overall_risk_score: number | null;
  overall_risk_band: RiskBand | null;
  overall_risk_provisional: boolean;
  overall_risk_status: 'assessed' | 'provisional' | 'pending' | 'incomplete' | 'no_supported_findings';
  completed_assessment_count: number;
  pending_assessment_count: number;
  incomplete_assessment_count: number;
  total_assessed_findings: number;
}

export interface ExperimentalDetectionItem {
  class_name: string;
  confidence: number;
  box: [number, number, number, number];
  class_id?: number | null;
  is_hazard: boolean;
}

export interface ExperimentalSafetyFinding {
  hazard_type: string;
  source_label: string;
  confidence?: number | null;
}

export interface ExperimentalRecommendation {
  hazard_type: string;
  recommendation_text: string;
  priority: string;
  status: string;
}

export interface ExperimentalAlertDecision {
  alert_recommended: boolean;
  reason: string;
  priority: string;
}

export interface ExperimentalSafetyDetectResponse {
  image_width: number;
  image_height: number;
  detections: ExperimentalDetectionItem[];
  detected_hazards: ExperimentalSafetyFinding[];
  assessments: AssessmentResponse[];
  recommendations: ExperimentalRecommendation[];
  alert: ExperimentalAlertDecision;
  safety_decision: SafetyDecisionResponse;
  routing_decision: 'safety_review_required' | 'no_supported_ppe_violations' | 'assessment_pending';
  routing_status: 'review_required' | 'no_findings' | 'pending';
  routing_reason: string;
  is_risk_assessed: boolean;
  status_note: string;
}

export interface ImageAssessmentParams {
  observation_id?: string;
  work_area?: string;
  people_count?: number;
  duration_minutes?: number;
  repeated_count?: number;
}

export interface AlertObservationSummary {
  observation_id: string;
  observed_at: string;
  source: string;
  work_area?: string | null;
}

export interface AlertViolationSummary {
  detected_hazard_id: number;
  hazard_type: string;
  source_label: string;
  confidence?: number | null;
  detected_at: string;
  evidence?: Record<string, unknown> | null;
}

export interface AlertAssessmentSummary {
  assessment_id: number;
  status: 'pending' | 'completed';
  risk_score?: number | null;
  risk_band?: RiskBand | null;
}

export type AlertStatus = 'open' | 'acknowledged' | 'resolved' | 'dismissed';

export interface AlertDetailResponse {
  review_required: boolean;
  reconciliation_reason: string | null;
  current_assessment: AlertAssessmentSummary | null;
  alert_id: number;
  observation_id: string;
  detected_hazard_id?: number | null;
  assessment_id?: number | null;
  alert_type: string;
  message: string;
  risk_band?: RiskBand | null;
  status: AlertStatus;
  recipient?: string | null;
  created_at: string;
  acknowledged_at?: string | null;
  resolved_at?: string | null;
  dismissed_at?: string | null;
  observation: AlertObservationSummary;
  violation?: AlertViolationSummary | null;
  assessment?: AlertAssessmentSummary | null;
}

export type SafetyCaseStatus = AlertStatus | 'mixed_closed';

export interface SafetyCaseResponse {
  case_id: string;
  observation_id: string;
  observed_at: string;
  work_area: string | null;
  evidence: { original_available: boolean; annotated_available: boolean };
  overall_risk_score: number | null;
  overall_risk_band: RiskBand | null;
  overall_risk_status: ObservationDetailResponse['overall_risk_status'];
  overall_risk_provisional: boolean;
  case_status: SafetyCaseStatus;
  alert_count: number;
  alert_status_counts: Record<AlertStatus, number>;
  unresolved_alert_count: number;
  review_required: boolean;
  alerts: AlertDetailResponse[];
  findings: PersistedHazardResponse[];
  assessment_corrections: AssessmentCorrectionAudit[];
}

export interface SafetyCaseFilters {
  work_area?: string;
  status?: SafetyCaseStatus;
  start?: string;
  end?: string;
  search?: string;
  sort?: 'newest' | 'oldest';
  limit?: number;
  offset?: number;
}

export interface SafetyCaseListResponse {
  total_cases: number;
  total_alerts: number;
  limit: number;
  offset: number;
  items: SafetyCaseResponse[];
}

export interface AnalyticsViolationMetric {
  violation_type: string;
  count: number;
  observation_ids: string[];
  detected_hazard_ids: number[];
}

export interface AnalyticsAreaMetric {
  work_area: string;
  violation_count: number;
  most_common_violation?: AnalyticsViolationMetric | null;
  observation_ids: string[];
  detected_hazard_ids: number[];
  violation_metrics: AnalyticsViolationMetric[];
  observation_count: number;
  valid_latest_completed_assessment_count: number;
  pending_latest_assessment_count: number;
  incomplete_latest_assessment_count: number;
  overall_observation_risk_distribution: Record<string, number>;
  provisional_observation_count: number;
  individual_alert_count: number;
  alert_status_counts: Record<'open' | 'acknowledged' | 'resolved' | 'dismissed', number>;
  unresolved_individual_alert_count: number;
  safety_case_count: number;
  highest_observation_risk_score: number | null;
  highest_observation_risk_band: 'Low' | 'Moderate' | 'High' | 'Critical' | null;
  highest_observation_risk_provisional: boolean;
  highest_risk_observation_ids: string[];
}

export interface SafetyAnalyticsResponse {
  total_violations: number;
  violations_by_work_area: AnalyticsAreaMetric[];
  highest_violation_area?: AnalyticsAreaMetric | null;
  lowest_violation_area?: AnalyticsAreaMetric | null;
  most_common_violation?: AnalyticsViolationMetric | null;
  most_common_violation_by_area: AnalyticsAreaMetric[];
  risk_level_distribution: Record<'Low' | 'Moderate' | 'High' | 'Critical' | 'pending', number>;
  open_alert_count: number;
  unresolved_alert_count: number;
  resolved_alert_count: number;
  unique_observation_count: number;
  valid_latest_completed_assessment_count: number;
  pending_latest_assessment_count: number;
  incomplete_latest_assessment_count: number;
  overall_observation_risk_distribution: Record<string, number>;
  provisional_observation_count: number;
  individual_alert_count: number;
  alert_status_counts: Record<'open' | 'acknowledged' | 'resolved' | 'dismissed', number>;
  all_unresolved_alert_count: number;
  safety_case_count: number;
  zone_risk_summary_version: string;
  zone_risk_summary_methodology: string;
  scope: { start: string | null; end: string | null; interval: '[start,end)' };
  metric_units: Record<string, string>;
  zone_identifier_source: string;
  zone_identifier_is_validated_entity: boolean;
  zone_identifier_note: string;
}

export interface FindingObservationItem extends ObservationDetailResponse {
  matching_detected_hazard_ids: number[];
  evidence: { original_available: boolean; annotated_available: boolean };
  safety_case_id: string | null;
}

export interface FindingObservationListResponse {
  total_observations: number;
  total_matching_findings: number;
  limit: number;
  offset: number;
  items: FindingObservationItem[];
}

export interface FindingObservationFilters {
  work_area?: string;
  hazard_type?: string;
  start?: string;
  end?: string;
  area_mode?: 'zone' | 'recurrence';
  sort?: 'newest' | 'oldest';
  limit?: number;
  offset?: number;
}

export interface WorkAreaRecurrenceGroup {
  work_area: string;
  hazard_type: string;
  observation_count: number;
  is_repeated: boolean;
  observation_ids: string[];
}

export interface WorkAreaObservationMetric {
  work_area: string;
  observation_count: number;
  observation_ids: string[];
}

export interface WorkAreaRecurrenceResponse {
  window_start: string | null;
  window_end: string | null;
  groups: WorkAreaRecurrenceGroup[];
  work_areas_by_observation_count: WorkAreaObservationMetric[];
  repeated_work_area_count: number;
  counting_unit: string;
  informational_only: boolean;
  work_area_note: string;
}

export interface SafetyReportObservationRisk {
  overall_risk_score: number | null;
  overall_risk_band: RiskBand | null;
  overall_risk_provisional: boolean;
  overall_risk_status: 'assessed' | 'provisional' | 'pending' | 'incomplete' | 'no_supported_findings';
  completed_assessment_count: number;
  pending_assessment_count: number;
  incomplete_assessment_count: number;
  total_assessed_findings: number;
}

export interface SafetyReportAlertReference {
  alert_id: number;
  status: AlertStatus;
  risk_band: RiskBand | null;
  assessment_id: number | null;
  created_at: string;
  acknowledged_at: string | null;
  resolved_at: string | null;
  dismissed_at: string | null;
  review_required: boolean;
  reconciliation_reason: string | null;
}

export interface SafetyReportObservationReference {
  observation_id: string;
  observed_at: string;
  work_area: string;
  overall_risk: SafetyReportObservationRisk;
  evidence: { original_available: boolean; annotated_available: boolean };
}

export interface SafetyReportCaseReference {
  case_id: string;
  observation_id: string;
  observed_at: string;
  work_area: string | null;
  case_status: SafetyCaseStatus;
  alert_count: number;
  unresolved_alert_count: number;
  review_required: boolean;
  alert_ids: number[];
}

export interface SafetyReport {
  generated_at: string;
  generated_by: { email: string; role: UserRole };
  scope: { window_start: string | null; window_end: string | null; all_work_areas: boolean; work_areas: string[]; include_unassigned: boolean };
  summary: {
    total_observations: number;
    supported_ppe_findings: number;
    actionable_alerts: number;
    individual_alert_count: number;
    unresolved_individual_alert_count: number;
    safety_case_count: number;
    unresolved_safety_case_count: number;
    warnings: number;
    pending_assessments: number;
    incomplete_assessments: number;
    missing_assessments: number;
    provisional_observations: number;
    resolved_alerts: number;
  };
  decision_counts: Record<'alert' | 'warning' | 'pending' | 'no_alert' | 'unavailable', number>;
  risk_distribution: Record<'Low' | 'Moderate' | 'High' | 'Critical' | 'pending', number>;
  validated_finding_risk_distribution: Record<RiskBand, number>;
  assessment_status_counts: Record<'completed' | 'pending' | 'incomplete' | 'missing', number>;
  overall_observation_risk: {
    risk_distribution: Record<RiskBand | 'pending' | 'incomplete' | 'no_supported_findings', number>;
    provisional_observation_count: number;
    observation_count: number;
  };
  observation_references: SafetyReportObservationReference[];
  evidence_summary: { observations_with_original_evidence: number; observations_with_annotated_evidence: number };
  safety_cases: {
    unique_case_count: number;
    unresolved_case_count: number;
    review_required_case_count: number;
    case_status_counts: Record<SafetyCaseStatus, number>;
    cases: SafetyReportCaseReference[];
  };
  zone_analytics: {
    supported_hazard_finding_rows: number;
    distinct_observations: number;
    valid_latest_completed_assessments: number;
    pending_latest_assessments: number;
    incomplete_latest_assessments: number;
    legacy_finding_risk_distribution: Record<RiskBand | 'pending', number>;
    overall_observation_risk_distribution: Record<string, number>;
    provisional_observations: number;
    individual_alert_count: number;
    alert_status_counts: Record<AlertStatus, number>;
    unresolved_individual_alert_count: number;
    safety_case_count: number;
    work_areas: {
      work_area: string;
      supported_hazard_finding_rows: number;
      distinct_observations: number;
      valid_latest_completed_assessments: number;
      pending_latest_assessments: number;
      incomplete_latest_assessments: number;
      overall_observation_risk_distribution: Record<string, number>;
      provisional_observations: number;
      individual_alert_count: number;
      alert_status_counts: Record<AlertStatus, number>;
      unresolved_individual_alert_count: number;
      safety_case_count: number;
    }[];
    metric_units: Record<string, string>;
  };
  violation_breakdown: { hazard_type: string; count: number }[];
  work_areas: { work_area: string; violation_count: number; most_common_violation: string | null }[];
  highest_violation_work_areas: string[];
  recurrence: { work_area: string; hazard_type: string; observation_count: number; observation_ids: string[] }[];
  repeated_work_area_count: number;
  recurrence_analytics: {
    window_start: string | null;
    window_end: string | null;
    informational_only: boolean;
    counting_unit: string;
    repeat_threshold_distinct_observations: number;
    groups: WorkAreaRecurrenceGroup[];
    work_areas_by_observation_count: WorkAreaObservationMetric[];
    repeated_work_area_count: number;
  };
  alert_status_counts: Record<AlertStatus, number>;
  alerts: (SafetyReportAlertReference & { observation_id: string; work_area: string; detected_hazard_id: number | null; hazard_type: string | null })[];
  findings: {
    observation_id: string;
    observed_at: string;
    work_area: string;
    detected_hazard_id: number;
    hazard_type: string;
    detection_confidence: number | null;
    assessment_status: 'completed' | 'pending' | 'incomplete' | 'missing';
    latest_assessment_id: number | null;
    latest_assessment_version: number | null;
    risk_score: number | null;
    risk_band: RiskBand | null;
    safety_decision: string;
    /** Legacy first-related-alert status; use related_alerts for complete lifecycle data. */
    alert_status: AlertStatus | null;
    related_alerts: SafetyReportAlertReference[];
  }[];
  disclaimer: string;
}

export interface SafetyReportFilters {
  start?: string;
  end?: string;
  scope: 'all' | 'selected';
  workAreas: string[];
  includeUnassigned: boolean;
}

export interface ComplianceOutcomeCounts { COMPLIANT: number; NON_COMPLIANT: number; UNCERTAIN: number }
export interface ComplianceResultCounts {
  total: number; verified_applicable: number; unknown_applicability: number;
  not_applicable: number; unavailable: number; with_review_history: number; unresolved: number;
}
export interface ComplianceAnalytics {
  performance?: import('../utils/complianceStatistics').ComplianceStatistics | null;
  catalogue_statuses?: Record<string, number> | null;
  schema_version: 'compliance-analytics-v1';
  scope: { work_area: string | null; start: string | null; end: string | null; timestamp_basis: string; interval: string; evaluation_selection: string; outcome_unit: string };
  observations: { total: number; evaluated: number; not_checked: number; supported_evaluated: number; legacy_only: number; unavailable: number };
  evaluations: { latest: number; with_review_history: number; with_unresolved_supported_results: number };
  supported_results: ComplianceResultCounts & { unsupported: number };
  applicable_outcomes: ComplianceOutcomeCounts;
  supported_outcomes: ComplianceOutcomeCounts;
  rules: Record<string, ComplianceResultCounts & ComplianceOutcomeCounts>;
  compliance_rate: number | null;
  compliance_rate_numerator: number;
  compliance_rate_denominator: number;
}
export interface ComplianceAnalyticsFilters { work_area?: string; start?: string; end?: string }

export interface InsuranceAnalyticsFilters { work_area?: string; start?: string; end?: string; review_status?: 'all' | 'reviewed' | 'more_information_required' | 'unreviewed' | 'unassessed' | 'unavailable' }
export interface InsuranceAnalytics {
  schema_version: 'insurance-analytics-v1';
  scope: { work_area: string | null; start: string | null; end: string | null; timestamp_basis: 'insurance_incident_drafts.created_at'; interval: string; ownership: 'all_permitted_incidents' | 'owned_incidents'; latest_assessment: string; latest_review: string; financial_unit: string; review_status: NonNullable<InsuranceAnalyticsFilters['review_status']> };
  incidents: { total: number; with_assessment: number; without_assessment: number; with_any_review_history: number; with_latest_review_history: number; with_incomplete_or_unavailable_latest: number };
  assessments: { historical_versions: number; latest: number; unsupported_report: number; unavailable_report: number; saved_review_required: number; saved_review_not_required: number; saved_review_requirement_unavailable: number };
  severity: Record<'none_reported' | 'minor' | 'moderate' | 'serious' | 'fatal' | 'unknown' | 'unavailable', number>;
  severity_evidence_status: Record<'verified' | 'reported_unverified' | 'conflicting' | 'unknown' | 'unavailable', number>;
  reviews: { reviewed: number; more_information_required: number; unreviewed: number; unavailable: number; latest_assessment_review_records: number };
  financial: Record<'complete' | 'partial' | 'missing' | 'unavailable', number>;
  currencies: InsuranceCurrencyAggregate[];
}
export interface InsuranceCurrencyAggregate {
  currency: string; basis: 'recorded' | 'hypothetical' | null; assessed_incidents: number;
  complete: number; partial: number; missing: number;
  subtotal_contributors: number; known_component_subtotal: string | null;
  complete_exposure_contributors: number; complete_exposure_total: string | null;
}
