import type { ObservationDetailResponse, UserRole } from '../types';
import type { SafetyAnalyticsResponse } from '../types';
/** Canonical individual-alert population; legacy finding-scoped counters are separate metrics. */
export function overviewAlertDetail(data: SafetyAnalyticsResponse): string {
  return `${data.all_unresolved_alert_count} unresolved (Open + Acknowledged); ${data.alert_status_counts.resolved} resolved; ${data.alert_status_counts.dismissed} dismissed. Scope: observations with supported PPE findings, including legacy sibling alerts. Individual records, not Safety Cases.`;
}
export const recentObservationFilters = { risk: 'All', sort: 'newest', limit: 5, offset: 0 } as const;
export const canReviewAgents = (role: UserRole) => role === 'admin' || role === 'safety_officer';
export function observationRiskLabel(item: ObservationDetailResponse): string {
  const band = item.overall_risk_band;
  switch (item.overall_risk_status) {
    case 'assessed': return band ? `${band} observation risk` : 'Assessment unavailable';
    case 'provisional': return `${band ?? 'Unspecified'} risk - provisional; pending assessments`;
    case 'pending': return 'Assessment pending';
    case 'incomplete': return `${band ? `${band} risk - ` : ''}Incomplete assessment evidence`;
    case 'no_supported_findings': return 'No supported findings; safety not verified';
    default: return 'Assessment status unavailable';
  }
}
export function requestFailure(reason: unknown): string {
  const status = reason && typeof reason === 'object' && 'status' in reason ? reason.status : null;
  if (status === 403) return 'Restricted: permission required.';
  if (status === 401) return 'Session unavailable: sign in again.';
  if (status === 503) return 'Data source unavailable. Use Refresh to retry.';
  return 'Unable to load this section. Use Refresh to retry.';
}
export function createRequestGate() {
  let generation = 0;
  return { next: () => ++generation, isCurrent: (value: number) => value === generation, invalidate: () => { generation++; } };
}
