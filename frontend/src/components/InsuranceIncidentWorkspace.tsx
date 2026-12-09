import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { ApiError, createInsuranceIncident, fetchComplianceEvaluation, fetchComplianceEvaluations, fetchInsuranceAssessment, fetchInsuranceAssessmentPage, fetchInsuranceDraft, fetchInsuranceDraftRevisionPage, listInsuranceIncidents, previewInsuranceObservation, queryObservations, saveInsuranceAssessment, submitInsuranceReview, updateInsuranceDraft } from '../api/client';
import type { AuthUser, ComplianceEvaluation, InsuranceAssessment, InsuranceAssessmentSummary, InsuranceCreateInput, InsuranceDraft, InsuranceDraftRevision, InsurancePage, InsuranceReportSnapshot, InsuranceReviewInput, InsuranceUpdateInput, ObservationDetailResponse } from '../types';
import { discardInsuranceDraft, emptyInsuranceFields, insuranceDraftKey, insuranceScope, PendingInsuranceActions, readInsuranceDraft, tabStorage, validateInsuranceDraft, writeInsuranceDraft } from '../utils/insuranceActions';
import { expenseLabels } from '../utils/insurancePreview';
import { ObservationEvidenceViewer } from './ObservationEvidenceViewer';
import { SavedInsuranceReport } from './IncidentReportPrintView';
import { LedgerDrawer } from './ledger';
import { ConstructionEmpty, ConstructionIllustration } from './ConstructionIllustration';

const subscribe = (notify: () => void) => { window.addEventListener('hashchange', notify); return () => window.removeEventListener('hashchange', notify); };
const hash = () => window.location.hash;
const message = (reason: unknown) => reason instanceof ApiError && reason.status === 409
  ? `${reason.message}. No newer saved data was overwritten. Retry the pending action or discard it and reload the latest draft.`
  : reason instanceof ApiError && reason.status === 401 ? 'Your session expired. Sign in again.'
    : reason instanceof ApiError && reason.status === 403 ? 'Your account cannot access this incident or action.'
      : reason instanceof Error ? reason.message : 'Insurance information could not be loaded.';
const date = (value: string) => new Date(value).toLocaleString();
const openIncident = (id: string) => { window.location.hash = `incident-review?incident_id=${encodeURIComponent(id)}`; };

export function InsuranceIncidentWorkspace({ user, onSaved }: { user: AuthUser; onSaved?: () => void }) {
  const location = useSyncExternalStore(subscribe, hash, () => '');
  const params = new URLSearchParams(location.split('?')[1] ?? '');
  const incidentId = params.get('incident_id') ?? '';
  const observationId = params.get('observation_id') ?? '';
  const newKey = params.get('new') ?? (observationId || 'new');
  const closeDetail = useCallback(() => { window.location.hash = 'incident-review'; }, []);
  if (!['admin', 'safety_officer'].includes(user.role)) return <p role="alert">Insurance incidents require a Safety Officer or Administrator account.</p>;
  const reportId = params.get('assessment_id');
  if (reportId) return <SavedInsuranceReport key={reportId + incidentId} assessmentId={reportId} incidentId={incidentId} />;
  return <div className="insurance-workspace mx-auto max-w-6xl space-y-6">
    <header><h2 className="page-title">Incident Review</h2><p className="page-description">Save attributed incident facts, capture a versioned Insurance assessment, and record human review. No claim or coverage decision is made.</p></header>
    {!incidentId && !params.has('new') && !observationId && <div className="insurance-steps" aria-label="How to record an Insurance incident"><div><strong>01 / Record facts</strong>Create or reopen an incident draft. Unknown inputs remain unknown.</div><div><strong>02 / Capture assessment</strong>Preview freely, then explicitly save a snapshot of the saved draft revision.</div><div><strong>03 / Review & report</strong>Append a review and print an exact saved assessment version.</div></div>}
    <IncidentDiscovery user={user} />
    <div className="insurance-drawer"><LedgerDrawer open={Boolean(incidentId || params.has('new') || observationId)} onClose={closeDetail} title={incidentId ? `Insurance incident ${incidentId}` : 'New Insurance incident'}>
      <nav className="insurance-section-nav" aria-label="Incident detail sections"><a href="#insurance-facts" onClick={event => { event.preventDefault(); document.getElementById('insurance-facts')?.scrollIntoView({behavior:'auto'}); }}>Facts & evidence</a><a href="#insurance-history" onClick={event => { event.preventDefault(); document.getElementById('insurance-history')?.scrollIntoView({behavior:'auto'}); }}>Assessment history</a></nav>
      <IncidentWorkspace key={JSON.stringify([user.user_id, incidentId, newKey])} user={user} incidentId={incidentId} observationId={observationId} newKey={newKey} onSaved={onSaved} />
    </LedgerDrawer></div>
  </div>;
}

function IncidentDiscovery({ user }: { user: AuthUser }) {
  const [search, setSearch] = useState('');
  const [query, setQuery] = useState('');
  const [observationSearch, setObservationSearch] = useState('');
  const [observationFilter, setObservationFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [offset, setOffset] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [page, setPage] = useState<InsurancePage<InsuranceDraft> | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    queueMicrotask(() => { if (active) { setLoading(true); setPage(null); setError(''); } });
    void listInsuranceIncidents({ q: query, observation_id: observationFilter || undefined, limit: 10, offset }).then(result => {
      if (!result || !Array.isArray(result.items) || !Number.isSafeInteger(result.total) || result.total < 0 || result.items.some(item => !item?.incident_id || !Number.isInteger(item.draft_revision))) throw new Error('Insurance incident register unavailable: invalid source response. No empty result has been inferred.');
      if (active) { setPage(result); setError(''); }
    }).catch(reason => { if (active) { setPage(null); setError(message(reason)); } }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [query, observationFilter, offset, refresh]);
  return <section className="panel space-y-3 p-5" aria-label="Saved Insurance incidents">
    <div className="flex flex-wrap justify-between gap-3"><h3 className="font-bold">{user.role === 'admin' ? 'Saved incidents' : 'Your saved incidents'}</h3><button className="button-primary" onClick={() => { window.location.hash = `incident-review?new=${crypto.randomUUID()}`; }}>New incident</button></div>
    <p className="text-sm text-slate-600">Start with New incident to record facts, or open an existing incident below to save an assessment, record a review or open a saved report.</p>
    <p className="text-sm text-slate-600">Incident register · newest updated first. Search by incident reference or linked observation.</p>
    <form className="flex flex-wrap items-end gap-3" onSubmit={event => { event.preventDefault(); setOffset(0); setQuery(search); setObservationFilter(observationSearch.trim()); setRefresh(value => value + 1); }}>
      <label>Incident search <input className="auth-input" aria-label="Incident search" value={search} maxLength={128} onChange={event => setSearch(event.target.value)} /></label><label>Exact observation ID<input className="auth-input" value={observationSearch} onChange={event => setObservationSearch(event.target.value)} /></label><button className="button-secondary">Search / Refresh</button><button type="button" className="button-secondary" onClick={() => { setSearch(''); setQuery(''); setObservationSearch(''); setObservationFilter(''); setOffset(0); setRefresh(value => value+1); }}>Clear register filters</button>
    </form>
    {error && <div role="alert" className="text-rose-800">{error} <button className="button-secondary" onClick={() => setRefresh(value => value+1)}>Retry incidents</button></div>}
    {loading && <p role="status">Loading saved incidents…</p>}
    {page && page.items.length > 0 && <div className="insurance-register" role="region" tabIndex={0} aria-label="Insurance incident register"><table><caption>{page.total} matching incident records · {page.items.length} on this page</caption><thead><tr><th scope="col">Incident reference</th><th scope="col">Linked observation</th><th scope="col">Draft revision</th><th scope="col">Last updated</th><th scope="col">Action</th></tr></thead><tbody>{page.items.map(item => <tr key={item.incident_id}><th scope="row"><code>{item.incident_id}</code></th><td className="break-all">{item.observation_id ?? 'No linked observation'}</td><td>{item.draft_revision}</td><td>{date(item.updated_at)}</td><td><button className="button-secondary" onClick={() => openIncident(item.incident_id)} aria-label={`Open incident ${item.incident_id}`}>Open details</button></td></tr>)}</tbody></table></div>}
    {page?.total === 0 && <ConstructionEmpty motif="incidents" title="No saved incidents match this search"><p>Clear the filters or create an incident to record attributed facts.</p></ConstructionEmpty>}
    {page && <div className="flex items-center gap-3"><button className="button-secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 10))}>Previous</button><span>{page.total} incident(s)</span><button className="button-secondary" disabled={offset + 10 >= page.total} onClick={() => setOffset(offset + 10)}>Next</button></div>}
  </section>;
}

function IncidentWorkspace({ user, incidentId, observationId, newKey, onSaved }: { user: AuthUser; incidentId: string; observationId: string; newKey: string; onSaved?: () => void }) {
  const [draft, setDraft] = useState<InsuranceDraft | null>(null);
  const [loading, setLoading] = useState(Boolean(incidentId));
  const [observations, setObservations] = useState<ObservationDetailResponse[]>([]);
  const [offset, setOffset] = useState(0);
  const [total, setTotal] = useState(0);
  const [assessments, setAssessments] = useState<InsuranceAssessmentSummary[]>([]);
  const [selected, setSelected] = useState<InsuranceAssessment | null>(null);
  const selectedId = useRef<string | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState('');
  const [historyState, setHistoryState] = useState({ revisions: { loading: Boolean(incidentId), ready: false, retryOlder: false, error: '', before: null as number | null, more: false }, assessments: { loading: Boolean(incidentId), ready: false, retryOlder: false, error: '', before: null as number | null, more: false } });
  const historyRequests = useRef({ revisions: 0, assessments: 0 });
  const historyPending = useRef({ revisions: false, assessments: false });
  const [revisions, setRevisions] = useState<InsuranceDraftRevision[]>([]);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [editorEpoch, setEditorEpoch] = useState(0);
  const [actions] = useState(() => new PendingInsuranceActions(tabStorage()));
  const mounted = useRef(true);
  const assessmentRequest = useRef(0);
  const entity = incidentId || `new:${newKey}`;
  const scope = (action: string) => insuranceScope(user.user_id, entity, action);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);


  const reload = async () => {
    if (!incidentId) return;
    void loadHistory('revisions', false, false, true);
    const latest = await fetchInsuranceDraft(incidentId);
    if (mounted.current) {
      if (draft) discardInsuranceDraft(insuranceDraftKey(user.user_id, entity, draft.draft_revision));
      discardInsuranceDraft(insuranceDraftKey(user.user_id, entity, latest.draft_revision));
      setDraft(latest); setEditorEpoch(value => value + 1);
    }
  };
  const run = async <T,>(action: string, payload: unknown, submit: (key: string) => Promise<T>, apply: (result: T) => void) => {
    if (actions.busy) return false;
    setBusy(true); setError(''); setNotice('');
    try {
      const result = await actions.run(scope(action), payload, submit);
      if (mounted.current) { apply(result); setNotice('Saved action confirmed by the server.'); onSaved?.(); }
      return true;
    } catch (reason) { if (mounted.current) setError(message(reason)); return false; }
    finally { if (mounted.current) setBusy(false); }
  };
  const saveDraft = (input: InsuranceCreateInput | InsuranceUpdateInput, existing = Boolean(draft)) => {
    const action = existing ? 'update' : 'create';
    return run(action, input, async key => {
      const result = existing ? await updateInsuranceDraft(incidentId, input as InsuranceUpdateInput, key) : await createInsuranceIncident(input as InsuranceCreateInput, key);
      return await fetchInsuranceDraft(result.incident_id);
    }, saved => {
      discardInsuranceDraft(insuranceDraftKey(user.user_id, entity, draft?.draft_revision ?? 'new'));
      if (!existing) openIncident(saved.incident_id);
      else { setDraft(saved); void loadHistory('revisions', false, false, true); }
    });
  };
  const saveAssessment = (revision: number) => run('assessment', { incident_id: incidentId, expected_draft_revision: revision }, async key => {
    const result = await saveInsuranceAssessment(incidentId, revision, key);
    return await fetchInsuranceAssessment(result.assessment_id);
  }, saved => { assessmentRequest.current += 1; selectedId.current = saved.assessment_id; setSelected(saved); setDetailLoading(false); setDetailError(''); void loadHistory('assessments', false, false, true); });
  const openAssessment = async (id: string) => {
    const request = ++assessmentRequest.current;
    selectedId.current = id; setDetailLoading(true); setDetailError('');
    try {
      const saved = await fetchInsuranceAssessment(id);
      if (mounted.current && request === assessmentRequest.current) setSelected(saved);
    } catch (reason) { if (mounted.current && request === assessmentRequest.current) setDetailError(message(reason)); }
    finally { if (mounted.current && request === assessmentRequest.current) setDetailLoading(false); }
  };

  async function loadHistory(kind: 'revisions' | 'assessments', older = false, selectLatest = false, force = false) {
    if (!incidentId || (historyPending.current[kind] && !force) || (older && ( !historyState[kind].more || historyState[kind].before === null))) return;
    const generation = ++historyRequests.current[kind];
    const selectionGeneration = assessmentRequest.current;
    historyPending.current[kind] = true;
    const before = older ? historyState[kind].before! : undefined;
    setHistoryState(state => ({ ...state, [kind]: { ...state[kind], loading: true, retryOlder: older, error: '' } }));
    try {
      if (kind === 'revisions') {
        const page = await fetchInsuranceDraftRevisionPage(incidentId, before);
        if (!mounted.current || generation !== historyRequests.current[kind]) return;
        setRevisions(items => [...new Map([...(older ? items : []), ...page.items].map(item => [item.draft_revision_id, item])).values()].sort((a,b) => b.revision_number-a.revision_number));
        setHistoryState(state => ({ ...state, [kind]: { loading: false, ready: true, retryOlder: false, error: '', before: page.next_before, more: page.has_more } }));
      } else {
        const page = await fetchInsuranceAssessmentPage(incidentId, before);
        if (!mounted.current || generation !== historyRequests.current[kind]) return;
        setAssessments(items => [...new Map([...(older ? items : []), ...page.items].map(item => [item.assessment_id, item])).values()].sort((a,b) => b.assessment_version-a.assessment_version));
        setHistoryState(state => ({ ...state, [kind]: { loading: false, ready: true, retryOlder: false, error: '', before: page.next_before, more: page.has_more } }));
        if (selectLatest && selectionGeneration === assessmentRequest.current && !selectedId.current && page.items[0]) void openAssessment(page.items[0].assessment_id);
      }
    } catch (reason) {
      if (mounted.current && generation === historyRequests.current[kind]) setHistoryState(state => ({ ...state, [kind]: { ...state[kind], loading: false, error: message(reason) } }));
    } finally { if (generation === historyRequests.current[kind]) historyPending.current[kind] = false; }
  }
  const historyControls = (kind: 'revisions' | 'assessments') => {
    const state = historyState[kind];
    return <>{state.loading && <p role="status">Loading {kind}...</p>}{state.error && <p role="alert">Could not load {kind}: {state.error} <button className="button-secondary" disabled={state.loading} onClick={() => void loadHistory(kind, state.retryOlder, kind === 'assessments' && !state.ready)}>Retry {kind}</button></p>}{state.more && <button className="button-secondary" disabled={state.loading} onClick={() => void loadHistory(kind, true)}>Load older {kind}</button>}<button className="button-secondary" disabled={state.loading} onClick={() => void loadHistory(kind, false, kind === 'assessments' && !selectedId.current)}>Refresh {kind}</button></>;
  };

  useEffect(() => {
    let active = true;
    void queryObservations({ limit: 30, offset: 0, sort: 'newest' }).then(page => { if (active) { setObservations(page.items); setOffset(page.items.length); setTotal(page.total); } }).catch(reason => { if (active) setError(message(reason)); });
    if (incidentId) {
      void fetchInsuranceDraft(incidentId).then(saved => { if (active) setDraft(saved); }).catch(reason => { if (active) setError(message(reason)); }).finally(() => { if (active) setLoading(false); });
      void loadHistory('revisions');
      void loadHistory('assessments', false, true);
    }
    return () => { active = false; };
    // The parent keys this workspace by incident and user. History/detail loaders
    // intentionally capture the initial traversal; state changes must not restart it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [incidentId]);

  const pendingCreate = actions.pending<InsuranceCreateInput>(scope('create'));
  const pendingUpdate = actions.pending<InsuranceUpdateInput>(scope('update'));
  const pendingAssessment = actions.pending<{ expected_draft_revision: number }>(scope('assessment'));
  const cancelPending = async (action: string) => { actions.cancel(scope(action)); setError(''); if (action === 'update') { if (draft) discardInsuranceDraft(insuranceDraftKey(user.user_id, entity, draft.draft_revision)); await reload(); } setNotice('Pending action discarded. Saved records were not changed.'); };

  return <div className="space-y-6">
    {error && <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-rose-900">{error}</p>}
    {notice && <p role="status" className="rounded-lg bg-teal-50 p-3 text-teal-900">{notice}</p>}
    {loading && <p role="status">Loading saved incident…</p>}
    {incidentId && !loading && !draft && <button className="button-secondary" onClick={() => window.location.reload()}>Retry opening incident</button>}
    {pendingCreate && <PendingAction label="create" busy={busy} retry={() => void saveDraft(pendingCreate, false)} discard={() => void cancelPending('create').catch(reason => setError(message(reason)))} />}
    {pendingUpdate && <PendingAction label={`update from revision ${pendingUpdate.expected_revision}`} busy={busy} retry={() => void saveDraft(pendingUpdate, true)} discard={() => void cancelPending('update').catch(reason => setError(message(reason)))} />}
    {pendingAssessment && <PendingAction label="assessment save" busy={busy} retry={() => void saveAssessment(pendingAssessment.expected_draft_revision)} discard={() => void cancelPending('assessment').catch(reason => setError(message(reason)))} />}
    {(!incidentId || draft) && <>
      {draft && <section className="panel space-y-2 p-5"><h3 className="text-lg font-bold">Saved incident {draft.incident_id} · revision {draft.draft_revision}</h3><p>Created by {draft.created_by_user_id} · {date(draft.created_at)}</p><p>Modified by {draft.updated_by_user_id} · {date(draft.updated_at)}</p><button className="button-secondary" disabled={busy} onClick={() => void reload().catch(reason => setError(message(reason)))}>Reload saved draft / discard tab edits</button></section>}
      <IncidentEditor key={`${entity}:${draft?.draft_revision ?? 'new'}:${editorEpoch}`} user={user} entity={entity} draft={draft} observationId={observationId} observations={observations} busy={busy} save={saveDraft} />
      {offset < total && <button className="button-secondary" disabled={busy} onClick={() => void queryObservations({ limit: 30, offset, sort: 'newest' }).then(page => { setObservations(items => [...items, ...page.items]); setOffset(offset + page.items.length); }).catch(reason => setError(message(reason)))}>Load more observation options</button>}
      {draft && <details className="panel space-y-3 p-5"><summary className="font-bold cursor-pointer">Draft revision history</summary>{revisions.map(item => <details key={item.draft_revision_id}><summary>Revision {item.revision_number} · {item.mutation_type} · {date(item.created_at)} · {item.actor_user_id}</summary><pre className="overflow-auto whitespace-pre-wrap text-xs">{JSON.stringify(item.draft_snapshot, null, 2)}</pre></details>)}{historyControls('revisions')}{historyState.revisions.ready && !historyState.revisions.loading && !historyState.revisions.error && revisions.length === 0 && <ConstructionEmpty motif="incidents" title="No saved draft revisions"/>}</details>}
      {draft && <section id="insurance-history" className="panel space-y-4 p-5"><h3 className="font-bold">Insurance assessment history</h3><p>Capture saved draft revision {draft.draft_revision} with the latest saved Compliance evaluation. Unsaved edits are not included.</p>{historyState.assessments.ready && !historyState.assessments.loading && !historyState.assessments.error && assessments.length === 0 && <ConstructionEmpty motif="assessment" title="No saved assessments"><p>Save a snapshot of the saved draft when ready. A preview is not a saved assessment.</p></ConstructionEmpty>}<button className="button-primary" disabled={busy} onClick={() => void saveAssessment(draft.draft_revision)}>Save Insurance Assessment</button>
        <div className="flex flex-wrap gap-2">{assessments.map(item => <span key={item.assessment_id}><button className="button-secondary" disabled={busy} onClick={() => void openAssessment(item.assessment_id)}>Open assessment v{item.assessment_version}</button> <a className="button-secondary" href={`#incident-review?incident_id=${encodeURIComponent(incidentId)}&assessment_id=${encodeURIComponent(item.assessment_id)}`}>Open saved report v{item.assessment_version}</a></span>)}</div>
        {historyControls('assessments')}
        {detailLoading && <p role="status">Loading selected assessment...</p>}
        {detailError && <p role="alert">{detailError} <button className="button-secondary" onClick={() => selectedId.current && void openAssessment(selectedId.current)}>Retry assessment details</button></p>}
        {selected && !detailLoading && !detailError && <><p className="text-xs font-semibold text-teal-800">{selected.assessment_id === assessments[0]?.assessment_id ? 'Last saved assessment' : 'Selected historical assessment'} · saved draft revision {selected.draft_revision_number}</p><h4 className="font-bold">Saved assessment v{selected.assessment_version} · {date(selected.created_at)}</h4><p className="break-all text-sm">Assessment {selected.assessment_id} · draft revision {selected.draft_revision_number} · observation {selected.observation_id ?? 'unavailable'}</p><p className="break-all text-sm">Exact Compliance evaluation: {selected.compliance_evaluation_id ?? 'Unavailable — no compliance inferred'}</p><p className="font-semibold">Current Insurance review status: {selected.review_history.at(-1)?.decision === 'reviewed' ? 'Human review recorded' : selected.review_history.at(-1)?.decision === 'more_information_required' ? 'More information required' : 'Awaiting human review'}</p><ReportSnapshot snapshot={selected.report_snapshot} /><details><summary>Captured injury and financial inputs</summary><pre className="overflow-auto whitespace-pre-wrap text-xs">{JSON.stringify(selected.input_snapshot, null, 2)}</pre></details><InsuranceReviewEditor key={selected.assessment_id} user={user} assessment={selected} onSaved={saved => { if (mounted.current && selectedId.current === saved.assessment_id) { assessmentRequest.current += 1; setSelected(saved); setDetailLoading(false); setDetailError(''); } onSaved?.(); }} /></>}
      </section>}
    </>}
  </div>;
}

function PendingAction({ label, busy, retry, discard }: { label: string; busy: boolean; retry: () => void; discard: () => void }) {
  return <div className="rounded-lg border border-amber-300 bg-amber-50 p-3"><p>Pending {label}: the server may already have saved it. Retry uses the original request and key.</p><button className="button-secondary" disabled={busy} onClick={retry}>Retry pending {label}</button> <button className="button-secondary" disabled={busy} onClick={discard}>Discard pending action</button></div>;
}

function IncidentEditor({ user, entity, draft, observationId, observations, busy, save }: { user: AuthUser; entity: string; draft: InsuranceDraft | null; observationId: string; observations: ObservationDetailResponse[]; busy: boolean; save: (value: InsuranceCreateInput | InsuranceUpdateInput) => Promise<boolean> }) {
  const draftKey = insuranceDraftKey(user.user_id, entity, draft?.draft_revision ?? 'new');
  const initial: InsuranceCreateInput = draft ? { incident_id: draft.incident_id, observation_id: draft.observation_id, incident_occurred_at: draft.incident_occurred_at, severity_evidence: draft.severity_evidence, financials: draft.financials } : { incident_id: '', ...emptyInsuranceFields(observationId) };
  const [form, setForm] = useState(() => readInsuranceDraft(draftKey, initial));
  const [error, setError] = useState('');
  const [preview, setPreview] = useState<InsuranceReportSnapshot | null>(null);
  const [previewBusy, setPreviewBusy] = useState(false);
  const previewRequest = useRef(0);
  const update = (next: InsuranceCreateInput) => { previewRequest.current += 1; setPreviewBusy(false); setPreview(null); setForm(next); writeInsuranceDraft(draftKey, next); };
  const validated = () => {
    const result = validateInsuranceDraft(form);
    setError(Object.entries(result.errors).map(([field, value]) => `${field}: ${value}`).join(' '));
    return Object.keys(result.errors).length ? null : result.fields;
  };
  const buildPreview = async () => {
    const fields = validated();
    if (!fields) return;
    if (!fields.observation_id) { setError('Link a saved observation for an unsaved preview, or save the draft and assess its recorded facts.'); return; }
    const request = ++previewRequest.current;
    setPreviewBusy(true);
    try {
      const result = await previewInsuranceObservation(fields.observation_id, { incident_id: fields.incident_id,
        ...(fields.incident_occurred_at ? { incident_occurred_at: fields.incident_occurred_at } : {}), severity_evidence: fields.severity_evidence, financials: fields.financials });
      if (request === previewRequest.current) setPreview(result);
    } catch (reason) { if (request === previewRequest.current) setError(message(reason)); }
    finally { if (request === previewRequest.current) setPreviewBusy(false); }
  };
  return <section id="insurance-facts" className="panel space-y-4 p-5"><h3 className="font-bold">{draft ? 'Edit incident draft' : 'Create incident'}</h3><p className="text-sm">Unsaved form edits stay isolated in this browser tab. Saved status changes only after server confirmation.</p>
    <p role="status">{draft && JSON.stringify(form) === JSON.stringify(initial) ? `Showing saved draft revision ${draft.draft_revision}` : 'Unsaved form changes'}</p>
    <form className="space-y-4" onSubmit={event => { event.preventDefault(); const fields = validated(); if (fields) void save(draft ? { observation_id: fields.observation_id, incident_occurred_at: fields.incident_occurred_at, severity_evidence: fields.severity_evidence, financials: fields.financials, expected_revision: draft.draft_revision } : fields).then(confirmed => { if (confirmed) discardInsuranceDraft(draftKey); }); }}>
      <fieldset disabled={busy} className="space-y-4">
        <label className="auth-label block">Incident reference<input className="auth-input mt-1" value={form.incident_id} readOnly={Boolean(draft)} maxLength={128} onChange={event => update({ ...form, incident_id: event.target.value })} /></label>
        <label className="auth-label block">Linked saved observation<select className="auth-input mt-1" value={form.observation_id ?? ''} onChange={event => update({ ...form, observation_id: event.target.value || null })}><option value="">No linked observation</option>{form.observation_id && !observations.some(item => item.observation_id === form.observation_id) && <option value={form.observation_id}>{form.observation_id}</option>}{observations.map(item => <option key={item.observation_id} value={item.observation_id}>{item.observation_id} · {item.work_area ?? 'Unassigned'} · {date(item.observed_at)}</option>)}</select></label>
        <label className="auth-label block">Reported incident time (ISO 8601 with timezone; leave unknown blank)<input className="auth-input mt-1" value={form.incident_occurred_at ?? ''} placeholder="2026-11-29T09:30:00+05:30" onChange={event => update({ ...form, incident_occurred_at: event.target.value || null })} /></label>
        <fieldset className="space-y-3 rounded-lg border p-3"><legend>Attributed injury statements — unverified</legend>{form.severity_evidence.map((item, index) => <div key={index} className="grid gap-2 sm:grid-cols-2"><label>Reported injury severity<select aria-label={`Reported injury severity ${index + 1}`} className="auth-input" value={item.reported_severity} onChange={event => update({ ...form, severity_evidence: form.severity_evidence.map((row, at) => at === index ? { ...row, reported_severity: event.target.value as typeof item.reported_severity } : row) })}>{['none_reported', 'minor', 'moderate', 'serious', 'fatal', 'unknown'].map(value => <option key={value} value={value}>{value.replaceAll('_', ' ')}</option>)}</select></label><label>Injury information source<input aria-label={`Injury information source ${index + 1}`} className="auth-input" value={item.source_reference} maxLength={2000} onChange={event => update({ ...form, severity_evidence: form.severity_evidence.map((row, at) => at === index ? { ...row, source_reference: event.target.value } : row) })} /></label><button type="button" className="button-secondary" onClick={() => update({ ...form, severity_evidence: form.severity_evidence.filter((_, at) => at !== index) })}>Remove statement {index + 1}</button></div>)}<button type="button" className="button-secondary" disabled={form.severity_evidence.length >= 20} onClick={() => update({ ...form, severity_evidence: [...form.severity_evidence, { reported_severity: 'unknown', source_reference: '' }] })}>Add injury statement</button></fieldset>
        <fieldset className="grid gap-3 rounded-lg border p-3 sm:grid-cols-2"><legend>Explicit expense inputs</legend><div className="insurance-finance-note sm:col-span-2"><ConstructionIllustration motif="finance"/><p className="text-sm">Record supplied incident expenses, not coverage or liability. Preserve the stated currency and recorded or hypothetical basis.</p></div><label>Currency<input className="auth-input" value={form.financials.currency} maxLength={3} onChange={event => update({ ...form, financials: { ...form.financials, currency: event.target.value.toUpperCase() } })} /></label><label>Expense input basis<select className="auth-input" value={form.financials.basis ?? ''} onChange={event => update({ ...form, financials: { ...form.financials, basis: event.target.value as typeof form.financials.basis || null } })}><option value="">Not supplied</option><option value="recorded">Recorded / attributed</option><option value="hypothetical">Hypothetical</option></select></label>{Object.entries(expenseLabels).map(([key, label]) => <label key={key}>{label}<input className="auth-input" inputMode="decimal" value={form.financials[key as keyof typeof expenseLabels] ?? ''} onChange={event => update({ ...form, financials: { ...form.financials, [key]: event.target.value || null } })} /></label>)}<label className="sm:col-span-2">Expense information source<input className="auth-input" value={form.financials.source_reference ?? ''} maxLength={2000} onChange={event => update({ ...form, financials: { ...form.financials, source_reference: event.target.value || null } })} /></label><p className="text-sm sm:col-span-2">Blank amounts remain unknown; zero must be explicitly entered. Reported expenses are not an insurance payout.</p></fieldset>
        {error && <p role="alert" className="text-rose-800">{error}</p>}
        <div className="flex flex-wrap gap-3"><button className="button-primary">{draft ? 'Save Draft Changes' : 'Create Incident'}</button><button className="button-secondary" type="button" disabled={previewBusy} onClick={() => void buildPreview()}>Build Unsaved Preview</button><button className="button-secondary" type="button" onClick={() => { discardInsuranceDraft(draftKey); update(initial); }}>Discard form edits</button></div>
      </fieldset>
    </form>
    {form.observation_id ? <section aria-label="Linked observation evidence" className="space-y-3"><h4 className="font-bold">Evidence / linked observation</h4><p className="text-xs">Shared authenticated observation images. Current bytes are retrieved separately; saved availability is capture-time information, not permanent archival.</p><InsuranceEvidence observationId={form.observation_id}/><CurrentCompliance key={form.observation_id} observationId={form.observation_id} /></section> : <ConstructionEmpty motif="unlinked" title="No linked observation"><p>Incident facts may be saved without an observation. A transient preview requires a linked saved observation.</p></ConstructionEmpty>}
    {previewBusy && <p role="status">Building unsaved preview…</p>}
    {preview && <><h4 className="font-bold text-amber-900">Unsaved preview — not an assessment record</h4><ReportSnapshot snapshot={preview} /></>}
  </section>;
}

function InsuranceEvidence({ observationId }: { observationId: string }) {
  return <div className="rounded-xl border border-slate-200 p-3"><div className="insurance-finance-note mb-3"><ConstructionIllustration motif="evidence"/><p className="text-xs">Inspect original and annotated images together. Unavailable or inaccessible imagery is not evidence of safety.</p></div><ObservationEvidenceViewer observationId={observationId}/></div>;
}
function CurrentCompliance({ observationId }: { observationId: string }) {
  const [evaluation, setEvaluation] = useState<ComplianceEvaluation | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true;
    void fetchComplianceEvaluations({ observation_id: observationId, limit: 1 }).then(async page => page.items[0] ? await fetchComplianceEvaluation(page.items[0].evaluation_id) : null).then(value => { if (active) setEvaluation(value); }).catch(reason => { if (active) setError(message(reason)); }).finally(() => { if(active) setLoading(false); });
    return () => { active = false; };
  }, [observationId]);
  return <details><summary>Current saved Compliance context</summary>{loading ? <p role="status">Loading current saved Compliance context…</p> : error ? <p role="alert">{error}</p> : evaluation ? <><p className="break-all">Latest saved evaluation {evaluation.evaluation_id} · {date(evaluation.evaluated_at)}</p><p>The saved Insurance assessment captures its exact source independently at creation.</p><ul>{evaluation.results.map(row => <li key={row.evaluation_result_id}>{row.rule_id}: original {String((row.snapshot as unknown as Record<string, unknown>).outcome ?? row.result)} · effective {row.effective_outcome ?? 'Legacy — not translated'}</li>)}</ul></> : <p>No saved Compliance evaluation available. No compliance is inferred.</p>}<a className="font-semibold text-teal-800 underline" href={`#compliance?observation_id=${encodeURIComponent(observationId)}`}>Open Compliance Agent</a></details>;
}

function ReportSnapshot({ snapshot }: { snapshot: InsuranceReportSnapshot }) {
  const report = snapshot.insurance_report;
  const evaluation = snapshot.compliance.latest_evaluation;
  return <div className="insurance-snapshot space-y-4 rounded-lg border border-slate-200 p-4">
    <p className="font-semibold">{snapshot.persisted ? 'Saved frozen report snapshot — captured as draft' : 'Unsaved preview — human review required'} · claim decision: none</p>
    <p>Incident time: {report.occurred_at ? date(report.occurred_at) : 'Unknown / not supplied'} · work area: {snapshot.observation?.work_area ?? 'Unavailable'}</p>
    <p>Injury severity: {report.severity.severity} · {report.severity.status}</p><p className="text-sm">{report.severity.explanation}</p>
    <p>Expense completeness: {report.exposure.status} · {report.exposure.currency} · {report.exposure.basis ?? 'Basis not supplied'} · source: {report.exposure.source_reference ?? 'Not supplied'}</p>
    <ul>{report.exposure.components.map(item => <li key={item.name}>{expenseLabels[item.name as keyof typeof expenseLabels] ?? ({ medical: "Medical", property_damage: "Property damage", business_interruption: "Business interruption", other: "Other" } as Record<string,string>)[item.name] ?? item.name}: {item.amount ?? 'Unknown'}</li>)}</ul><p>Known subtotal: {report.exposure.known_subtotal ?? 'Unknown'} · complete total: {report.exposure.total_exposure ?? 'Not asserted'}</p><p>Missing components: {report.exposure.missing_components.join(', ') || 'None'}</p>
    <h5 className="font-bold">Captured Compliance outcomes</h5>{evaluation ? <><p className="break-all">Evaluation {evaluation.evaluation_id} · policy {evaluation.policy_version} · {date(evaluation.evaluated_at)}</p><div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr><th>Rule</th><th>Original automated</th><th>Effective reviewed</th><th>Applicability</th></tr></thead><tbody>{evaluation.results.map(row => <tr key={row.evaluation_result_id}><td>{row.rule_id}</td><td>{row.original_automated_outcome ?? row.result}</td><td>{row.effective_outcome ?? 'Legacy — not translated'}</td><td>{({ verified_applicable: 'Applicable', not_applicable: 'Not applicable', unknown: 'Unverified' } as Record<string,string>)[row.policy_context?.applicability ?? ''] ?? 'Not recorded'}</td></tr>)}</tbody></table></div><details><summary>Captured Compliance evidence and unchanged review history</summary><pre className="overflow-auto whitespace-pre-wrap text-xs">{JSON.stringify(evaluation.results, null, 2)}</pre></details></> : <p>Saved Compliance unavailable — no Compliant outcome inferred.</p>}
    <details><summary>Captured provenance and evidence references</summary><pre className="overflow-auto whitespace-pre-wrap text-xs">{JSON.stringify({ provenance: snapshot.provenance, evidence: snapshot.source_references }, null, 2)}</pre></details>
    <details><summary>Capture-time image status and current evidence</summary>{report.observation_id ? <ObservationEvidenceViewer observationId={report.observation_id} capturedAvailability={{ original: snapshot.evidence?.original_available, annotated: snapshot.evidence?.annotated_available }} /> : <p>{!snapshot.observation && !snapshot.evidence?.references?.length ? 'No linked evidence: no observation or image evidence is linked to this record.' : 'Evidence references are recorded; an observation image reference is unavailable.'}</p>}</details>
  </div>;
}

function InsuranceReviewEditor({ user, assessment, onSaved }: { user: AuthUser; assessment: InsuranceAssessment; onSaved: (value: InsuranceAssessment) => void }) {
  const scope = insuranceScope(user.user_id, assessment.incident_id, `review:${assessment.assessment_id}`);
  const draftKey = insuranceDraftKey(user.user_id, assessment.incident_id, `review:${assessment.assessment_id}:${assessment.draft_revision_number}`);
  const empty: InsuranceReviewInput = { decision: 'more_information_required', note: '', evidence_reference: null };
  const [form, setForm] = useState(() => readInsuranceDraft(draftKey, empty));
  const [actions] = useState(() => new PendingInsuranceActions(tabStorage()));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const update = (value: InsuranceReviewInput) => { setForm(value); writeInsuranceDraft(draftKey, value); };
  const save = async (input: InsuranceReviewInput) => {
    if (actions.busy) return;
    if (input.note.trim().length < 3) { setError('Add a review note of at least three characters.'); return; }
    setBusy(true); setError('');
    try {
      const saved = await actions.run(scope, input, async key => { await submitInsuranceReview(assessment.assessment_id, input, key); return await fetchInsuranceAssessment(assessment.assessment_id); });
      onSaved(saved); discardInsuranceDraft(draftKey); setForm(empty);
    } catch (reason) { setError(message(reason)); }
    finally { setBusy(false); }
  };
  const pending = actions.pending<InsuranceReviewInput>(scope);
  return <section className="space-y-3 border-t pt-4"><h4 className="font-bold">Insurance human review history</h4><p>Reviews are append-only. “Reviewed” does not approve a claim or confirm coverage.</p>{assessment.review_history.map(item => <article key={item.review_id} className="rounded-lg border p-3"><strong>{item.decision.replaceAll('_', ' ')}</strong><p>{item.note}</p><p className="text-sm">{item.reviewer_user_id} · {date(item.created_at)} · evidence: {item.evidence_reference ?? 'Not supplied'}</p></article>)}{assessment.review_history.length === 0 && <ConstructionEmpty motif="review" title="No Insurance reviews recorded"><p>A saved assessment is not a human review. Add a note when ready.</p></ConstructionEmpty>}
    {pending && <PendingAction label="review" busy={busy} retry={() => void save(pending)} discard={() => { actions.cancel(scope); setError(''); setBusy(false); }} />}
    <form className="space-y-3" onSubmit={event => { event.preventDefault(); void save({ ...form, note: form.note.trim(), evidence_reference: form.evidence_reference?.trim() || null }); }}><fieldset className="space-y-3" disabled={busy}><label className="block">Review decision<select className="auth-input" value={form.decision} onChange={event => update({ ...form, decision: event.target.value as InsuranceReviewInput['decision'] })}><option value="more_information_required">More information required</option><option value="reviewed">Reviewed</option></select></label><label className="block">Review note<textarea className="auth-input" value={form.note} maxLength={4000} onChange={event => update({ ...form, note: event.target.value })} /></label><label className="block">Review evidence reference (optional)<input className="auth-input" value={form.evidence_reference ?? ''} maxLength={2000} onChange={event => update({ ...form, evidence_reference: event.target.value || null })} /></label>{error && <p role="alert" className="text-rose-800">{error}</p>}<button className="button-primary">Save Insurance Review</button></fieldset></form>
  </section>;
}
