import { useEffect, useRef, useState } from 'react';
import { fetchComplianceObservationQueue, fetchObservationComplianceChecklist } from '../api/client';
import { previewAllObservations, type BatchState } from '../utils/complianceBatch';
import { CataloguePreview } from './CatalogueEvaluation';
import { complianceStatistics } from '../utils/complianceStatistics';
import { ComplianceStatisticsPanel } from './ComplianceStatisticsPanel';

export function ComplianceBatchPanel() {
  const [state, setState] = useState<BatchState | null>(null);
  const [busy, setBusy] = useState(false);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  const run = async () => {
    if (active.current) return;
    const controller = new AbortController(); active.current = controller; setBusy(true);
    try {
      await previewAllObservations({ page: fetchComplianceObservationQueue, checklist: fetchObservationComplianceChecklist }, setState, controller.signal);
    } finally {
      if (!controller.signal.aborted) { active.current = null; setBusy(false); }
    }
  };
  return <section className="panel p-5 space-y-3" aria-label="Batch Compliance preview">
    <h3 className="font-bold">Evaluate all saved observations</h3>
    <p className="text-sm">Preview only: all twelve policies using each observation's work-area configuration. No evaluations or reviews are saved. Manual-only policies still require human verification. Existing saved results and reviews remain unchanged.</p>
    <button className="button-primary" disabled={busy} onClick={() => void run()}>Evaluate all observations</button>
    {state && <>
      <h4 className="font-bold">Unsaved previews only — successful observations in this run</h4>
      <ComplianceStatisticsPanel statistics={complianceStatistics(state.rows.flatMap(row => row.checklist?.catalogue_evaluation ? [row.checklist.catalogue_evaluation.results] : []))} />
      <p role="status">{state.phase} — Total found: {state.total ?? 'unknown'}; discovered: {state.discovered}; evaluated: {state.rows.filter(r => r.state === 'evaluated').length}; skipped: {state.rows.filter(r => r.state === 'skipped').length}; failed: {state.rows.filter(r => r.state === 'failed').length}. {state.complete ? 'All advertised pages retrieved.' : 'Discovery not confirmed complete.'}</p>
      {state.error && <p role="alert">Saved observations cannot be fully retrieved. {state.error}</p>}
      {state.complete && state.total === 0 && <p>No saved observations were returned by the available source.</p>}
      <p className="text-sm">Previews are current automatic checks, not replacements for human-reviewed effective outcomes. To persist, open an observation in the existing evaluation workspace and explicitly use Save Evaluation; saving rechecks current sources. Offset pagination is not an atomic database snapshot.</p>
      {state.rows.map(row => <details key={row.id}><summary>{row.id} — {row.state}{row.reason ? `: ${row.reason}` : ''}</summary>
        {row.checklist?.catalogue_evaluation && <CataloguePreview checks={row.checklist.catalogue_evaluation.results} />}
        <a href={`#compliance?observation_id=${encodeURIComponent(row.id)}`}>Open observation evaluation and saved review history</a>
      </details>)}
    </>}
  </section>;
}
