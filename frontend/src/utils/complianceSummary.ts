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
