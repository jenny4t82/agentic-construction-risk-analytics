import type { InsuranceAnalytics, InsuranceCurrencyAggregate } from '../types';

export interface InsuranceCountTile {
  key: 'incidents' | 'assessed' | 'versions' | 'unreviewed';
  label: string;
  /** One line saying exactly what the number counts. */
  counts: string;
  /** null means the source did not provide a usable count. It is never shown as 0. */
  value: number | null;
}
export interface InsuranceMoneyLine {
  key: string;
  currency: string;
  basis: string;
  /** Exact backend decimal string, or null when no incident contributed. Never summed or converted. */
  completeExposureTotal: string | null;
  completeContributors: number;
  knownComponentSubtotal: string | null;
  subtotalContributors: number;
  assessedIncidents: number;
}

const count = (value: unknown): number | null => typeof value === 'number' && Number.isSafeInteger(value) && value >= 0 ? value : null;

export function insuranceBasisLabel(basis: InsuranceCurrencyAggregate['basis']): string {
  return basis === 'hypothetical' ? 'hypothetical' : basis === 'recorded' ? 'recorded (attributed, not verified)' : 'unspecified basis';
}

/** Headline counts come only from GET /insurance/analytics. */
export function insuranceCountTiles(data: InsuranceAnalytics | null | undefined): InsuranceCountTile[] {
  return [
    { key: 'incidents', label: 'Accessible incidents', counts: 'Saved incident records in this scope, not assessment versions.', value: count(data?.incidents?.total) },
    { key: 'assessed', label: 'Incidents with a saved assessment', counts: 'Each incident counted once, however many versions it has.', value: count(data?.incidents?.with_assessment) },
    { key: 'versions', label: 'Saved assessment versions', counts: 'Immutable saved versions, including each latest one.', value: count(data?.assessments?.historical_versions) },
    { key: 'unreviewed', label: 'Latest assessments not reviewed', counts: 'Latest saved assessments with no human review recorded yet.', value: count(data?.reviews?.unreviewed) },
  ];
}

/** One line per currency and basis. Lines are never added together across currencies or bases. */
export function insuranceMoneyLines(data: InsuranceAnalytics | null | undefined): InsuranceMoneyLine[] | null {
  if (!data || !Array.isArray(data.currencies)) return null;
  return data.currencies.map(row => ({
    key: JSON.stringify([row.currency, row.basis]), currency: row.currency, basis: insuranceBasisLabel(row.basis),
    completeExposureTotal: row.complete_exposure_total, completeContributors: row.complete_exposure_contributors,
    knownComponentSubtotal: row.known_component_subtotal, subtotalContributors: row.subtotal_contributors,
    assessedIncidents: row.assessed_incidents,
  }));
}

export const amountLabel = (amount: string | null): string => amount === null ? 'Not available' : amount;
export const countLabel = (value: number | null): string => value === null ? 'Not available' : value.toLocaleString();
