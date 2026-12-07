import type { ComplianceChecklist, ComplianceEvaluation, ComplianceEvaluationListItem, ComplianceQueueFilters, ComplianceQueuePage } from '../types';
import { analyticsError } from './complianceDashboard';

export const COMPLIANCE_PAGE_SIZE = 25;
export type QueueState = { page: ComplianceQueuePage | null; loading: boolean; error: string | null };
/** Each mounted effect owns one request; cancellation also guards fetchers ignoring abort. */
export function loadComplianceQueue(filters: ComplianceQueueFilters,
  fetchPage: (filters: ComplianceQueueFilters, signal: AbortSignal) => Promise<ComplianceQueuePage>,
  publish: (state: QueueState) => void) {
  const controller = new AbortController();
  let active = true;
  queueMicrotask(() => {
    if (!active) return;
    publish({ page: null, loading: true, error: null });
    void fetchPage(filters, controller.signal).then(page => {
      if (active) publish({ page, loading: false, error: null });
    }).catch(reason => {
      if (active) publish({ page: null, loading: false, error: analyticsError(reason) });
    });
  });
  return () => { active = false; controller.abort(); };
}

export function queueDate(value: string): string | undefined {
  if (!value) return undefined;
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) throw new Error('Enter valid observation dates.');
  return date.toISOString();
}

export async function loadSelectedCompliance(id: string, api: {
  checklist: (id: string, signal: AbortSignal) => Promise<ComplianceChecklist>;
  evaluations: (filters: { observation_id: string; limit: number }, signal: AbortSignal) => Promise<{ items: ComplianceEvaluationListItem[] }>;
  evaluation: (id: string, signal: AbortSignal) => Promise<ComplianceEvaluation>;
}, signal: AbortSignal) {
  const [checklist, saved] = await Promise.all([
    api.checklist(id, signal),
    api.evaluations({ observation_id: id, limit: 1 }, signal).then(async list => {
      if (signal.aborted) throw new DOMException('Selection changed', 'AbortError');
      const latest = list.items[0];
      if (!latest) return null;
      if (latest.observation_id !== id) throw new Error('Evaluation belongs to another observation.');
      const value = await api.evaluation(latest.evaluation_id, signal);
      if (value.observation_id !== id || value.evaluation_id !== latest.evaluation_id) throw new Error('Evaluation reference mismatch.');
      return value;
    }),
  ]);
  return { checklist, saved };
}
