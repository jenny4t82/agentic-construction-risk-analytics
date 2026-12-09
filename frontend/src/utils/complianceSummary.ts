import type { ComplianceAnalytics } from '../types';
import type { LedgerTone } from './ledger/tones';

export type ComplianceSummaryKey = 'COMPLIANT' | 'NON_COMPLIANT' | 'UNCERTAIN' | 'NOT_CHECKED';
export interface ComplianceSummaryTile {
  key: ComplianceSummaryKey;
  label: string;
  /** One line saying exactly what the number counts. */
  counts: string;
  /** null means the source did not provide a usable count. It is never shown as 0. */
  value: number | null;
  tone: LedgerTone;
}

const tiles: Omit<ComplianceSummaryTile, 'value'>[] = [
  { key: 'COMPLIANT', label: 'Compliant', tone: 'low', counts: 'Applicable policy checks confirmed compliant in the latest saved evaluations.' },
  { key: 'NON_COMPLIANT', label: 'Non-compliant', tone: 'critical', counts: 'Applicable policy checks found non-compliant in the latest saved evaluations.' },
  { key: 'UNCERTAIN', label: 'Uncertain', tone: 'uncertain', counts: 'Policy checks that still need verification, including unverified applicability. Not compliant.' },
  { key: 'NOT_CHECKED', label: 'Not checked', tone: 'pending', counts: 'Applicable policy checks with no assessment yet. Not compliant.' },
];

const count = (value: unknown): number | null => typeof value === 'number' && Number.isSafeInteger(value) && value >= 0 ? value : null;

/** Headline counts come only from GET /compliance/analytics `performance.outcomes`. */
export function complianceSummary(data: ComplianceAnalytics | null | undefined): ComplianceSummaryTile[] {
  const outcomes = data?.performance?.outcomes;
  return tiles.map(tile => ({ ...tile, value: outcomes ? count(outcomes[tile.key]) : null }));
}

export function summaryValueLabel(value: number | null): string {
  return value === null ? 'Not available' : value.toLocaleString();
}

/** One status segment of the "Saved policy outcomes" bar. share is a percentage of the bar total, one decimal. */
export interface PolicyOutcomeSegment { key: ComplianceSummaryKey; label: string; value: number; share: number; tone: LedgerTone; hatched: boolean; notCompliant: boolean }
export interface PolicyOutcomeBreakdown {
  /** The backend's compliance rate, as provided (never recomputed); null when no checks are resolved yet. */
  rate: number | null;
  rateNumerator: number;
  rateDenominator: number;
  segments: PolicyOutcomeSegment[];
  barTotal: number;
  notApplicable: number;
}

const outcomeRows: { key: ComplianceSummaryKey; label: string; tone: LedgerTone; hatched: boolean; notCompliant: boolean }[] = [
  { key: 'COMPLIANT', label: 'Compliant', tone: 'low', hatched: false, notCompliant: false },
  { key: 'NON_COMPLIANT', label: 'Non-compliant', tone: 'critical', hatched: false, notCompliant: false },
  { key: 'UNCERTAIN', label: 'Needs verification', tone: 'uncertain', hatched: false, notCompliant: true },
  { key: 'NOT_CHECKED', label: 'Not checked', tone: 'pending', hatched: true, notCompliant: true },
];

/**
 * Same source as the summary strip: GET /compliance/analytics `performance`. N/A is reported separately and is
 * never part of the bar. Returns null if any number is missing or inconsistent, so nothing is shown as 0.
 */
export function policyOutcomeBreakdown(data: ComplianceAnalytics | null | undefined): PolicyOutcomeBreakdown | null {
  const p = data?.performance;
  if (!p?.outcomes || !p.applicability) return null;
  const values = outcomeRows.map(row => count(p.outcomes[row.key]));
  const notApplicable = count(p.applicability.not_applicable);
  const resolved = count(p.resolved_applicable);
  if (values.some(value => value === null) || notApplicable === null || resolved === null) return null;
  const compliant = values[0]!, nonCompliant = values[1]!;
  if (resolved !== compliant + nonCompliant) return null;
  const rate = p.compliance_rate;
  if (rate !== null && !(typeof rate === 'number' && Number.isFinite(rate) && rate >= 0 && rate <= 100)) return null;
  if ((rate === null) !== (resolved === 0)) return null;
  const barTotal = values.reduce<number>((sum, value) => sum + value!, 0);
  const share = (value: number) => barTotal === 0 ? 0 : Math.round(1000 * value / barTotal) / 10;
  return {
    rate, rateNumerator: compliant, rateDenominator: resolved, barTotal, notApplicable,
    segments: outcomeRows.map((row, index) => ({ ...row, value: values[index]!, share: share(values[index]!) })),
  };
}
