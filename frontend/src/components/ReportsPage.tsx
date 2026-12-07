import { useEffect, useMemo, useState, useSyncExternalStore, type FormEvent } from 'react';
import { Download, FileText, RefreshCw } from 'lucide-react';
import { downloadSafetyReport, fetchReportWorkAreas, fetchSafetyReport } from '../api/client';
import type { AuthUser, SafetyReport, SafetyReportFilters } from '../types';
import { canReviewAgents } from '../utils/overview';
import { ConsolidatedReportingPage } from './ConsolidatedReportingPage';
import { ObservationEvidenceViewer } from './ObservationEvidenceViewer';
import { ObservationThumbnail } from './ObservationThumbnail';
import { formatConfidence, formatDateTime, formatHazardType } from '../utils/formatters';
import { incidentLink } from '../utils/incidentNavigation';

const riskBands = ['Low', 'Moderate', 'High', 'Critical'] as const;
const alertStates = ['open', 'acknowledged', 'resolved', 'dismissed'] as const;
const caseStates = ['open', 'acknowledged', 'resolved', 'dismissed', 'mixed_closed'] as const;
const RISK_CLASS: Record<string, string> = {
  Low: 'border-emerald-200 bg-emerald-50 text-emerald-900',
  Moderate: 'border-yellow-200 bg-yellow-50 text-yellow-900',
  High: 'border-orange-200 bg-orange-50 text-orange-900',
  Critical: 'border-rose-200 bg-rose-50 text-rose-900',
};

function RiskValue({ band, score, provisional = false }: { band: string | null; score: number | null; provisional?: boolean }) {
  if (!band || score === null) return <span className="inline-flex rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-semibold text-slate-700">{band || 'No confirmed score'}</span>;
  return <span className={`inline-flex flex-wrap items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-bold ${RISK_CLASS[band] ?? 'border-slate-300 bg-slate-50 text-slate-800'}`}>
    {band} · {score}{provisional && <span className="font-semibold">· Provisional</span>}
  </span>;
}

function StateCount({ label, value }: { label: string; value: number }) {
  return <span className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"><strong>{value}</strong> {label}</span>;
}

function EvidenceItem({ item, hasCase, expanded, onToggle }: {
  item: SafetyReport['observation_references'][number];
  hasCase: boolean;
  expanded: boolean;
  onToggle: () => void;
}) {
  const risk = item.overall_risk;
  return <article className="rounded-xl border border-slate-200 bg-white p-3 sm:p-4">
    <div className="flex min-w-0 items-start gap-3">
      <ObservationThumbnail observationId={item.observation_id} size="md" />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0"><h4 className="break-all font-semibold text-slate-900">Observation {item.observation_id}</h4><p className="mt-0.5 text-sm text-slate-600">{item.work_area} · {formatDateTime(item.observed_at)}</p></div>
          <RiskValue band={risk.overall_risk_band} score={risk.overall_risk_score} provisional={risk.overall_risk_provisional} />
        </div>
        <p className="mt-2 text-xs text-slate-600">
          {risk.overall_risk_status === 'no_supported_findings'
            ? 'No supported PPE findings; this does not establish that the site is safe.'
            : `${risk.completed_assessment_count} completed · ${risk.pending_assessment_count} pending · ${risk.incomplete_assessment_count} incomplete assessments`}
        </p>
        <p className="mt-1 text-xs text-slate-500">Evidence: {item.evidence.original_available ? 'original available' : 'original unavailable'} · {item.evidence.annotated_available ? 'annotated available' : 'annotated unavailable'}</p>
        <div className="mt-3 flex flex-wrap gap-x-4 gap-y-2 text-xs font-semibold">
          <button type="button" onClick={onToggle} aria-expanded={expanded} className="text-slate-700 underline underline-offset-2">{expanded ? 'Hide image evidence' : 'View image evidence'}</button>
          <a href={incidentLink(item.observation_id)} className="text-teal-800 underline underline-offset-2">Open in Safety Incidents</a>
          {hasCase && <a href={`#alerts?observation_id=${encodeURIComponent(item.observation_id)}`} className="text-teal-800 underline underline-offset-2">Open safety case</a>}
        </div>
      </div>
    </div>
    {expanded && <div className="mt-4 border-t border-slate-100 pt-4"><ObservationEvidenceViewer observationId={item.observation_id} /></div>}
  </article>;
}

const subscribeReportRoute = (notify: () => void) => { window.addEventListener('hashchange', notify); return () => window.removeEventListener('hashchange', notify); };
export function ReportsPage({ user }: { user: AuthUser }) {
  const location = useSyncExternalStore(subscribeReportRoute, () => window.location.hash, () => '#reports');
  const allowed = canReviewAgents(user.role);
  const consolidated = allowed && new URLSearchParams(location.split('?')[1] ?? '').get('mode') === 'consolidated';
  return <div className="min-w-0 space-y-5">
    <nav aria-label="Reporting modes" className="flex flex-wrap gap-2"><a href="#reports" aria-current={!consolidated ? 'page' : undefined} className={!consolidated ? 'button-primary' : 'button-secondary'}>Safety Reports</a>{allowed && <a href="#reports?mode=consolidated" aria-current={consolidated ? 'page' : undefined} className={consolidated ? 'button-primary' : 'button-secondary'}>Consolidated Reporting</a>}</nav>
    {consolidated ? <ConsolidatedReportingPage key={`${user.user_id}:${user.role}:${location}`} user={user} /> : <SafetyReportsPage />}
  </div>;
}

function SafetyReportsPage() {
  const [areas, setAreas] = useState<string[]>([]);
  const [areaError, setAreaError] = useState<string | null>(null);
  const [areasLoading, setAreasLoading] = useState(true);
  const [startInput, setStartInput] = useState('');
  const [endInput, setEndInput] = useState('');
  const [scope, setScope] = useState<'all' | 'selected'>('all');
  const [selectedAreas, setSelectedAreas] = useState<string[]>([]);
  const [includeUnassigned, setIncludeUnassigned] = useState(false);
  const [report, setReport] = useState<SafetyReport | null>(null);
  const [appliedFilters, setAppliedFilters] = useState<SafetyReportFilters | null>(null);
  const [loading, setLoading] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [areaPageSize, setAreaPageSize] = useState(12);
  const [expandedEvidenceId, setExpandedEvidenceId] = useState<string | null>(null);

  const refreshAreas = async () => {
    setAreaError(null); setAreasLoading(true);
    try {
      const names = await fetchReportWorkAreas();
      setAreas(names);
      setSelectedAreas((current) => current.filter((name) => names.includes(name)));
    } catch (reason) {
      setAreaError(reason instanceof Error ? reason.message : 'Unable to load named work areas');
    } finally { setAreasLoading(false); }
  };
  useEffect(() => {
    let active = true;
    void fetchReportWorkAreas().then((names) => {
      if (active) setAreas(names);
    }).catch((reason: unknown) => {
      if (active) setAreaError(reason instanceof Error ? reason.message : 'Unable to load named work areas');
    }).finally(() => {
      if (active) setAreasLoading(false);
    });
    return () => { active = false; };
  }, []);

  const invalidate = () => { setReport(null); setAppliedFilters(null); setError(null); setExpandedEvidenceId(null); };
  const toggleArea = (name: string) => {
    setSelectedAreas((current) => current.includes(name) ? current.filter((item) => item !== name) : [...current, name]);
    invalidate();
  };
  const clearFilters = () => {
    setStartInput(''); setEndInput(''); setScope('all'); setSelectedAreas([]); setIncludeUnassigned(false); invalidate();
  };

  const preview = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const start = startInput ? new Date(startInput) : null;
    const end = endInput ? new Date(endInput) : null;
    if ((start && Number.isNaN(start.getTime())) || (end && Number.isNaN(end.getTime())) || (start && end && start >= end)) {
      setError('Enter a valid period with the start earlier than the end.'); return;
    }
    if (scope === 'selected' && selectedAreas.length === 0 && !includeUnassigned) {
      setError('Select at least one named work area or include unassigned observations.'); return;
    }
    const filters: SafetyReportFilters = {
      start: start?.toISOString(), end: end?.toISOString(), scope,
      workAreas: scope === 'selected' ? [...selectedAreas].sort() : [],
      includeUnassigned: scope === 'selected' && includeUnassigned,
    };
    setLoading(true); setError(null); setReport(null); setExpandedEvidenceId(null); setAreaPageSize(12);
    try { setReport(await fetchSafetyReport(filters)); setAppliedFilters(filters); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Unable to generate report preview'); }
    finally { setLoading(false); }
  };

  const download = async () => {
    if (!appliedFilters) return;
    setDownloading(true); setError(null);
    try { await downloadSafetyReport(appliedFilters); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Unable to download the PDF report'); }
    finally { setDownloading(false); }
  };

  const caseIds = useMemo(() => new Set(report?.safety_cases.cases.map((item) => item.observation_id) ?? []), [report]);
  const visibleObservations = report?.observation_references.slice(0, areaPageSize) ?? [];
  const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'local timezone';

  return <div className="mx-auto max-w-7xl space-y-6 sm:space-y-8">
    <header className="rounded-2xl bg-[var(--ss-forest-dark)] p-5 text-white shadow-sm sm:p-7">
      <p className="page-kicker text-teal-200">Persisted safety records</p>
      <h2 className="page-title mt-2 text-white">Safety Intelligence Reports</h2>
      <p className="page-description mt-2 text-slate-200">Review observation risk, PPE findings, safety cases, recorded alert lifecycle, and a bounded selection of evidence in one report.</p>
    </header>

    <form onSubmit={preview} className="panel space-y-5 p-4 sm:p-6">
      <div className="flex items-center gap-2"><FileText size={20} className="text-teal-700" /><h3 className="text-lg font-bold">Report configuration</h3></div>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="text-sm font-semibold">Start date and time<input aria-label="Report start date and time" type="datetime-local" value={startInput} onChange={(event) => { setStartInput(event.target.value); invalidate(); }} className="mt-1 block w-full rounded-lg border border-slate-300 p-2 text-sm" /></label>
        <label className="text-sm font-semibold">End date and time<input aria-label="Report end date and time" type="datetime-local" value={endInput} onChange={(event) => { setEndInput(event.target.value); invalidate(); }} className="mt-1 block w-full rounded-lg border border-slate-300 p-2 text-sm" /></label>
      </div>
      <p className="text-xs text-slate-500">Your browser timezone is {timeZone}. Start is inclusive and end is exclusive. Leave both blank for all recorded history.</p>
      <fieldset className="space-y-3"><legend className="text-sm font-bold">Work area / zone</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          <label className="flex items-start gap-2 text-sm"><input type="radio" name="report-scope" checked={scope === 'all'} onChange={() => { setScope('all'); invalidate(); }} /> All work areas, including unassigned observations</label>
          <label className="flex items-start gap-2 text-sm"><input type="radio" name="report-scope" checked={scope === 'selected'} onChange={() => { setScope('selected'); invalidate(); }} /> Select named work areas</label>
        </div>
        {scope === 'selected' && <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4">
          <button type="button" onClick={() => void refreshAreas()} disabled={areasLoading} className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-800 underline disabled:opacity-50"><RefreshCw size={13} aria-hidden="true" />{areasLoading ? 'Loading areas…' : 'Refresh available areas'}</button>
          {areaError && <p role="alert" className="text-sm text-rose-700">{areaError}</p>}
          {!areasLoading && areas.length === 0 && !areaError && <p className="text-sm text-slate-500">No named work areas are available.</p>}
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{areas.map((name) => <label key={name} className="flex min-w-0 items-start gap-2 break-words text-sm"><input className="mt-0.5 shrink-0" type="checkbox" checked={selectedAreas.includes(name)} onChange={() => toggleArea(name)} /> {name}</label>)}</div>
          <label className="flex items-start gap-2 text-sm"><input className="mt-0.5" type="checkbox" checked={includeUnassigned} onChange={(event) => { setIncludeUnassigned(event.target.checked); invalidate(); }} /> Include unassigned observations</label>
        </div>}
      </fieldset>
      <div className="flex flex-wrap gap-3">
        <button type="submit" disabled={loading} className="rounded-lg bg-teal-800 px-5 py-2.5 text-sm font-bold text-white hover:bg-teal-900 disabled:opacity-50">{loading ? 'Preparing preview…' : 'Preview report'}</button>
        <button type="button" onClick={clearFilters} disabled={loading || downloading} className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50">Clear filters</button>
      </div>
    </form>

    {loading && <p role="status" className="panel p-4 text-sm text-slate-600">Loading canonical report data…</p>}
    {error && <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</p>}

    {report && <section className="space-y-6" aria-label="Safety report preview">
      <section className="panel space-y-3 p-4 sm:p-6">
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
          <div><p className="text-sm font-bold text-teal-800">SafeSite Risk Intelligence</p><h3 className="mt-1 text-xl font-bold text-slate-900 sm:text-2xl">Safety Intelligence Report</h3></div>
          <button type="button" onClick={() => void download()} disabled={downloading || !appliedFilters} className="button-primary"><Download size={17} aria-hidden="true" />{downloading ? 'Generating PDF…' : 'Download PDF'}</button>
        </div>
        <div className="grid gap-1 text-sm text-slate-600 sm:grid-cols-2">
          <p><strong>Period:</strong> {report.scope.window_start || report.scope.window_end ? `${report.scope.window_start ? formatDateTime(report.scope.window_start) : 'Beginning'} through before ${report.scope.window_end ? formatDateTime(report.scope.window_end) : 'present'}` : 'All recorded history'}</p>
          <p><strong>Work areas:</strong> {report.scope.all_work_areas ? 'All work areas' : [...report.scope.work_areas, ...(report.scope.include_unassigned ? ['Unassigned work area'] : [])].join(', ') || 'None'}</p>
        </div>
        <p className="text-xs text-slate-500">Preview generated {formatDateTime(report.generated_at)} by {report.generated_by.email} ({report.generated_by.role}). Download makes a new report request; record changes between requests can change the PDF contents.</p>
      </section>

      <section aria-labelledby="executive-summary-title" className="space-y-3">
        <div><h3 id="executive-summary-title" className="text-lg font-bold text-slate-900">Executive safety summary</h3><p className="text-xs text-slate-500">Observations, supported finding rows, individual alerts, and derived safety cases are separate counts.</p></div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {[
            ['Distinct observations', report.summary.total_observations], ['Supported PPE finding rows', report.summary.supported_ppe_findings],
            ['Individual alerts', report.summary.individual_alert_count], ['Unique safety cases', report.summary.safety_case_count],
            ['Pending findings', report.summary.pending_assessments], ['Incomplete findings', report.summary.incomplete_assessments + report.summary.missing_assessments],
            ['Provisional observations', report.summary.provisional_observations], ['Warning decisions', report.summary.warnings],
          ].map(([label, value]) => <article key={label} className="panel p-4"><p className="text-xs font-semibold text-slate-600">{label}</p><p className="mt-1 text-2xl font-bold text-slate-900">{value}</p></article>)}
        </div>
        <div className="flex flex-wrap gap-2"><StateCount label="Unresolved alerts" value={report.summary.unresolved_individual_alert_count} /><StateCount label="Unresolved cases" value={report.summary.unresolved_safety_case_count} /><StateCount label="Resolved alerts" value={report.summary.resolved_alerts} /></div>
      </section>

      {report.summary.total_observations === 0 && <p role="status" className="panel p-5 text-sm text-slate-700">No recorded observations match this report scope. Clear or adjust filters to include other persisted records.</p>}

      <section className="panel space-y-4 p-4 sm:p-5">
        <div><h3 className="text-lg font-bold">Risk assessment overview</h3><p className="text-xs text-slate-600">Observation-level classification uses the highest valid latest finding score. Finding-level risk counts each supported PPE finding row.</p></div>
        <div><h4 className="mb-2 text-sm font-bold">Overall observation risk · {report.overall_observation_risk.observation_count} observations</h4><div className="flex flex-wrap gap-2">{riskBands.map((band) => <StateCount key={band} label={band} value={report.overall_observation_risk.risk_distribution[band] ?? 0} />)}{(['pending', 'incomplete', 'no_supported_findings'] as const).map((status) => <StateCount key={status} label={status.replaceAll('_', ' ')} value={report.overall_observation_risk.risk_distribution[status] ?? 0} />)}</div></div>
        <div><h4 className="mb-2 text-sm font-bold">Validated latest finding risk · supported finding rows</h4><div className="flex flex-wrap gap-2">{riskBands.map((band) => <StateCount key={band} label={band} value={report.validated_finding_risk_distribution[band] ?? 0} />)}</div></div>
        <div className="flex flex-wrap gap-2"><StateCount label="Completed findings" value={report.assessment_status_counts.completed} /><StateCount label="Pending findings" value={report.assessment_status_counts.pending} /><StateCount label="Incomplete findings" value={report.assessment_status_counts.incomplete} /><StateCount label="Missing assessments" value={report.assessment_status_counts.missing} /><StateCount label="Provisional observations" value={report.overall_observation_risk.provisional_observation_count} /></div>
        <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs leading-relaxed text-amber-950">Risk is a project-defined heuristic assessment, not a verified probability of an accident. Pending and incomplete findings are not assigned fabricated scores; an observation without supported PPE findings is not an all-clear.</p>
        <p className="text-xs text-slate-500">Legacy stored-band distribution (supported finding rows): {Object.entries(report.risk_distribution).map(([name, count]) => `${name}: ${count}`).join(' · ')}. Use the validated distributions above for canonical score classification.</p>
      </section>

      <section className="panel space-y-3 p-4 sm:p-5">
        <div><h3 className="text-lg font-bold">Safety cases and alert lifecycle</h3><p className="text-xs text-slate-600">Cases group alerts by observation. Case status and risk severity are independent dimensions.</p></div>
        <div className="flex flex-wrap gap-2">{caseStates.map((state) => <StateCount key={state} label={`${state.replaceAll('_', ' ')} cases`} value={report.safety_cases.case_status_counts[state] ?? 0} />)}</div>
        <div className="flex flex-wrap gap-2">{alertStates.map((state) => <StateCount key={state} label={`${state} alerts`} value={report.alert_status_counts[state] ?? 0} />)}</div>
        <p className="text-xs text-slate-600">{report.safety_cases.unresolved_case_count} unresolved cases · {report.summary.unresolved_individual_alert_count} unresolved individual alerts · {report.safety_cases.review_required_case_count} cases require review.</p>
        {report.safety_cases.cases.length === 0 ? <p className="text-sm text-slate-500">No safety cases in this report scope.</p> : <div className="overflow-x-auto rounded-lg border border-slate-200"><table className="w-full min-w-[620px] text-left text-sm"><thead className="bg-slate-100 text-xs text-slate-700"><tr>{['Observation / Case', 'Case status', 'Risk', 'Alerts', 'Unresolved', 'Review'].map((name) => <th key={name} className="p-3">{name}</th>)}</tr></thead><tbody>{report.safety_cases.cases.map((item) => {
          const observation = report.observation_references.find((ref) => ref.observation_id === item.observation_id);
          return <tr key={item.case_id} className="border-t border-slate-100"><td className="p-3"><a href={`#alerts?observation_id=${encodeURIComponent(item.observation_id)}`} className="break-all font-semibold text-teal-800 underline">{item.observation_id}</a><p className="text-xs text-slate-500">{item.work_area || 'Unassigned work area'} · {formatDateTime(item.observed_at)}</p></td><td className="p-3">{item.case_status.replaceAll('_', ' ')}</td><td className="p-3"><RiskValue band={observation?.overall_risk.overall_risk_band ?? null} score={observation?.overall_risk.overall_risk_score ?? null} provisional={observation?.overall_risk.overall_risk_provisional} /></td><td className="p-3">{item.alert_count}</td><td className="p-3">{item.unresolved_alert_count}</td><td className="p-3">{item.review_required ? 'Required' : 'No'}</td></tr>;
        })}</tbody></table></div>}
      </section>

      <section className="panel space-y-3 p-4 sm:p-5">
        <div><h3 className="text-lg font-bold">Zone analytics</h3><p className="text-xs text-slate-600">Frequency is not severity. Work areas are operator-entered text; most recorded findings does not mean highest risk.</p></div>
        {report.zone_analytics.work_areas.length === 0 ? <p className="text-sm text-slate-500">No named work-area findings in this scope. Unassigned observations are reported in summary totals when selected.</p> : <div className="overflow-x-auto rounded-lg border border-slate-200"><table className="w-full min-w-[950px] text-left text-sm"><thead className="bg-slate-100 text-xs text-slate-700"><tr>{['Work area', 'Finding rows', 'Distinct observations', 'Valid assessments', 'Pending', 'Incomplete', 'Overall risk distribution', 'Alerts', 'Cases'].map((name) => <th key={name} className="p-3">{name}</th>)}</tr></thead><tbody>{report.zone_analytics.work_areas.map((item) => <tr key={item.work_area} className="border-t border-slate-100"><th scope="row" className="max-w-56 break-words p-3 font-semibold">{item.work_area}</th><td className="p-3">{item.supported_hazard_finding_rows}</td><td className="p-3">{item.distinct_observations}</td><td className="p-3">{item.valid_latest_completed_assessments}</td><td className="p-3">{item.pending_latest_assessments}</td><td className="p-3">{item.incomplete_latest_assessments}</td><td className="p-3">{Object.entries(item.overall_observation_risk_distribution).map(([key, value]) => `${key}: ${value}`).join(' · ') || '—'}</td><td className="p-3">{item.individual_alert_count}</td><td className="p-3">{item.safety_case_count}</td></tr>)}</tbody></table></div>}
        <p className="text-xs text-slate-500">Top frequency areas by supported finding rows: {report.highest_violation_work_areas.join(', ') || 'No named-area finding rows'}.</p>
        <p className="text-xs text-slate-500">Supported finding breakdown: {report.violation_breakdown.map((item) => `${formatHazardType(item.hazard_type)} (${item.count} rows)`).join(' · ') || 'none'}.</p>
      </section>

      <section className="panel space-y-3 p-4 sm:p-5">
        <div><h3 className="text-lg font-bold">Recurrence analytics</h3><p className="text-xs text-slate-600">The same supported PPE category in the same named work area across distinct observations. Reassessment and repeated detections within one observation do not increase this count; recurrence does not identify workers.</p></div>
        {report.recurrence_analytics.groups.length === 0 ? <p className="text-sm text-slate-500">No named work-area hazard groups match this report period.</p> : <div className="overflow-x-auto rounded-lg border border-slate-200"><table className="w-full min-w-[620px] text-left text-sm"><thead className="bg-slate-100 text-xs text-slate-700"><tr>{['Work area', 'Supported PPE category', 'Distinct observations', 'Pattern', 'Supporting observations'].map((name) => <th key={name} className="p-3">{name}</th>)}</tr></thead><tbody>{report.recurrence_analytics.groups.map((item) => <tr key={`${item.work_area}:${item.hazard_type}`} className="border-t border-slate-100"><td className="p-3">{item.work_area}</td><td className="p-3">{formatHazardType(item.hazard_type)}</td><td className="p-3">{item.observation_count}</td><td className="p-3">{item.is_repeated ? 'Repeated pattern' : 'Observed once'}</td><td className="p-3">{item.observation_ids.map((id) => <a key={id} href={incidentLink(id)} className="mr-2 break-all text-teal-800 underline">{id}</a>)}</td></tr>)}</tbody></table></div>}
        <p className="text-xs text-slate-500">Unknown-area placeholders are excluded by the existing recurrence definition. Recurrence frequency is not a risk score or prediction of accident probability.</p>
      </section>

      <section className="panel space-y-3 p-4 sm:p-5">
        <div><h3 className="text-lg font-bold">Supporting evidence</h3><p className="text-xs text-slate-600">Evidence is fetched through authenticated observation image endpoints. Missing images remain explicit; records and source evidence are not changed.</p></div>
        {report.observation_references.length === 0 ? <p className="text-sm text-slate-500">No observations to display.</p> : <>
          <p className="text-xs text-slate-500">{report.evidence_summary.observations_with_original_evidence} observations have original image evidence; {report.evidence_summary.observations_with_annotated_evidence} have annotated evidence.</p>
          <div className="space-y-3">{visibleObservations.map((item) => <EvidenceItem key={item.observation_id} item={item} hasCase={caseIds.has(item.observation_id)} expanded={expandedEvidenceId === item.observation_id} onToggle={() => setExpandedEvidenceId((current) => current === item.observation_id ? null : item.observation_id)} />)}</div>
          {areaPageSize < report.observation_references.length && <button type="button" onClick={() => setAreaPageSize((current) => current + 12)} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50">Show more observations ({report.observation_references.length - areaPageSize} remaining)</button>}
        </>}
      </section>

      <section className="panel space-y-3 p-4 sm:p-5">
        <div><h3 className="text-lg font-bold">Supported PPE findings</h3><p className="text-xs text-slate-600">Each row is one persisted supported finding. Latest effective assessment only; related alert details preserve every child alert.</p></div>
        {report.findings.length === 0 ? <p className="text-sm text-slate-500">No supported PPE findings in this scope.</p> : <div className="overflow-x-auto rounded-lg border border-slate-200"><table className="w-full min-w-[980px] text-left text-xs"><thead className="bg-slate-100 text-slate-700"><tr>{['Observation', 'Observed at', 'Work area', 'PPE finding', 'Confidence', 'Assessment', 'Finding risk', 'Decision', 'Related alerts'].map((name) => <th key={name} className="p-3">{name}</th>)}</tr></thead><tbody>{report.findings.map((item) => <tr key={item.detected_hazard_id} className="border-t border-slate-100 align-top"><td className="p-3"><a href={incidentLink(item.observation_id, item.latest_assessment_id ?? undefined)} className="break-all font-semibold text-teal-800 underline">{item.observation_id}</a></td><td className="p-3">{formatDateTime(item.observed_at)}</td><td className="p-3">{item.work_area}</td><td className="p-3">{formatHazardType(item.hazard_type)}</td><td className="p-3">{formatConfidence(item.detection_confidence)}</td><td className="p-3">{item.assessment_status}{item.latest_assessment_version != null ? ` · v${item.latest_assessment_version}` : ''}</td><td className="p-3"><RiskValue band={item.risk_band} score={item.risk_score} /></td><td className="p-3">{item.safety_decision}</td><td className="p-3">{item.related_alerts.length ? item.related_alerts.map((alert) => <div key={alert.alert_id}>#{alert.alert_id} · {alert.status}{alert.review_required ? ' · review required' : ''}</div>) : '—'}</td></tr>)}</tbody></table></div>}
      </section>

      <section className="panel space-y-3 p-4 sm:p-5">
        <div><h3 className="text-lg font-bold">Individual alert records</h3><p className="text-xs text-slate-600">Persisted child alerts are listed individually; this list is not a case count.</p></div>
        {report.alerts.length === 0 ? <p className="text-sm text-slate-500">No individual alerts in this report scope.</p> : <div className="overflow-x-auto rounded-lg border border-slate-200"><table className="w-full min-w-[820px] text-left text-xs"><thead className="bg-slate-100 text-slate-700"><tr>{['Alert ID', 'Observation', 'Finding', 'Historical alert band', 'Lifecycle status', 'Review required', 'Created / lifecycle'].map((name) => <th key={name} className="p-3">{name}</th>)}</tr></thead><tbody>{report.alerts.map((item) => <tr key={item.alert_id} className="border-t border-slate-100 align-top"><td className="p-3">#{item.alert_id}</td><td className="p-3"><a href={`#alerts?observation_id=${encodeURIComponent(item.observation_id)}`} className="break-all text-teal-800 underline">{item.observation_id}</a></td><td className="p-3">{item.hazard_type ? formatHazardType(item.hazard_type) : 'Unavailable'}</td><td className="p-3">{item.risk_band || 'Not recorded'}</td><td className="p-3">{item.status}</td><td className="p-3">{item.review_required ? item.reconciliation_reason || 'Yes' : 'No'}</td><td className="p-3">Created {formatDateTime(item.created_at)}{item.acknowledged_at && <div>Acknowledged {formatDateTime(item.acknowledged_at)}</div>}{item.resolved_at && <div>Resolved {formatDateTime(item.resolved_at)}</div>}{item.dismissed_at && <div>Dismissed {formatDateTime(item.dismissed_at)}</div>}</td></tr>)}</tbody></table></div>}
      </section>

      <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs leading-relaxed text-amber-950">{report.disclaimer} Report metrics are sourced from persisted observations, supported findings, latest valid assessment history, alert lifecycle records, and the existing Zone and Recurrence analytics functions. PDF generation is a separate request and may reflect updates made after this preview.</p>
    </section>}
  </div>;
}
