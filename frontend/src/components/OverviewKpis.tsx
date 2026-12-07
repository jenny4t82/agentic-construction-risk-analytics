import { ClipboardList, HardHat, ScanSearch, Bell, FolderCheck } from 'lucide-react';
import type { ObservationQueryResponse, SafetyAnalyticsResponse } from '../types';
import type { OverviewResource } from '../hooks/useOverviewResource';
import { scopeAnalytics, type OverviewScope } from '../utils/overviewDashboard';
import { ErrorState, SkeletonBlock } from './ledger';
export function OverviewKpis({ analytics, observations, scope, onExplore, onRetry }: {
  analytics: OverviewResource<SafetyAnalyticsResponse>;
  observations: OverviewResource<ObservationQueryResponse>;
  scope: OverviewScope;
  onExplore: (id: string) => void;
  onRetry: (id: string) => void;
}) {
  const data = scopeAnalytics(analytics.data, scope.workArea);
  const definitions = [
    { id: 'observations', label: 'Saved observations', value: observations.data?.total, unit: 'saved observation records', resource: observations },
    { id: 'findings', label: 'Supported PPE findings', value: data?.findingCount, unit: 'supported finding rows', resource: analytics },
    { id: 'supported', label: 'Observations with supported findings', value: data?.observationCount, unit: 'distinct observations', resource: analytics },
    { id: 'alerts', label: 'Individual alerts', value: data?.alertCount, unit: 'saved alert records', resource: analytics },
    { id: 'cases', label: 'Safety Cases', value: data?.cases, unit: 'observations associated with alerts', resource: analytics },
  ];
  const icons = [ClipboardList, HardHat, ScanSearch, Bell, FolderCheck];
  return <section className="overview-kpis" aria-label="Saved Safety populations">{definitions.map((m, index) => {
    const Icon = icons[index];
    return <article key={m.id} className="ledger-panel ledger-kpi" aria-busy={m.resource.loading}>
      <Icon className="overview-kpi-icon" size={23} aria-hidden="true" />
      <h3>{m.label}</h3>
      <div className="ledger-kpi-number">
        {m.resource.loading ? <SkeletonBlock /> : m.resource.error
          ? <ErrorState message={"Unavailable: " + m.resource.error} onRetry={() => onRetry(m.id)} />
          : m.value == null ? "Unavailable" : m.value}
      </div>
      <p className="ledger-secondary">{m.unit}</p>
      {m.id === "alerts" && data && <p className="ledger-secondary">{data.unresolved} unresolved; {data.statuses.resolved} resolved</p>}
      <button type="button" onClick={() => onExplore(m.id)}>Explore</button>
    </article>;
  })}</section>;
}
