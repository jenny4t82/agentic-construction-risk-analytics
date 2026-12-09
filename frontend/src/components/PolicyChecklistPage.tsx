import { CatalogueEvaluation, CataloguePreview, catalogueVersion } from './CatalogueEvaluation';
import { useEffect, useRef, useState } from 'react';
import { CheckCircle2, CircleHelp, LoaderCircle, ShieldAlert } from 'lucide-react';
import { fetchComplianceEvaluation, fetchComplianceEvaluations, fetchComplianceObservationQueue, fetchObservationComplianceChecklist, queryObservations, saveComplianceEvaluation, submitComplianceReview } from '../api/client';
import type { AutomaticPpeCheck, AutomaticPpeEvaluation, ComplianceEvaluation, ComplianceQueueFilters, ObservationDetailResponse } from '../types';
import { formatHazardType } from '../utils/formatters';
import { ObservationEvidenceViewer } from './ObservationEvidenceViewer';
import { PendingComplianceActions, complianceDraftKey } from '../utils/complianceActions';
import { analyticsError, complianceObservationTarget, complianceResultTarget, complianceWorkflowLabel } from '../utils/complianceDashboard';
import { COMPLIANCE_PAGE_SIZE, loadComplianceQueue, loadSelectedCompliance, queueDate, type QueueState } from '../utils/complianceQueue';

type ReviewDecision = 'approved' | 'rejected' | 'more_evidence';
const effectiveOutcome = (check: AutomaticPpeCheck): AutomaticPpeCheck['outcome'] => {
  if (check.effective_outcome) return check.effective_outcome;
  const review = check.review_history?.at(-1);
  if (!review) return check.outcome;
  if (review.review_kind === 'positive_inspection') return review.inspection_result === 'confirmed_present' ? 'COMPLIANT' : review.inspection_result === 'observed_absent' ? 'NON_COMPLIANT' : 'UNCERTAIN';
  if (review.decision === 'approved') return 'NON_COMPLIANT';
  return 'UNCERTAIN';
};

export function PolicyChecklistPage({ onSaved }: { onSaved?: () => void } = {}) {
  const [cataloguePreview, setCataloguePreview] = useState<{ rule_id: string; applicability_state: string; compliance_status: string; automatic_assessment_supported: boolean }[]>([]);
  const [queueState, setQueueState] = useState<QueueState>({ page: null, loading: true, error: null });
  const observations = queueState.page?.items.map(item => item.observation) ?? [];
  const [queueFilters, setQueueFilters] = useState<ComplianceQueueFilters>({});
  const [queueOffset, setQueueOffset] = useState(0);
  const [queueRevision, setQueueRevision] = useState(0);
  const [exactId, setExactId] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const loading = queueState.loading;
  const queueError = queueState.error;
  const queueReady = !!queueState.page && !loading;
  const refresh = () => setQueueRevision(value => value + 1);
  const [evaluations, setEvaluations] = useState<Record<string, ComplianceEvaluation>>({});
  const [selectedId, setSelectedId] = useState('');
  const [linkedObservation, setLinkedObservation] = useState<ObservationDetailResponse | null>(null);
  const [linkError, setLinkError] = useState<string | null>(null);
  const [linkLoading, setLinkLoading] = useState(false);
  const [selectedLoaded, setSelectedLoaded] = useState(false);
  const [selectedRevision, setSelectedRevision] = useState(0);
  // Set by a Needs review link: the result to mark below the evidence. Focus goes to the evidence first, never to the form.
  const [highlightResultId, setHighlightResultId] = useState<number | null>(null);
  const focusEvidence = useRef(false);
  const linkGeneration = useRef(0);
  const linkAbort = useRef<AbortController | null>(null);
  const busyRef = useRef(false);
  const [preview, setPreview] = useState<AutomaticPpeEvaluation | null>(null);
  const [selectedEvaluation, setSelectedEvaluation] = useState<ComplianceEvaluation | null>(null);
  const [workAreaFilter, setWorkAreaFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [busy, setBusy] = useState(false);
  useEffect(() => { busyRef.current = busy; }, [busy]);
  const [actions] = useState(() => {
    try { return new PendingComplianceActions(window.sessionStorage); }
    catch { return new PendingComplianceActions(); }
  });
  const [error, setError] = useState<string | null>(null);
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [inspectionReferences, setInspectionReferences] = useState<Record<string, string>>({});
  const [inspectionResults, setInspectionResults] = useState<Record<string, 'confirmed_present' | 'observed_absent' | 'inconclusive'>>({});
  const draftKey = (check: AutomaticPpeCheck) => complianceDraftKey(selectedId, check.evaluation_result_id, check.check_id);

  useEffect(() => loadComplianceQueue({ ...queueFilters, limit: COMPLIANCE_PAGE_SIZE, offset: queueOffset },
    fetchComplianceObservationQueue, setQueueState), [queueFilters, queueOffset, queueRevision]);
  const applyQueueFilters = () => {
    try {
      const start = queueDate(startDate), end = queueDate(endDate);
      if (start && end && start >= end) throw new Error('Observation start must precede end.');
      setError(null); setQueueOffset(0);
      setQueueFilters({ observation_id: exactId.trim() || undefined, work_area: workAreaFilter || undefined,
        workflow: statusFilter as ComplianceQueueFilters['workflow'], start, end });
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Invalid queue filters.'); }
  };
  useEffect(() => {
    let mounted = true;
    const cancelLinks = () => { linkGeneration.current++; linkAbort.current?.abort(); };
    const openLink = async () => {
      const generation = ++linkGeneration.current;
      linkAbort.current?.abort();
      const controller = new AbortController();
      linkAbort.current = controller;
      if (!mounted) return;
      try {
        const id = complianceObservationTarget(window.location.hash);
        if (!id) return;
        if (busyRef.current) { setLinkError('Finish the current action, then reopen the observation link.'); return; }
        setLinkLoading(true); setLinkError(null); setSelectedId(''); setPreview(null); setCataloguePreview([]); setSelectedEvaluation(null); setSelectedLoaded(false); setLinkedObservation(null);
        const page = await queryObservations({ observation_id: id, risk: 'All', limit: 1 }, controller.signal);
        if (!mounted || generation !== linkGeneration.current) return;
        const record = page.items.find(item => item.observation_id === id);
        if (!record) { setLinkError('The requested observation was not found or is inaccessible.'); return; }
        setLinkedObservation(record); setSelectedId(record.observation_id);
        const resultId = complianceResultTarget(window.location.hash);
        setHighlightResultId(resultId); focusEvidence.current = resultId !== null;
      } catch (reason) {
        if (mounted && generation === linkGeneration.current) setLinkError(reason instanceof Error && reason.message === 'Invalid observation link.' ? reason.message : analyticsError(reason));
      } finally {
        if (mounted && generation === linkGeneration.current) setLinkLoading(false);
      }
    };
    queueMicrotask(() => void openLink());
    const changed = () => void openLink();
    window.addEventListener('hashchange', changed);
    return () => { mounted = false; cancelLinks(); window.removeEventListener('hashchange', changed); };
  }, []);
  useEffect(() => {
    if (!selectedId) return;
    let active = true;
    const controller = new AbortController();
    void loadSelectedCompliance(selectedId, { checklist: fetchObservationComplianceChecklist,
      evaluations: fetchComplianceEvaluations, evaluation: fetchComplianceEvaluation }, controller.signal).then(({ checklist, saved }) => {
      if (!active) return;
      setPreview(checklist.automatic_ppe_evaluation ?? null); setCataloguePreview(checklist.catalogue_evaluation?.results ?? []);
      setSelectedEvaluation(saved);
      if (saved) setEvaluations({ [selectedId]: saved });
      setSelectedLoaded(true);
    }).catch(reason => { if (active) setError(reason instanceof Error ? reason.message : 'Unable to load observation evidence and history.'); });
    return () => { active = false; controller.abort(); };
  }, [selectedId, selectedRevision]);

  useEffect(() => {
    if (!selectedLoaded || !focusEvidence.current) return;
    focusEvidence.current = false;
    requestAnimationFrame(() => { const element = document.getElementById('compliance-selected-evidence'); element?.scrollIntoView({ block: 'start' }); element?.focus(); });
  }, [selectedLoaded]);
  const visible = observations;
  const checks: AutomaticPpeCheck[] = selectedEvaluation?.policy_version === 'safesite-ppe-check-v1'
    ? selectedEvaluation.results.filter(result => ['C001', 'C003', 'C004'].includes(result.rule_id)).map(result => ({
      ...(result.snapshot as unknown as AutomaticPpeCheck),
      evaluation_result_id: result.evaluation_result_id,
      review_history: result.review_history,
      effective_outcome: result.effective_outcome,
      outcome: ((result.snapshot as unknown as { outcome?: AutomaticPpeCheck['outcome'] }).outcome ?? ({ Pass: 'COMPLIANT', Violation: 'NON_COMPLIANT', 'Needs Review': 'UNCERTAIN', 'Not Applicable': 'UNCERTAIN' } as const)[result.result]) as AutomaticPpeCheck['outcome'],
    }))
    : preview?.results ?? [];
  const effectiveCompliant = checks.filter(check => effectiveOutcome(check) === 'COMPLIANT').length;
  const effectiveNonCompliant = checks.filter(check => effectiveOutcome(check) === 'NON_COMPLIANT').length;
  const effectiveUncertain = checks.filter(check => effectiveOutcome(check) === 'UNCERTAIN').length;
  const displayedOutcome = effectiveNonCompliant ? 'NON_COMPLIANT' : effectiveUncertain ? 'UNCERTAIN' : checks.length === 3 && effectiveCompliant === 3 ? 'COMPLIANT' : 'UNCERTAIN';
  const denominator = effectiveCompliant + effectiveNonCompliant;
  const displayedRate = denominator ? Math.round((100 * effectiveCompliant / denominator) * 100) / 100 : null;

  const runCheck = async () => {
    if (!selectedId || actions.busy || busy) return;
    actions.cancel(`evaluation:${selectedId}`);
    setBusy(true); setError(null);
    try { const result = await fetchObservationComplianceChecklist(selectedId); setPreview(result.automatic_ppe_evaluation ?? null); setCataloguePreview(result.catalogue_evaluation?.results ?? []); setSelectedEvaluation(null); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Compliance check failed.'); }
    finally { setBusy(false); }
  };
  const saveEvaluation = async () => {
    if (!selectedId || actions.busy || busy) return;
    setBusy(true); setError(null);
    try {
      const saved = await actions.run(`evaluation:${selectedId}`, { observation_id: selectedId },
        key => saveComplianceEvaluation(selectedId, key));
      setSelectedEvaluation(saved); setEvaluations({ [selectedId]: saved }); refresh(); onSaved?.();
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Unable to save evaluation.'); }
    finally { setBusy(false); }
  };
  const review = async (check: AutomaticPpeCheck, decision: ReviewDecision) => {
    const evidence_reference = inspectionReferences[draftKey(check)]?.trim();
    if (actions.busy || busy || !check.evaluation_result_id || !reviewNotes[draftKey(check)]?.trim() || (decision === 'approved' && !evidence_reference)) return;
    setBusy(true); setError(null);
    try {
      const payload = { decision, note: reviewNotes[draftKey(check)].trim(), evidence_reference };
      const saved = await actions.run(`review:${draftKey(check)}`, payload, async key => {
        await submitComplianceReview(check.evaluation_result_id!, { ...payload, idempotency_key: key });
        return fetchComplianceEvaluation(selectedEvaluation!.evaluation_id);
      });
      setSelectedEvaluation(saved); setEvaluations({ [selectedId]: saved }); refresh(); onSaved?.();
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Unable to save review.'); }
    finally { setBusy(false); }
  };

  const recordInspection = async (check: AutomaticPpeCheck) => {
    const evidence_reference = inspectionReferences[draftKey(check)]?.trim();
    const note = reviewNotes[draftKey(check)]?.trim();
    const inspection_result = inspectionResults[draftKey(check)];
    if (actions.busy || busy || !check.evaluation_result_id || !evidence_reference || !note || !inspection_result) return;
    setBusy(true); setError(null);
    try {
      const payload = { review_kind: 'positive_inspection' as const, inspection_result, note, evidence_reference };
      const saved = await actions.run(`review:${draftKey(check)}`, payload, async key => {
        await submitComplianceReview(check.evaluation_result_id!, { ...payload, idempotency_key: key });
        return fetchComplianceEvaluation(selectedEvaluation!.evaluation_id);
      });
      setSelectedEvaluation(saved); setEvaluations({ [selectedId]: saved }); refresh(); onSaved?.();
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Unable to save inspection.'); }
    finally { setBusy(false); }
  };

  const selectObservation = (observationId: string) => {
    if (actions.busy || busy || observationId === selectedId) return;
    linkGeneration.current++; linkAbort.current?.abort(); setLinkLoading(false); setLinkError(null); setSelectedLoaded(false);
    setLinkedObservation(observations.find(item => item.observation_id === observationId) ?? null);
    setSelectedId(observationId); setHighlightResultId(null); focusEvidence.current = false;
    setPreview(null); setCataloguePreview([]);
    setSelectedEvaluation(null);
    setError(null);
  };

  const labelStatus = (id: string) => {
    const saved = (id !== selectedId || selectedLoaded) ? evaluations[id] ?? (selectedEvaluation?.observation_id === id ? selectedEvaluation : null) : null;
    const known = id === selectedId ? selectedLoaded : queueReady;
    if (id === selectedId) return complianceWorkflowLabel(saved, known);
    const row = queueState.page?.items.find(item => item.observation.observation_id === id);
    return row ? ({ not_checked: 'Not Checked', evaluated: 'Evaluated', reviewed: 'Has review history' } as const)[row.workflow_status] : 'Evaluation data unavailable';
  };
  return <div className="mx-auto max-w-7xl space-y-5">
    <p className="text-sm text-slate-600">Select a saved observation to inspect evidence and review its checks.</p>
    {linkLoading && <p role="status" className="panel p-4">Opening linked observation…</p>}{linkError && <p role="alert" className="panel p-4 text-rose-800">{linkError}</p>}
    {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}{selectedId && !selectedLoaded && <button type="button" className="button-secondary mt-2" onClick={() => { setError(null); setSelectedRevision(value => value + 1); }}>Retry selected observation</button>}</div>}
    <div className="grid gap-5 lg:grid-cols-[minmax(18rem,0.9fr)_minmax(0,1.5fr)]">
      <section className="panel p-4" aria-label="Observation work queue">
        <h3 className="font-bold">Observation Queue <span className="text-sm font-normal text-slate-500">({queueState.page ? `${queueState.page.total} matching / ${observations.length} on this page` : 'Matching total unavailable'})</span></h3>
        <form className="mt-3 grid gap-2" onSubmit={event => { event.preventDefault(); applyQueueFilters(); }}>
          <label className="auth-label">Exact observation ID<input className="auth-input mt-1" value={exactId} onChange={e => setExactId(e.target.value)} placeholder="All observation IDs" /></label>
          <label className="auth-label">Exact work area<input className="auth-input mt-1" value={workAreaFilter} onChange={e => setWorkAreaFilter(e.target.value)} placeholder="All work areas" /></label>
          <label className="auth-label">Evaluation status<select className="auth-input mt-1" value={statusFilter} onChange={e => setStatusFilter(e.target.value)}><option value="all">All statuses</option><option value="not_checked">Not Checked</option><option value="evaluated">Evaluated</option><option value="reviewed">Has review history</option></select></label>
          <label className="auth-label">Observation start (inclusive)<input type="datetime-local" className="auth-input mt-1" value={startDate} onChange={e => setStartDate(e.target.value)} /></label>
          <label className="auth-label">Observation end (exclusive)<input type="datetime-local" className="auth-input mt-1" value={endDate} onChange={e => setEndDate(e.target.value)} /></label>
          <div className="flex flex-wrap gap-2"><button className="button-primary" type="submit">Search all observations</button><button className="button-secondary" type="button" onClick={() => { setWorkAreaFilter(''); setStatusFilter('all'); setExactId(''); setStartDate(''); setEndDate(''); setQueueOffset(0); setQueueFilters({}); }}>Clear queue filters</button><button className="button-secondary" type="button" onClick={refresh}>Refresh queue</button></div>
        </form>
        <p className="mt-2 text-xs text-slate-600">Server-side filters apply to all matching observations, newest timestamp then ID first. Dates use observation time. Selected evidence stays open across queue pages.</p>
        <p aria-label="Applied queue scope" className="mt-2 break-words text-xs text-slate-600">Applied scope: {queueFilters.observation_id ? `observation ${queueFilters.observation_id}` : 'all observation IDs'}; {queueFilters.work_area ? `work area ${queueFilters.work_area}` : 'all work areas'}; {queueFilters.workflow ?? 'all'} workflow; start {queueFilters.start ?? 'unbounded'}; end {queueFilters.end ?? 'unbounded'}.</p>
        {queueError && <div role="alert" className="mt-3 text-sm text-rose-800">{queueError}<button type="button" className="button-secondary mt-2" onClick={refresh}>Retry queue</button></div>}
        {loading ? <p role="status" className="py-5 text-sm text-slate-600">Loading saved observations...</p> : observations.length === 0 && !queueError ? <p className="py-5 text-sm text-slate-600">{queueState.page && queueState.page.total > 0 ? 'No records on this page. Use Previous page or clear filters to return to the beginning.' : 'No observations match the server-side filters.'}</p> : visible.length === 0 && !queueError ? <p role="status" className="py-5 text-sm text-slate-600">No observations match the server-side filters.</p> : <ul className="mt-3 max-h-[70vh] space-y-2 overflow-y-auto">{visible.map(item => <li key={item.observation_id}><button type="button" onClick={() => selectObservation(item.observation_id)} aria-pressed={selectedId === item.observation_id} className={`w-full rounded-lg border p-3 text-left ${selectedId === item.observation_id ? 'border-teal-600 bg-teal-50' : 'border-slate-200 hover:bg-slate-50'}`}>
          <span className="flex justify-between gap-2"><strong className="break-all text-sm">{item.observation_id}</strong><span className="shrink-0 text-xs font-semibold">{labelStatus(item.observation_id)}</span></span>
          <span className="mt-1 block text-xs text-slate-600">{new Date(item.observed_at).toLocaleString()} · {item.work_area || 'No work area'}</span>
          <span className="mt-1 block text-xs text-slate-600">{item.detected_hazards.length ? item.detected_hazards.map(h => formatHazardType(h.hazard_type)).join(', ') : 'No detected PPE issues'}</span>
          <span className="mt-1 block text-xs text-slate-600">Safety risk: {item.overall_risk_band ?? item.overall_risk_status.replaceAll('_', ' ')}</span>
        </button></li>)}</ul>}
        <nav aria-label="Compliance queue pages" className="mt-4 flex flex-wrap items-center gap-2">
          <button type="button" className="button-secondary" disabled={loading || !queueState.page || queueOffset === 0} onClick={() => setQueueOffset(value => Math.max(0, value - COMPLIANCE_PAGE_SIZE))}>Previous page</button>
          <span className="text-sm" role="status">{queueState.page ? `Page ${Math.floor(queueState.page.offset / COMPLIANCE_PAGE_SIZE) + 1} of ${Math.max(1, Math.ceil(queueState.page.total / COMPLIANCE_PAGE_SIZE))}` : 'Page unavailable'}</span>
          <button type="button" className="button-secondary" disabled={loading || !queueState.page || queueOffset + COMPLIANCE_PAGE_SIZE >= queueState.page.total} onClick={() => setQueueOffset(value => value + COMPLIANCE_PAGE_SIZE)}>Next page</button>
        </nav>
      </section>
      <section className="space-y-4">
        {!selectedId ? <div className="panel p-8 text-center text-slate-600">Select an observation to inspect saved evidence and compliance history.</div> : <>
          {(() => { const item = observations.find(row => row.observation_id === selectedId) ?? (linkedObservation?.observation_id === selectedId ? linkedObservation : null); if (!item) return null; return <article id="compliance-selected-evidence" tabIndex={-1} aria-label={`Evidence for observation ${item.observation_id}`} className="panel p-5"><div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="break-all font-bold">Observation {item.observation_id}</h3><p className="mt-1 text-sm text-slate-600">{new Date(item.observed_at).toLocaleString()} · {item.work_area || 'No work area'} · Safety risk {item.overall_risk_band ?? item.overall_risk_status.replaceAll('_', ' ')}</p></div><span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold">{labelStatus(item.observation_id)}</span></div><ObservationEvidenceViewer observationId={item.observation_id} /><h4 className="mt-4 font-semibold">Saved detections</h4><ul className="mt-2 space-y-1 text-sm">{item.detected_hazards.map(h => <li key={h.detected_hazard_id}>{formatHazardType(h.hazard_type)} · confidence {h.detection_confidence == null ? 'unavailable' : `${(h.detection_confidence * 100).toFixed(1)}%`} · finding #{h.detected_hazard_id}</li>)}</ul></article>; })()}
          {selectedEvaluation && <section aria-label="Saved evaluation record" className="panel p-5 space-y-2 break-words"><h3 className="font-bold">Saved evaluation</h3><dl className="text-sm space-y-1"><div><dt className="font-semibold">Evaluation ID</dt><dd className="break-all">{selectedEvaluation.evaluation_id}</dd></div><div><dt className="font-semibold">Status</dt><dd>Saved evaluation{selectedEvaluation.results.some(result => result.review_history.length > 0) ? ' - Has human-review history' : ''}</dd></div><div><dt className="font-semibold">Policy version</dt><dd className="break-all">{selectedEvaluation.policy_version}</dd></div><div><dt className="font-semibold">Evaluated at</dt><dd>{new Date(selectedEvaluation.evaluated_at).toLocaleString()}</dd></div></dl><p className="text-sm">{['safesite-ppe-check-v1', catalogueVersion].includes(selectedEvaluation.policy_version) ? 'Current saved evaluation. Original and human-reviewed outcomes remain separate.' : 'Saved legacy evaluation. Original stored results are retained unchanged; current PPE preview checks are not part of this record.'}</p>{!['safesite-ppe-check-v1', catalogueVersion].includes(selectedEvaluation.policy_version) && <details open><summary className="cursor-pointer font-semibold">Original stored legacy results and review history</summary><ul className="mt-2 space-y-3">{selectedEvaluation.results.map(result => <li key={result.evaluation_result_id} className="rounded border border-slate-200 p-2 text-sm"><strong>{result.rule_id}</strong><p>Stored result: {result.result}</p><details><summary>Stored snapshot</summary><pre className="whitespace-pre-wrap break-all text-xs">{JSON.stringify(result.snapshot, null, 2)}</pre></details>{result.review_history.map(review => <p key={review.review_id} className="mt-1 break-words">Saved review: {review.decision} - {review.reviewer_user_id} - {new Date(review.created_at).toLocaleString()} - {review.note}</p>)}</li>)}</ul></details>}</section>}
          {selectedEvaluation?.policy_version !== catalogueVersion && cataloguePreview.length > 0 && <CataloguePreview checks={cataloguePreview} />}
          {selectedEvaluation?.policy_version === catalogueVersion ? <CatalogueEvaluation evaluation={selectedEvaluation} highlightResultId={highlightResultId} onUpdated={updated => { setSelectedEvaluation(updated); setEvaluations(current => ({ ...current, [selectedId]: updated })); onSaved?.(); }} /> : <article aria-label={selectedEvaluation?.policy_version === 'safesite-ppe-check-v1' ? 'Saved supported PPE outcomes' : 'Unsaved current PPE preview'} className="panel p-5"><div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="font-bold">{selectedEvaluation?.policy_version === 'safesite-ppe-check-v1' ? 'Saved supported PPE outcomes' : 'Unsaved current PPE preview'}</h3>{selectedEvaluation?.policy_version !== 'safesite-ppe-check-v1' && <p className="mt-2 rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">Unsaved current PPE preview - safesite-ppe-check-v1. These checks and the summary below are not part of the selected saved evaluation. A preview is not a saved decision.</p>}<p className="text-xs text-slate-600">Automatic preview only: C001 helmet, C003 vest and C004 mask. Save Evaluation checks the complete C001?C012 catalogue; other policies require manual verification.</p></div><button className="button-secondary" type="button" onClick={() => void runCheck()} disabled={busy}>{busy && <LoaderCircle size={15} className="animate-spin"/>}Run Compliance Check</button></div>
            {(preview || selectedEvaluation) && <div className="mt-4 space-y-3"><div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 p-3"><strong>Overall outcome: {displayedOutcome.replace('_', ' ')}</strong><span className="text-xs text-slate-600">Compliance rate: {displayedRate == null ? 'not calculable' : `${displayedRate}%`} · compliant {effectiveCompliant} · non-compliant {effectiveNonCompliant} · uncertain {effectiveUncertain}</span></div>
              {checks.map(check => { const outcome = effectiveOutcome(check); const Icon = outcome === 'COMPLIANT' ? CheckCircle2 : outcome === 'NON_COMPLIANT' ? ShieldAlert : CircleHelp; return <div key={`${check.rule_id}:${check.check_id}`} className="rounded-lg border border-slate-200 p-3"><div className="flex items-start gap-2"><Icon size={18} className="mt-0.5"/><div className="min-w-0 flex-1"><div className="flex flex-wrap justify-between gap-2"><strong>{check.rule_id} · {check.rule_id === 'C001' ? 'Helmet' : check.rule_id === 'C003' ? 'Safety vest' : 'Protective mask'}</strong><span className="text-xs font-bold">{outcome.replace('_', ' ')}</span></div><p className="mt-1 text-sm font-medium text-slate-800">Effective outcome: {outcome.replaceAll('_', ' ')}</p>{check.review_history?.at(-1) && <div className="mt-2 rounded bg-teal-50 p-2 text-sm"><strong>Latest human decision: </strong>{check.review_history.at(-1)!.review_kind === 'positive_inspection' ? check.review_history.at(-1)!.inspection_result?.replaceAll('_', ' ') : check.review_history.at(-1)!.decision.replaceAll('_', ' ')}<p>{check.review_history.at(-1)!.note}</p><p>Evidence: {check.review_history.at(-1)!.evidence_reference ?? 'No supporting evidence reference'}</p><p className="text-xs">Reviewer: {check.review_history.at(-1)!.reviewer_user_id} · {new Date(check.review_history.at(-1)!.created_at).toLocaleString()}</p></div>}<details className="mt-2 text-sm text-slate-600"><summary>Original AI assessment and explanation</summary><p>{check.reason}</p></details><p className="mt-1 text-xs text-slate-500">Original automated outcome: {check.outcome.replace('_', ' ')} · screening confidence: {check.screening_confidence == null ? 'not available' : `${(check.screening_confidence * 100).toFixed(1)}%`} · {check.applicability.replaceAll('_', ' ')}</p>
                {check.evaluation_result_id && <div className="mt-3 border-t pt-3"><label className="auth-label">Review / inspection note<textarea className="auth-input mt-1" value={reviewNotes[draftKey(check)] ?? ''} onChange={e => setReviewNotes(current => ({ ...current, [draftKey(check)]: e.target.value }))} rows={2} placeholder="Record what was inspected and why"/></label><label className="auth-label mt-2 block">Inspection finding<select className="auth-input mt-1" value={inspectionResults[draftKey(check)] ?? ''} onChange={e => setInspectionResults(current => ({ ...current, [draftKey(check)]: e.target.value as 'confirmed_present' | 'observed_absent' | 'inconclusive' }))}><option value="">Choose inspection result</option><option value="confirmed_present">Required PPE positively observed</option><option value="observed_absent">Required PPE not observed</option><option value="inconclusive">Inconclusive</option></select></label><label className="auth-label mt-2 block">Supporting evidence reference<input className="auth-input mt-1" value={inspectionReferences[draftKey(check)] ?? ''} onChange={e => setInspectionReferences(current => ({ ...current, [draftKey(check)]: e.target.value }))} placeholder="Image, document or inspection reference"/></label><div className="mt-2 flex flex-wrap gap-2"><button className="button-primary" type="button" disabled={busy || !reviewNotes[draftKey(check)]?.trim() || !inspectionResults[draftKey(check)] || !inspectionReferences[draftKey(check)]?.trim()} onClick={() => void recordInspection(check)}>Record Inspection</button><button className="button-secondary" type="button" disabled={busy || !reviewNotes[draftKey(check)]?.trim() || !inspectionReferences[draftKey(check)]?.trim()} onClick={() => void review(check, 'approved')}>Confirm finding</button><button className="button-secondary" type="button" disabled={busy || !reviewNotes[draftKey(check)]?.trim()} onClick={() => void review(check, 'rejected')}>Reject as unsupported</button><button className="button-secondary" type="button" disabled={busy || !reviewNotes[draftKey(check)]?.trim()} onClick={() => void review(check, 'more_evidence')}>Leave uncertain</button></div>{check.review_history?.map(reviewRow => <p key={reviewRow.review_id} className="mt-2 text-xs text-slate-600">{reviewRow.review_kind === 'positive_inspection' ? `Saved inspection: ${reviewRow.inspection_result?.replaceAll('_', ' ')}` : `Saved review: ${reviewRow.decision.replaceAll('_', ' ')}`} · {reviewRow.reviewer_user_id} · {new Date(reviewRow.created_at).toLocaleString()} · {reviewRow.evidence_reference ?? 'No evidence reference'} · {reviewRow.note}</p>)}</div>}
              </div></div></div>; })}
              <div className="flex flex-wrap gap-2">{selectedEvaluation ? <><button className="button-secondary" type="button" onClick={() => setSelectedEvaluation(evaluations[selectedId] ?? null)}>View Saved Evaluation</button><button className="button-secondary" type="button" disabled={busy} onClick={() => { setSelectedEvaluation(null); void runCheck(); }}>Run New Check</button></> : <button className="button-primary" type="button" disabled={busy || !preview?.preview_only} onClick={() => void saveEvaluation()}>Save Evaluation</button>}</div>
            </div>}

          </article>}
        </>}
      </section>
    </div>
  </div>;
}
