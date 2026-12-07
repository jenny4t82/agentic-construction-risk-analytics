import { useMemo, useRef, useState } from 'react';
import { useAuth } from '../auth/AuthContext';
import type { ComplianceChecklist, DemoPPEScreening } from '../types';
import { sessionFindingStatus, sessionReviewKey, sessionReviewNoteError, summarizeSessionReviews, type SessionReviewChoice } from '../utils/demoPpeReview';
import { formatHazardType } from '../utils/formatters';
import { ObservationEvidenceViewer } from './ObservationEvidenceViewer';

interface SessionReview {
  decision: SessionReviewChoice;
  note: string;
  reviewer: string;
  reviewedAt: string;
}

export function DemoPPEScreening({ checklist }: { checklist: ComplianceChecklist }) {
  const { user } = useAuth();
  const demo = checklist.demo_ppe_screening;
  const [reviews, setReviews] = useState<Record<string, SessionReview>>({});
  const [editingFinding, setEditingFinding] = useState<string | null>(null);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [noteErrors, setNoteErrors] = useState<Record<string, string>>({});
  const evidenceDetails = useRef<HTMLDetailsElement>(null);

  const keyFor = (detectedHazardId: number) => sessionReviewKey(checklist.observation_id, detectedHazardId);
  const findings = useMemo(() => {
    const unique = new Map<number, DemoPPEScreening['results'][number]['findings'][number]>();
    for (const result of demo?.results ?? []) {
      for (const finding of result.findings) unique.set(finding.detected_hazard_id, finding);
    }
    return [...unique.values()];
  }, [demo]);

  if (!demo) return <p role="status" className="rounded-xl border border-slate-200 p-4 text-sm">Automatic PPE screening is unavailable in this API response. Refresh after the backend loads the updated version. You can still inspect the saved observation evidence and continue to Insurance.</p>;

  const reviewSummary = summarizeSessionReviews(checklist.observation_id, findings.map(finding => finding.detected_hazard_id),
    Object.fromEntries(Object.entries(reviews).map(([key, review]) => [key, review.decision])));

  const saveSessionReview = (findingId: number, decision: SessionReviewChoice) => {
    const key = keyFor(findingId);
    const note = (notes[key] ?? '').trim();
    const noteError = sessionReviewNoteError(decision, note);
    if (noteError) {
      setNoteErrors(current => ({ ...current, [key]: noteError }));
      return;
    }
    setReviews(current => ({
      ...current,
      [key]: {
        decision,
        note,
        reviewer: user?.email ?? 'Signed-in user',
        reviewedAt: new Date().toISOString(),
      },
    }));
    setNoteErrors(current => ({ ...current, [key]: '' }));
    setEditingFinding(null);
  };

  const reviewLabel = (decision: SessionReviewChoice) => ({
    confirmed_missing_ppe: 'Confirmed missing PPE',
    rejected_ai_finding: 'Rejected AI finding / false positive',
    needs_review: 'Keep Needs Review',
  })[decision];

  const statusStyle = (status: string) => status === 'Human-confirmed finding'
    ? 'bg-teal-50 text-teal-900'
    : status === 'Rejected — false positive'
      ? 'bg-slate-100 text-slate-800'
      : status === 'Potential violation'
        ? 'bg-rose-50 text-rose-900'
        : status === 'Supported as met'
          ? 'bg-teal-50 text-teal-900'
          : 'bg-amber-50 text-amber-900';

  return <section className="space-y-4 rounded-xl border border-teal-200 bg-teal-50/40 p-4 sm:p-5" aria-label="Automatic Compliance Screening">
    <header>
      <p className="page-kicker text-teal-700">Automatic Compliance Screening · Provisional</p>
      <h3 className="mt-1 text-xl font-bold text-slate-900">{demo.name}</h3>
      <p className="mt-2 text-sm text-slate-600">{demo.applicability_basis} No work-area setup is needed for this provisional preview.</p>
    </header>

    <p className="rounded-lg bg-white p-3 text-sm font-semibold text-slate-900" role="status">
      {reviewSummary.stillNeedsReviewCount > 0
        ? `${reviewSummary.stillNeedsReviewCount} detected finding(s) still require human review.`
        : findings.length > 0
          ? 'All detected findings have a session-only review choice. Unmatched rules remain unassessed.'
          : 'No supported negative PPE findings are available; this does not establish compliance.'}
    </p>
    <dl className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {[
        ['Potential PPE violations (excluding rejected findings)', reviewSummary.potentialViolationCount],
        ['Human-confirmed missing PPE', reviewSummary.confirmedCount],
        ['Rejected AI findings', reviewSummary.rejectedCount],
        ['Detected findings still requiring review', reviewSummary.stillNeedsReviewCount],
      ].map(([label, value]) => <div key={label} className="rounded-lg border border-slate-200 bg-white p-3"><dt className="text-xs text-slate-600">{label}</dt><dd className="mt-1 text-xl font-bold text-slate-900">{value}</dd></div>)}
    </dl>
    <p className="text-xs leading-5 text-slate-600">Counts use distinct saved detection IDs. A potential finding remains in the potential count when confirmed; a rejected finding is excluded. PPE rules without matched findings remain unassessed, never Pass. Original AI results are not changed.</p>

    <div className="space-y-3">{demo.results.map(row => {
      const rowFindingStatuses = row.findings.map(finding => sessionFindingStatus(reviews[keyFor(finding.detected_hazard_id)]?.decision, row.result));
      const uniqueRowStatuses = [...new Set(rowFindingStatuses)];
      const cardStatus = row.findings.length === 0 ? row.result : uniqueRowStatuses.length === 1 ? uniqueRowStatuses[0] : 'Review statuses vary by finding';
      return <article key={row.rule_id} className="min-w-0 rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap justify-between gap-2"><h4 className="font-bold text-slate-900">{row.rule_id} · {row.name}</h4><strong className={`rounded-full px-3 py-1 text-xs ${statusStyle(cardStatus)}`}>{cardStatus}</strong></div>
      <p className="mt-2 text-sm text-slate-700">{row.requirement}</p>
      {row.findings.length > 0 ? <ul className="mt-2 space-y-3 text-sm">{row.findings.map(finding => {
        const key = keyFor(finding.detected_hazard_id);
        const review = reviews[key];
        const effectiveStatus = sessionFindingStatus(review?.decision, row.result);
        const imageReference = finding.evidence_references.find(reference => reference.kind === 'observation_evidence');
        const assessmentReferences = finding.evidence_references.filter(reference => reference.kind === 'risk_assessment');
        return <li key={finding.detected_hazard_id} className="break-words rounded-md bg-slate-50 p-3">
          <strong>{formatHazardType(finding.hazard_type)}</strong> ({finding.source_label}) → {row.rule_id} · saved detection #{finding.detected_hazard_id} · confidence {finding.confidence === null ? 'unavailable / invalid' : `${(finding.confidence * 100).toFixed(1)}%`}
          <p className="mt-1 text-xs font-semibold text-slate-700">Initial AI screening: {row.result}</p>
          {row.findings.length > 1 && <strong className={`mt-2 inline-flex rounded-full px-3 py-1 text-xs ${statusStyle(effectiveStatus)}`}>{effectiveStatus}</strong>}
          <p className="mt-1 text-xs text-slate-600">{assessmentReferences.map(ref => `Assessment #${String(ref.assessment_id)} v${String(ref.assessment_version)} (${String(ref.status)})`).join('; ') || 'No linked risk assessment reference.'}</p>
          <p className="mt-1 text-xs text-slate-600">Image evidence: original {imageReference?.original_available === true ? 'available' : 'unavailable'}; annotated {imageReference?.annotated_available === true ? 'available' : 'unavailable'}.</p>
          <button type="button" className="mt-1 text-xs font-semibold text-teal-800 underline" onClick={() => {
            if (evidenceDetails.current) {
              evidenceDetails.current.open = true;
              evidenceDetails.current.scrollIntoView({ block: 'nearest' });
            }
          }}>Open original / annotated evidence</button>
          {review && <div className="mt-2 rounded border border-teal-200 bg-white p-2 text-xs" aria-live="polite">
            <p className="font-semibold">Session-only review details</p>
            <p>Reviewer: {review.reviewer} · {new Date(review.reviewedAt).toLocaleString()}</p>
            <p>Decision: {reviewLabel(review.decision)}</p>
            {review.note && <p>Note: {review.note}</p>}
            <p>This is not a saved audit record and does not change the AI result.</p>
          </div>}
          <button type="button" className="button-secondary mt-2 min-h-8 px-3 py-1 text-xs" aria-expanded={editingFinding === key} onClick={() => {
            setEditingFinding(current => current === key ? null : key);
            setNoteErrors(current => ({ ...current, [key]: '' }));
          }}>{editingFinding === key ? 'Close review' : review ? 'Change session review' : 'Review finding'}</button>
          {editingFinding === key && <fieldset className="mt-3 space-y-2 rounded-md border border-slate-200 bg-white p-3">
            <legend className="px-1 text-xs font-semibold text-slate-700">Human verification for detection #{finding.detected_hazard_id}</legend>
            <label className="block text-xs font-medium text-slate-700" htmlFor={`review-note-${finding.detected_hazard_id}`}>Reviewer note (required to confirm or reject; optional to keep review pending)</label>
            <textarea id={`review-note-${finding.detected_hazard_id}`} className="auth-input min-h-20" maxLength={500} value={notes[key] ?? ''} onChange={event => setNotes(current => ({ ...current, [key]: event.target.value }))} />
            {noteErrors[key] && <p className="text-xs text-rose-800" role="alert">{noteErrors[key]}</p>}
            <div className="flex flex-wrap gap-2">
              <button type="button" className="button-primary min-h-8 px-3 py-1 text-xs" onClick={() => saveSessionReview(finding.detected_hazard_id, 'confirmed_missing_ppe')}>Confirm missing PPE</button>
              <button type="button" className="button-secondary min-h-8 px-3 py-1 text-xs" onClick={() => saveSessionReview(finding.detected_hazard_id, 'rejected_ai_finding')}>Reject AI finding / false positive</button>
              <button type="button" className="button-secondary min-h-8 px-3 py-1 text-xs" onClick={() => saveSessionReview(finding.detected_hazard_id, 'needs_review')}>Keep Needs Review</button>
            </div>
          </fieldset>}
        </li>;
      })}</ul> : <p className="mt-2 text-sm text-slate-600">No matched negative PPE finding; this is not a Pass.</p>}
      <p className="mt-2 text-sm text-slate-700">{row.reason}</p>
      {row.missing_information.length > 0 && <ul className="mt-2 list-inside list-disc space-y-1 text-sm text-slate-600">{row.missing_information.map(item => <li key={item}>{item}</li>)}</ul>}
      <p className="mt-2 text-xs font-semibold text-slate-600">{row.findings.some(finding => reviews[keyFor(finding.detected_hazard_id)])
        ? 'Session review choices do not change the initial AI screening or create a saved compliance decision or legal certification.'
        : 'Human verification is required. This project screening is not a saved compliance decision or legal certification.'}</p>
    </article>; })}</div>

    <details ref={evidenceDetails} className="rounded-lg border border-slate-200 bg-white p-3"><summary className="cursor-pointer font-semibold text-teal-800">Original image and annotated evidence · {checklist.observation_id}</summary><div className="mt-3"><ObservationEvidenceViewer key={checklist.observation_id} observationId={checklist.observation_id} /></div></details>
    <a className="button-primary" href={`#incident-review?observation_id=${encodeURIComponent(checklist.observation_id)}&step=insurance`} onClick={event => {
      const heading = document.getElementById('insurance-preview-heading');
      if (heading) { event.preventDefault(); heading.scrollIntoView({ block: 'start' }); heading.focus({ preventScroll: true }); }
    }}>Continue to Insurance</a>
    <p className="text-xs text-slate-600">Insurance uses saved compliance records when available. This demo preview is not saved or substituted for those records.</p>
  </section>;
}
