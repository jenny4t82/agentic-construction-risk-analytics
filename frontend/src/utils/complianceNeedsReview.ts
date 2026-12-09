import type { ComplianceEvaluation, ComplianceQueueFilters, ComplianceQueuePage, ObservationDetailResponse } from '../types';

/** Current twelve-policy evaluations only; older formats are counted, not listed. */
export const NEEDS_REVIEW_VERSION = 'safesite-catalogue-check-v1';
/** Only the three automatically screened PPE policies are queued. */
export const NEEDS_REVIEW_RULES = ['C001', 'C003', 'C004'] as const;
export const needsReviewRuleNames: Record<string, string> = { C001: 'Helmet', C003: 'High-visibility vest', C004: 'Face mask' };

export type NeedsReviewReason = 'possible_violation' | 'nothing_detected' | 'unavailable';
export const needsReviewReasonLabels: Record<NeedsReviewReason, string> = {
  possible_violation: 'Possible violation detected',
  nothing_detected: 'Nothing detected, awaiting inspection',
  unavailable: 'Reason unavailable in the saved result',
};

export interface NeedsReviewRow {
  key: string;
  observationId: string;
  observedAt: string;
  workArea: string | null;
  evaluationId: string;
  resultId: number;
  ruleId: string;
  reason: NeedsReviewReason;
  detections: number | null;
  /** A previous inspection was recorded as inconclusive; the result is still Uncertain. */
  inconclusive: boolean;
}

/** One evaluated observation. evaluation null means its saved evaluation could not be loaded. */
export interface NeedsReviewEntry { observation: ObservationDetailResponse; evaluation: ComplianceEvaluation | null }

export interface NeedsReviewSummary {
  rows: NeedsReviewRow[];
  /** Uncertain C001/C003/C004 results whose work-area applicability is not verified: a review cannot resolve them. */
  unverifiedApplicability: number;
  /** Observations whose latest evaluation uses an older format. */
  olderFormat: number;
  /** Observations whose saved evaluation could not be loaded. Never read as zero rows. */
  failed: number;
}

const reasonOrder: Record<NeedsReviewReason, number> = { possible_violation: 0, nothing_detected: 1, unavailable: 2 };

/** Reads the backend's effective status; nothing is recalculated here. */
const isUncertain = (row: ComplianceEvaluation['results'][number]) =>
  row.status_code ? row.status_code === 'UNCERTAIN' : row.compliance_status === 'Needs verification';

export function needsReviewRows(entries: NeedsReviewEntry[]): NeedsReviewSummary {
  const rows: NeedsReviewRow[] = [];
  let unverifiedApplicability = 0, olderFormat = 0, failed = 0;
  for (const { observation, evaluation } of entries) {
    if (!evaluation) { failed++; continue; }
    if (evaluation.policy_version !== NEEDS_REVIEW_VERSION) { olderFormat++; continue; }
    for (const result of evaluation.results) {
      if (!(NEEDS_REVIEW_RULES as readonly string[]).includes(result.rule_id) || !isUncertain(result)) continue;
      if (result.applicability_state !== 'Applicable') { unverifiedApplicability++; continue; }
      const snapshot = (result.snapshot ?? {}) as unknown as Record<string, unknown>;
      const ids = snapshot.detected_hazard_ids;
      const detections = Array.isArray(ids) ? ids.length : null;
      const reason: NeedsReviewReason = detections === null ? 'unavailable' : detections > 0 ? 'possible_violation' : 'nothing_detected';
      rows.push({
        key: `${evaluation.evaluation_id}:${result.evaluation_result_id}`,
        observationId: observation.observation_id, observedAt: observation.observed_at, workArea: observation.work_area ?? null,
        evaluationId: evaluation.evaluation_id, resultId: result.evaluation_result_id, ruleId: result.rule_id, reason, detections,
        inconclusive: result.review_history.some(review => review.inspection_result === 'inconclusive'),
      });
    }
  }
  rows.sort((a, b) => reasonOrder[a.reason] - reasonOrder[b.reason]
    || b.observedAt.localeCompare(a.observedAt) || a.observationId.localeCompare(b.observationId) || a.ruleId.localeCompare(b.ruleId));
  return { rows, unverifiedApplicability, olderFormat, failed };
}

export interface NeedsReviewFilters { rule: string; workArea: string; reason: '' | NeedsReviewReason }
export const emptyNeedsReviewFilters: NeedsReviewFilters = { rule: '', workArea: '', reason: '' };
/** Sentinel for rows with no work area, so they can still be filtered. */
export const NO_WORK_AREA = '__none__';

export function filterNeedsReview(rows: NeedsReviewRow[], filters: NeedsReviewFilters): NeedsReviewRow[] {
  return rows.filter(row => (!filters.rule || row.ruleId === filters.rule)
    && (!filters.workArea || (filters.workArea === NO_WORK_AREA ? !row.workArea : row.workArea === filters.workArea))
    && (!filters.reason || row.reason === filters.reason));
}

export function needsReviewWorkAreas(rows: NeedsReviewRow[]): string[] {
  return [...new Set(rows.map(row => row.workArea ?? NO_WORK_AREA))].sort((a, b) => a === NO_WORK_AREA ? 1 : b === NO_WORK_AREA ? -1 : a.localeCompare(b));
}

/** The existing observation deep link, plus the result to mark in the review panel. */
export const needsReviewLink = (row: Pick<NeedsReviewRow, 'observationId' | 'resultId'>) =>
  `compliance?observation_id=${encodeURIComponent(row.observationId)}&result_id=${row.resultId}`;

export interface NeedsReviewFetchers {
  queue: (filters: ComplianceQueueFilters, signal?: AbortSignal) => Promise<ComplianceQueuePage>;
  evaluation: (evaluationId: string, signal?: AbortSignal) => Promise<ComplianceEvaluation>;
}
export const NEEDS_REVIEW_PAGE_SIZE = 100;
export const NEEDS_REVIEW_CONCURRENCY = 4;

/**
 * Loads every evaluated observation and its latest saved evaluation (read-only GETs).
 * `known` holds evaluations already loaded; they are reused unless their id is in `refetch`.
 * A failed evaluation becomes `evaluation: null` (counted as failed); a failed queue page rejects.
 */
export async function loadNeedsReviewEntries(fetchers: NeedsReviewFetchers, options: {
  signal?: AbortSignal; known?: Map<string, ComplianceEvaluation>; refetch?: Set<string>;
  onProgress?: (loaded: number, total: number) => void;
} = {}): Promise<NeedsReviewEntry[]> {
  const { signal, known = new Map(), refetch = new Set(), onProgress } = options;
  const items: ComplianceQueuePage['items'] = [];
  for (let offset = 0; ; offset += NEEDS_REVIEW_PAGE_SIZE) {
    const page = await fetchers.queue({ workflow: 'all', limit: NEEDS_REVIEW_PAGE_SIZE, offset }, signal);
    items.push(...page.items);
    if (page.items.length === 0 || offset + NEEDS_REVIEW_PAGE_SIZE >= page.total) break;
  }
  const evaluated = items.filter(item => item.latest_evaluation);
  const entries: NeedsReviewEntry[] = new Array(evaluated.length);
  let next = 0, loaded = 0;
  onProgress?.(0, evaluated.length);
  const worker = async () => {
    while (next < evaluated.length) {
      const index = next++;
      const { observation, latest_evaluation } = evaluated[index];
      const id = latest_evaluation!.evaluation_id;
      let evaluation: ComplianceEvaluation | null = known.has(id) && !refetch.has(id) ? known.get(id)! : null;
      if (!evaluation) {
        try { evaluation = await fetchers.evaluation(id, signal); }
        catch (reason) { if (signal?.aborted) throw reason; evaluation = null; }
      }
      entries[index] = { observation, evaluation };
      onProgress?.(++loaded, evaluated.length);
    }
  };
  await Promise.all(Array.from({ length: Math.min(NEEDS_REVIEW_CONCURRENCY, evaluated.length) }, worker));
  return entries;
}
