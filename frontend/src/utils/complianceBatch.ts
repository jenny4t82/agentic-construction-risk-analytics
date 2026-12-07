import type { ComplianceChecklist, ComplianceQueueFilters, ComplianceQueuePage } from '../types';

export type BatchRow = { id: string; state: 'evaluated' | 'skipped' | 'failed'; checklist?: ComplianceChecklist; reason?: string };
export type BatchState = { total: number | null; discovered: number; complete: boolean; phase: 'discovering' | 'evaluating' | 'done'; rows: BatchRow[]; error?: string };
export function batchError(error: unknown): string {
  const status = (error as { status?: number })?.status;
  if (status === 401 || status === 403) return 'Authentication or Compliance permission required.';
  if (status === 503) return 'Database-backed observations unavailable. Retry when the database is available.';
  if (status === 404) return 'Saved observation no longer available.';
  if (error instanceof TypeError) return 'Backend unreachable. Database availability cannot be determined.';
  return 'Source retrieval or catalogue evaluation failed. No compliance outcome inferred.';
}

/** GET-only orchestration. Never converts a failed source into a policy result. */
export async function previewAllObservations(api: {
  page: (filters: ComplianceQueueFilters, signal: AbortSignal) => Promise<ComplianceQueuePage>;
  checklist: (id: string, signal: AbortSignal) => Promise<ComplianceChecklist>;
}, publish: (state: BatchState) => void, signal: AbortSignal): Promise<BatchState> {
  const state: BatchState = { total: null, discovered: 0, complete: false, phase: 'discovering', rows: [] };
  const emit = () => { if (!signal.aborted) publish({ ...state, rows: [...state.rows] }); };
  const ids = new Set<string>();
  emit();
  try {
    let offset = 0;
    do {
      if (signal.aborted) return state;
      const page = await api.page({ limit: 100, offset, workflow: 'all' }, signal);
      if (signal.aborted) return state;
      if (page.offset !== offset || !Number.isInteger(page.total) || page.total < 0 || page.limit < 1 || page.items.length > page.limit) throw new Error('Invalid pagination');
      if (state.total !== null && state.total !== page.total) throw new Error('Observation list changed');
      state.total = page.total;
      for (const item of page.items) {
        const id = item.observation.observation_id;
        if (!id || ids.has(id)) throw new Error('Duplicate observation during pagination');
        ids.add(id);
      }
      state.discovered = ids.size;
      offset += page.items.length;
      emit();
      if (offset >= page.total) break;
      if (!page.items.length) throw new Error('Incomplete pagination');
    } while (!signal.aborted);
    state.complete = ids.size === state.total;
  } catch (error) {
    state.error = `${batchError(error)} Discovery incomplete; not all saved observations are accounted for. Regenerate after connectivity is restored or the list stabilizes.`;
  }
  state.discovered = ids.size;
  state.phase = 'evaluating'; emit();
  for (const id of ids) {
    if (signal.aborted) return state;
    try {
      const checklist = await api.checklist(id, signal);
      const checks = checklist.catalogue_evaluation?.results;
      if (checklist.observation_id !== id || !checklist.preview_only || !checks || checks.length !== 12 ||
          new Set(checks.map(row => row.rule_id)).size !== 12 ||
          checks.some(row => !/^C00[1-9]$|^C01[0-2]$/.test(row.rule_id) ||
            !['Applicable', 'Non-applicable', 'Unverified'].includes(row.applicability_state) ||
            !['Compliant', 'Non-compliant', 'Needs verification', 'Not checked'].includes(row.compliance_status))) throw new Error('Incomplete catalogue');
      state.rows.push({ id, state: 'evaluated', checklist });
    } catch (error) {
      state.rows.push({ id, state: (error as { status?: number })?.status === 404 ? 'skipped' : 'failed', reason: batchError(error) });
    }
    emit();
  }
  state.phase = 'done'; emit(); return state;
}
