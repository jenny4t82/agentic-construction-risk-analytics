import { useEffect, useState, type FormEvent } from 'react';
import type { AuthUser, ComplianceEvaluationListItem, InsuranceAssessment } from '../types';
import type { ConsolidatedReport, ReportSelection } from '../types/reporting';
import { apiFetch, downloadConsolidatedReport, fetchSafetyCases, fetchSafetyCase, fetchComplianceEvaluations, fetchInsuranceAssessments, fetchObservationDetail, listInsuranceIncidents, previewConsolidatedReport, queryObservations } from '../api/client';
import { canReviewAgents } from '../utils/overview';
import { formatDateTime } from '../utils/formatters';

/**
 * Default period: From = the 1st of the current month, To = tomorrow. To is exclusive and the query sends
 * T00:00:00Z, so tomorrow (UTC calendar, matching that query) includes today's observations.
 */
export function defaultPeriodRange(now: Date): { start: string; end: string } {
  const today = now.toISOString().slice(0, 10);
  const tomorrow = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + 1)).toISOString().slice(0, 10);
  return { start: `${today.slice(0, 8)}01`, end: tomorrow };
}
import { reportBlobDownloads, reportingError, reportingRequests } from '../utils/consolidatedReporting';
import { ConsolidatedReportPreview } from './ConsolidatedReportPreview';

type Kind = ReportSelection['kind'];
interface Choice { id: string; description: string }
const PAGE = 10;

export function ConsolidatedReportingPage({ user }: { user: AuthUser }) {
  const params = new URLSearchParams(typeof window === 'undefined' ? '' : window.location.hash.split('?')[1]);
  const [kind, setKind] = useState<Kind>(() => params.get('kind') === 'incident' ? 'incident' : params.get('kind') === 'case' ? 'case' : 'observation');
  const [mode, setMode] = useState<'source' | 'period'>('source');
  if (!canReviewAgents(user.role)) return <p role="alert" className="panel p-5">Consolidated Reporting requires Safety Officer or Administrator access.</p>;
  return <div className="mx-auto min-w-0 max-w-7xl space-y-5">
    <header className="rounded-2xl bg-[var(--ss-forest-dark)] p-5 text-white sm:p-7"><p className="page-kicker text-teal-200">Reporting Agent / saved sources</p><h2 className="page-title text-white">SafeSite Risk Intelligence - Consolidated Report</h2><p className="page-description text-slate-200">Generate a unified report from saved Safety, Site Risk, Compliance and Insurance information.</p></header>
    <nav className="flex flex-wrap gap-2" aria-label="Report mode"><button type="button" className={mode === 'source' ? 'button-primary' : 'button-secondary'} aria-pressed={mode === 'source'} onClick={() => setMode('source')}>Saved source report</button><button type="button" className={mode === 'period' ? 'button-primary' : 'button-secondary'} aria-pressed={mode === 'period'} onClick={() => setMode('period')}>Period report</button></nav>
    {mode === 'period' ? <PeriodReport /> : <>
    <section className="panel p-4 sm:p-5" aria-label="Report source type"><label className="text-sm font-bold" htmlFor="report-source-kind">Report source</label><select id="report-source-kind" className="auth-input max-w-md" value={kind} onChange={e => setKind(e.target.value as Kind)}><option value="observation">Safety Observation</option><option value="case">Safety Case (observation alert group)</option><option value="incident">Insurance Incident</option></select><p className="mt-2 text-xs text-slate-600">Read-only report generation. No assessment, evaluation or report entity is created or overwritten.</p></section>
    <SourceSession key={`${user.user_id}:${user.role}:${kind}`} kind={kind} initialObservation={kind !== 'incident' ? params.get('observation_id') : null} />
    </>}
  </div>;
}

function PeriodReport() {
  const [initialRange] = useState(() => defaultPeriodRange(new Date()));
  const [start, setStart] = useState(initialRange.start);
  const [end, setEnd] = useState(initialRange.end);
  const [scope, setScope] = useState<'safety' | 'compliance' | 'insurance' | 'consolidated'>('consolidated');
  const [report, setReport] = useState<Record<string, any> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const url = (path: string) => `/reports/consolidated/period/${path}?${new URLSearchParams({ start: `${start}T00:00:00Z`, end: `${end}T00:00:00Z`, scope })}`;
  const preview = async () => { setBusy(true); setError(''); try { const response = await apiFetch(url('preview')); if (!response.ok) throw new Error(`Report preview failed (HTTP ${response.status})`); setReport(await response.json()); } catch (reason) { setError(reason instanceof Error ? reason.message : 'Unable to generate report'); } finally { setBusy(false); } };
  const download = async () => { setBusy(true); setError(''); try { const response = await apiFetch(url('download')); if (!response.ok) throw new Error(`PDF download failed (HTTP ${response.status})`); const blob = await response.blob(); const href = URL.createObjectURL(blob); const anchor = document.createElement('a'); anchor.href = href; anchor.download = 'SafeSite_Period_Report.pdf'; anchor.click(); URL.revokeObjectURL(href); } catch (reason) { setError(reason instanceof Error ? reason.message : 'Unable to download PDF'); } finally { setBusy(false); } };
  return <div className="space-y-5"><section className="panel flex flex-wrap items-end gap-3 p-5" aria-label="Period report configuration"><label className="text-sm font-semibold">From<input className="auth-input mt-1" type="date" value={start} onChange={event => setStart(event.target.value)} /></label><label className="text-sm font-semibold">To (exclusive)<input className="auth-input mt-1" type="date" value={end} onChange={event => setEnd(event.target.value)} /></label><label className="text-sm font-semibold">Report type<select className="auth-input mt-1" value={scope} onChange={event => setScope(event.target.value as typeof scope)}><option value="consolidated">Consolidated period report</option><option value="safety">Safety Agent report</option><option value="compliance">Compliance Agent report</option><option value="insurance">Insurance Agent report</option></select></label><button className="button-primary" type="button" disabled={busy || !start || !end || start >= end} onClick={() => void preview()}>{busy ? 'Generating…' : 'Generate report preview'}</button><button className="button-secondary" type="button" disabled={busy || !report} onClick={() => void download()}>Download PDF</button></section>{error && <p role="alert" className="panel p-4 text-rose-800">{error}</p>}{report && <section className="panel space-y-4 p-5" aria-label="Period report preview"><div><p className="page-kicker">Generated {new Date(report.generated_at).toLocaleString()}</p><h3 className="text-xl font-bold">Executive summary</h3><p className="text-sm">{report.period.start} through {report.period.end_exclusive} · {report.scope} scope</p></div><div className="grid gap-3 sm:grid-cols-3">{[['Observations', report.safety.observations], ['Safety findings', report.safety.findings], ['Alerts', report.safety.alerts], ['Compliance evaluations', report.compliance.evaluations.latest], ['Compliance rate', report.compliance.compliance_rate == null ? 'N/A' : `${report.compliance.compliance_rate}%`], ['Insurance incidents', report.insurance.incidents.total]].filter(([label]) => report.included_sections.includes(label === 'Observations' || label === 'Safety findings' || label === 'Alerts' ? 'safety' : label === 'Compliance evaluations' || label === 'Compliance rate' ? 'compliance' : 'insurance')).map(([label, value]) => <article key={label} className="rounded-xl border border-slate-200 bg-slate-50 p-4"><p className="text-xs font-semibold text-slate-600">{label}</p><p className="mt-1 text-2xl font-bold">{value}</p></article>)}</div><div className="grid gap-4 lg:grid-cols-3">{report.included_sections.map((section: string) => <article key={section} className="min-w-0 rounded-xl border border-slate-200 p-4"><h4 className="font-bold">{section === 'safety' ? 'Safety & Site Risk' : section[0].toUpperCase() + section.slice(1)}</h4><ReportMetrics value={report[section]} /></article>)}</div></section>}</div>;
}

function ReportMetrics({ value }: { value: unknown }) {
  const rows: [string, number][] = [];
  const visit = (node: unknown, prefix = '') => {
    if (!node || typeof node !== 'object') return;
    for (const [key, item] of Object.entries(node)) {
      const label = prefix ? `${prefix} / ${key.replaceAll('_', ' ')}` : key.replaceAll('_', ' ');
      if (typeof item === 'number' && Number.isFinite(item)) rows.push([label, item]);
      else if (item && typeof item === 'object') visit(item, label);
    }
  };
  visit(value);
  const max = Math.max(1, ...rows.map(([, count]) => count));
  if (!rows.length) return <p className="mt-3 text-sm text-slate-600">No numeric aggregates are available in this report period.</p>;
  return <ul className="mt-4 space-y-3">{rows.slice(0, 10).map(([label, count]) => <li key={label}><div className="mb-1 flex justify-between gap-2 text-xs"><span className="capitalize">{label}</span><strong className="tabular-nums">{count.toLocaleString()}</strong></div><div className="h-2 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-teal-700" style={{ width: `${Math.max(count ? 4 : 0, count / max * 100)}%` }} /></div></li>)}</ul>;
}

function SourceSession({ kind, initialObservation }: { kind: Kind; initialObservation: string | null }) {
  const [choices, setChoices] = useState<Choice[]>([]);
  const [total, setTotal] = useState<number | null>(null);
  const [offset, setOffset] = useState(0);
  const [query, setQuery] = useState('');
  const [appliedQuery, setAppliedQuery] = useState('');
  const [exact, setExact] = useState(initialObservation ?? '');
  const [selected, setSelected] = useState<string | null>(initialObservation);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    let active = true;
    const load = async () => {
      await Promise.resolve(); if (!active) return;
      setLoading(true); setError(null); setChoices([]); setTotal(null);
      try {
        if (kind === 'case') {
          const data = await fetchSafetyCases({ limit: PAGE, offset });
          if (active) { setChoices(data.items.map(c => ({ id: c.observation_id, description: c.case_id + ' / ' + c.case_status + ' / ' + (c.work_area ?? 'Work area unavailable') }))); setTotal(data.total_cases); }
        } else if (kind === 'observation') {
          const data = await queryObservations({ sort: 'newest', limit: PAGE, offset });
          if (active) { setChoices(data.items.map(o => ({ id: o.observation_id, description: `${o.work_area ?? 'Work area unavailable'} / ${formatDateTime(o.observed_at)}` }))); setTotal(data.total); }
        } else {
          const data = await listInsuranceIncidents({ q: appliedQuery || undefined, limit: PAGE, offset });
          if (active) { setChoices(data.items.map(i => ({ id: i.incident_id, description: `Saved draft revision ${i.draft_revision} / modified ${formatDateTime(i.updated_at)}` }))); setTotal(data.total); }
        }
      } catch (reason) { if (active) setError(reportingError(reason)); }
      finally { if (active) setLoading(false); }
    };
    void load(); return () => { active = false; };
  }, [kind, offset, appliedQuery, refresh]);
  const page = (next: number) => { setSelected(null); setOffset(next); };
  return <>
    <section className="panel min-w-0 space-y-4 p-4 sm:p-5" aria-label="Saved source discovery"><h3 className="text-lg font-bold">Choose a saved {kind === 'observation' ? 'observation' : kind === 'case' ? 'case (observation ID)' : 'incident'}</h3>
      {kind !== 'incident' ? <form className="flex flex-wrap items-end gap-3" onSubmit={(e: FormEvent) => { e.preventDefault(); if (exact.trim()) setSelected(exact.trim()); }}><label className="w-full min-w-0 text-sm font-semibold sm:w-auto sm:flex-1" htmlFor="report-exact-observation">Exact observation ID<input id="report-exact-observation" className="auth-input" maxLength={255} value={exact} onChange={e => { setExact(e.target.value); setSelected(null); }} required aria-describedby="report-exact-help" /></label><button type="submit" className="button-secondary">Open exact observation</button><p id="report-exact-help" className="w-full text-xs text-slate-500">Exact lookup also finds records beyond the loaded page. Observations are never combined by work area or timestamp.</p></form>
        : <form className="flex flex-wrap items-end gap-3" onSubmit={e => { e.preventDefault(); setSelected(null); setOffset(0); setAppliedQuery(query.trim()); setRefresh(n => n+1); }}><label htmlFor="report-incident-search" className="w-full min-w-0 text-sm font-semibold sm:w-auto sm:flex-1">Search accessible incident references<input id="report-incident-search" className="auth-input" maxLength={128} value={query} onChange={e => setQuery(e.target.value)} /></label><button className="button-secondary" type="submit">Search incidents</button><p className="w-full text-xs text-slate-500">Safety Officers see their own incidents; Administrators see incidents permitted by the server. Select a returned record.</p></form>}
      {loading && <p role="status" className="text-sm text-slate-600">Loading saved source records...</p>}
      {error && <p role="alert" className="text-sm text-rose-800">{error}</p>}
      {!loading && !error && choices.length === 0 && <p role="status" className="text-sm text-slate-600">No accessible results in this scope.</p>}
      <ul className="grid gap-2 md:grid-cols-2">{choices.map(c => <li key={c.id} className="min-w-0"><button type="button" aria-pressed={selected === c.id} className={`w-full rounded-xl border p-3 text-left [overflow-wrap:anywhere] ${selected === c.id ? 'border-teal-600 bg-teal-50' : 'border-slate-200 hover:bg-slate-50'}`} onClick={() => { setSelected(c.id); if (kind === 'observation') setExact(c.id); }}><span className="block text-sm font-bold text-teal-900">{c.id}</span><span className="mt-1 block text-xs text-slate-600">{c.description}</span></button></li>)}</ul>
      <div className="flex flex-wrap items-center gap-3"><button type="button" className="button-secondary" disabled={loading || offset === 0} onClick={() => page(Math.max(0, offset-PAGE))}>Previous sources</button><button type="button" className="button-secondary" disabled={loading || total === null || offset+PAGE >= total} onClick={() => page(offset+PAGE)}>Next sources</button><span className="text-xs text-slate-600">{total === null ? 'Total unavailable' : `${total} accessible saved records / page ${Math.floor(offset/PAGE)+1}`}</span><button type="button" className="text-sm font-semibold text-teal-800 underline" onClick={() => { setSelected(null); setRefresh(n => n+1); }} disabled={loading}>Refresh sources</button></div>
    </section>
    {selected ? <RecordSession key={`${kind}:${selected}`} kind={kind} id={selected} /> : <p role="status" className="panel p-5 text-sm text-slate-600">Select a saved source to choose a version and generate a preview.</p>}
  </>;
}

function RecordSession({ kind, id }: { kind: Kind; id: string }) {
  const [version, setVersion] = useState('');
  const [evaluations, setEvaluations] = useState<ComplianceEvaluationListItem[]>([]);
  const [assessments, setAssessments] = useState<InsuranceAssessment[]>([]);
  const [offset, setOffset] = useState(0);
  const [total, setTotal] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sourceValid, setSourceValid] = useState(false);
  const [sourceSummary, setSourceSummary] = useState('');
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    let active = true;
    const load = async () => {
      await Promise.resolve(); if (!active) return;
      setLoading(true); setError(null); setSourceValid(false); setTotal(null); setEvaluations([]); setAssessments([]);
      try {
        if (kind !== 'incident') {
          if (kind === 'case') await fetchSafetyCase(id);
          const saved = await fetchObservationDetail(id);
          if (saved.observation_id !== id) throw new Error('Inconsistent source');
          if (active) setSourceSummary((saved.work_area ?? 'Work area unavailable') + ' / observed ' + formatDateTime(saved.observed_at));
          const data = await fetchComplianceEvaluations({ observation_id: id, limit: 20, offset });
          if (data.items.some(e => e.observation_id !== id)) throw new Error('Inconsistent evaluation');
          if (active) { setEvaluations(data.items); setTotal(data.total); setSourceValid(true); }
        } else {
          // IDs originate only from authorized discovery; no guessing another officer's ID.
          const data = await fetchInsuranceAssessments(id);
          if (data.items.some(a => a.incident_id !== id)) throw new Error('Inconsistent assessment');
          if (active) { setAssessments(data.items); setTotal(data.total); setSourceValid(true); }
        }
      } catch (reason) { if (active) setError(reportingError(reason)); }
      finally { if (active) setLoading(false); }
    };
    void load(); return () => { active = false; };
  }, [kind, id, offset, refresh]);
  const selection: ReportSelection = kind !== 'incident' ? { kind, observation_id: id, compliance_evaluation_id: version || null } : { kind, incident_id: id, insurance_assessment_id: version || null };
  return <>
    <section aria-label="Selected report source" className="panel min-w-0 space-y-3 p-4 sm:p-5 [overflow-wrap:anywhere]"><h3 className="text-lg font-bold">Selected {kind}: {id}</h3>
      {loading && <p role="status" className="text-sm text-slate-600">Loading saved source and eligible versions...</p>}
      {error && <div role="alert" className="text-sm text-rose-800">{error} <button type="button" className="underline" onClick={() => setRefresh(n => n+1)}>Retry source lookup</button></div>}
      {sourceValid && <><p className="text-sm">{sourceSummary}</p><label htmlFor="report-source-version" className="block text-sm font-semibold">{kind !== 'incident' ? 'Saved Compliance evaluation' : 'Saved Insurance assessment'}<select id="report-source-version" className="auth-input" value={version} onChange={e => setVersion(e.target.value)}><option value="">Latest saved version (resolved by server)</option>{evaluations.map(e => <option key={e.evaluation_id} value={e.evaluation_id}>{e.evaluation_id} / {e.policy_version} / {formatDateTime(e.evaluated_at)}</option>)}{assessments.map(a => <option key={a.assessment_id} value={a.assessment_id}>Version {a.assessment_version} / {a.assessment_id} / {formatDateTime(a.created_at)}</option>)}</select></label>
        {total === 0 && <p className="text-sm text-amber-900">{kind !== 'incident' ? 'No saved Compliance evaluation. The report will explicitly mark it unavailable, not compliant.' : 'No saved Insurance assessment. Only the saved draft context is available; no new assessment will be run.'}</p>}
        {kind !== 'incident' && total !== null && total > 20 && <div className="flex flex-wrap gap-3"><button type="button" className="button-secondary" disabled={offset === 0} onClick={() => { setVersion(''); setOffset(n => Math.max(0,n-20)); }}>Previous evaluation versions</button><button type="button" className="button-secondary" disabled={offset+20 >= total} onClick={() => { setVersion(''); setOffset(n => n+20); }}>Next evaluation versions</button><p className="self-center text-xs">{total} saved evaluation versions</p></div>}
        <p className="text-xs text-slate-600">{kind !== 'incident' ? 'Current saved observation and selected/latest Compliance context. Only accessible Insurance incidents linked to this observation are included; absent associations are omitted. Legacy records remain untranslated.' : 'The exact selected/latest saved assessment is authoritative. Later draft updates or Compliance reviews do not replace captured facts. Insurance reviews remain separate read-time records.'}</p></>}
    </section>
    {sourceValid && !loading && <ReportActions key={JSON.stringify(selection)} selection={selection} />}
  </>;
}

function ReportActions({ selection }: { selection: ReportSelection }) {
  const [report, setReport] = useState<ConsolidatedReport | null>(null);
  const [state, setState] = useState<'idle' | 'previewing' | 'ready' | 'downloading' | 'downloaded' | 'source_changed'>('idle');
  const [error, setError] = useState<string | null>(null);
  const [requests] = useState(reportingRequests);
  const [blobs] = useState(reportBlobDownloads);
  useEffect(() => () => { requests.cancel(); blobs.dispose(); }, [requests, blobs]);
  const preview = async () => {
    const request = requests.start(); if (!request) return;
    blobs.dispose(); setState('previewing'); setReport(null); setError(null);
    try {
      const next = await previewConsolidatedReport(selection, request.signal);
      if (request.current()) { setReport(next); setState('ready'); }
    } catch (reason) { if (request.current()) { setError(reportingError(reason)); setState('idle'); } }
    finally { request.finish(); }
  };
  const download = async () => {
    if (!report) return;
    const request = requests.start(); if (!request) return;
    setState('downloading'); setError(null);
    try {
      const result = await downloadConsolidatedReport(report.selection, report.source_fingerprint, request.signal);
      if (request.current()) { blobs.save(result.blob, result.filename); setState('downloaded'); }
    } catch (reason) {
      if (request.current()) {
        setError(reportingError(reason));
        const status = (reason as {status?: number})?.status;
        if (status === 409 || status === 401 || status === 403 || status === 404) { blobs.dispose(); setReport(null); setState(status === 409 ? 'source_changed' : 'idle'); }
        else setState('ready');
      }
    } finally { request.finish(); }
  };
  const busy = state === 'previewing' || state === 'downloading';
  return <div className="min-w-0 space-y-5">
    <section className="panel space-y-3 p-4 sm:p-5" aria-label="Report actions"><div className="flex flex-wrap gap-3"><button type="button" className="button-primary" onClick={() => void preview()} disabled={busy}>{state === 'source_changed' ? 'Regenerate Preview' : 'Generate Consolidated Preview'}</button><button type="button" className="button-secondary" onClick={() => void download()} disabled={!report || busy}>Download Consolidated PDF</button></div>
      <p role="status" aria-live="polite" className="text-sm text-slate-600">{state === 'previewing' ? 'Generating report preview...' : state === 'downloading' ? 'Downloading consolidated PDF...' : state === 'downloaded' ? 'PDF download requested. Check your browser downloads; this file is not archived on the server.' : report ? 'Preview ready. Download reauthorizes and checks for source changes.' : 'A successful preview is required before PDF download.'}</p>
      {error && <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</p>}
    </section>
    {report && <ConsolidatedReportPreview key={report.generation_id} report={report} />}
  </div>;
}
