import { useEffect, useState, useSyncExternalStore } from 'react';
import type { AuthUser, InsuranceAnalytics, InsuranceAnalyticsFilters } from '../types';
import { fetchInsuranceAnalytics } from '../api/client';
import { InsuranceIncidentWorkspace } from './InsuranceIncidentWorkspace';
import { ConstructionEmpty, ConstructionIllustration } from './ConstructionIllustration';
import { InsuranceKpi } from './InsuranceKpi';
import { InsuranceAnalyticsChart } from './InsuranceAnalyticsChart';
import { InsuranceSummaryStrip } from './InsuranceSummaryStrip';
import { PageTabs } from './PageTabs';
import { DashboardFilterDisclosure, DemoDataBadge } from './DashboardFilterDisclosure';
import type { ChartDatum, LedgerTone } from '../utils/ledger/tones';
import { canReviewAgents, createRequestGate } from '../utils/overview';
import { displayAmount, evidenceLabels, financeLabels, insuranceAnalyticsError, insuranceInitialTab, reviewLabels, severityLabels } from '../utils/insuranceDashboard';
const subscribe = (notify: () => void) => { window.addEventListener('hashchange',notify); return () => window.removeEventListener('hashchange',notify); };
type InsuranceTab = 'incidents' | 'analytics';
/** Waits for the newly selected tab panel to be visible, then scrolls to and focuses the target. */
function focusAfterTabChange(id: string) { requestAnimationFrame(() => { const element = document.getElementById(id); element?.scrollIntoView({ block: 'start' }); element?.focus(); }); }
export function InsuranceDashboardPage({ user }: { user: AuthUser }) {
  const location = useSyncExternalStore(subscribe, () => window.location.hash, () => '');
  if (!canReviewAgents(user.role)) return <p role="alert" className="panel p-6">Insurance Dashboard requires Safety Officer or Administrator access.</p>;
  // Saved report routes retain their original layout and printing boundary.
  if (new URLSearchParams(location.split('?')[1] ?? '').has('assessment_id')) return <InsuranceIncidentWorkspace user={user} />;
  return <AuthorizedInsuranceDashboard key={user.user_id} user={user} />;
}
function AuthorizedInsuranceDashboard({ user }: { user: AuthUser }) {
  const [filters, setFilters] = useState<InsuranceAnalyticsFilters>({});
  const [refresh,setRefresh] = useState(0);
  const [data,setData] = useState<InsuranceAnalytics | null>(null);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState<string | null>(null);
  const [gate] = useState(createRequestGate);
  const [tab,setTab] = useState<InsuranceTab>(() => insuranceInitialTab(typeof window === 'undefined' ? '' : window.location.hash));
  // Links that open the incident drawer select Incidents, also when the link changes while this page is open.
  useEffect(() => {
    const onHash = () => { if (insuranceInitialTab(window.location.hash) === 'incidents') setTab('incidents'); };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);
  // Same hash as the register's New incident button; the drawer lives in the Incidents tab, so select it first.
  const newIncident = () => { setTab('incidents'); window.location.hash = `incident-review?new=${crypto.randomUUID()}`; };
  const openIncidents = () => { setTab('incidents'); focusAfterTabChange('insurance-operations'); };
  const reload = () => { gate.invalidate(); setData(null); setLoading(true); setRefresh(value => value+1); };
  useEffect(() => {
    const generation = gate.next();
    queueMicrotask(() => {
      if (!gate.isCurrent(generation)) return;
      setLoading(true); setData(null); setError(null);
      void fetchInsuranceAnalytics(filters).then(result => {
        if (gate.isCurrent(generation)) { setData(result); setLoading(false); }
      }).catch(reason => {
        if (gate.isCurrent(generation)) { setError(insuranceAnalyticsError(reason)); setLoading(false); }
      });
    });
    return () => gate.invalidate();
  },[filters,refresh,gate]);
  return <div className="insurance-page mx-auto max-w-7xl space-y-6">
    <header className="insurance-heading"><div><div className="dash-kicker-row"><p className="page-kicker text-teal-700">Insurance Agent / Incident intelligence</p><DemoDataBadge /></div><h2 className="page-title">Insurance Dashboard</h2><p className="text-sm text-slate-600">{user.role === "admin" ? "All permitted incidents" : "Your owned incidents"}</p><p className="page-description text-slate-600">Accessible incidents and their latest saved assessments. Injury statements, financial input coverage and human review remain distinct. No claim, payout, coverage or liability decision is made.</p><div className="mt-3 flex flex-wrap gap-2"><button type="button" className="button-primary" onClick={newIncident}>New incident</button><button type="button" className="button-secondary" onClick={openIncidents}>Jump to incident workspace</button></div></div><ConstructionIllustration motif="report"/></header>
    <DashboardFilterDisclosure label="Insurance portfolio filters" activeCount={[filters.work_area, filters.start, filters.end].filter(value => value !== undefined).length + (filters.review_status && filters.review_status !== 'all' ? 1 : 0)}><section className="panel flex flex-wrap items-end gap-3 p-4" aria-label="Insurance portfolio filters"><label className="text-sm font-semibold">Work area<input className="auth-input mt-1 min-w-48" value={filters.work_area ?? ''} onChange={event => setFilters(current => ({ ...current, work_area: event.target.value || undefined }))} placeholder="All work areas" /></label><label className="text-sm font-semibold">From<input className="auth-input mt-1" type="date" value={filters.start?.slice(0, 10) ?? ''} onChange={event => setFilters(current => ({ ...current, start: event.target.value ? `${event.target.value}T00:00:00Z` : undefined }))} /></label><label className="text-sm font-semibold">To (exclusive)<input className="auth-input mt-1" type="date" value={filters.end?.slice(0, 10) ?? ''} onChange={event => setFilters(current => ({ ...current, end: event.target.value ? `${event.target.value}T00:00:00Z` : undefined }))} /></label><label className="text-sm font-semibold">Latest assessment review<select className="auth-input mt-1" value={filters.review_status ?? 'all'} onChange={event => setFilters(current => ({ ...current, review_status: event.target.value as InsuranceAnalyticsFilters['review_status'] }))}><option value="all">All review states</option><option value="reviewed">Reviewed</option><option value="more_information_required">More information required</option><option value="unreviewed">Unreviewed</option><option value="unassessed">No saved assessment</option><option value="unavailable">Unavailable review status</option></select></label><button type="button" className="button-secondary" onClick={() => setFilters({})}>Clear filters</button></section></DashboardFilterDisclosure>
    <InsuranceSummaryStrip data={data} loading={loading} error={error} />
    <PageTabs selectedId={tab} onSelectedIdChange={id => setTab(id as InsuranceTab)} tabs={[
      { id: 'analytics', label: 'Analytics', content: <section className="space-y-5" aria-label="Insurance analytics" aria-busy={loading}>
        {loading && <p role="status" className="panel p-5 text-sm text-slate-600">Loading Insurance analytics...</p>}
        {error && <div role="alert" className="panel p-5 text-sm text-rose-800">{error} <button type="button" className="button-secondary" onClick={reload}>Retry analytics</button></div>}
        {data && <InsuranceAnalyticsPanels data={data} />}
        <section className="panel ins-reports-link p-5" aria-labelledby="insurance-reports-link-title"><div><h3 id="insurance-reports-link-title" className="font-bold">Saved assessment reports</h3><p className="mt-1 text-sm text-slate-600">Saved assessments are immutable versions. To view one, open its incident in the Incidents tab, then choose Open saved report for the version you need. Reviews are added as separate records and never change a saved assessment.</p></div><button type="button" className="button-secondary" onClick={openIncidents}>Go to incidents</button></section>
      </section> },
      { id: 'incidents', label: 'Incidents', content: <section id="insurance-operations" tabIndex={-1} className="space-y-4" aria-labelledby="insurance-operations-title"><h2 id="insurance-operations-title" className="text-xl font-bold">Insurance Incident Workspace</h2><p className="text-sm text-slate-600">Create or reopen incidents, edit drafts, save assessments and record reviews. Analytics refreshes after confirmed operations.</p><InsuranceIncidentWorkspace user={user} onSaved={reload} /></section> },
    ]} />
  </div>;
}
export function InsuranceAnalyticsPanels({ data }: { data: InsuranceAnalytics }) {
  const latest=data.assessments.latest;
  return <>
    {data.incidents.total === 0 ? <ConstructionEmpty motif="incidents" title="No accessible incidents in this scope"><p>Create an incident or reopen an existing incident below.</p></ConstructionEmpty> : latest === 0 ? <ConstructionEmpty motif="assessment" title="No saved assessments in this scope"><p>Unassessed incidents are separate from unavailable assessment information.</p></ConstructionEmpty> : null}
    <div className="insurance-kpis">{[
      ['Accessible incidents',data.incidents.total,'Saved incident records, not assessment versions.'],
      ['Incidents with saved assessments',data.incidents.with_assessment,'Each incident counted once, regardless of versions.'],
      ['Incidents without saved assessments',data.incidents.without_assessment,'No saved assessment; not an unavailable severity.'],
      ['Incomplete / unavailable latest information',data.incidents.with_incomplete_or_unavailable_latest,'Coverage indicator, not a review-required count or claim decision.'],
    ].map(([label,value,detail], index) => <InsuranceKpi key={label} label={String(label)} value={value as number} detail={String(detail)} kind={(['incidents','assessed','unassessed','incomplete'] as const)[index]} compact={index > 1}/>)}</div>
    <div className="insurance-chart-grid"><InsuranceAnalyticsChart title="Incident assessment coverage" description="Saved incident records, not assessment versions" scope={insuranceScopeText(data)} population={`${data.incidents.total} accessible incident records`} donut data={[
      { key:'assessed',label:'With saved assessment',value:data.incidents.with_assessment,tone:'low',tooltip:`${data.incidents.with_assessment} incident records have at least one saved assessment.` },
      { key:'unassessed',label:'Without saved assessment',value:data.incidents.without_assessment,tone:'pending',tooltip:`${data.incidents.without_assessment} incident records have no saved assessment; not zero severity.` },
    ]}/><CountBars title="Latest-assessment review status" labels={reviewLabels} counts={data.reviews} denominator={latest} description="Only review actions on each incident's latest assessment determine these states. A review on an older assessment does not review a newer version." scope={insuranceScopeText(data)} donut/></div>
    <section className="panel p-5" aria-labelledby="insurance-assessment-coverage"><h3 id="insurance-assessment-coverage" className="font-bold">Saved assessment coverage</h3><dl className="mt-3 grid gap-4 sm:grid-cols-2"><Value label="Latest saved assessments" value={latest} /><Value label="Saved assessment versions (including latest)" value={data.assessments.historical_versions} /><Value label="Unsupported latest report snapshots" value={data.assessments.unsupported_report} /><Value label="Unavailable latest report snapshots" value={data.assessments.unavailable_report} /></dl><p className="mt-3 text-xs text-slate-600">Current charts count at most one latest saved assessment per incident. Historical versions are not additional incidents.</p></section>
    <div className="grid gap-5 lg:grid-cols-2"><CountBars title="Saved injury severity" labels={severityLabels} counts={data.severity} denominator={latest} description="Saved injury-severity information, not Safety Agent risk bands. None reported does not establish safety. Unassessed incidents are excluded." donut /><CountBars title="Severity evidence status" labels={evidenceLabels} counts={data.severity_evidence_status} denominator={latest} description="Saved evidence attribution and uncertainty. Reported-unverified information is not independently verified; unknown differs from unavailable." /></div>
    <section className="panel p-5" aria-labelledby="insurance-review-title"><h3 id="insurance-review-title" className="font-bold">Human-review activity and frozen requirements</h3><div className="mt-4 grid gap-5 lg:grid-cols-2"><div className="insurance-finance-note"><ConstructionIllustration motif="review"/><p className="text-sm">Review history is separate from the frozen assessment. A review on an older assessment does not review a newer version.</p></div><dl className="space-y-3 text-sm"><Value label="Incidents with any review history" value={data.incidents.with_any_review_history} /><Value label="Incidents with latest-assessment review history" value={data.incidents.with_latest_review_history} /><Value label="Review records on latest assessments" value={data.reviews.latest_assessment_review_records} /><Value label="Frozen assessments flagged review required" value={data.assessments.saved_review_required} /><Value label="Frozen assessments not flagged review required" value={data.assessments.saved_review_not_required} /><Value label="Frozen review requirement unavailable" value={data.assessments.saved_review_requirement_unavailable} /></dl></div><p className="mt-4 text-xs leading-5 text-slate-600">Reviewed means a human action was recorded, not claim approval, payout authorization or verified coverage. Review actions do not clear the frozen assessment's original review-required flag.</p></section>
    <CountBars title="Financial input completeness" labels={financeLabels} counts={data.financial} denominator={latest} description="One latest saved assessment per incident. Complete inputs are not independently verified expenses. Missing amounts remain unknown; inconsistent or unsupported blocks are unavailable." />
    <section className="panel overflow-hidden" aria-labelledby="insurance-money-title"><div className="panel-heading"><div><h3 id="insurance-money-title">Saved financial aggregates by currency and basis</h3><p>Known-component subtotals are distinct from complete exposure totals. Recorded and hypothetical figures remain separate. No currency conversion or combined portfolio total.</p></div></div>
      {data.currencies.length === 0 ? <p className="p-5 text-sm text-slate-600" role="status">No supported currency/basis groups available. Monetary values are unavailable, not zero.</p> : <><MobileFinancialGroups rows={data.currencies} /><div className="hidden overflow-x-auto md:block"><table className="w-full text-left text-sm"><caption className="sr-only">Exact saved decimal aggregates, separated by currency and recorded or hypothetical basis</caption><thead className="bg-slate-50"><tr>{['Currency / basis','Assessed incidents / completeness','Known-component subtotal','Complete-exposure total'].map(label => <th key={label} scope="col" className="px-4 py-3">{label}</th>)}</tr></thead><tbody>{data.currencies.map(row => <tr key={JSON.stringify([row.currency,row.basis])} className="border-t border-slate-200"><th scope="row" className="px-4 py-4 align-top font-semibold">{row.currency}<span className="mt-1 block text-xs font-normal">{row.basis === null ? 'Unspecified basis' : row.basis === 'recorded' ? 'Recorded / attributed' : 'Hypothetical'}</span></th><td className="px-4 py-4 align-top">{row.assessed_incidents} assessed incidents<p className="mt-1 text-xs text-slate-600">{row.complete} complete; {row.partial} partial; {row.missing} missing</p></td><td className="px-4 py-4 align-top"><span className="block max-w-80 break-all font-semibold tabular-nums">{displayAmount(row.known_component_subtotal)}</span><p className="mt-1 text-xs text-slate-600">{row.subtotal_contributors} / {row.assessed_incidents} incidents contributed known components</p></td><td className="px-4 py-4 align-top"><span className="block max-w-80 break-all font-semibold tabular-nums">{displayAmount(row.complete_exposure_total)}</span><p className="mt-1 text-xs text-slate-600">{row.complete_exposure_contributors} / {row.assessed_incidents} incidents contributed complete inputs</p></td></tr>)}</tbody></table></div></>}
      <p className="border-t border-slate-200 p-5 text-xs leading-5 text-slate-600">N/A means no contributing amount; an explicit zero remains zero. Amounts retain backend decimal strings. Complete saved inputs do not represent a complete portfolio exposure while other incidents are partial, missing or unavailable. Recorded basis is attribution, not independent verification. These values are not payouts, settlements, premiums, coverage or liability findings.</p>
    </section>
  </>;
}
function Value({label,value}:{label:string;value:number}) { return <div className="flex justify-between gap-3"><dt className="text-slate-600">{label}</dt><dd className="font-bold tabular-nums">{value}</dd></div>; }
function insuranceScopeText(data: InsuranceAnalytics) { return `Exact work area ${data.scope.work_area ?? 'all'}; incident record creation start ${data.scope.start ?? 'unbounded'}, exclusive end ${data.scope.end ?? 'unbounded'}; ${data.scope.ownership}. Latest saved assessment per incident.`; }
function CountBars({title,description,labels,counts,denominator,scope='Same selected Insurance analytics scope; incident creation time.',donut=false,embedded=false}:{title:string;description:string;labels:Record<string,string>;counts:Record<string,number>;denominator:number;scope?:string;donut?:boolean;embedded?:boolean}) {
  const data: ChartDatum[] = Object.entries(labels).map(([key,label]) => {
    const tone: LedgerTone = key === 'fatal' ? 'critical' : key === 'serious' ? 'high' : ['moderate','partial','conflicting','reported_unverified','more_information_required'].includes(key) ? 'uncertain' : ['unavailable','unknown','missing','unreviewed','none_reported'].includes(key) ? 'pending' : 'low';
    return { key,label,value:counts[key],tone,tooltip:`${label}: ${counts[key]} of ${denominator} latest saved assessments. ${description}` };
  });
  return <div className={embedded ? 'min-w-0' : ''}><InsuranceAnalyticsChart title={title} description={description} data={data} population={`${denominator} latest saved assessments`} scope={scope} donut={donut}/><ul className="sr-only">{data.map(row => <li key={row.key}>{row.label}: {row.value} of {denominator} latest saved assessments</li>)}</ul></div>;
}

/** Exact strings only: this view performs no financial calculation. */
export function MobileFinancialGroups({ rows }: { rows: InsuranceAnalytics['currencies'] }) {
  return <div className="space-y-3 p-4 md:hidden" aria-label="Mobile financial groups">{rows.map(row => {
    const basis = row.basis === null ? 'Unspecified basis' : row.basis === 'recorded' ? 'Recorded / attributed' : 'Hypothetical';
    return <article key={JSON.stringify([row.currency, row.basis])} className="min-w-0 rounded-lg border border-slate-200 p-3" aria-label={row.currency + ' / ' + basis}>
      <h4 className="font-bold">{row.currency} / {basis}</h4>
      <p className="mt-2 text-sm">{row.assessed_incidents} assessed incidents</p>
      <p className="text-xs text-slate-600">{row.complete} complete; {row.partial} partial; {row.missing} missing</p>
      <dl className="mt-3 space-y-3 text-sm">
        <div><dt className="text-slate-600">Known-component subtotal ({row.currency} / {basis})</dt><dd className="break-all font-semibold tabular-nums">{displayAmount(row.known_component_subtotal)}</dd><dd className="text-xs text-slate-600">{row.subtotal_contributors} / {row.assessed_incidents} incidents contributed known components</dd></div>
        <div><dt className="text-slate-600">Complete-exposure total ({row.currency} / {basis})</dt><dd className="break-all font-semibold tabular-nums">{displayAmount(row.complete_exposure_total)}</dd><dd className="text-xs text-slate-600">{row.complete_exposure_contributors} / {row.assessed_incidents} incidents contributed complete inputs</dd></div>
      </dl>
    </article>;
  })}</div>;
}
