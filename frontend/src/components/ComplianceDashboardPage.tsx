import { useEffect, useState, type ReactNode } from 'react';
import { ClipboardList, ListChecks, ShieldAlert, ShieldCheck } from 'lucide-react';
import { fetchComplianceAnalytics, fetchCompliancePolicies } from '../api/client';
import type { ComplianceAnalytics, ComplianceAnalyticsFilters, CompliancePolicy, UserRole } from '../types';
import type { ChartDatum } from '../utils/ledger/tones';
import { ChartFrame, DonutChart, HBarChart, StackedBar } from './ledger';
import { PolicyChecklistPage } from './PolicyChecklistPage';
import { ComplianceBatchPanel } from './ComplianceBatchPanel';
import { ComplianceStatisticsPanel } from './ComplianceStatisticsPanel';
import { ComplianceManagementPanels, PolicyCatalogue } from './ComplianceManagementPanels';
import { ComplianceSummaryStrip } from './ComplianceSummaryStrip';
import { CompliancePolicyOutcomes } from './CompliancePolicyOutcomes';
import { ComplianceNeedsReview } from './ComplianceNeedsReview';
import { ComplianceRuleChart } from './ComplianceRuleChart';
import { PageTabs } from './PageTabs';
import { DashboardFilterDisclosure, DemoDataBadge } from './DashboardFilterDisclosure';
import { canReviewAgents, createRequestGate } from '../utils/overview';
import { analyticsError, complianceInitialTab, rateExclusions, rateLabel, ruleLabels } from '../utils/complianceDashboard';

const outcomes = ['COMPLIANT', 'NON_COMPLIANT', 'UNCERTAIN'] as const;
const tones = { COMPLIANT: 'low', NON_COMPLIANT: 'critical', UNCERTAIN: 'uncertain' } as const;
const labels = { COMPLIANT: 'Compliant', NON_COMPLIANT: 'Non-compliant', UNCERTAIN: 'Uncertain' } as const;

type ComplianceTab = 'review' | 'analytics' | 'records';
/** Waits for the newly selected tab panel to be visible, then scrolls to and focuses the target. */
function focusAfterTabChange(find: () => HTMLElement | null) {
  requestAnimationFrame(() => { const element = find(); element?.scrollIntoView({ block: 'start' }); element?.focus(); });
}

export function ComplianceDashboardPage({ role }: { role: UserRole }) {
  return canReviewAgents(role) ? <AuthorizedComplianceDashboard role={role} /> : <div role="alert" className="panel p-6">Compliance Dashboard requires Safety Officer or Administrator access.</div>;
}
function AuthorizedComplianceDashboard({ role }: { role: UserRole }) {
  const [filters, setFilters] = useState<ComplianceAnalyticsFilters>({});
  const [revision, setRevision] = useState(0);
  const [data, setData] = useState<ComplianceAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [policies, setPolicies] = useState<CompliancePolicy[] | null>(null);
  const [policyError, setPolicyError] = useState<string | null>(null);
  const [tab, setTab] = useState<ComplianceTab>(() => complianceInitialTab(typeof window === 'undefined' ? '' : window.location.hash));
  const [gate] = useState(createRequestGate);
  const reload = () => setRevision(value => value + 1);
  useEffect(() => {
    const generation = gate.next();
    queueMicrotask(() => {
      if (!gate.isCurrent(generation)) return;
      setLoading(true); setData(null); setError(null);
      void fetchComplianceAnalytics(filters).then(value => {
        if (gate.isCurrent(generation)) { setData(value); setLoading(false); }
      }).catch(reason => {
        if (gate.isCurrent(generation)) { setError(analyticsError(reason)); setLoading(false); }
      });
    });
    return () => gate.invalidate();
  }, [filters, revision, gate]);
  useEffect(() => { let active = true; void fetchCompliancePolicies().then(value => { if (active) { setPolicies(value); setPolicyError(null); } }).catch(reason => { if (active) setPolicyError(analyticsError(reason)); }); return () => { active = false; }; }, [revision]);
  // A link to one observation opens Review, also when the link changes while this page is open.
  useEffect(() => {
    const onHash = () => { if (complianceInitialTab(window.location.hash) === 'review') setTab('review'); };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);
  const openWorkspace = () => { setTab('review'); focusAfterTabChange(() => document.getElementById('compliance-operations')); };
  const openRecords = () => {
    setTab('records');
    focusAfterTabChange(() => document.querySelector<HTMLElement>('[aria-label="Saved evaluations scrollable table"]') ?? document.getElementById('compliance-records-heading'));
  };

  const reviewTab = <section id="compliance-operations" tabIndex={-1} aria-labelledby="compliance-operations-title" className="space-y-4">
    <div><h2 id="compliance-operations-title" className="text-xl font-bold">Evaluation and review workspace</h2><p className="mt-1 text-sm">Screen observations, inspect evidence, save evaluations explicitly, then review saved results. Analytics refreshes after a confirmed save or review.</p></div>
    <ComplianceNeedsReview revision={revision} />
    <ComplianceBatchPanel />
    <PolicyChecklistPage onSaved={reload} />
  </section>;

  const analyticsTab = <section aria-label="Compliance analytics" aria-busy={loading} className="space-y-5">
    {loading && <p role="status" className="panel p-5">Loading Compliance analytics...</p>}
    {error && <p role="alert" className="panel p-5">{error} <button type="button" className="button-secondary" onClick={reload}>Retry</button></p>}
    {data && <CompliancePolicyOutcomes data={data} />}
    {data && <ComplianceAnalyticsPanels data={data} />}
    {data?.performance && <ComplianceRuleChart data={data} />}
    {data && <ComplianceDetailedStatistics data={data} />}
    <section className="panel com-records-link p-5" aria-labelledby="compliance-records-link-title">
      <div><h3 id="compliance-records-link-title" className="font-bold">Records</h3><p className="mt-1 text-sm">The saved records table lists every saved Compliance evaluation, one row per immutable snapshot. Search it by observation ID or filter it by evaluation state, then open a row to see evidence, original and reviewed outcomes, and to record a human review. It is not filtered by the work area and dates above.</p></div>
      <button type="button" className="button-secondary" onClick={openRecords}>Open saved records</button>
    </section>
  </section>;

  const recordsTab = <div className="space-y-5">
    {policyError && <p role="alert" className="panel p-4">Policy catalogue unavailable. {policyError} <button type="button" className="button-secondary" onClick={reload}>Retry</button></p>}
    {policies && <PolicyCatalogue policies={policies} />}
    {policies && <ComplianceManagementPanels role={role} policies={policies} onPolicySaved={reload} />}
  </div>;

  return <div className="com-01 mx-auto max-w-7xl space-y-6">
    <header className="com-01-heading"><div><div className="dash-kicker-row"><p className="page-kicker">Compliance Agent</p><DemoDataBadge /></div><h2 className="page-title">Compliance intelligence</h2><p className="page-description">The pilot monitors four PPE policies (C001 to C004): confirm work-area requirements and track human inspections.</p></div><a href="#compliance-operations" className="button-secondary" onClick={event => { event.preventDefault(); openWorkspace(); }}>Open evaluation workspace</a></header>
    <DashboardFilterDisclosure label="Compliance reporting filters" activeCount={[filters.work_area, filters.start, filters.end].filter(value => value !== undefined).length}><section className="panel flex flex-wrap items-end gap-3 p-4" aria-label="Compliance reporting filters"><label className="text-sm font-semibold">Work area<input className="auth-input mt-1 min-w-48" value={filters.work_area ?? ''} onChange={event => setFilters(current => ({ ...current, work_area: event.target.value || undefined }))} placeholder="All work areas" /></label><label className="text-sm font-semibold">From<input className="auth-input mt-1" type="date" value={filters.start?.slice(0, 10) ?? ''} onChange={event => setFilters(current => ({ ...current, start: event.target.value ? `${event.target.value}T00:00:00Z` : undefined }))} /></label><label className="text-sm font-semibold">To (exclusive)<input className="auth-input mt-1" type="date" value={filters.end?.slice(0, 10) ?? ''} onChange={event => setFilters(current => ({ ...current, end: event.target.value ? `${event.target.value}T00:00:00Z` : undefined }))} /></label><button type="button" className="button-secondary" onClick={() => setFilters({})}>Clear filters</button></section></DashboardFilterDisclosure>
    <ComplianceSummaryStrip data={data} loading={loading} error={error} />
    <PageTabs selectedId={tab} onSelectedIdChange={id => setTab(id as ComplianceTab)} tabs={[
      { id: 'analytics', label: 'Analytics', content: analyticsTab },
      { id: 'review', label: 'Review', content: reviewTab },
      { id: 'records', label: 'Records and policies', content: recordsTab },
    ]} />
  </div>;
}

function ScopeChart({ title, subtitle, data, children, scope, unit, population }: { title: string; subtitle: string; data: ChartDatum[]; children: (selected: string | null, select: (key: string | null) => void) => ReactNode; scope: string; unit: string; population: string }) {
  const [selected, setSelected] = useState<string | null>(null);
  return <div className="ledger com-01-chart-shell"><ChartFrame title={title} subtitle={subtitle} scopeText={scope} state="ready" data={data} unitLabel={unit} population={population} actions={selected && <button type="button" className="button-secondary" onClick={() => setSelected(null)}>Clear selection</button>}>{children(selected, setSelected)}</ChartFrame></div>;
}

/** The bordered statistics boxes, collapsed by default below the charts. Nothing is removed; it only starts closed. */
export function ComplianceDetailedStatistics({ data }: { data: ComplianceAnalytics }) {
  if (!data.performance) return null;
  return <details className="panel com-details">
    <summary className="com-details-summary">Detailed statistics</summary>
    <div className="com-details-body"><ComplianceStatisticsPanel statistics={data.performance} /></div>
  </details>;
}

export function ComplianceAnalyticsPanels({ data }: { data: ComplianceAnalytics }) {
  const scope = `Exact work area ${data.scope.work_area ?? 'all'}; observation start ${data.scope.start ?? 'unbounded'}; exclusive end ${data.scope.end ?? 'unbounded'}. Latest saved evaluation per observation.`;
  const outcomeData: ChartDatum[] = outcomes.map(key => ({ key, label: labels[key], value: data.supported_outcomes[key], tone: tones[key], tooltip: `${labels[key]}: ${data.supported_outcomes[key]} supported rule-result rows in latest saved evaluations; not observations or workers.` }));
  const coverageData: ChartDatum[] = [
    { key: 'evaluated', label: 'Evaluated', value: data.observations.evaluated, tone: 'low', tooltip: `${data.observations.evaluated} observations have a saved evaluation.` },
    { key: 'not_checked', label: 'Not Checked', value: data.observations.not_checked, tone: 'pending', tooltip: `${data.observations.not_checked} observations have no saved evaluation; not compliant.` },
  ];
  const reviewData: ChartDatum[] = [
    { key: 'unresolved', label: 'Unresolved supported results', value: data.supported_results.unresolved, tone: 'uncertain', tooltip: `${data.supported_results.unresolved} supported rule-result rows still need review.` },
    { key: 'history', label: 'Results with review history', value: data.supported_results.with_review_history, tone: 'low', tooltip: `${data.supported_results.with_review_history} supported rule-result rows have review history; this does not imply resolution.` },
    { key: 'unavailable', label: 'Unavailable supported results', value: data.supported_results.unavailable, tone: 'pending', tooltip: `${data.supported_results.unavailable} supported rule-result rows have unavailable data.` },
  ];
  const rate = data.compliance_rate;
  if (data.performance) {
    const statistics = data.performance;
    // Not checked uses the hatched pending tone so it is never read as Uncertain.
    const chart: ChartDatum[] = Object.entries(statistics.outcomes).map(([key, value]) => ({ key, value,
      label: ({ COMPLIANT: 'Compliant', NON_COMPLIANT: 'Non-compliant', UNCERTAIN: 'Needs verification', NOT_CHECKED: 'Not checked' } as Record<string, string>)[key],
      tone: key === 'COMPLIANT' ? 'low' : key === 'NON_COMPLIANT' ? 'critical' : key === 'NOT_CHECKED' ? 'pending' : 'uncertain',
      tooltip: `${value} current policy checks; N/A is separate and unresolved applicability cannot establish compliance.` }));
    return <section className="panel p-5 space-y-4" aria-label="Current saved Compliance statistics">
      <h3 className="font-bold">Current saved Compliance statistics</h3>
      <p>{data.observations.total} saved observations; {data.evaluations.latest} latest saved evaluations. Unsaved previews are separate. Unsupported legacy formats are excluded, not translated into current outcomes.</p>
      <p className="text-sm">All twelve policies in supported catalogue evaluations use effective human-reviewed outcomes. Counts are current policy checks, not unique policies or workers. {scope}</p>
      <ScopeChart title="Compliance outcomes" subtitle="Four separate effective statuses; N/A excluded" data={chart} scope={scope} unit="policy checks" population="Current supported saved policy results">{(selected, select) => <DonutChart data={chart} selectedKey={selected} onSelect={select} ariaLabel="Current Compliance outcome distribution" unitLabel="policy checks" population="Latest supported evaluations; N/A separate" emptyMessage="No current supported saved checks. Performance is not available." />}</ScopeChart>
    </section>;
  }
  return <>
    {data.observations.total === 0 ? <p role="status" className="panel p-5">No saved observations in this scope. Clear filters to check the wider dataset.</p> : data.evaluations.latest === 0 ? <p role="status" className="panel p-5">No saved Compliance evaluations in this scope. Not Checked is a workflow state, not an uncertain outcome.</p> : null}
    <div className="com-01-kpis" aria-label="Compliance key performance indicators">
      <Kpi icon={<ClipboardList />} label="Observations in scope" value={data.observations.total} unit="saved observations" />
      <Kpi icon={<ListChecks />} label="Latest evaluations" value={data.evaluations.latest} unit="one per evaluated observation" />
      <Kpi icon={<ShieldAlert />} label="Needs attention" value={data.supported_results.unresolved} unit="unresolved supported rule-result rows" />
      <Kpi icon={<ShieldCheck />} label="Verified applicable" value={data.supported_results.verified_applicable} unit="supported rule-result rows" />
    </div>
    <div className="com-01-chart-grid">
      <ScopeChart title="Effective outcomes" subtitle="Supported rule-result rows, not observations or workers" data={outcomeData} scope={scope} unit="rule-result rows" population="Latest supported saved evaluations">{(selected, select) => <DonutChart data={outcomeData} selectedKey={selected} onSelect={select} ariaLabel="Effective supported PPE outcomes" unitLabel="rule-result rows" population="Latest supported saved evaluations; excludes Not Checked and Not Applicable" emptyMessage="No supported outcomes in this scope." />}</ScopeChart>
      <section className="panel com-01-rate" aria-labelledby="rate-title"><div><p className="page-kicker">Verified applicable</p><h3 id="rate-title" className="font-bold">Assessed-result compliance rate</h3></div><div className="com-01-rate-body"><div className="com-01-rate-ring" role="img" aria-label={rate === null ? 'Compliance rate not calculable: denominator zero' : `Verified-applicable compliance rate ${rateLabel(rate)}`} style={{ background: `conic-gradient(var(--ss-jade) ${rate ?? 0}%, var(--ss-sage-highlight) 0)` }}><div><strong>{rateLabel(rate)}</strong><span>verified applicable</span></div></div><div><p className="com-01-rate-fraction">{data.compliance_rate_numerator} / {data.compliance_rate_denominator}</p><p className="text-sm">Compliant / (Compliant + Non-compliant) verified-applicable rule-result rows.</p><p className="mt-2 text-xs">{rateExclusions}</p></div></div><p className="text-xs">Verified-applicable uncertain: {data.applicable_outcomes.UNCERTAIN}; unknown applicability: {data.supported_results.unknown_applicability}; unsupported: {data.supported_results.unsupported}; not applicable: {data.supported_results.not_applicable}.</p></section>
    </div>
    <section className="panel com-01-rule-panel" aria-labelledby="rule-title"><header><p className="page-kicker">Supported automatic PPE rules</p><h3 id="rule-title" className="font-bold">Rule-wise comparison</h3><p className="text-sm">Effective outcome counts for C001 helmet, C003 high-visibility vest and C004 mask only. Each row is a rule-result population.</p></header><div className="com-01-rules">{Object.entries(ruleLabels).map(([id, label]) => { const rule = data.rules[id]; if (!rule) return <p key={id} role="status">{id} data unavailable.</p>; const chartData: ChartDatum[] = outcomes.map(key => ({ key, label: labels[key], value: rule[key], tone: tones[key], tooltip: `${id} ${label}: ${rule[key]} ${labels[key].toLowerCase()} supported rule-result rows; verified applicable ${rule.verified_applicable}, unknown applicability ${rule.unknown_applicability}, not applicable ${rule.not_applicable}, unavailable ${rule.unavailable}.` })); return <div key={id} className="com-01-rule"><h4>{id} - {label}</h4><ScopeChart title={`${id} outcomes`} subtitle={`${rule.total} supported rule-result rows; ${rule.unresolved} unresolved`} data={chartData} scope={scope} unit="rule-result rows" population={`${id} in latest supported saved evaluations`}>{(selected, select) => <StackedBar data={chartData} selectedKey={selected} onSelect={select} ariaLabel={`${id} effective outcome distribution`} unitLabel="rule-result rows" population={`${id} in latest supported saved evaluations`} emptyMessage="No effective outcomes for this rule." />}</ScopeChart></div>; })}</div></section>
    <div className="com-01-chart-grid com-01-lower">
      <ScopeChart title="Evaluation coverage" subtitle="Mutually exclusive observation states" data={coverageData} scope={scope} unit="observations" population="All saved observations in scope">{(selected, select) => <StackedBar data={coverageData} selectedKey={selected} onSelect={select} ariaLabel="Observation evaluation coverage" unitLabel="observations" population="All saved observations in scope" emptyMessage="No observations in scope." />}</ScopeChart>
      <ScopeChart title="Review and availability" subtitle="History does not imply resolution. Categories can overlap" data={reviewData} scope={scope} unit="rule-result rows" population="Supported results in latest saved evaluations">{(selected, select) => <HBarChart data={reviewData} selectedKey={selected} onSelect={select} ariaLabel="Review and availability counts" unitLabel="rule-result rows" population="Supported results in latest saved evaluations" emptyMessage="No supported results in scope." />}</ScopeChart>
    </div>

  </>;
}

function Kpi({ icon, label, value, unit }: { icon: ReactNode; label: string; value: number; unit: string }) {
  return <article className="panel com-01-kpi"><span aria-hidden="true" className="com-01-kpi-icon">{icon}</span><h3>{label}</h3><strong>{value.toLocaleString()}</strong><p>{unit}</p></article>;
}
