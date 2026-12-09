import type { InsuranceAnalytics, InsuranceAnalyticsFilters } from '../types';
export const severityLabels = { none_reported: 'None reported', minor: 'Minor', moderate: 'Moderate', serious: 'Serious', fatal: 'Fatal', unknown: 'Unknown', unavailable: 'Unavailable' } as const;
export const evidenceLabels = { verified: 'Verified (saved evidence status)', reported_unverified: 'Reported — unverified', conflicting: 'Conflicting', unknown: 'Unknown', unavailable: 'Unavailable' } as const;
export const reviewLabels = { reviewed: 'Reviewed', more_information_required: 'More information required', unreviewed: 'Unreviewed', unavailable: 'Unavailable review status' } as const;
export const financeLabels = { complete: 'Complete financial inputs', partial: 'Partial financial inputs', missing: 'Missing financial inputs', unavailable: 'Unavailable / inconsistent financial data' } as const;
export const displayAmount = (amount: string | null): string => amount === null ? 'N/A' : amount;
export function insuranceAnalyticsFilters(workArea: string, start: string, end: string): InsuranceAnalyticsFilters {
  const filters: InsuranceAnalyticsFilters = {};
  if (workArea !== '') filters.work_area = workArea;
  for (const [key,value] of [['start',start],['end',end]] as const) {
    if (!value) continue;
    const date = new Date(value);
    if (!Number.isFinite(date.getTime())) throw new Error('Enter valid incident-record creation timestamps.');
    filters[key] = date.toISOString();
  }
  if (filters.start && filters.end && filters.start >= filters.end) throw new Error('Start must precede exclusive end.');
  return filters;
}
/** Analytics is the default tab; links that open the incident drawer (incident_id, observation_id or new) open Incidents. */
export function insuranceInitialTab(hash: string): 'analytics' | 'incidents' {
  if (hash.split('?')[0] !== '#incident-review') return 'analytics';
  const params = new URLSearchParams(hash.split('?')[1] ?? '');
  return ['incident_id', 'observation_id', 'new'].some(key => params.has(key)) ? 'incidents' : 'analytics';
}
export function insuranceAnalyticsError(reason: unknown): string {
  const status = reason && typeof reason === 'object' && 'status' in reason ? reason.status : null;
  if (status === 401) return 'Your session expired. Sign in again to view Insurance analytics.';
  if (status === 403) return 'Permission denied. Safety Officer or Administrator access is required.';
  return 'Insurance analytics unavailable. Refresh to retry. No zero counts have been inferred.';
}
export function isInsuranceAnalytics(value: unknown): value is InsuranceAnalytics {
  const object = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
  const count = (v: unknown) => typeof v === 'number' && Number.isSafeInteger(v) && v >= 0;
  const counts = (v: unknown, fields: string[]) => object(v) && fields.every(key => count(v[key]));
  const amount = (v: unknown) => v === null || typeof v === 'string' && /^(?:\d+(?:\.\d+)?|-0(?:\.0+)?)$/.test(v);
  if (!object(value) || value.schema_version !== 'insurance-analytics-v1' || !object(value.scope)) return false;
  const scope = value.scope;
  if (scope.timestamp_basis !== 'insurance_incident_drafts.created_at' || !['owned_incidents','all_permitted_incidents'].includes(String(scope.ownership))) return false;
  if (!['all','reviewed','more_information_required','unreviewed','unassessed','unavailable'].includes(String(scope.review_status))) return false;
  if (!['work_area','start','end'].every(key => scope[key] === null || typeof scope[key] === 'string')) return false;
  if (!['interval','latest_assessment','latest_review','financial_unit'].every(key => typeof scope[key] === 'string')) return false;
  return counts(value.incidents,['total','with_assessment','without_assessment','with_any_review_history','with_latest_review_history','with_incomplete_or_unavailable_latest'])
    && counts(value.assessments,['historical_versions','latest','unsupported_report','unavailable_report','saved_review_required','saved_review_not_required','saved_review_requirement_unavailable'])
    && counts(value.severity,Object.keys(severityLabels)) && counts(value.severity_evidence_status,Object.keys(evidenceLabels))
    && counts(value.reviews,[...Object.keys(reviewLabels),'latest_assessment_review_records']) && counts(value.financial,Object.keys(financeLabels))
    && Array.isArray(value.currencies) && value.currencies.every(row => object(row)
      && typeof row.currency === 'string' && /^[A-Z]{3}$/.test(row.currency)
      && (row.basis === null || row.basis === 'recorded' || row.basis === 'hypothetical')
      && counts(row,['assessed_incidents','complete','partial','missing','subtotal_contributors','complete_exposure_contributors'])
      && amount(row.known_component_subtotal) && amount(row.complete_exposure_total));
}
