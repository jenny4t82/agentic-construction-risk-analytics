import { useRef, useState } from 'react';
import type { CompliancePolicy, WorkAreaPolicyAssignment } from '../types';
import { apiFetch, fetchWorkAreaPolicyHistory, saveWorkAreaPolicySelection, verifyWorkAreaPolicyAssignment } from '../api/client';
import { policyDraft, PolicySelectionSave, selectionItems, type PolicyDraft } from '../utils/policySelection';

export function WorkAreaPolicySelection({ policies, assignments, areas, loading, onSaved }: {
  policies: CompliancePolicy[]; assignments: WorkAreaPolicyAssignment[]; areas: string[];
  loading: boolean; onSaved: () => Promise<void>;
}) {
  const [area, setArea] = useState('');
  const [drafts, setDrafts] = useState<Record<string, PolicyDraft>>({});
  const [history, setHistory] = useState<Record<number, WorkAreaPolicyAssignment[]>>({});
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const [save] = useState(() => new PolicySelectionSave());
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const current = assignments.filter(item => item.work_area === area && policies.some(policy => policy.rule_id === item.rule_id && policy.policy_version === item.policy_version));
  const pending = !!save.pending;
  const disabled = busy || loading || pending;
  const update = (rule: string, value: PolicyDraft) => {
    setDrafts(previous => ({ ...previous, [rule]: { ...value, expected_assignment_id:
      previous[rule]?.expected_assignment_id === undefined ? current.find(item => item.rule_id === rule)?.assignment_id ?? null : previous[rule].expected_assignment_id } }));
    setNotice(''); setError('');
  };
  const run = async (operation: () => Promise<void>) => {
    if (lock.current) return;
    lock.current = true; setBusy(true); setError(''); setNotice('');
    try { await operation(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Action unavailable. No success has been confirmed.'); }
    finally { lock.current = false; setBusy(false); }
  };
  const saveSelection = () => run(async () => {
    const items = save.pending ?? selectionItems(area, policies, assignments, drafts);
    if (!items.length) { setNotice('No changed decisions to save. Unassigned policies remain unresolved.'); return; }
    const result = await save.run(items, saveWorkAreaPolicySelection);
    setDrafts({});
    setNotice(`${result.total} policy decisions acknowledged. New decisions are unverified; identical retries retain their existing verification. Verify each saved revision explicitly below.`);
    await onSaved();
  });
  const revise = (item: WorkAreaPolicyAssignment) => run(async () => {
    if (item.verification_state === 'unverified') await verifyWorkAreaPolicyAssignment(item.assignment_id);
    else {
      const response = await apiFetch(`/compliance/work-area-policies/${item.assignment_id}/unverify`, { method: 'POST' });
      if (!response.ok) throw new Error('Verification-state change was not confirmed. Reload the configuration.');
    }
    setNotice('A revision was acknowledged; earlier configuration history is preserved. Existing saved observation snapshots are unchanged.');
    await onSaved();
  });
  return <section className="panel p-5 sm:p-6 space-y-4" aria-labelledby="site-policy-heading">
    <div><p className="page-kicker text-teal-700">Step 1 · Work-area policy selection</p><h3 id="site-policy-heading" tabIndex={-1} className="text-lg font-bold">Site Policy Configuration</h3></div>
    <p className="text-sm text-slate-600">Choose an existing work area, save explicit decisions, then verify each revision. Safety Officers and Admins may self-verify (self-verification permitted). Unselected means unresolved, never N/A or Compliant. N/A requires a justified decision and verification. This is not statutory certification.</p>
    <label className="auth-label">Existing work area<select className="auth-input mt-1" disabled={disabled || Object.keys(drafts).length > 0} value={area} onChange={event => { setArea(event.target.value); setDrafts({}); setNotice(''); setError(''); }}>
      <option value="">Select a saved work area</option>{areas.map(value => <option key={value}>{value}</option>)}
    </select></label>
    {Object.keys(drafts).length > 0 && !pending && <button type="button" className="button-secondary" disabled={busy} onClick={() => { setDrafts({}); setError(''); }}>Discard unsaved form edits</button>}
    {loading && <p role="status">Loading current work-area configuration…</p>}
    {!loading && !areas.length && <p>No named work areas are available. Configuration cannot be saved.</p>}
    <p className="text-sm">{area ? `${current.filter(item => item.verification_state === 'verified').length} verified · ${current.filter(item => item.verification_state === 'unverified').length} pending verification · ${policies.length - current.length} unassigned` : 'Select an area to edit the twelve-policy checklist.'}</p>
    <div className="grid gap-3 lg:grid-cols-2">{policies.map(policy => {
      const assignment = current.find(item => item.rule_id === policy.rule_id);
      const draft = drafts[policy.rule_id] ?? policyDraft(assignment);
      return <article key={policy.rule_id} className="rounded-xl border border-slate-200 p-4 space-y-3 min-w-0">
        <h4 className="font-bold">{policy.rule_id} · {policy.name}</h4><p className="text-sm text-slate-600">{policy.requirement}</p>
        <p className="text-xs font-semibold">{policy.automatic_assessment_supported ? 'Automatic PPE support + human review' : 'Manual verification only'}</p>
        <p className="text-sm">Saved applicability: {assignment ? assignment.applicability === 'applicable' ? 'Applicable' : 'Not applicable (N/A)' : 'Unassigned / unresolved'} · {assignment?.verification_state ?? 'Not configured'}{assignment ? ` · revision ${assignment.revision}` : ''}</p>
        <fieldset disabled={disabled || !area} className="space-y-3">
          <legend className="sr-only">{policy.rule_id} applicability decision</legend>
          <label className="auth-label">Applicability<select className="auth-input" aria-label={`${policy.rule_id} applicability`} value={draft.applicability} onChange={event => update(policy.rule_id, { ...draft, applicability: event.target.value as PolicyDraft['applicability'] })}>
            <option value="unassigned" disabled={!!assignment}>Unassigned / unresolved</option><option value="applicable">Applicable</option><option value="not_applicable">Not applicable — explicit decision</option>
          </select></label>
          {assignment && <p className="text-xs">Saved assignments cannot be deselected or deleted. Changes append an unverified revision; they do not erase earlier violations.</p>}
          {draft.applicability !== 'unassigned' && <label className="auth-label">Policy source / decision justification<input className="auth-input" maxLength={2000} minLength={3} value={draft.source_reference} onChange={event => update(policy.rule_id, { ...draft, source_reference: event.target.value })} /></label>}
          {policy.rule_id === 'C002' && draft.applicability !== 'unassigned' && <label className="auth-label">Configured PPE kit components (comma-separated)<input className="auth-input" value={draft.components} onChange={event => update(policy.rule_id, { ...draft, components: event.target.value })} /><span className="text-xs">No default component list is assumed. Component-level evidence is still required.</span></label>}
        </fieldset>
        <details><summary>Policy details{assignment ? ' and saved revision history' : ''}</summary><p className="text-sm">{policy.applicable_conditions}</p><p className="text-sm">Evidence expectations: {policy.evidence_expectations}</p>
          {assignment && <><p className="text-sm break-words">Saved source: {assignment.source_reference}</p><p className="text-xs">Configured by {assignment.configured_by_user_id} · {new Date(assignment.configured_at).toLocaleString()}{assignment.verified_at ? ` · verified by ${assignment.verified_by_user_id} at ${new Date(assignment.verified_at).toLocaleString()}` : ''}</p>
            <button className="button-secondary mt-2" disabled={disabled || Object.keys(drafts).length > 0} onClick={() => void revise(assignment)}>{assignment.verification_state === 'unverified' ? 'Verify new revision' : 'Mark applicability unverified'}</button>
            <button className="button-secondary mt-2" disabled={busy || loading || pending} onClick={() => void run(async () => { const response = await fetchWorkAreaPolicyHistory(assignment.assignment_id); setHistory(previous => ({ ...previous, [assignment.assignment_id]: response.items })); })}>View configuration history</button>
            {history[assignment.assignment_id] && <ol className="text-xs mt-2 space-y-2">{history[assignment.assignment_id].map(item => <li key={item.assignment_id}>Revision {item.revision}: {item.applicability}, {item.verification_state} · {item.source_reference} · {new Date(item.configured_at).toLocaleString()}</li>)}</ol>}
          </>}
        </details>
      </article>;
    })}</div>
    <div className="flex flex-wrap gap-3"><button className="button-primary" disabled={busy || loading || !area || policies.length !== 12} onClick={() => void saveSelection()}>{busy ? 'Saving…' : pending ? 'Retry original policy selection' : 'Save policy selection'}</button>
      {pending && <button className="button-secondary" disabled={busy} onClick={() => void run(async () => { await onSaved(); save.pending = null; setDrafts({}); setNotice('Configuration reloaded. Inspect saved revisions before making another decision; the earlier response was not confirmed.'); })}>Reload and inspect uncertain save</button>}
    </div>
    {pending && <p className="text-sm text-amber-900">The save response is unconfirmed. Inputs are locked. Retry sends the identical request; stale conflicting revisions are rejected. Reload to inspect server state before editing again.</p>}
    {notice && <p role="status" className="text-sm text-teal-900">{notice}</p>}{error && <p role="alert" className="text-sm text-rose-800">{error}</p>}
    <p className="text-xs text-slate-600">Step 2: Open an observation below and save its complete twelve-policy evaluation. Later policy changes do not rewrite saved evaluations or review history.</p>
  </section>;
}
