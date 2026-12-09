import { useState } from 'react';
import type { ComplianceEvaluation, ComplianceEvaluationResult } from '../types';
import { fetchComplianceEvaluation, submitComplianceReview } from '../api/client';
import { PendingComplianceActions } from '../utils/complianceActions';
import { complianceStatistics, type StatisticsCheck } from '../utils/complianceStatistics';
import { ComplianceStatisticsPanel } from './ComplianceStatisticsPanel';
import { catalogueReviewInput } from '../utils/catalogueReview';

export const catalogueVersion = 'safesite-catalogue-check-v1';
const labels = { COMPLIANT: 'Compliant', NON_COMPLIANT: 'Non-compliant', UNCERTAIN: 'Needs verification', NOT_CHECKED: 'Not checked' };
const names = ['Helmet', 'PPE kit', 'High-visibility vest', 'Face mask', 'Eye protection / goggles', 'Protective gloves', 'Safety footwear', 'Fall protection / harness', 'Scaffolding / platform inspection', 'Restricted zone access', 'Emergency access clearance', 'Safety procedures / training'];

export function CataloguePreview({ checks }: { checks: (StatisticsCheck & { automatic_assessment_supported: boolean })[] }) {
  return <><ComplianceStatisticsPanel statistics={complianceStatistics([checks])} /><CataloguePreviewTable checks={checks} /></>;
}

function CataloguePreviewTable({ checks }: { checks: (StatisticsCheck & { automatic_assessment_supported: boolean })[] }) {
  return <section className="panel p-5 space-y-3" aria-label="Unsaved twelve-policy preview"><h3 className="font-bold">Unsaved complete catalogue preview — C001–C012</h3><p className="text-sm">This is not a saved evaluation. N/A, Not checked and Needs verification are not compliant. Save Evaluation below to retain all twelve checks and enable append-only manual verification.</p><div className="overflow-x-auto"><table className="w-full text-sm text-left"><caption className="sr-only">Current applicability and compliance status for all twelve policies</caption><thead><tr><th scope="col">Policy</th><th scope="col">Applicability</th><th scope="col">Compliance status</th><th scope="col">Assessment method</th></tr></thead><tbody>{checks.map(row => <tr key={row.rule_id} className="border-t"><th scope="row" className="p-2">{row.rule_id} · {names[Number(row.rule_id.slice(1)) - 1]}</th><td>{row.applicability_state}</td><td>{row.applicability_state === 'Non-applicable' ? 'N/A' : row.compliance_status}</td><td>{row.automatic_assessment_supported ? 'PPE evidence + human review' : 'Manual verification only'}</td></tr>)}</tbody></table></div></section>;
}

export function CatalogueEvaluation({ evaluation, onUpdated, highlightResultId = null }: { evaluation: ComplianceEvaluation; onUpdated: (record: ComplianceEvaluation) => void; highlightResultId?: number | null }) {
  return <section className="panel p-5 space-y-4" aria-label="Saved twelve-policy evaluation">
    <h3 className="font-bold">Complete policy evaluation — C001–C012</h3>
    <p className="text-sm">Applicability and compliance are separate. N/A, Not checked and Needs verification are never counted as compliant. Automatic evidence is limited to helmet, vest and mask; other policies require manual verification.</p>
    <ComplianceStatisticsPanel statistics={complianceStatistics([evaluation.results])} />
    {evaluation.results.map(row => <PolicyReview key={row.evaluation_result_id} row={row} evaluation={evaluation} onUpdated={onUpdated} highlighted={row.evaluation_result_id === highlightResultId} />)}
  </section>;
}

function PolicyReview({ row, evaluation, onUpdated, highlighted = false }: { row: ComplianceEvaluationResult; evaluation: ComplianceEvaluation; onUpdated: (record: ComplianceEvaluation) => void; highlighted?: boolean }) {
  const [status, setStatus] = useState<keyof typeof labels>('UNCERTAIN');
  const [note, setNote] = useState('');
  const [evidence, setEvidence] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [actions] = useState(() => { try { return new PendingComplianceActions(window.sessionStorage); } catch { return new PendingComplianceActions(); } });
  const snapshot = row.snapshot as unknown as Record<string, unknown>;
  const definitions = evaluation.event_snapshot?.policy_definitions;
  const definition = Array.isArray(definitions) ? definitions.find(item => item && typeof item === 'object' && item.rule_id === row.rule_id) as Record<string, unknown> | undefined : undefined;
  const na = row.applicability_state === 'Non-applicable';
  const definitive = status === 'COMPLIANT' || status === 'NON_COMPLIANT';
  const save = async () => {
    if (busy || actions.busy) return;
    setBusy(true); setError('');
    try {
      const payload = catalogueReviewInput(row, status, note, evidence);
      const updated = await actions.run(`manual:${row.evaluation_result_id}`, payload, async key => {
        await submitComplianceReview(row.evaluation_result_id, { ...payload, idempotency_key: key });
        return fetchComplianceEvaluation(evaluation.evaluation_id);
      });
      onUpdated(updated); setNote(''); setEvidence('');
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Manual verification unavailable.'); }
    finally { setBusy(false); }
  };
  return <article id={`policy-review-${row.evaluation_result_id}`} className={`rounded-xl border border-slate-200 p-4 space-y-2${highlighted ? ' com-needs-target' : ''}`}>
    {highlighted && <p className="com-needs-target-label">Opened from Needs review. Check the evidence above, then record the review below.</p>}
    <h4 className="font-bold">{row.rule_id} · {names[Number(row.rule_id.slice(1)) - 1]}</h4>
    <p>Applicability: <strong>{row.applicability_state ?? 'Unverified'}</strong>{na ? ' — N/A' : ''}</p>
    <p>Effective compliance status: <strong>{na ? 'Not checked — excluded (N/A — not counted as compliant)' : row.compliance_status ?? 'Needs verification'}</strong></p>
    <p className="text-sm">{snapshot.automatic_assessment_supported ? 'Supported automatic evidence; human verification available' : 'Manual verification only — no automatic detector'}</p>
    <p className="text-sm">Evidence availability: {Array.isArray(snapshot.evidence_references) && snapshot.evidence_references.length ? `${snapshot.evidence_references.length} saved references (expand below)` : 'No saved evidence references; manual inspection may be required'}</p>
    {row.rule_id === 'C002' && <p className="text-sm">Saved PPE kit components: {Array.isArray(snapshot.required_components) && snapshot.required_components.length ? snapshot.required_components.join(', ') : 'Not configured — cannot confirm kit compliance'}</p>}
    {definition && <details><summary>Saved policy details</summary><p>{String(definition.requirement ?? '')}</p><p>Evidence expectations: {String(definition.evidence_expectations ?? '')}</p></details>}
    <details><summary>Original saved assessment and evidence</summary><p className="text-sm">Original status: {String(snapshot.original_status ?? 'Unavailable')} · Original automated outcome: {snapshot.automatic_assessment_supported ? String(snapshot.outcome) : 'Not automatically assessed'}</p><p className="text-sm">{String(snapshot.reason ?? '')}</p><ul className="text-xs">{(snapshot.evidence_references as Record<string, unknown>[] ?? []).map((ref, i) => <li key={i}>{String(ref.kind)}: {String(ref.source_reference ?? ref.reference ?? ref.detected_hazard_id ?? 'Saved observation evidence')}</li>)}</ul></details>
    {row.review_history.length > 0 && <details><summary>Append-only review history ({row.review_history.length})</summary><ol>{row.review_history.map(review => <li key={review.review_id} className="text-sm border-t py-2">{review.compliance_status ? labels[review.compliance_status] : review.inspection_result ?? review.decision} · Reviewer {review.reviewer_user_id} · {new Date(review.created_at).toLocaleString()}<p>{review.note}</p><p>Evidence: {review.evidence_reference ?? 'Not supplied'}</p></li>)}</ol></details>}
    {!na && <details><summary>Record manual verification</summary><form className="grid gap-3 mt-3" onSubmit={e => { e.preventDefault(); void save(); }}>
      <p className="text-xs">Definitive outcomes require verified applicability and supporting evidence. Configure applicability, then save a new evaluation if the saved policy context is unverified. Reviewer and timestamp are recorded by the server.</p>
      <label className="auth-label">Compliance outcome<select className="auth-input" value={status} onChange={e => setStatus(e.target.value as keyof typeof labels)}>{Object.entries(labels).map(([key, label]) => <option key={key} value={key} disabled={(key === 'COMPLIANT' || key === 'NON_COMPLIANT') && row.applicability_state !== 'Applicable'}>{label}</option>)}</select></label>
      <label className="auth-label">Verification notes<textarea required minLength={3} maxLength={4000} className="auth-input" value={note} onChange={e => setNote(e.target.value)} /></label>
      <p className="text-xs">An automatic result can be corrected only with a positive inspection record and evidence. Original results remain unchanged.</p>
      <label className="auth-label">Supporting evidence reference {definitive || (snapshot.automatic_assessment_supported && status !== 'NOT_CHECKED') ? '(required)' : '(optional)'}<input required={definitive || (!!snapshot.automatic_assessment_supported && status !== 'NOT_CHECKED')} maxLength={2000} className="auth-input" value={evidence} onChange={e => setEvidence(e.target.value)} /></label>
      <button className="button-primary justify-self-start" disabled={busy || actions.busy || note.trim().length < 3 || ((definitive || (!!snapshot.automatic_assessment_supported && status !== 'NOT_CHECKED')) && !evidence.trim()) || (row.rule_id === 'C002' && status === 'COMPLIANT' && (!Array.isArray(snapshot.required_components) || !snapshot.required_components.length))}>Save manual verification</button>
      {error && <p role="alert">{error}</p>}
    </form></details>}
  </article>;
}
