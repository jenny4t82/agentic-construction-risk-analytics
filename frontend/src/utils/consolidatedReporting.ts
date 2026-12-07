import type { ConsolidatedReport, ReportSelection } from '../types/reporting.ts';

type Check = (value: unknown) => boolean;
const text: Check = v => typeof v === 'string';
const number: Check = v => typeof v === 'number' && Number.isFinite(v);
const bool: Check = v => typeof v === 'boolean';
const nullable = (check: Check): Check => v => v === null || check(v);
const array = (check: Check): Check => v => Array.isArray(v) && v.every(check);
const oneOf = (...values: unknown[]): Check => v => values.includes(v);
const object = (fields: Record<string, Check>): Check => v => !!v && typeof v === 'object' && !Array.isArray(v)
  && Object.entries(fields).every(([key, check]) => key in v && check((v as Record<string, unknown>)[key]));
const nt = nullable(text), nn = nullable(number), nb = nullable(bool), texts = array(text);
const date: Check = v => typeof v === 'string' && Number.isFinite(Date.parse(v));
const nd = nullable(date);
const hash: Check = v => typeof v === 'string' && /^[0-9a-f]{64}$/.test(v);
const uuid: Check = v => typeof v === 'string' && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(v);
const source = object({ kind: text, identifier: text, version: nt });
const section = { availability: oneOf('available','partial','unavailable','not_included','legacy_unsupported'),
  temporal_context: oneOf('current_read','captured_at_insurance_assessment'), sources: array(source), limitations: texts };
const review = object({ review_id: number, reviewer_user_id: text, decision: text, note: nt, original_note: nt,
  evidence_reference: nt, created_at: nd, evaluation_result_id: nn, review_kind: nt, inspection_result: nt,
  observation_id: nt, work_area: nt, rule_id: nt, policy_version: nt });
const identifier: Check = v => typeof v === 'string' && !!v.trim() && v === v.trim() && [...v].every(c => c.charCodeAt(0) >= 32);

/** Only identifiers are serialized; caller objects never supply conclusions. */
export function reportSelection(selection: ReportSelection): ReportSelection {
  if (selection.kind !== 'incident' && identifier(selection.observation_id) && selection.observation_id.length <= 255
      && (selection.compliance_evaluation_id == null || uuid(selection.compliance_evaluation_id))) {
    return { kind: selection.kind, observation_id: selection.observation_id, compliance_evaluation_id: selection.compliance_evaluation_id ?? null };
  }
  if (selection.kind === 'incident' && identifier(selection.incident_id) && selection.incident_id.length <= 128
      && (selection.insurance_assessment_id == null || uuid(selection.insurance_assessment_id))) {
    return { kind: 'incident', incident_id: selection.incident_id, insurance_assessment_id: selection.insurance_assessment_id ?? null };
  }
  throw new Error('Select a valid saved source and version.');
}
export const sameReportSelection = (a: ReportSelection, b: ReportSelection) => JSON.stringify(reportSelection(a)) === JSON.stringify(reportSelection(b));
export const isFingerprint = hash;

/** Validate every consumed field; malformed responses are never empty reports. */
export function isConsolidatedReport(value: unknown): value is ConsolidatedReport {
  const valid = object({ schema_version: oneOf('consolidated-report-v1'), renderer_version: oneOf('consolidated-pdf-v1'),
    generation_id: uuid, generated_at: date, generated_by_user_id: text, generated_by_role: text,
    selection: v => { try { reportSelection(v as ReportSelection); return true; } catch { return false; } },
    source_fingerprint: hash, narrative: texts, limitations: texts,
    identity: object({ observation_id: nt, incident_id: nt, observed_at: nd, occurred_at: nd, work_area: nt }),
    safety: object({ ...section, findings: array(object({ finding_id: number, observation_id: text, hazard_type: text, source_label: text,
      supported: nb, confidence: nn, detector_name: nt, detector_version: nt, detected_at: nd, evidence_reference: nt, evidence_available: nb,
      detection_evidence: array(object({ class_name: text, class_id: nn, confidence: nn, x_min: nn, y_min: nn, x_max: nn, y_max: nn })) })),
      saved_notification: nt, notification_policy_version: nt, alerts: array(object({ alert_id: number, observation_id: text,
        finding_id: nn, assessment_id: nn, status: nt, risk_band: nt, created_at: nd })), safety_case_id: nt, safety_case_status: nt }),
    site_risk: object({ ...section, overall_status: nt, overall_score: nn, overall_band: nt, provisional: nb,
      latest_findings: array(object({ finding_id: number, status: text, validated_score: nn, validated_band: nt })),
      assessments: array(object({ assessment_id: number, finding_id: number, assessment_version: number, saved_status: text,
        severity: nn, likelihood: nn, exposure: nn, saved_score: nn, stored_band: nt, scoring_rule_version: nt,
        assessed_at: nd, is_latest: bool, explanation: nt, missing_inputs: nullable(texts) })) }),
    compliance: object({ ...section, evaluation_id: nullable(uuid), policy_version: nt, evaluated_at: nd, evaluator_user_id: nt,
      evaluation_status: nt, checks: array(object({ result_id: number, rule_id: text, policy_version: text, original_result: nt,
        original_automated_outcome: nt, effective_outcome: nullable(oneOf('COMPLIANT','NON_COMPLIANT','UNCERTAIN')),
        interpretation_supported: bool, applicability: nt, original_automated_explanation: nt, evidence_references: texts,
        finding_ids: array(number), reviews: array(review), unresolved: nb })) }),
    insurance: object({ ...section, assessment_id: nullable(uuid), assessment_version: nn, draft_revision: nn,
      assessment_created_at: nd, assessment_creator: nt, report_schema_version: nt, severity: nt, severity_evidence_status: nt,
      severity_rule_version: nt, severity_explanation: nt,
      injury_statements: array(object({ source_reference: text, reported_severity: text, verified: bool })),
      financials: nullable(object({ currency: nt, basis: nt, source_reference: nt, components: array(object({ name: text, amount: nt })),
        known_subtotal: nt, total_exposure: nt, completeness: nt, missing_components: texts, rule_version: nt, explanation: nt })),
      reviews: array(review), review_history_as_of: nd }),
    evidence: object({ ...section, items: array(object({ observation_id: text, variant: oneOf('original','annotated'),
      availability: oneOf('available','unavailable','unreadable','too_large'), sha256: nullable(hash), byte_count: nn,
      temporal_context: oneOf('current_retained_bytes') })) }),
    provenance: object({ source_read_consistency: oneOf('postgresql_repeatable_read','fixture_transaction'),
      compliance_interpretation_version: nt, compliance_captured_at: nd, sources: array(source), source_record_fingerprint: hash }),
  })(value);
  if (!valid) return false;
  const report = value as ConsolidatedReport;
  if (report.associated_insurance !== undefined && (!Array.isArray(report.associated_insurance)
    || !report.associated_insurance.every(section => isConsolidatedReport({ ...report, insurance: section, associated_insurance: undefined })))) return false;
  if (report.safety.recommendations !== undefined && !array(object({ recommendation_id: number, finding_id: number, assessment_id: nn, text, priority: nt, status: text }))(report.safety.recommendations)) return false;
  return report.compliance.checks.every(check => (check.compliance_status == null || typeof check.compliance_status === 'string')
    && (check.applicability_state == null || typeof check.applicability_state === 'string'));
}

export function reportingError(reason: unknown): string {
  const r = reason as { status?: number; code?: string } | null;
  if (r?.code === 'unsupported_report') return 'Unsupported or incomplete report response. No new preview or PDF was accepted.';
  if (r?.status === 401) return 'Session expired or unavailable. Sign in again.';
  if (r?.status === 403) return 'Access denied. Safety Officer or Administrator permission and incident access are required.';
  if (r?.status === 404) return 'Saved source not found. Select another record.';
  if (r?.status === 409 && r.code === 'source_changed') return 'Source information changed. Regenerate Preview before downloading.';
  if (r?.status === 409) return 'Saved source references are inconsistent. Select the correct record or version.';
  if (r?.status === 422) return 'Invalid report selection. Check the saved identifiers and version.';
  if (r?.status === 503) return 'Reporting service unavailable. Retry when the saved data source is available.';
  if (r?.status === 500) return 'The server could not prepare this report. Retry or contact an administrator.';
  return 'Unable to complete the report request. Check the connection and retry.';
}
export function consolidatedFilename(disposition: string | null): string {
  const filename = disposition?.match(/(?:^|;)\s*filename="([^"]+)"/i)?.[1];
  return filename && /^SafeSite_Consolidated_[A-Za-z0-9_-]{1,170}\.pdf$/.test(filename)
    ? filename : 'SafeSite_Consolidated_Report.pdf';
}

/** Per-selection request generation and synchronous submission lock. */
export function reportingRequests() {
  let generation = 0;
  let controller: AbortController | null = null;
  let busy = false;
  return {
    start() {
      if (busy) return null;
      busy = true; controller = new AbortController(); const current = ++generation;
      return { signal: controller.signal, current: () => current === generation && !controller?.signal.aborted,
        finish: () => { if (current === generation) busy = false; } };
    },
    cancel() { generation++; controller?.abort(); controller = null; busy = false; },
  };
}

/** Object URLs are short-lived and owned by this mounted report session. */
export function reportBlobDownloads() {
  const pending = new Map<string, ReturnType<typeof setTimeout>>();
  const revoke = (url: string) => { clearTimeout(pending.get(url)); URL.revokeObjectURL(url); pending.delete(url); };
  return {
    save(blob: Blob, filename: string) {
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      try { anchor.href = url; anchor.download = filename; document.body.appendChild(anchor); anchor.click(); }
      finally { anchor.remove(); pending.set(url, setTimeout(() => revoke(url), 1000)); }
    },
    dispose() { for (const url of pending.keys()) revoke(url); },
  };
}
