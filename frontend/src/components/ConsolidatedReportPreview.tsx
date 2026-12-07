import { useState, type ReactNode } from 'react';
import type { ConsolidatedReport, ReportReview, ReportSection } from '../types/reporting';
import { formatDateTime } from '../utils/formatters';
import { ObservationEvidenceViewer } from './ObservationEvidenceViewer';

const shown = (value: string | number | null | undefined) => value ?? 'Unavailable / not supplied';
const label = (value: string | null) => value?.replaceAll('_', ' ') ?? 'Unavailable';
const availability = { available: 'Available', partial: 'Partial information', unavailable: 'Unavailable', not_included: 'Not included', legacy_unsupported: 'Legacy / unsupported' };
function Field({ name, value }: { name: string; value: ReactNode }) {
  return <div className="min-w-0"><dt className="text-xs font-semibold text-slate-500">{name}</dt><dd className="mt-1 break-words [overflow-wrap:anywhere] text-sm text-slate-900">{value}</dd></div>;
}
function Panel({ name, section, children }: { name: string; section: ReportSection; children: ReactNode }) {
  return <section aria-label={name} className="panel min-w-0 space-y-4 p-4 sm:p-5">
    <div className="flex flex-wrap items-start justify-between gap-2"><h3 className="text-lg font-bold">{name}</h3><span className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-semibold">{availability[section.availability]}</span></div>
    <p className="text-xs font-semibold text-teal-800">{section.temporal_context === 'captured_at_insurance_assessment' ? 'Captured at the selected Insurance assessment' : 'Current saved-record context at report generation'}</p>
    {children}
    {section.limitations.length > 0 && <ul className="list-disc space-y-1 pl-5 text-xs text-slate-600">{section.limitations.map((text,i) => <li key={i}>{text}</li>)}</ul>}
    {section.sources.length > 0 && <details className="text-xs"><summary className="cursor-pointer py-1 font-semibold text-teal-800">Source references ({section.sources.length})</summary><ul className="mt-2 space-y-1 break-words [overflow-wrap:anywhere] text-slate-600">{section.sources.map((s,i) => <li key={i}>{s.kind}: {s.identifier}{s.version !== null ? ` / version ${s.version}` : ''}</li>)}</ul></details>}
  </section>;
}
function Reviews({ reviews, context }: { reviews: ReportReview[]; context: string }) {
  return <details className="mt-3 text-sm"><summary className="cursor-pointer py-1 font-semibold text-teal-800">{context} ({reviews.length})</summary>
    {reviews.length === 0 ? <p className="mt-2 text-xs text-slate-500">No review history supplied.</p> : <ol className="mt-2 space-y-3">{reviews.map(r => <li key={r.review_id} className="rounded-lg border border-slate-200 p-3 text-xs [overflow-wrap:anywhere]">
      <p className="font-bold">{label(r.compliance_status ?? r.decision)}{r.inspection_result ? ` / ${label(r.inspection_result)}` : ''}</p>
      <p className="mt-1">Reviewer {r.reviewer_user_id} / {r.created_at ? formatDateTime(r.created_at) : 'Timestamp unavailable'}</p>
      <p className="mt-1">Evidence: {shown(r.evidence_reference)}</p><p className="mt-1 whitespace-pre-wrap">{shown(r.note)}</p>
      {r.rule_id && <p className="mt-1">Inspection context: {r.rule_id} / {shown(r.observation_id)} / {shown(r.work_area)} / {shown(r.policy_version)}</p>}
      {r.original_note !== null && r.original_note !== r.note && <details className="mt-2"><summary className="cursor-pointer">Original stored review note</summary><p className="mt-1 whitespace-pre-wrap">{r.original_note}</p></details>}
    </li>)}</ol>}
  </details>;
}

export function ConsolidatedReportPreview({ report: r }: { report: ConsolidatedReport }) {
  const [viewEvidence, setViewEvidence] = useState(false);
  const money = r.insurance.financials;
  return <div aria-label="Consolidated report preview" className="min-w-0 space-y-5 [overflow-wrap:anywhere]">
    <section className="panel space-y-4 p-4 sm:p-5" aria-label="Report identity">
      <div><p className="page-kicker text-teal-700">Internal consolidated draft</p><h3 className="mt-1 text-xl font-bold">Report preview</h3></div>
      <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Field name="Report scope" value={r.selection.kind === 'incident' ? 'Saved Insurance incident context' : r.selection.kind === 'case' ? 'Saved Safety Case context' : 'Saved Safety observation context'} />
        <Field name="Observation ID" value={shown(r.identity.observation_id)} />{r.selection.kind === 'case' && <Field name="Case reference" value={shown(r.safety.safety_case_id)} />}<Field name="Incident reference" value={shown(r.identity.incident_id)} />
        <Field name="Work area" value={shown(r.identity.work_area)} /><Field name="Observation timestamp" value={r.identity.observed_at ? formatDateTime(r.identity.observed_at) : 'Unavailable'} />
        <Field name="Reported incident timestamp" value={r.identity.occurred_at ? formatDateTime(r.identity.occurred_at) : 'Not supplied'} />
        <Field name="Report generation timestamp" value={formatDateTime(r.generated_at)} />
      </dl>
      <ul className="space-y-2 text-sm leading-relaxed text-slate-600">{r.narrative.map((text,i) => <li key={i}>{text}</li>)}</ul>
    </section>
    <Panel name="Site Risk Agent" section={r.site_risk}>
      <dl className="grid gap-4 sm:grid-cols-3"><Field name="Observation risk status" value={label(r.site_risk.overall_status)} /><Field name="Validated observation risk" value={r.site_risk.overall_score === null ? 'No validated score supplied' : `${shown(r.site_risk.overall_band)} / ${r.site_risk.overall_score}`} /><Field name="Provisional" value={r.site_risk.provisional === null ? 'Unavailable' : r.site_risk.provisional ? 'Yes - unresolved assessments remain' : 'No'} /></dl>
      <p className="text-xs text-slate-600">Pending and incomplete findings remain unscored. Missing assessment information is not Low risk.</p>
      {r.site_risk.latest_findings.map(f => <p key={f.finding_id} className="text-sm">Finding {f.finding_id}: <strong>{f.status}</strong> / validated {shown(f.validated_band)} / {shown(f.validated_score)}</p>)}
      <details className="text-sm"><summary className="cursor-pointer py-1 font-semibold text-teal-800">Saved risk assessment versions ({r.site_risk.assessments.length})</summary><div className="mt-3 grid gap-3 md:grid-cols-2">{r.site_risk.assessments.map(a => <article key={a.assessment_id} className="rounded-lg border border-slate-200 p-3 text-xs"><h4 className="font-bold">Assessment {a.assessment_id} / v{a.assessment_version}{a.is_latest ? ' / latest for finding' : ' / historical'}</h4><p className="mt-2">Finding {a.finding_id} / saved status {a.saved_status}</p><p className="mt-1">Severity {shown(a.severity)} / Likelihood {shown(a.likelihood)} / Exposure {shown(a.exposure)}</p><p className="mt-1">Stored score {shown(a.saved_score)} / stored band {shown(a.stored_band)} / rule {shown(a.scoring_rule_version)}</p><p className="mt-1">{a.assessed_at ? formatDateTime(a.assessed_at) : 'Assessment timestamp unavailable'}</p><p className="mt-2 whitespace-pre-wrap">{shown(a.explanation)}</p>{a.missing_inputs?.length ? <p className="mt-1">Missing inputs: {a.missing_inputs.join(', ')}</p> : null}</article>)}</div></details>
    </Panel>
    <Panel name="Safety Agent" section={r.safety}>
      {r.safety.findings.length === 0 ? <p className="text-sm text-slate-600">No saved findings supplied. Detection absence does not prove safety.</p> : <div className="grid gap-3 md:grid-cols-2">{r.safety.findings.map(f => <article key={f.finding_id} className="rounded-xl border border-slate-200 p-3 text-sm">
        <h4 className="font-bold">{label(f.hazard_type)}</h4><p className="mt-1 text-xs text-slate-600">Finding {f.finding_id} / original class {f.source_label}</p>
        <dl className="mt-3 grid gap-3 sm:grid-cols-2"><Field name="Detection confidence (not risk)" value={f.confidence === null ? 'Unavailable' : String(f.confidence)} />
          <Field name="Detector / version" value={`${shown(f.detector_name)} / ${shown(f.detector_version)}`} /><Field name="Evidence reference" value={shown(f.evidence_reference)} />
          <Field name="Supported finding" value={f.supported === null ? 'Unknown / legacy' : f.supported ? 'Yes' : 'No'} /></dl>
        {f.detection_evidence.length > 0 && <details className="mt-3 text-xs"><summary className="cursor-pointer font-semibold">Saved detection metadata</summary>{f.detection_evidence.map((box,i) => <p key={i} className="mt-2">{box.class_name} / confidence {shown(box.confidence)} / box ({shown(box.x_min)}, {shown(box.y_min)}) to ({shown(box.x_max)}, {shown(box.y_max)})</p>)}</details>}
      </article>)}</div>}
      <p className="text-xs text-slate-600">Saved notification: {shown(r.safety.saved_notification)} / policy {shown(r.safety.notification_policy_version)}. Safety case: {shown(r.safety.safety_case_id)} / {shown(r.safety.safety_case_status)}.</p>
      {r.safety.alerts.length > 0 && <details className="text-xs"><summary className="cursor-pointer font-semibold">Saved alert references ({r.safety.alerts.length})</summary>{r.safety.alerts.map(a => <p key={a.alert_id} className="mt-2">Alert {a.alert_id}: {shown(a.status)} / saved band {shown(a.risk_band)} / finding {shown(a.finding_id)} / assessment {shown(a.assessment_id)}</p>)}</details>}
      {(r.safety.recommendations ?? []).map(item => <p className="text-sm" key={item.recommendation_id}>Recommendation {item.recommendation_id} / finding {item.finding_id}: {item.text} / {item.status} / {item.priority ?? 'Priority unavailable'}</p>)}
    </Panel>
    <Panel name="Compliance Agent" section={r.compliance}>
      <dl className="grid gap-4 sm:grid-cols-2"><Field name="Exact saved Compliance evaluation" value={shown(r.compliance.evaluation_id)} /><Field name="Policy version / saved status" value={`${shown(r.compliance.policy_version)} / ${shown(r.compliance.evaluation_status)}`} /><Field name="Evaluation timestamp" value={r.compliance.evaluated_at ? formatDateTime(r.compliance.evaluated_at) : 'Unavailable'} /><Field name="Evaluator" value={shown(r.compliance.evaluator_user_id)} /></dl>
      {r.compliance.checks.length === 0 && <p className="text-sm text-slate-600">No saved checks available in this report context. This is not a compliant result.</p>}
      <div className="space-y-3">{r.compliance.checks.map(c => <article key={c.result_id} className="rounded-xl border border-slate-200 p-3 sm:p-4">
        <h4 className="font-bold">{c.rule_id} / {c.policy_version}</h4><div className="mt-3 grid gap-3 sm:grid-cols-2"><div className="rounded-lg bg-slate-50 p-3"><p className="text-xs font-semibold text-slate-500">Original automated outcome (saved)</p><p className="mt-1 text-sm font-bold">{c.policy_version === 'safesite-catalogue-check-v1' && c.original_automated_outcome == null ? 'Not automatically assessed' : shown(c.original_automated_outcome ?? c.original_result)}</p><p className="mt-2 text-xs text-slate-600 whitespace-pre-wrap">{shown(c.original_automated_explanation)}</p></div><div className="rounded-lg border border-teal-200 bg-teal-50 p-3"><p className="text-xs font-semibold text-teal-800">{c.reviews.length ? 'Effective human-reviewed outcome' : 'Effective outcome (no human review recorded)'}</p><p className="mt-1 text-sm font-bold">{c.interpretation_supported ? (c.applicability_state === 'Non-applicable' ? 'N/A' : c.compliance_status ?? shown(c.effective_outcome)) : 'Unavailable / legacy - not translated'}</p><p className="mt-2 text-xs">Applicability: {shown(c.applicability_state ?? c.applicability)}</p><p className="mt-1 text-xs">Unresolved: {c.unresolved === null ? 'Unavailable' : c.unresolved ? 'Yes' : 'No'}</p></div></div>
        <p className="mt-3 text-xs">Evidence: {c.evidence_references.length ? c.evidence_references.join('; ') : 'No references supplied'} / matched findings: {c.finding_ids.length ? c.finding_ids.join(', ') : 'None supplied'}</p>
        <Reviews reviews={c.reviews} context={r.compliance.temporal_context === 'captured_at_insurance_assessment' ? 'Captured Compliance review history' : 'Saved Compliance review history'} />
      </article>)}</div>
    </Panel>
    {(r.associated_insurance?.length ? r.associated_insurance : r.insurance.availability === 'not_included' ? [] : [r.insurance]).map((insurance, index) => { const money = insurance.financials; return (
    <Panel key={insurance.incident_id ?? index} name="Insurance Agent" section={insurance}>
      <p className="font-semibold">Incident: {insurance.incident_id ?? r.identity.incident_id ?? 'Unavailable'}</p>
      {insurance.availability === 'not_included' ? <p className="text-sm text-slate-600">Insurance is not included in an observation-based report. Select an accessible saved incident for Insurance context.</p> : <>
      <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"><Field name="Exact saved assessment" value={shown(insurance.assessment_id)} /><Field name="Assessment version / draft revision" value={`${shown(insurance.assessment_version)} / ${shown(insurance.draft_revision)}`} /><Field name="Assessment created" value={insurance.assessment_created_at ? formatDateTime(insurance.assessment_created_at) : 'No saved assessment supplied'} /><Field name="Assessment creator" value={shown(insurance.assessment_creator)} /><Field name="Injury severity assessment" value={shown(insurance.severity)} /><Field name="Severity evidence status" value={shown(insurance.severity_evidence_status)} /></dl>
      <p className="text-sm text-slate-600 whitespace-pre-wrap">{shown(insurance.severity_explanation)}</p>
      {insurance.injury_statements.map((s,i) => <p key={i} className="text-sm">Reported {s.reported_severity} / source: {s.source_reference} / {s.verified ? 'verified in saved source' : 'unverified statement'}</p>)}
      {money ? <section className="rounded-xl border border-slate-200 p-3 sm:p-4" aria-label="Saved financial information"><h4 className="font-bold">Financial information</h4><p className="mt-1 text-sm">Currency: {shown(money.currency)} / basis: {shown(money.basis)} / completeness: {shown(money.completeness)}</p><p className="mt-1 text-xs text-slate-600">Source: {shown(money.source_reference)}</p><dl className="mt-4 grid gap-4 sm:grid-cols-2">{money.components.map((c,i) => <Field key={i} name={label(c.name)} value={shown(c.amount)} />)}<Field name="Known subtotal" value={shown(money.known_subtotal)} /><Field name="Total exposure" value={shown(money.total_exposure)} /></dl><p className="mt-3 text-xs">Missing components: {money.missing_components.length ? money.missing_components.join(', ') : 'None listed by saved source'}</p><p className="mt-2 text-xs text-slate-600">{shown(money.explanation)}</p><p className="mt-2 text-xs font-semibold text-amber-900">Amounts retain saved decimal strings. Missing is not zero; hypothetical exposure is not a confirmed expense or payout.</p></section> : <p className="text-sm text-slate-600">Financial information unavailable or not included.</p>}
      <p className="text-xs text-slate-600">Separate Insurance reviews are read-time records, as of {insurance.review_history_as_of ? formatDateTime(insurance.review_history_as_of) : 'unavailable'}. They do not rewrite the frozen assessment or approve/deny a claim.</p>
      <Reviews reviews={insurance.reviews} context="Read-time Insurance review history" />
      </>}
    </Panel>
    ); })}
    <Panel name="Evidence and provenance" section={r.evidence}>
      <p className="text-sm text-slate-600">Image references refer to current retained bytes, not an archive frozen with the Insurance assessment. Images may be unavailable or change later.</p>
      {r.evidence.items.map((e,i) => <p key={i} className="text-xs">{e.observation_id} / {e.variant}: <strong>{label(e.availability)}</strong> / bytes {shown(e.byte_count)}{e.sha256 ? ` / SHA-256 ${e.sha256}` : ''}</p>)}
      {r.identity.observation_id && r.evidence.items.some(e => e.availability === 'available') && <><button type="button" className="button-secondary" aria-expanded={viewEvidence} onClick={() => setViewEvidence(v => !v)}>{viewEvidence ? 'Hide current retained images' : 'View current retained images'}</button>{viewEvidence && <ObservationEvidenceViewer observationId={r.identity.observation_id} />}</>}
      <details className="text-sm"><summary className="cursor-pointer py-1 font-semibold text-teal-800">Generation, policy versions and source provenance</summary><dl className="mt-3 grid gap-4 sm:grid-cols-2"><Field name="Generation ID (not an archived report ID)" value={r.generation_id} /><Field name="Schema / renderer" value={`${r.schema_version} / ${r.renderer_version}`} /><Field name="Generated by" value={`${r.generated_by_user_id} / ${r.generated_by_role}`} /><Field name="Source read consistency" value={r.provenance.source_read_consistency} /><Field name="Compliance interpretation version" value={shown(r.provenance.compliance_interpretation_version)} /><Field name="Compliance captured at" value={r.provenance.compliance_captured_at ? formatDateTime(r.provenance.compliance_captured_at) : 'Unavailable / current read'} /><Field name="Insurance schema / severity rule" value={`${shown(r.insurance.report_schema_version)} / ${shown(r.insurance.severity_rule_version)}`} /><Field name="Exposure rule version" value={shown(money?.rule_version)} /><Field name="Source fingerprint (change detection, not a signature)" value={r.source_fingerprint} /><Field name="Source record fingerprint" value={r.provenance.source_record_fingerprint} /></dl><ul className="mt-4 space-y-1 text-xs text-slate-600">{r.provenance.sources.map((s,i) => <li key={i}>{s.kind}: {s.identifier}{s.version ? ` / ${s.version}` : ''}</li>)}</ul></details>
    </Panel>
    <section aria-label="Report limitations" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950"><h3 className="font-bold">Limitations</h3><ul className="mt-2 list-disc space-y-2 pl-5">{r.limitations.map((text,i) => <li key={i}>{text}</li>)}</ul></section>
  </div>;
}
