import { CatalogueEvaluation, catalogueVersion } from './CatalogueEvaluation';
import { useCallback, useEffect, useRef, useState } from 'react';
import { RotateCw } from 'lucide-react';
import {
  fetchComplianceEvaluation,
  fetchComplianceEvaluations,
  fetchComplianceOverview,
  fetchReportWorkAreas,
  fetchWorkAreaPolicyAssignments,
  submitComplianceReview,
} from '../api/client';
import type {
  ComplianceEvaluation,
  ComplianceEvaluationListItem,
  ComplianceOverview,
  CompliancePolicy,
  WorkAreaPolicyAssignment,
} from '../types';
import { ObservationEvidenceViewer } from './ObservationEvidenceViewer';
import { LedgerDrawer } from './ledger';
import { WorkAreaPolicySelection } from './WorkAreaPolicySelection';
import { PendingComplianceActions, complianceDraftKey } from '../utils/complianceActions';

interface Props {
  role: string | null;
  policies: CompliancePolicy[];
  onPolicySaved?: () => void;
}

const managerRole = (role: string | null) => role === 'safety_officer' || role === 'admin';


function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'The request could not be completed.';
}

function referenceLabel(reference: Record<string, unknown>): string {
  if (reference.kind === 'detected_hazard') return `Finding ${String(reference.detected_hazard_id)} · ${String(reference.hazard_type)} (${String(reference.source_label)})`;
  if (reference.kind === 'risk_assessment') return `Assessment ${String(reference.assessment_id)} · version ${String(reference.assessment_version)} · ${String(reference.status)}`;
  if (reference.kind === 'alert') return `Alert ${String(reference.alert_id)} · ${String(reference.status)}`;
  if (reference.kind === 'verified_policy_assignment') return `Verified policy source ${String(reference.source_reference)} · assignment ${String(reference.assignment_id)}`;
  if (reference.kind === 'observation_evidence') return `Observation image evidence · original ${reference.original_available ? 'available' : 'unavailable'}, annotated ${reference.annotated_available ? 'available' : 'unavailable'}`;
  return String(reference.kind ?? 'Evidence reference');
}

function historicalPolicyField(evaluation: ComplianceEvaluation, ruleId: string, field: 'name' | 'requirement', fallback: string): string {
  const definitions = evaluation.event_snapshot?.policy_definitions;
  if (!Array.isArray(definitions)) return fallback;
  const definition = definitions.find((item) => item && typeof item === 'object' && (item as Record<string, unknown>).rule_id === ruleId);
  const value = definition && typeof definition === 'object' ? (definition as Record<string, unknown>)[field] : null;
  return typeof value === 'string' ? value : fallback;
}

export function ComplianceManagementPanels({ role, policies, onPolicySaved }: Props) {
  const [assignments, setAssignments] = useState<WorkAreaPolicyAssignment[]>([]);
  const [areas, setAreas] = useState<string[]>([]);
  const [records, setRecords] = useState<ComplianceEvaluationListItem[]>([]);
  const [recordTotal, setRecordTotal] = useState(0);
  const [recordOffset, setRecordOffset] = useState(0);
  const [recordSearch, setRecordSearch] = useState('');
  const [recordFilter, setRecordFilter] = useState<'all' | 'completed' | 'needs_review'>('all');
  const [overview, setOverview] = useState<ComplianceOverview | null>(null);
  const [selectedRecord, setSelectedRecord] = useState<ComplianceEvaluation | null>(null);
  const [activeReview, setActiveReview] = useState<number | null>(null);
  const [reviewDecision, setReviewDecision] = useState<'approved' | 'rejected' | 'more_evidence'>('more_evidence');
  const [reviewNote, setReviewNote] = useState('');
  const [reviewEvidence, setReviewEvidence] = useState('');
  const [reviewActions] = useState(() => { try { return new PendingComplianceActions(window.sessionStorage); } catch { return new PendingComplianceActions(); } });
  const [busy, setBusy] = useState(false);
  const [loadingData, setLoadingData] = useState(true);
  const requestGeneration = useRef(0);
  const cancelRequests = useCallback(() => { requestGeneration.current++; }, []);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const storedObservation = selectedRecord?.event_snapshot?.observation;
  const storedAlerts = storedObservation && typeof storedObservation === 'object'
    ? (storedObservation as Record<string, unknown>).alerts : null;
  const hasRelatedAlerts = Array.isArray(storedAlerts) && storedAlerts.length > 0;

  const reload = useCallback(async () => {
    if (!managerRole(role)) return;
    const generation = ++requestGeneration.current;
    setLoadingData(true);
    setRecords([]);
    setRecordTotal(0);
    setOverview(null);
    try {
      const [assignmentResponse, page, summary, workAreas] = await Promise.all([
        fetchWorkAreaPolicyAssignments(),
        fetchComplianceEvaluations({ observation_id: recordSearch.trim() || undefined, evaluation_status: recordFilter === 'all' ? undefined : recordFilter, limit: 20, offset: recordOffset }),
        fetchComplianceOverview(),
        fetchReportWorkAreas(),
      ]);
      if (generation !== requestGeneration.current) return;
      setAssignments(assignmentResponse.items);
      setRecords(page.items);
      setRecordTotal(page.total);
      setOverview(summary);
      setAreas(workAreas);
      setError(null);
      return true;
    } catch (reason) {
      if (generation === requestGeneration.current) setError(errorMessage(reason));
      return false;
    } finally {
      if (generation === requestGeneration.current) setLoadingData(false);
    }
  }, [role, recordFilter, recordOffset, recordSearch]);

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => active ? reload() : undefined);
    return () => { active = false; cancelRequests(); };
  }, [reload, cancelRequests]);

  const openRecord = async (record: ComplianceEvaluationListItem) => {
    setBusy(true); setError(null);
    try { setSelectedRecord(await fetchComplianceEvaluation(record.evaluation_id)); setActiveReview(null); }
    catch (reason) { setError(errorMessage(reason)); }
    finally { setBusy(false); }
  };

  const submitReview = async (resultId: number, ruleId: string) => {
    if (!selectedRecord || busy || reviewActions.busy || reviewNote.trim().length < 3 || (reviewDecision === 'approved' && !reviewEvidence.trim())) return;
    const payload = { decision: reviewDecision, note: reviewNote.trim(), evidence_reference: reviewEvidence.trim() || undefined };
    const scope = `review:${complianceDraftKey(selectedRecord.observation_id, resultId, ruleId)}`;
    setBusy(true); setError(null); setNotice(null);
    try {
      const updated = await reviewActions.run(scope, payload, async key => {
        await submitComplianceReview(resultId, { ...payload, idempotency_key: key });
        return fetchComplianceEvaluation(selectedRecord.evaluation_id);
      });
      setSelectedRecord(updated);
      setActiveReview(null); setReviewNote(''); setReviewEvidence('');
      setNotice('Review recorded in append-only history. The original evaluation snapshot remains unchanged.');
      await reload();
    } catch (reason) { setError(errorMessage(reason)); }
    finally { setBusy(false); }
  };

  if (!managerRole(role)) return null;

  return <div className="space-y-5">
    <WorkAreaPolicySelection policies={policies} assignments={assignments} areas={areas} loading={loadingData || !!error} onSaved={async () => {
      if (!await reload()) throw new Error('Server action may have succeeded, but configuration refresh failed. Reload before editing again.');
      onPolicySaved?.();
    }} />
    <section className="panel p-5 sm:p-6" aria-labelledby="compliance-overview-heading">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div><p className="page-kicker text-teal-700">Persisted records</p><h3 id="compliance-overview-heading" className="text-lg font-bold text-slate-900">Compliance Overview</h3></div>
        <button className="button-secondary" type="button" onClick={() => void reload()} disabled={busy}><RotateCw size={15} aria-hidden="true" /> Refresh</button>
      </div>
      <p className="mt-2 text-sm text-slate-600">Counts reflect saved evaluations from the backend. A review disposition is not a risk score, alert status, or legal compliance certification.</p>
      {loadingData && <p className="mt-3 text-sm text-slate-600" role="status">Loading saved compliance records and policy assignments…</p>}
      {overview && <><dl className="mt-4 grid gap-3 sm:grid-cols-3">
        <Metric label="Verified policy assignments" value={overview.verified_policy_assignment_count} />
        <Metric label="Saved evaluations" value={overview.saved_evaluation_count} />
        <Metric label="Evaluation results marked Violation" value={overview.violation_result_count} />
        <Metric label="Evaluation results marked Needs Review" value={overview.needs_review_result_count} />
        <Metric label="Results with reviewer history" value={overview.reviewed_result_count} />
        <Metric label="Results awaiting review" value={overview.review_pending_result_count} />
      </dl><p className="mt-3 text-xs text-slate-500">{overview.counting_units.result_counts}; review decisions remain separate from automated results.</p></>}
      {!loadingData && !overview && <p className="mt-3 text-sm" role="status">Saved-record totals unavailable; no zero counts have been inferred.</p>}
    </section>

    <section className="panel p-5 sm:p-6" aria-labelledby="compliance-records-heading">
      <div className="flex flex-wrap items-center justify-between gap-3"><div><p className="page-kicker text-teal-700">Saved snapshots and review history</p><h3 id="compliance-records-heading" className="text-lg font-bold text-slate-900">Compliance Records</h3></div><span className="text-sm text-slate-600">{overview ? `${recordTotal} evaluations` : 'Count unavailable'}</span></div>
      <div className="mt-4 grid gap-3 sm:grid-cols-[1fr_13rem]"><label className="auth-label">Search by observation ID<input className="auth-input mt-1" value={recordSearch} onChange={(event) => { setRecordSearch(event.target.value); setRecordOffset(0); }} /></label><label className="auth-label">Evaluation state<select className="auth-input mt-1" value={recordFilter} onChange={(event) => { setRecordFilter(event.target.value as typeof recordFilter); setRecordOffset(0); }}><option value="all">All states</option><option value="completed">Completed</option><option value="needs_review">Needs review</option></select></label></div>
      <div className="com-01-register mt-4 overflow-x-auto" tabIndex={0} role="region" aria-label="Saved evaluations scrollable table"><table className="w-full min-w-[680px] text-left text-sm"><caption className="sr-only">Saved evaluation snapshots; {recordTotal} evaluations across all pages</caption><thead><tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-600"><th scope="col" className="p-3">Evaluation</th><th scope="col" className="p-3">Observation</th><th scope="col" className="p-3">Work area</th><th scope="col" className="p-3">State</th><th scope="col" className="p-3">Date</th><th scope="col" className="p-3">Action</th></tr></thead><tbody>
        {records.map((record) => <tr key={record.evaluation_id} className="border-b border-slate-100"><td className="p-3"><code className="break-all text-xs">{record.evaluation_id.slice(0, 12)}</code></td><td className="max-w-48 break-all p-3">{record.observation_id}</td><td className="p-3">{record.work_area ?? 'Unassigned'}</td><td className="p-3">{record.evaluation_status === 'needs_review' ? 'Needs review' : 'Completed'}</td><td className="p-3">{new Date(record.evaluated_at).toLocaleString()}</td><td className="p-3"><button className="font-semibold text-teal-800 underline" type="button" onClick={() => void openRecord(record)}>Open</button></td></tr>)}
        {records.length === 0 && <tr><td className="p-4 text-slate-600" colSpan={6}>{loadingData ? 'Loading saved evaluations…' : overview ? 'No saved compliance evaluations match this search.' : 'Saved evaluations unavailable.'}</td></tr>}
      </tbody></table></div>
      <div className="mt-3 flex items-center justify-between gap-3"><p className="text-xs text-slate-500">Showing {recordTotal === 0 ? 0 : recordOffset + 1}–{Math.min(recordOffset + records.length, recordTotal)} of {recordTotal}</p><div className="flex gap-2"><button type="button" className="button-secondary" onClick={() => setRecordOffset((offset) => Math.max(0, offset - 20))} disabled={recordOffset === 0}>Previous</button><button type="button" className="button-secondary" onClick={() => setRecordOffset((offset) => offset + 20)} disabled={recordOffset + records.length >= recordTotal}>Next</button></div></div>
    </section>

    <LedgerDrawer open={!!selectedRecord} onClose={() => setSelectedRecord(null)} title={selectedRecord ? `Saved evaluation ${selectedRecord.evaluation_id}` : 'Saved evaluation'}>
    {selectedRecord && <div className="com-01-evaluation-detail space-y-4 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="page-kicker text-teal-700">Saved snapshot · {selectedRecord.policy_version}</p><h3 id="evaluation-detail-heading" className="break-all text-lg font-bold text-slate-900">Evaluation {selectedRecord.evaluation_id}</h3><p className="text-sm text-slate-600">Observation {selectedRecord.observation_id} · {selectedRecord.work_area ?? 'Unassigned work area'} · {new Date(selectedRecord.evaluated_at).toLocaleString()}</p></div><button className="button-secondary" type="button" onClick={() => setSelectedRecord(null)}>Close details</button></div>
      {notice && <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm">{notice}</p>}
      {error && <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm">{error}</p>}
      <div className="mt-4 flex flex-wrap gap-3"><a className="button-secondary" href={`#incidents?observation_id=${encodeURIComponent(selectedRecord.observation_id)}`}>Open Safety Incident</a>{hasRelatedAlerts && <a className="button-secondary" href={`#alerts?observation_id=${encodeURIComponent(selectedRecord.observation_id)}`}>Open related Safety Case</a>}</div>
      <div className="com-01-drawer-summary text-sm"><div><strong>Evaluation status</strong><p>{selectedRecord.evaluation_status === 'needs_review' ? 'Needs review' : 'Completed'}</p></div><div><strong>Record identity</strong><p>Saved immutable evaluation, not a preview</p></div></div>
      <div className="mt-4 max-w-3xl"><h4 className="font-bold">Authenticated observation evidence</h4><p className="text-xs">Original and annotated images are shown only when available for this observation.</p><ObservationEvidenceViewer observationId={selectedRecord.observation_id} /></div>
      <div className="mt-4 space-y-4">{selectedRecord.policy_version === catalogueVersion ? <CatalogueEvaluation evaluation={selectedRecord} onUpdated={record => { setSelectedRecord(record); void reload(); }} /> : selectedRecord.results.map((result) => <article key={result.evaluation_result_id} className="rounded-xl border border-slate-200 p-4"><div className="flex flex-wrap justify-between gap-2"><h4 className="font-semibold text-slate-900">{result.rule_id} · {historicalPolicyField(selectedRecord, result.rule_id, 'name', policies.find((item) => item.rule_id === result.rule_id)?.name ?? 'Policy rule')}</h4><span className="text-sm font-bold">{result.result}</span></div><p className="mt-1 text-sm font-medium text-slate-700">{historicalPolicyField(selectedRecord, result.rule_id, 'requirement', '')}</p><div className="com-01-drawer-summary mt-3 text-sm"><div><strong>Original saved outcome</strong><p>{typeof (result.snapshot as { outcome?: unknown }).outcome === 'string' ? String((result.snapshot as { outcome?: unknown }).outcome) : result.result}</p></div><div><strong>Effective reviewed outcome</strong><p>{result.effective_outcome ?? 'Unavailable / legacy'}</p></div></div><p className="mt-2 text-sm leading-6 text-slate-700">{result.snapshot.reason}</p><p className="mt-1 text-xs text-slate-500">{result.review_required ? 'Human review required' : 'No review flag'} · {result.snapshot.evidence_references.length} evidence references</p>
            {result.snapshot.evidence_references.length > 0 && <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-600">{result.snapshot.evidence_references.map((reference, index) => <li key={`${result.evaluation_result_id}-evidence-${index}`} className="break-all">{referenceLabel(reference)}</li>)}</ul>}
            {result.review_history.length > 0 && <div className="mt-3 border-l-2 border-teal-300 pl-3"><p className="text-xs font-bold uppercase tracking-wide text-slate-600">Append-only review history</p>{result.review_history.map((review) => <p key={review.review_id} className="mt-1 text-sm text-slate-700">{review.decision.replace('_', ' ')} · reviewer {review.reviewer_user_id} · {review.note} · {new Date(review.created_at).toLocaleString()}</p>)}</div>}
        {result.review_required && ['C001', 'C003', 'C004'].includes(result.rule_id) && <div className="mt-3 border-t border-slate-200 pt-3"><button type="button" className="button-secondary" aria-expanded={activeReview === result.evaluation_result_id} onClick={() => { setActiveReview(activeReview === result.evaluation_result_id ? null : result.evaluation_result_id); setReviewDecision('more_evidence'); setReviewNote(''); setReviewEvidence(''); }}>Record human review</button>{activeReview === result.evaluation_result_id && <form className="mt-3 grid gap-3" onSubmit={event => { event.preventDefault(); void submitReview(result.evaluation_result_id, result.rule_id); }}><p className="text-xs">A review appends a new decision; it does not rewrite the original AI result or certify legal compliance.</p><label className="auth-label">Reviewer decision<select className="auth-input mt-1" value={reviewDecision} onChange={event => setReviewDecision(event.target.value as typeof reviewDecision)}><option value="more_evidence">Leave uncertain / request evidence</option><option value="approved">Confirm original finding</option><option value="rejected">Reject as unsupported</option></select></label><label className="auth-label">Review note<textarea className="auth-input mt-1" value={reviewNote} onChange={event => setReviewNote(event.target.value)} minLength={3} maxLength={4000} required /></label><label className="auth-label">Evidence reference {reviewDecision === 'approved' ? '(required)' : '(optional)'}<input className="auth-input mt-1" value={reviewEvidence} onChange={event => setReviewEvidence(event.target.value)} maxLength={2000} required={reviewDecision === 'approved'} /></label><button className="button-primary justify-self-start" type="submit" disabled={busy || reviewActions.busy || reviewNote.trim().length < 3 || (reviewDecision === 'approved' && !reviewEvidence.trim())}>Save review decision</button></form>}</div>}
        {['C001', 'C003', 'C004'].includes(result.rule_id) && <a className="button-secondary mt-3" href={`#compliance?observation_id=${encodeURIComponent(selectedRecord.observation_id)}`} onClick={() => setSelectedRecord(null)}>Open full observation workspace</a>}
      </article>)}</div>
    </div>}
    </LedgerDrawer>
    {notice && <p className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900" role="status">{notice}</p>}
    {error && <p className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800" role="alert">{error}</p>}
  </div>;
}

function Metric({ label, value }: { label: string; value: number }) {
  return <div className="rounded-xl border border-slate-200 bg-slate-50 p-4"><dt className="text-sm font-medium text-slate-600">{label}</dt><dd className="mt-1 text-2xl font-bold text-slate-900">{value.toLocaleString()}</dd></div>;
}

export function PolicyCatalogue({ policies }: { policies: CompliancePolicy[] }) {
  return (<section className="panel p-5 sm:p-6" aria-labelledby="compliance-catalogue-heading">
      <p className="page-kicker">Policy catalogue</p><h3 id="compliance-catalogue-heading" className="text-lg font-bold">Complete twelve-policy catalogue</h3>
      <p className="mt-2 text-sm">C001 helmet, C003 high-visibility vest and C004 mask are the only supported automatic PPE checks. Configuration and verification are work-area-specific; a catalogue entry alone does not establish applicability.</p>
      <div className="com-01-policy-grid mt-4">{policies.map(policy => <article key={policy.rule_id} className="rounded-xl border border-slate-200 bg-white p-4"><div className="flex items-start justify-between gap-3"><h4 className="font-bold">{policy.rule_id} · {policy.name}</h4><span className="rounded-full bg-emerald-50 px-2 py-1 text-xs font-semibold text-emerald-900">{policy.automatic_assessment_supported ? 'Automatic PPE + manual review' : 'Manual verification'}</span></div><p className="mt-2 text-sm">{policy.requirement}</p><p className="mt-2 text-xs font-semibold">Configuration: {policy.configuration_status.replaceAll('_', ' ')} · verified assignments {policy.verified_assignment_count} · unverified assignments {policy.unverified_assignment_count}</p></article>)}</div>
      {policies.some(policy => !['C001', 'C003', 'C004'].includes(policy.rule_id)) && <details className="mt-4 rounded-xl border border-slate-200 p-4"><summary className="cursor-pointer font-semibold">Manual verification policies</summary><p className="mt-2 text-xs">These entries are not supported automatic PPE checks and do not appear in the automatic outcome charts.</p><ul className="mt-3 space-y-2">{policies.filter(policy => !['C001', 'C003', 'C004'].includes(policy.rule_id)).map(policy => <li key={policy.rule_id} className="rounded-lg bg-slate-50 p-3 text-sm"><strong>{policy.rule_id} · {policy.name}</strong><p>{policy.requirement}</p><p className="text-xs">{'Manual assessment available in saved twelve-policy evaluations'} · {policy.configuration_status.replaceAll('_', ' ')}</p></li>)}</ul></details>}
    </section>);
}
