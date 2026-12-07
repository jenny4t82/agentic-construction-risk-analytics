import { useEffect, useState } from 'react';
import { ApiError, fetchInsuranceAssessment } from '../api/client';
import type { InsuranceAssessment } from '../types';
import { savedReportModel } from '../utils/insuranceReport';
import { ConstructionIllustration } from './ConstructionIllustration';
import { ObservationEvidenceViewer } from './ObservationEvidenceViewer';
import { captureAvailability } from '../utils/evidenceSession';

const value = (input: unknown) => input == null || input === '' ? 'Unavailable / not supplied' : typeof input === 'object' ? JSON.stringify(input) : String(input);

export function SavedInsuranceReport({ assessmentId, incidentId }: { assessmentId: string; incidentId: string }) {
  const [assessment, setAssessment] = useState<InsuranceAssessment | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    void fetchInsuranceAssessment(assessmentId).then(saved => {
      if (incidentId && saved.incident_id !== incidentId) throw new Error('The assessment does not belong to this incident.');
      if (active) setAssessment(saved);
    }).catch(reason => { if (active) setError(reason instanceof ApiError ? `Report unavailable (${reason.status}). Sign in with an authorized account or check the assessment reference.` : 'Report unavailable: incident reference mismatch or network failure.'); });
    return () => { active = false; };
  }, [assessmentId, incidentId]);
  return <div className="mx-auto max-w-5xl"><a className="button-secondary no-print mb-4" href={`#incident-review${assessment ? `?incident_id=${encodeURIComponent(assessment.incident_id)}` : ''}`}>Return to incident</a>{error ? <p role="alert">{error}</p> : assessment ? <IncidentReportPrintView assessment={assessment} /> : <p role="status">Loading saved report...</p>}</div>;
}

export function IncidentReportPrintView({ assessment }: { assessment: InsuranceAssessment }) {
  const snapshot = assessment.report_snapshot;
  const report = snapshot.insurance_report;
  const model = savedReportModel(assessment);
  const evaluation = snapshot.compliance?.latest_evaluation;
  const exposure = report.exposure;
  return <>
    <div className="no-print insurance-finance-note mb-4"><ConstructionIllustration motif="report"/><div><h2 className="font-bold">Exact saved assessment report</h2><p className="text-sm mb-3">Choose Save as PDF in Chrome. This report loads only the selected saved assessment.</p><button className="button-primary" onClick={() => window.print()}>Print / Save as PDF</button></div></div>
    <article className="incident-report-print saved-insurance-report" aria-label="Saved Insurance assessment report">
      <header><p>SafeSite • Internal draft assessment</p><h2>Incident Risk &amp; Financial Assessment</h2><p>Not an official claim decision, coverage confirmation, liability finding or settlement.</p></header>
      <section><h3>Saved assessment provenance</h3><dl>
        {Object.entries({ 'Incident reference': assessment.incident_id, 'Assessment ID': assessment.assessment_id, 'Assessment version': assessment.assessment_version, 'Created at': assessment.created_at, 'Created by': assessment.created_by_user_id, 'Observation ID': assessment.observation_id, 'Exact draft revision': assessment.draft_revision_number, 'Saved Compliance evaluation ID': assessment.compliance_evaluation_id, 'Incident time (reported)': model.incidentTime, 'Observation time (Safety capture)': model.observationTime, 'Work area': snapshot.observation?.work_area, 'Report schema': assessment.report_schema_version, 'Severity rule': assessment.severity_rule_version, 'Exposure rule': assessment.exposure_rule_version }).map(([label, item]) => <div key={label}><dt>{label}</dt><dd>{value(item)}</dd></div>)}
      </dl><p>Content below is captured at assessment creation. Later incident changes and Compliance reviews are not substituted into this snapshot.</p><p>Compliance captured at: {value(snapshot.provenance?.compliance_captured_at)} • Interpretation version: {value(snapshot.provenance?.compliance_interpretation_version)}</p><details className="no-print"><summary>Stored capture provenance</summary><pre>{JSON.stringify(snapshot.provenance, null, 2)}</pre></details></section>
      <section><h3>Captured Compliance checks</h3><p>Policy version: {value(evaluation?.policy_version)} • Evaluation time: {value(evaluation?.evaluated_at)}</p>
        {!model.checks.length && <p>Saved Compliance evaluation unavailable. No compliance is inferred.</p>}
        {model.checks.map(row => <div className="report-check" key={row.evaluation_result_id}><h4>{row.rule_id} • result {row.evaluation_result_id}</h4><p><strong>Effective outcome at assessment creation: {row.effective}</strong></p><p>Original automated outcome: {row.original}</p><p>Policy applicability: {value(row.policy_context?.applicability)} • Area: {value(row.policy_context?.work_area)} • Rule version: {value(row.policy_context?.policy_version)}</p><p>Matched finding references: {row.findingIds.join(', ') || 'No detector finding linked; inspect affirmative evidence below.'}</p><p>Original evidence / historical AI explanation: {value(row.snapshot?.explanation ?? row.snapshot?.reasoning ?? 'Historical explanation unavailable')}</p>
          <p>Original evidence references: {value(row.snapshot?.evidence_references)}</p><p>Latest captured human decision: {row.latest_review ? `${row.latest_review.inspection_result ?? row.latest_review.decision} • ${row.latest_review.reviewer_user_id} • ${row.latest_review.created_at} • ${row.latest_review.note} • Evidence: ${value(row.latest_review.evidence_reference)}` : 'No captured human decision'}</p>
          <h4>Captured Compliance review history</h4>{(row.decoded_review_history ?? row.review_history ?? []).map(review => <p key={review.review_id}>{review.created_at} • {review.reviewer_user_id} • {review.inspection_result ?? review.decision} • {review.note} • Evidence: {value(review.evidence_reference)}</p>)}
          <details className="no-print"><summary>Unchanged original review records</summary><pre>{JSON.stringify(row.review_history, null, 2)}</pre></details>
        </div>)}
      </section>
      <section><h3>Captured Safety findings and evidence</h3><p>Overall Safety risk (not injury severity): {value(snapshot.observation?.overall_risk.overall_risk_band)} • Status: {value(snapshot.observation?.overall_risk.overall_risk_status)}</p>
        {(snapshot.observation?.findings ?? []).map(finding => <div className="report-check" key={finding.detected_hazard_id}><h4>{finding.hazard_type} • finding {finding.detected_hazard_id}</h4><p>Detector confidence: {value(finding.detection_confidence)} • label: {finding.source_label}</p><p>Evidence reference: {value(finding.evidence_reference)}</p><p>Safety assessment history: {finding.assessment_history.map(item => `Assessment ${value(item.assessment_id)} / version ${value(item.assessment_version)} • ${value(item.status)} • risk ${value(item.risk_band ?? item.stored_risk_band)} • ${value(item.assessed_at)}`).join('; ') || 'Unavailable / legacy'}</p></div>)}
        {!snapshot.observation?.findings.length && <p>No captured detector findings available.</p>}
        <p>Alerts: {value(snapshot.alerts)} • Derived Safety case: {value(snapshot.safety_case)}</p><p>Evidence references: {value(snapshot.evidence?.references)}</p><p>Original image at capture: {captureAvailability(snapshot.evidence?.original_available)} • Annotated image at capture: {captureAvailability(snapshot.evidence?.annotated_available)}</p><p>Image bytes are not frozen by this report. Capture status does not establish permanent retention or verification. Current authenticated access is provided separately.</p>
        {!assessment.observation_id && !snapshot.observation && !snapshot.evidence?.references?.length && <p>No linked evidence: this saved assessment has no linked observation or image evidence.</p>}
      </section>
      <section><h3>Reported injury and Insurance severity</h3>{assessment.input_snapshot.severity_evidence.length ? assessment.input_snapshot.severity_evidence.map((item, index) => <p key={index}>Reported / unverified: {item.reported_severity} • Information source: {item.source_reference}</p>) : <p>No injury statement supplied. A PPE finding does not establish an injury.</p>}<p><strong>Assessment severity: {report.severity.severity}</strong> • Evidence status: {report.severity.status}</p><p>{report.severity.explanation}</p><p>Severity evidence: {value(report.severity.evidence_references)}</p></section>
      <section><h3>Financial inputs and exposure</h3><p>Currency: {exposure.currency} • Basis: {value(exposure.basis)} • Source: {value(exposure.source_reference)}</p><table><thead><tr><th>Component</th><th>Amount ({exposure.currency})</th></tr></thead><tbody>{exposure.components.map(item => <tr key={item.name}><td>{item.name.replaceAll('_', ' ')}</td><td>{item.amount ?? 'Not supplied'}</td></tr>)}</tbody></table><p>Known subtotal: {value(exposure.known_subtotal)} • Total exposure: {exposure.total_exposure ?? 'Not calculated — incomplete inputs'}</p><p>Completeness: {exposure.status} • Missing: {exposure.missing_components.join(', ') || 'None'}</p><p>{exposure.explanation}</p></section>
      <section><h3>Insurance review appendix — separate current records</h3><p>These append-only records are retrieved with the report; they do not modify the assessment snapshot. Reviewed and more information required are not claim approval or denial.</p><p>Review status: {assessment.review_history.at(-1)?.decision ?? 'Awaiting human review'}</p>{assessment.review_history.map(review => <div className="report-check" key={review.review_id}><p>{review.decision} • {review.created_at} • Reviewer {review.reviewer_user_id}</p><p>{review.note}</p><p>Evidence: {value(review.evidence_reference)}</p></div>)}</section>
      <footer><p>{report.explanation}</p><p>Internal draft • Human review required before external use.</p></footer>
    </article>
    {assessment.observation_id && <ReportEvidence key={assessment.assessment_id} observationId={assessment.observation_id} capturedAvailability={{ original: snapshot.evidence?.original_available, annotated: snapshot.evidence?.annotated_available }} />}
  </>;
}

function ReportEvidence({ observationId, capturedAvailability }: { observationId: string; capturedAvailability: { original?: boolean; annotated?: boolean } }) {
  const [open, setOpen] = useState(false);
  return <section className="panel no-print mt-4 p-4"><h3>Current authenticated image access</h3><p className="text-sm">These current images are retrieved separately, not frozen into the saved assessment.</p><button className="button-secondary" aria-expanded={open} onClick={() => setOpen(value => !value)}>{open ? 'Hide current evidence' : 'Open current evidence'}</button>{open && <ObservationEvidenceViewer observationId={observationId} capturedAvailability={capturedAvailability} />}</section>;
}
