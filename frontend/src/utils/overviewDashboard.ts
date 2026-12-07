import type { AnalyticsAreaMetric, ObservationFilters, SafetyAnalyticsResponse, SafetyDecisionResponse } from '../types';
import type { ChartDatum, LedgerTone } from './ledger/tones';
import { formatHazardType } from './formatters';

export interface OverviewScope { workArea: string; start?: string; end?: string }
export const initialScope: OverviewScope = { workArea: '' };
export function validateOverviewAnalytics(data: SafetyAnalyticsResponse) {
  const count = (n: unknown) => Number.isSafeInteger(n) && Number(n) >= 0;
  const distribution = (v: unknown) => !!v && typeof v === 'object' && !Array.isArray(v) && Object.values(v).every(count);
  if (!data || !Array.isArray(data.violations_by_work_area) || ![data.total_violations, data.unique_observation_count, data.individual_alert_count, data.all_unresolved_alert_count, data.safety_case_count, data.provisional_observation_count].every(count) || !distribution(data.overall_observation_risk_distribution) || !distribution(data.risk_level_distribution) || !distribution(data.alert_status_counts)) throw new Error('Invalid analytics response');
  for (const a of data.violations_by_work_area) if (typeof a.work_area !== 'string' || ![a.violation_count, a.observation_count, a.individual_alert_count, a.unresolved_individual_alert_count, a.safety_case_count, a.provisional_observation_count].every(count) || !distribution(a.overall_observation_risk_distribution) || !distribution(a.alert_status_counts)) throw new Error('Invalid area analytics response');
  return data;
}
/** Display the original stored snapshot, with the same shape checks as ObservationRow. No new decision. */
export function storedDecision(metadata?: Record<string, unknown> | null): SafetyDecisionResponse | null {
  const v = metadata?.safety_decision;
  if (!v || typeof v !== 'object' || Array.isArray(v)) return null;
  const d = v as Record<string, unknown>;
  return ['alert', 'warning', 'pending', 'no_alert'].includes(String(d.outcome)) && typeof d.reason === 'string' && typeof d.priority === 'string' && typeof d.policy_version === 'string' && Array.isArray(d.supporting_evidence) && (d.risk_band === null || typeof d.risk_band === 'string') ? v as SafetyDecisionResponse : null;
}
export function overviewDates(start: string, end: string): Pick<OverviewScope, 'start' | 'end'> {
  const parse = (s: string) => { if (!s) return undefined; const d = new Date(s); if (!Number.isFinite(d.getTime())) throw new Error('Invalid date'); return d.toISOString(); };
  const a = parse(start), b = parse(end); if (a && b && a >= b) throw new Error('Start must precede exclusive end.'); return { start: a, end: b };
}
export function overviewQuery(scope: OverviewScope): ObservationFilters { return { risk: 'All', sort: 'newest', limit: 5, offset: 0, ...(scope.workArea ? { work_area: scope.workArea } : {}), ...(scope.start ? { start: scope.start } : {}), ...(scope.end ? { end: scope.end } : {}) }; }
export function scopeLabel(scope: OverviewScope) { return `${scope.workArea || 'All work areas'}; observation time ${scope.start || 'unbounded'} to ${scope.end || 'unbounded'} (end exclusive)`; }
export function scopeAnalytics(data: SafetyAnalyticsResponse | null, area: string) {
  if (!data) return null;
  if (!area) return { findingCount: data.total_violations, observationCount: data.unique_observation_count, alertCount: data.individual_alert_count, unresolved: data.all_unresolved_alert_count, cases: data.safety_case_count, statuses: data.alert_status_counts, risk: data.overall_observation_risk_distribution, provisional: data.provisional_observation_count };
  const row = data.violations_by_work_area.find(r => r.work_area === area);
  // Absence from the complete area aggregate is a genuine zero, not a failed lookup.
  return { findingCount: (row ? row.violation_count : 0), observationCount: (row ? row.observation_count : 0), alertCount: (row ? row.individual_alert_count : 0), unresolved: (row ? row.unresolved_individual_alert_count : 0), cases: (row ? row.safety_case_count : 0), statuses: row ? row.alert_status_counts : { open: 0, acknowledged: 0, resolved: 0, dismissed: 0 }, risk: row ? row.overall_observation_risk_distribution : {}, provisional: (row ? row.provisional_observation_count : 0) };
}
export function categoryData(data: SafetyAnalyticsResponse, area: string): ChartDatum[] | null {
  const rows = area ? data.violations_by_work_area.filter(r => r.work_area === area) : data.violations_by_work_area;
  const counts = new Map<string, number>();
  for (const row of rows) {
    if (!Array.isArray(row.violation_metrics)) return null;
    for (const metric of row.violation_metrics) {
      if (!Number.isSafeInteger(metric.count) || metric.count < 0) return null;
      counts.set(metric.violation_type, (counts.get(metric.violation_type) ?? 0) + metric.count);
    }
  }
  const expected = scopeAnalytics(data, area)!.findingCount;
  if ([...counts.values()].reduce((a, b) => a + b, 0) !== expected || (!area && rows.reduce((a, b) => a + b.violation_count, 0) !== data.total_violations)) return null;
  return [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([key, value]) => ({ key, label: formatHazardType(key), value, tone: 'ai', tooltip: `${formatHazardType(key)} — ${value} supported finding rows. Detector observations, not verified injuries or workers.` }));
}
export function areaData(rows: AnalyticsAreaMetric[]): ChartDatum[] {
  return [...rows].sort((a, b) => b.violation_count - a.violation_count || a.work_area.localeCompare(b.work_area)).map(r => ({ key: r.work_area, label: r.work_area, value: r.violation_count, tone: 'ai', disabled: r.work_area === 'Unspecified', tooltip: `${r.work_area} — ${r.violation_count} supported finding rows. Frequency is not injury probability or risk severity.${r.work_area === 'Unspecified' ? ' Grouped unknown labels cannot be applied as an exact observation filter; inspect Work areas.' : ' Select to filter the dashboard.'}` }));
}
const riskTones: Record<string, LedgerTone> = { Low: 'low', Moderate: 'moderate', High: 'high', Critical: 'critical' };
export function riskData(distribution: Record<string, number>, population: string): ChartDatum[] {
  return Object.entries(distribution).map(([key, value]) => ({ key, label: key === 'no_supported_findings' ? 'No supported findings — safety unverified' : key[0].toUpperCase() + key.slice(1), value, tone: riskTones[key] ?? 'pending', tooltip: `${key}: ${value} ${population}. Missing or pending assessment is not Low. Valid bands may include provisional observations.` }));
}
export function reconciles(data: ChartDatum[], expected: number) { return Number.isSafeInteger(expected) && expected >= 0 && data.every(d => Number.isSafeInteger(d.value) && d.value >= 0) && data.reduce((n, d) => n + d.value, 0) === expected; }
