import type { AppPage, AppSection } from '../types/navigation';
import type { ComplianceAnalytics, ComplianceOverview, InsuranceAnalytics, ObservationQueryResponse, SafetyAnalyticsResponse, SafetyCaseListResponse } from '../types';
import type { ChartDatum } from './ledger/tones';

/** One source per tile. A source that failed or has not loaded is null: never read as zero. */
export interface AdminSources {
  observations: ObservationQueryResponse | null;
  cases: SafetyCaseListResponse | null;
  zones: SafetyAnalyticsResponse | null;
  complianceAnalytics: ComplianceAnalytics | null;
  complianceOverview: ComplianceOverview | null;
  insurance: InsuranceAnalytics | null;
}

export type AdminAgent = 'Safety Agent' | 'Compliance Agent' | 'Insurance Agent' | 'Reporting Agent';
export type AdminSourceKey = keyof AdminSources;
export interface AdminTile { key: string; agent: AdminAgent; source: AdminSourceKey | null; label: string; value: string | null; counts: string; notRecorded?: boolean }

const count = (value: unknown): number | null => typeof value === 'number' && Number.isSafeInteger(value) && value >= 0 ? value : null;
const single = (value: unknown) => { const n = count(value); return n === null ? null : String(n); };
const ofTotal = (part: unknown, whole: unknown) => {
  const a = count(part), b = count(whole);
  return a === null || b === null || a > b ? null : `${a} of ${b}`;
};

/** Headline numbers grouped by agent. Observations, Safety Cases and alerts stay separate tiles. */
export function adminTiles(s: AdminSources): AdminTile[] {
  return [
    { key: 'observations', source: 'observations', agent: 'Safety Agent', label: 'Observations recorded', value: single(s.observations?.total), counts: 'Saved site observations. Not findings, alerts or Safety Cases.' },
    { key: 'cases', source: 'cases', agent: 'Safety Agent', label: 'Safety Cases', value: single(s.cases?.total_cases), counts: 'Observations that have at least one alert, counted once each.' },
    { key: 'alerts', source: 'cases', agent: 'Safety Agent', label: 'Alerts', value: single(s.cases?.total_alerts), counts: 'Individual alerts inside those Safety Cases. Not the same as cases.' },
    { key: 'open-alerts', source: 'zones', agent: 'Safety Agent', label: 'Open alerts', value: single(s.zones?.alert_status_counts?.open), counts: 'Alerts in the "open" state only. Acknowledged alerts are not included.' },
    { key: 'evaluated', source: 'complianceAnalytics', agent: 'Compliance Agent', label: 'Observations with a saved evaluation', value: ofTotal(s.complianceAnalytics?.observations?.evaluated, s.complianceAnalytics?.observations?.total), counts: 'Observations whose latest Compliance evaluation is saved, out of all observations.' },
    { key: 'saved-evaluations', source: 'complianceOverview', agent: 'Compliance Agent', label: 'Saved evaluations (all versions)', value: single(s.complianceOverview?.saved_evaluation_count), counts: 'Every saved evaluation, including earlier versions replaced by a re-evaluation.' },
    { key: 'awaiting-review', source: 'complianceOverview', agent: 'Compliance Agent', label: 'Results awaiting human review', value: single(s.complianceOverview?.review_pending_result_count), counts: 'Policy results marked for review that have no review yet. Not compliant.' },
    { key: 'assessed-incidents', source: 'insurance', agent: 'Insurance Agent', label: 'Incidents with a saved assessment', value: ofTotal(s.insurance?.incidents?.with_assessment, s.insurance?.incidents?.total), counts: 'Insurance incidents with at least one saved assessment, out of all incidents.' },
    { key: 'assessment-versions', source: 'insurance', agent: 'Insurance Agent', label: 'Saved assessment versions', value: single(s.insurance?.assessments?.historical_versions), counts: 'Every saved assessment version. Saved assessments are never changed.' },
    { key: 'reports', source: null, agent: 'Reporting Agent', label: 'Reports generated', value: null, notRecorded: true, counts: 'Report runs are not stored anywhere yet.' },
  ];
}

export const tileValueLabel = (tile: AdminTile) => tile.notRecorded ? 'Not recorded yet' : tile.value ?? 'Not available';

/** Four Compliance statuses, kept separate; N/A is reported beside the chart, not inside it. Null if unavailable. */
export function complianceStatusChart(analytics: ComplianceAnalytics | null): { data: ChartDatum[]; notApplicable: number | null } | null {
  const statuses = analytics?.catalogue_statuses;
  if (!statuses) return null;
  const rows = [
    { key: 'COMPLIANT', label: 'Compliant', tone: 'low' as const, meaning: 'confirmed compliant' },
    { key: 'NON_COMPLIANT', label: 'Non-compliant', tone: 'critical' as const, meaning: 'non-compliant' },
    { key: 'UNCERTAIN', label: 'Uncertain', tone: 'uncertain' as const, meaning: 'uncertain (not compliant)' },
    { key: 'NOT_CHECKED', label: 'Not checked', tone: 'pending' as const, meaning: 'not checked yet (not compliant)' },
  ];
  const values = rows.map(row => count(statuses[row.key]));
  if (values.some(value => value === null)) return null;
  return {
    data: rows.map((row, index) => ({ key: row.key, label: row.label, value: values[index]!, tone: row.tone,
      tooltip: `${values[index]} policy checks ${row.meaning}, from each observation's latest saved evaluation.` })),
    notApplicable: count(statuses.NOT_APPLICABLE),
  };
}

/** Alerts by their four recorded states; each alert is in exactly one state. Null if unavailable. */
export function alertStatusChart(zones: SafetyAnalyticsResponse | null): ChartDatum[] | null {
  const statuses = zones?.alert_status_counts;
  if (!statuses) return null;
  const rows = [
    { key: 'open', label: 'Open', tone: 'high' as const },
    { key: 'acknowledged', label: 'Acknowledged', tone: 'moderate' as const },
    { key: 'resolved', label: 'Resolved', tone: 'low' as const },
    { key: 'dismissed', label: 'Dismissed', tone: 'neutral' as const },
  ];
  const values = rows.map(row => count(statuses[row.key as keyof typeof statuses]));
  if (values.some(value => value === null)) return null;
  return rows.map((row, index) => ({ key: row.key, label: row.label, value: values[index]!, tone: row.tone,
    tooltip: `${values[index]} alerts currently ${row.label.toLowerCase()}. Alerts, not Safety Cases or observations.` }));
}

/** Items the system does not store yet. Shown as text, never as numbers. */
export const notRecordedItems = [
  { key: 'agent-runs', label: 'Agent runs, durations and errors', reason: 'An agent run table exists but nothing writes to it yet.' },
  { key: 'reports', label: 'Reports generated', reason: 'Report previews and downloads are not logged.' },
  { key: 'users', label: 'Users and logins', reason: 'There is no user list or login history endpoint.' },
  { key: 'trends', label: 'Trends over time', reason: 'No endpoint returns a dated series for these totals.' },
] as const;

/** Admins start on the Admin overview; every other role keeps its saved landing page. An explicit page in the URL still wins. */
export function landingPage(role: string, preferred: AppSection): AppPage {
  return role === 'admin' ? 'admin' : preferred;
}

const valid = (values: unknown[]) => values.every(value => count(value) !== null);

/**
 * Observations by risk band, from /observation-query. An observation is counted in every band
 * in which it has a finding, so the bars can add up to more than the number of observations.
 */
export function observationBandChart(query: ObservationQueryResponse | null): ChartDatum[] | null {
  const counts = query?.observation_counts;
  if (!counts) return null;
  const rows = [
    { key: 'Critical', label: 'Critical', tone: 'critical' as const },
    { key: 'High', label: 'High', tone: 'high' as const },
    { key: 'Moderate', label: 'Moderate', tone: 'moderate' as const },
    { key: 'Low', label: 'Low', tone: 'low' as const },
    { key: 'Pending', label: 'Pending assessment', tone: 'pending' as const },
  ];
  const values = rows.map(row => counts[row.key as keyof typeof counts]);
  if (!valid(values)) return null;
  return rows.map((row, index) => ({ key: row.key, label: row.label, value: values[index] as number, tone: row.tone, hatched: row.key === 'Pending',
    tooltip: `${values[index]} observations with at least one ${row.key === 'Pending' ? 'finding still pending assessment (not Low)' : `${row.label} finding`}. Observations, not findings or alerts.` }));
}

/** Supported findings per work area, from /analytics/zones. Findings, not observations or alerts. */
export function workAreaFindingChart(zones: SafetyAnalyticsResponse | null): ChartDatum[] | null {
  const rows = zones?.violations_by_work_area;
  if (!Array.isArray(rows) || rows.some(row => typeof row?.work_area !== 'string' || count(row.violation_count) === null)) return null;
  return [...rows].sort((a, b) => b.violation_count - a.violation_count || a.work_area.localeCompare(b.work_area)).map(row => ({
    key: row.work_area, label: row.work_area, value: row.violation_count, tone: 'ai' as const,
    tooltip: `${row.work_area}: ${row.violation_count} supported findings. Findings, not observations, alerts or injuries.` }));
}

/** Stored risk level of each supported finding, from /analytics/zones. Pending is not Low. */
export function findingRiskChart(zones: SafetyAnalyticsResponse | null): ChartDatum[] | null {
  const distribution = zones?.risk_level_distribution;
  if (!distribution) return null;
  const rows = [
    { key: 'Critical', label: 'Critical', tone: 'critical' as const },
    { key: 'High', label: 'High', tone: 'high' as const },
    { key: 'Moderate', label: 'Moderate', tone: 'moderate' as const },
    { key: 'Low', label: 'Low', tone: 'low' as const },
    { key: 'pending', label: 'Pending assessment', tone: 'pending' as const },
  ];
  const values = rows.map(row => distribution[row.key as keyof typeof distribution]);
  if (!valid(values)) return null;
  return rows.map((row, index) => ({ key: row.key, label: row.label, value: values[index] as number, tone: row.tone, hatched: row.key === 'pending',
    tooltip: `${values[index]} findings with stored risk level ${row.label}${row.key === 'pending' ? ' (not Low)' : ''}. Findings, not observations.` }));
}
