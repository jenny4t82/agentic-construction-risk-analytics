import { useEffect, useRef, useState } from 'react';
import { fetchComplianceEvaluation, fetchComplianceObservationQueue } from '../api/client';
import type { ComplianceEvaluation } from '../types';
import { analyticsError, complianceObservationTarget } from '../utils/complianceDashboard';
import {
  emptyNeedsReviewFilters, filterNeedsReview, loadNeedsReviewEntries, needsReviewLink, needsReviewReasonLabels, needsReviewRows,
  needsReviewRuleNames, needsReviewWorkAreas, NEEDS_REVIEW_RULES, NO_WORK_AREA,
  type NeedsReviewFilters, type NeedsReviewReason, type NeedsReviewRow, type NeedsReviewSummary,
} from '../utils/complianceNeedsReview';
import { toneStyle, type LedgerTone } from '../utils/ledger/tones';
import { DataTable } from './ledger';

const reasonTones: Record<NeedsReviewReason, LedgerTone> = { possible_violation: 'high', nothing_detected: 'uncertain', unavailable: 'neutral' };

/**
 * "Needs review" queue: Uncertain C001/C003/C004 results in latest saved evaluations.
 * Read-only. Each row only opens the existing review panel for one result; there are no bulk actions.
 */
export function ComplianceNeedsReview({ revision }: { revision: number }) {
  const [summary, setSummary] = useState<NeedsReviewSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [progress, setProgress] = useState<{ loaded: number; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadAll, setReloadAll] = useState(0);
  const known = useRef(new Map<string, ComplianceEvaluation>());
  const lastOpened = useRef<string | null>(null);
  const loadedOnce = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    // After a saved review, refetch only the evaluation(s) just worked on; a full refresh refetches everything.
    const refetch = new Set<string>();
    let target: string | null = null;
    try { target = complianceObservationTarget(window.location.hash); } catch { target = null; }
    for (const [id, evaluation] of known.current) if (evaluation.observation_id === target) refetch.add(id);
    if (lastOpened.current) refetch.add(lastOpened.current);
    const incremental = loadedOnce.current;
    queueMicrotask(() => {
      if (!active) return;
      setLoading(true); setError(null);
      if (!incremental) setProgress(null);
      void loadNeedsReviewEntries({ queue: fetchComplianceObservationQueue, evaluation: fetchComplianceEvaluation }, {
        signal: controller.signal, known: incremental ? known.current : new Map(), refetch,
        onProgress: (loaded, total) => { if (active && !incremental) setProgress({ loaded, total }); },
      }).then(entries => {
        if (!active) return;
        known.current = new Map(entries.filter(entry => entry.evaluation).map(entry => [entry.evaluation!.evaluation_id, entry.evaluation!]));
        loadedOnce.current = true;
        setSummary(needsReviewRows(entries)); setLoading(false);
      }).catch(reason => {
        if (active) { setError(analyticsError(reason)); setLoading(false); }
      });
    });
    return () => { active = false; controller.abort(); };
  }, [revision, reloadAll]);

  const refresh = () => { loadedOnce.current = false; setReloadAll(value => value + 1); };
  const open = (row: NeedsReviewRow) => { lastOpened.current = row.evaluationId; window.location.hash = needsReviewLink(row); };
  return <NeedsReviewView summary={summary} loading={loading} progress={progress} error={error} onOpen={open} onRefresh={refresh} />;
}

export function NeedsReviewView({ summary, loading, progress, error, onOpen, onRefresh }: {
  summary: NeedsReviewSummary | null; loading: boolean; progress: { loaded: number; total: number } | null; error: string | null;
  onOpen: (row: NeedsReviewRow) => void; onRefresh: () => void;
}) {
  const [filters, setFilters] = useState<NeedsReviewFilters>(emptyNeedsReviewFilters);
  const rows = summary ? filterNeedsReview(summary.rows, filters) : [];
  const areas = summary ? needsReviewWorkAreas(summary.rows) : [];
  const filtered = filters.rule || filters.workArea || filters.reason;
  const set = (key: keyof NeedsReviewFilters) => (event: { target: { value: string } }) => setFilters(current => ({ ...current, [key]: event.target.value }));
  return <section className="panel com-needs p-5" aria-labelledby="com-needs-title" aria-busy={loading}>
    <header className="com-needs-header">
      <div>
        <h3 id="com-needs-title" className="font-bold">Needs review: Uncertain PPE checks (C001, C003, C004)</h3>
        <p className="com-outcomes-muted">Latest saved evaluations with verified applicability. Uncertain is not compliant until a person records a review. Open each one to see the evidence and record the review there; there is no bulk approval.</p>
      </div>
      <button type="button" className="button-secondary" onClick={onRefresh} disabled={loading}>Refresh</button>
    </header>
    <p role="status" className="com-needs-count">
      {error ? 'Remaining count not available.'
        : !summary ? (progress ? `Loading saved evaluations: ${progress.loaded} of ${progress.total}…` : 'Loading saved evaluations…')
        : <><strong>{summary.rows.length}</strong> remaining{filtered ? ` · ${rows.length} match the filters` : ''}{loading ? ' · updating…' : ''}</>}
    </p>
    {error && <p role="alert" className="com-needs-note">{error} <button type="button" className="button-secondary" onClick={onRefresh}>Retry</button></p>}
    {summary && <>
      <div className="com-needs-filters" role="group" aria-label="Needs review filters">
        <label className="auth-label">Rule<select className="auth-input mt-1" value={filters.rule} onChange={set('rule')}>
          <option value="">All three rules</option>
          {NEEDS_REVIEW_RULES.map(rule => <option key={rule} value={rule}>{rule} · {needsReviewRuleNames[rule]}</option>)}
        </select></label>
        <label className="auth-label">Work area<select className="auth-input mt-1" value={filters.workArea} onChange={set('workArea')}>
          <option value="">All work areas</option>
          {areas.map(area => <option key={area} value={area}>{area === NO_WORK_AREA ? 'No work area' : area}</option>)}
        </select></label>
        <label className="auth-label">Why uncertain<select className="auth-input mt-1" value={filters.reason} onChange={set('reason')}>
          <option value="">All reasons</option>
          {(Object.keys(needsReviewReasonLabels) as NeedsReviewReason[]).map(reason => <option key={reason} value={reason}>{needsReviewReasonLabels[reason]}</option>)}
        </select></label>
        {filtered && <button type="button" className="button-secondary self-end" onClick={() => setFilters(emptyNeedsReviewFilters)}>Clear filters</button>}
      </div>
      {summary.rows.length === 0 ? <p className="com-needs-note">No Uncertain C001, C003 or C004 results are waiting for review in the loaded evaluations.</p>
        : rows.length === 0 ? <p className="com-needs-note">No results match these filters.</p>
        : <DataTable caption="Uncertain PPE checks awaiting human review, possible violations first" columns={[
          { key: 'observation', label: 'Observation' }, { key: 'area', label: 'Work area' }, { key: 'rule', label: 'Rule' },
          { key: 'why', label: 'Why uncertain' }, { key: 'action', label: 'Action' },
        ]} rows={rows.map(row => ({ key: row.key, cells: {
          observation: <span className="com-needs-obs"><strong>{row.observationId}</strong><span>{new Date(row.observedAt).toLocaleString()}</span></span>,
          area: row.workArea ?? 'No work area',
          rule: `${row.ruleId} · ${needsReviewRuleNames[row.ruleId] ?? row.ruleId}`,
          why: <span className="com-needs-why"><span className="com-summary-swatch" style={toneStyle(reasonTones[row.reason])} aria-hidden="true" />
            {needsReviewReasonLabels[row.reason]}{row.reason === 'possible_violation' && row.detections ? ` (${row.detections} detection${row.detections === 1 ? '' : 's'})` : ''}
            {row.inconclusive && <em className="com-needs-flag"> · earlier inspection inconclusive</em>}</span>,
          action: <button type="button" className="button-secondary" onClick={() => onOpen(row)} aria-label={`Open review for ${row.ruleId} on observation ${row.observationId}`}>Open review</button>,
        } }))} />}
      {(summary.unverifiedApplicability > 0 || summary.olderFormat > 0 || summary.failed > 0) && <ul className="com-needs-excluded" aria-label="Not in this list">
        {summary.unverifiedApplicability > 0 && <li>{summary.unverifiedApplicability} Uncertain result{summary.unverifiedApplicability === 1 ? '' : 's'} excluded: work-area applicability is not verified, so a review cannot resolve {summary.unverifiedApplicability === 1 ? 'it' : 'them'}. Fix in Records and policies.</li>}
        {summary.olderFormat > 0 && <li>{summary.olderFormat} observation{summary.olderFormat === 1 ? '' : 's'} excluded: latest evaluation uses an older format.</li>}
        {summary.failed > 0 && <li>{summary.failed} saved evaluation{summary.failed === 1 ? '' : 's'} could not be loaded, so {summary.failed === 1 ? 'its' : 'their'} results are not counted (not 0). Use Refresh to retry.</li>}
      </ul>}
    </>}
  </section>;
}
