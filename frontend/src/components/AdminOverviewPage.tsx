import { useEffect, useState, type ReactNode } from 'react';
import { fetchComplianceAnalytics, fetchComplianceOverview, fetchInsuranceAnalytics, fetchSafetyCases, fetchZoneAnalytics, queryObservations } from '../api/client';
import type { ChartDatum } from '../utils/ledger/tones';
import { adminTiles, alertStatusChart, complianceStatusChart, findingRiskChart, notRecordedItems, observationBandChart, tileValueLabel, workAreaFindingChart, type AdminAgent, type AdminSourceKey, type AdminSources } from '../utils/adminOverview';
import { ComplianceAnalyticsPanels, ComplianceDetailedStatistics } from './ComplianceDashboardPage';
import { ComplianceRuleChart } from './ComplianceRuleChart';
import { InsuranceAnalyticsPanels } from './InsuranceDashboardPage';
import { ChartFrame, DonutChart, HBarChart, StackedBar } from './ledger';

const emptySources: AdminSources = { observations: null, cases: null, zones: null, complianceAnalytics: null, complianceOverview: null, insurance: null };
const agents: AdminAgent[] = ['Safety Agent', 'Compliance Agent', 'Insurance Agent', 'Reporting Agent'];

/**
 * The six read-only requests this page makes on load (the feedback panel adds one more: 7 in total).
 * They start together and each settles on its own, so one failure never blanks the page.
 */
export const adminLoaders: { [K in AdminSourceKey]: () => Promise<NonNullable<AdminSources[K]>> } = {
  observations: () => queryObservations({ limit: 1 }),
  cases: () => fetchSafetyCases({ limit: 1 }),
  zones: () => fetchZoneAnalytics(),
  complianceAnalytics: () => fetchComplianceAnalytics(),
  complianceOverview: () => fetchComplianceOverview(),
  insurance: () => fetchInsuranceAnalytics(),
};
const sourceKeys = Object.keys(adminLoaders) as AdminSourceKey[];
type LoadingState = boolean | Partial<Record<AdminSourceKey, boolean>>;

/** Read-only administrator overview: aggregates only, no records, images or links into records. */
export function AdminOverviewPage({ feedback }: { feedback?: ReactNode }) {
  const [sources, setSources] = useState<AdminSources>(emptySources);
  const [loading, setLoading] = useState<Partial<Record<AdminSourceKey, boolean>>>(() => Object.fromEntries(sourceKeys.map(key => [key, true])));
  useEffect(() => {
    let active = true;
    for (const key of sourceKeys) {
      // A failed source stays null and reads "Not available", never 0.
      void (adminLoaders[key]() as Promise<unknown>).then(value => value, () => null).then(value => {
        if (!active) return;
        setSources(current => ({ ...current, [key]: value }));
        setLoading(current => ({ ...current, [key]: false }));
      });
    }
    return () => { active = false; };
  }, []);
  return <AdminOverviewView sources={sources} loading={loading} feedback={feedback} />;
}

function AdminChart({ title, subtitle, scope, state, data, unit, population, kind = 'bar', emptyMessage }: {
  title: string; subtitle: string; scope: string; state: 'loading' | 'unavailable' | 'ready'; data: ChartDatum[] | null;
  unit: string; population: string; kind?: 'bar' | 'donut' | 'stacked'; emptyMessage: string;
}) {
  const [selected, setSelected] = useState<string | null>(null);
  const props = { data: data ?? [], selectedKey: selected, onSelect: setSelected, ariaLabel: title, unitLabel: unit, population, emptyMessage, semanticColors: true };
  return <div className="ledger">
    <ChartFrame title={title} subtitle={subtitle} scopeText={scope} state={state} data={data ?? []} unitLabel={unit} population={population}>
      {data && (kind === 'donut' ? <DonutChart {...props} /> : kind === 'stacked' ? <StackedBar {...props} /> : <HBarChart {...props} />)}
    </ChartFrame>
  </div>;
}

function Unavailable({ what }: { what: string }) {
  return <p role="status" className="panel adm-unavailable p-5">{what}: Not available. The request failed, so no figures are shown (not 0).</p>;
}

export function AdminOverviewView({ sources, loading, feedback }: { sources: AdminSources; loading: LoadingState; feedback?: ReactNode }) {
  const isLoading = (key: AdminSourceKey) => typeof loading === 'boolean' ? loading : loading[key] ?? false;
  const state = (key: AdminSourceKey, data: unknown) => isLoading(key) ? 'loading' as const : data === null ? 'unavailable' as const : 'ready' as const;
  const tiles = adminTiles(sources);
  const compliance = complianceStatusChart(sources.complianceAnalytics);
  const bands = observationBandChart(sources.observations);
  const areas = workAreaFindingChart(sources.zones);
  const findingRisk = findingRiskChart(sources.zones);
  const alerts = alertStatusChart(sources.zones);
  const allScope = 'All work areas; all time.';
  const empty = (what: string) => `No ${what} recorded yet. This is a recorded count, not missing data.`;

  const charts: Record<AdminAgent, ReactNode> = {
    'Safety Agent': <div className="adm-charts">
      <AdminChart title="Observations by risk band" subtitle="An observation is counted in each band where it has a finding, so bars can add up to more than the total. Pending is not Low."
        scope={allScope} state={state('observations', bands)} data={bands} unit="observations" population="Saved observations" emptyMessage={empty('observations')} />
      <AdminChart title="Findings by work area" subtitle="Supported findings in each work area. Findings, not observations, alerts or injuries."
        scope={allScope} state={state('zones', areas)} data={areas} unit="findings" population="Supported findings" emptyMessage={empty('findings')} />
      <AdminChart title="Finding risk level distribution" subtitle="Stored risk level of each supported finding. Pending assessment is not Low."
        scope={allScope} state={state('zones', findingRisk)} data={findingRisk} unit="findings" population="Supported findings" kind="donut" emptyMessage={empty('findings')} />
      <AdminChart title="Alerts by status" subtitle="Each alert is counted once, in its current state. Alerts, not Safety Cases or observations."
        scope="All recorded alerts." state={state('zones', alerts)} data={alerts} unit="alerts" population="All alerts" emptyMessage={empty('alerts')} />
    </div>,
    'Compliance Agent': <div className="space-y-4">
      <AdminChart title="Compliance policy checks by status" subtitle="Policy checks in each observation's latest saved evaluation. Uncertain and Not checked are not compliant."
        scope="All observations; latest saved evaluation per observation." state={state('complianceAnalytics', compliance)} data={compliance?.data ?? null}
        unit="policy checks" population="Latest saved evaluations" kind="stacked" emptyMessage={empty('policy checks')} />
      {compliance && <p className="adm-note">Not applicable (N/A) checks are excluded from this chart: {compliance.notApplicable === null ? 'count not available' : compliance.notApplicable}.</p>}
      {isLoading('complianceAnalytics') ? <p role="status" className="panel p-5">Loading Compliance analytics...</p>
        : sources.complianceAnalytics === null ? <Unavailable what="Compliance analytics" />
        : <>
          <ComplianceAnalyticsPanels data={sources.complianceAnalytics} />
          {sources.complianceAnalytics.performance && <ComplianceRuleChart data={sources.complianceAnalytics} />}
          <ComplianceDetailedStatistics data={sources.complianceAnalytics} />
        </>}
    </div>,
    'Insurance Agent': isLoading('insurance') ? <p role="status" className="panel p-5">Loading Insurance analytics...</p>
      : sources.insurance === null ? <Unavailable what="Insurance analytics" />
      : sources.insurance.incidents?.total === 0 ? <p role="status" className="panel p-5">No incidents in scope. This is a recorded count, not missing data.</p>
      : <div className="space-y-5">
        <p className="adm-note">Money figures are hypothetical saved estimates, not payouts. Each currency is shown separately and never added together.</p>
        <InsuranceAnalyticsPanels data={sources.insurance} />
      </div>,
    'Reporting Agent': <p className="adm-note">Not recorded yet. Report runs are not stored anywhere, so there is nothing to chart.</p>,
  };

  return <div className="adm-page space-y-6">
    <header>
      <p className="page-kicker">Administration</p>
      <h2 className="page-title">Admin overview</h2>
      <p className="page-description">Aggregates for the whole system, grouped by agent. Read-only: no records, images or individual cases are shown here. A figure that could not be loaded reads "Not available", never 0.</p>
    </header>

    {agents.map(agent => {
      const id = `adm-${agent.split(' ')[0].toLowerCase()}-title`;
      return <section key={agent} className="adm-agent-section" aria-labelledby={id}>
        <h3 id={id} className="adm-section-title">{agent}</h3>
        <dl className="adm-tiles">{tiles.filter(tile => tile.agent === agent).map(tile => <div key={tile.key} className="adm-tile">
          <dt>{tile.label}</dt>
          <dd className={tile.value === null ? 'adm-value is-missing' : 'adm-value'}>{tile.source && isLoading(tile.source) ? 'Loading...' : tileValueLabel(tile)}</dd>
          <dd className="adm-counts">{tile.counts}</dd>
        </div>)}</dl>
        {charts[agent]}
      </section>;
    })}

    {feedback}

    <section className="adm-not-recorded" aria-labelledby="adm-not-recorded-title">
      <h3 id="adm-not-recorded-title" className="adm-section-title">Not recorded yet</h3>
      <p className="adm-note">These are not stored by the system today, so no number is shown for them.</p>
      <ul>{notRecordedItems.map(item => <li key={item.key}><strong>{item.label}:</strong> Not recorded yet. {item.reason}</li>)}</ul>
    </section>
  </div>;
}
