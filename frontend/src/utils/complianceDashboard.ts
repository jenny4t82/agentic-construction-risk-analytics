import type { ComplianceAnalyticsFilters } from '../types';
import { isComplianceStatistics } from './complianceStatistics.ts';
import type { ComplianceAnalytics } from '../types';
import type { ComplianceEvaluation } from '../types';
export const ruleLabels = { C001: 'Helmet', C003: 'Safety Vest', C004: 'Face Mask' } as const;
export const rateExclusions = 'UNCERTAIN, unavailable, unsupported and non-applicable results are excluded. Only verified-applicable Compliant and Non-compliant results enter the denominator. This is not site-wide legal compliance.';
export function analyticsFilters(workArea: string, start: string, end: string): ComplianceAnalyticsFilters {
  const result: ComplianceAnalyticsFilters = {};
  if (workArea !== '') result.work_area = workArea; // Exact string; intentionally do not trim.
  for (const [key, value] of [['start', start], ['end', end]] as const) {
    if (!value) continue;
    const date = new Date(value);
    if (!Number.isFinite(date.getTime())) throw new Error('Enter valid observation timestamps.');
    result[key] = date.toISOString();
  }
  if (result.start && result.end && result.start >= result.end) throw new Error('Start must precede exclusive end.');
  return result;
}
export function complianceObservationTarget(hash: string): string | null {
  if (hash.split('?')[0] !== '#compliance') return null;
  const params = new URLSearchParams(hash.split('?')[1] ?? '');
  if (!params.has('observation_id')) return null;
  const values = params.getAll('observation_id');
  if (values.length !== 1 || !values[0].trim() || values[0].length > 256 || [...values[0]].some(char => char.charCodeAt(0) < 32 || char.charCodeAt(0) === 127)) throw new Error('Invalid observation link.');
  return values[0];
}
/** Optional result to mark in the review panel (#compliance?observation_id=...&result_id=N). Anything but one positive integer is ignored. */
export function complianceResultTarget(hash: string): number | null {
  if (hash.split('?')[0] !== '#compliance') return null;
  const values = new URLSearchParams(hash.split('?')[1] ?? '').getAll('result_id');
  if (values.length !== 1 || !/^[1-9]\d{0,15}$/.test(values[0])) return null;
  const id = Number(values[0]);
  return Number.isSafeInteger(id) ? id : null;
}
/** Analytics is the default tab; a link to one observation (#compliance?observation_id=...) opens Review. An invalid link also opens Review, where its error is shown. */
export function complianceInitialTab(hash: string): 'analytics' | 'review' {
  try { return complianceObservationTarget(hash) === null ? 'analytics' : 'review'; } catch { return 'review'; }
}
export function analyticsError(reason: unknown): string {
  const status = reason && typeof reason === 'object' && 'status' in reason ? reason.status : null;
  if (status === 401) return 'Your session expired. Sign in again to view Compliance analytics.';
  if (status === 403) return 'Permission denied. Safety Officer or Administrator access is required.';
  if (status === 404) return 'The requested observation was not found or is inaccessible.';
  return 'Compliance data unavailable. Refresh to retry; no zero or Not Checked status has been inferred.';
}
export function rateLabel(value: number | null): string { return value === null ? 'Not available' : `${value}%`; }

export function complianceWorkflowLabel(saved: ComplianceEvaluation | null | undefined, lookupKnown: boolean): string {
  if (saved) return saved.results.some(row => row.review_history.length > 0) ? 'Has review history' : 'Evaluated';
  return lookupKnown ? 'Not Checked' : 'Evaluation data unavailable';
}

export function isComplianceAnalytics(value: unknown): value is ComplianceAnalytics {
  if (!value || typeof value !== 'object') return false;
  const data = value as Record<string, unknown>;
  const counts = (value: unknown, fields: string[]) => !!value && typeof value === 'object' && fields.every(field => {
    const number = (value as Record<string, unknown>)[field];
    return typeof number === 'number' && Number.isSafeInteger(number) && number >= 0;
  });
  const outcomes = ['COMPLIANT', 'NON_COMPLIANT', 'UNCERTAIN'];
  const results = ['total', 'verified_applicable', 'unknown_applicability', 'not_applicable', 'unavailable', 'with_review_history', 'unresolved'];
  return data.schema_version === 'compliance-analytics-v1'
    && (data.performance == null || isComplianceStatistics(data.performance))
    && !!data.scope && typeof data.scope === 'object'
    && counts(data.observations, ['total','evaluated','not_checked','supported_evaluated','legacy_only','unavailable'])
    && counts(data.evaluations, ['latest','with_review_history','with_unresolved_supported_results'])
    && counts(data.supported_results, [...results,'unsupported'])
    && counts(data.supported_outcomes, outcomes) && counts(data.applicable_outcomes, outcomes)
    && counts(data, ['compliance_rate_numerator','compliance_rate_denominator'])
    && (data.compliance_rate === null || (typeof data.compliance_rate === 'number' && Number.isFinite(data.compliance_rate) && data.compliance_rate >= 0 && data.compliance_rate <= 100))
    && !!data.rules && typeof data.rules === 'object'
    && Object.values(data.rules).every(rule => counts(rule, [...results,...outcomes]));
}
