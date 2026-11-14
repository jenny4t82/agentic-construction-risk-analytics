import { useEffect, useState } from 'react';
import { Activity, AlertTriangle, ArrowUpRight, CheckCircle2, FileText, MapPinned, RefreshCw, Repeat2, ShieldAlert, TrendingUp } from 'lucide-react';
import { fetchAlerts, fetchZoneAnalytics } from '../api/client';
import type { AlertDetailResponse, SafetyAnalyticsResponse } from '../types';
import { formatHazardType } from '../utils/formatters';

type WorkspaceRoute = 'analysis' | 'incidents' | 'alerts' | 'zones' | 'recurrence' | 'reports';
const bandColors: Record<string, string> = { Critical: 'bg-rose-600', High: 'bg-orange-500', Moderate: 'bg-amber-500', Low: 'bg-emerald-600', pending: 'bg-slate-400' };
const formatTime = (value: string) => new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }).format(new Date(value));

export function OverviewPage({ onNavigate }: { onNavigate: (section: WorkspaceRoute) => void }) {
  const [analytics, setAnalytics] = useState<SafetyAnalyticsResponse | null>(null);
  const [alerts, setAlerts] = useState<AlertDetailResponse[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [zoneData, alertData] = await Promise.all([fetchZoneAnalytics(), fetchAlerts()]);
      setAnalytics(zoneData);
      setAlerts(alertData.slice(0, 5));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to load workspace data');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { void load(); }, []);
  const distribution = analytics ? Object.entries(analytics.risk_level_distribution) : [];
  const findingTotal = analytics?.total_violations ?? 0;
  const highestArea = analytics?.highest_violation_area;

  return <div className="space-y-6 sm:space-y-7">
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div><p className="page-kicker text-teal-700">Safety overview</p><h2 className="page-title text-slate-900">Recorded safety activity</h2><p className="page-description text-slate-600">A current view of persisted observations, supported PPE findings, finding-level risk, and individual alert review.</p></div>
      <button type="button" onClick={() => void load()} disabled={loading} className="button-secondary"><RefreshCw size={16} className={loading ? 'animate-spin' : ''} aria-hidden="true" /> Refresh</button>
    </header>

    {error && <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">{error}</div>}
    {loading && !analytics && <div role="status" className="panel p-6 text-sm text-slate-600">Loading current safety activity…</div>}

    <section aria-label="Safety activity summary" aria-busy={loading} className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <Metric icon={ShieldAlert} label="Supported PPE findings" value={analytics?.total_violations ?? '—'} detail="Detected-hazard rows; not unique observations" tone="teal" />
      <Metric icon={Activity} label="Unique observations" value={analytics?.unique_observation_count ?? '—'} detail="Distinct persisted observation IDs" tone="blue" />
      <Metric icon={AlertTriangle} label="Individual alerts" value={analytics?.individual_alert_count ?? '—'} detail={analytics ? `${analytics.unresolved_alert_count} unresolved (Open + Acknowledged) · ${analytics.resolved_alert_count} resolved` : 'Counts refer to alert records'} tone="orange" />
      <Metric icon={CheckCircle2} label="Safety cases" value={analytics?.safety_case_count ?? '—'} detail="Unique observations with one or more alert records" tone="green" />
    </section>

    <section aria-labelledby="overview-shortcuts-title" className="panel p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3"><div><h3 id="overview-shortcuts-title" className="text-base font-bold text-slate-900">Investigation workspace</h3><p className="mt-1 text-sm text-slate-600">Continue from the recorded observation through review, analytics, and reporting.</p></div><ArrowUpRight className="text-teal-700" size={20} aria-hidden="true" /></div>
      <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6">
        <Shortcut icon={TrendingUp} label="AI Safety Analysis" onClick={() => onNavigate('analysis')} />
        <Shortcut icon={ShieldAlert} label="Safety Incidents" onClick={() => onNavigate('incidents')} />
        <Shortcut icon={AlertTriangle} label="Safety Cases" onClick={() => onNavigate('alerts')} />
        <Shortcut icon={MapPinned} label="Zone Analytics" onClick={() => onNavigate('zones')} />
        <Shortcut icon={Repeat2} label="Recurrence" onClick={() => onNavigate('recurrence')} />
        <Shortcut icon={FileText} label="Safety Reports" onClick={() => onNavigate('reports')} />
      </div>
    </section>

    <div className="grid grid-cols-1 gap-5 xl:grid-cols-[1.2fr_.8fr]">
      <section className="panel overflow-hidden" aria-labelledby="finding-risk-title">
        <div className="panel-heading"><div><h3 id="finding-risk-title">Latest finding risk distribution</h3><p>Unit: supported PPE finding rows, classified by their latest assessment. This is distinct from overall observation risk.</p></div><TrendingUp className="shrink-0 text-teal-700" size={20} aria-hidden="true" /></div>
        {!analytics && !loading ? <div className="p-6"><Empty text="Risk distribution is unavailable." /></div> : distribution.length === 0 ? <div className="p-6"><Empty text="No finding risk data is available yet." /></div> : <div className="space-y-4 p-5 sm:p-6">{distribution.map(([level, count]) => <div key={level} role="img" aria-label={`${level} risk: ${count} of ${findingTotal} supported findings`}><div className="mb-1.5 flex justify-between gap-3 text-sm"><span className="font-semibold text-slate-700">{level === 'pending' ? 'Pending' : `${level} risk`}</span><span className="font-bold tabular-nums text-slate-900">{count}</span></div><div className="h-2.5 overflow-hidden rounded-full bg-slate-100" aria-hidden="true"><div className={`h-full rounded-full ${bandColors[level] ?? 'bg-teal-700'}`} style={{ width: `${findingTotal ? Math.max(count / findingTotal * 100, count ? 3 : 0) : 0}%` }} /></div></div>)}</div>}
      </section>

      <section className="panel overflow-hidden" aria-labelledby="area-frequency-title">
        <div className="panel-heading"><div><h3 id="area-frequency-title">Work-area finding frequency</h3><p>Areas are ranked by supported finding rows, not risk severity.</p></div><button type="button" onClick={() => onNavigate('zones')} className="rounded-lg p-2 text-teal-800 hover:bg-teal-50 focus-visible:outline-2" aria-label="Open Zone Analytics"><ArrowUpRight size={19} aria-hidden="true" /></button></div>
        <div className="p-5 sm:p-6">{highestArea ? <><p className="break-words text-2xl font-bold leading-tight text-slate-900">{highestArea.work_area}</p><p className="mt-2 text-sm text-slate-600">{highestArea.violation_count} supported finding rows</p><div className="mt-5 flex flex-wrap justify-between gap-2 border-t border-slate-100 pt-4 text-sm"><span className="text-slate-600">Fewest recorded findings</span><span className="break-words font-semibold text-slate-900">{analytics?.lowest_violation_area?.work_area ?? '—'}</span></div></> : <Empty text="No named work-area findings are available." />}</div>
      </section>
    </div>

    <section className="panel overflow-hidden" aria-labelledby="recent-alerts-title">
      <div className="panel-heading"><div><h3 id="recent-alerts-title">Recent individual alerts</h3><p>Persisted alert records and their lifecycle status. Alert records may share a Safety Case.</p></div><button type="button" onClick={() => onNavigate('alerts')} className="text-sm font-bold text-teal-800 underline-offset-4 hover:underline">View Safety Cases</button></div>
      <div className="divide-y divide-slate-100">{alerts.length === 0 ? <div className="p-8"><Empty text={loading ? 'Loading recent alerts…' : 'No alerts are available in the current records.'} /></div> : alerts.map((alert) => <div key={alert.alert_id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6"><div className="flex min-w-0 items-center gap-3"><div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-rose-50 text-rose-700"><AlertTriangle size={17} aria-hidden="true" /></div><div className="min-w-0"><p className="truncate text-sm font-bold capitalize text-slate-900">{formatHazardType(alert.alert_type)}</p><p className="mt-1 text-xs text-slate-600">{alert.observation.work_area || 'Unspecified area'} <span aria-hidden="true">·</span> {formatTime(alert.created_at)}</p></div></div><span className={`status-badge ${alert.status === 'resolved' ? 'status-green' : alert.status === 'open' ? 'status-red' : 'status-amber'}`}>{alert.status}</span></div>)}</div>
    </section>
  </div>;
}

function Metric({ icon: Icon, label, value, detail, tone }: { icon: typeof ShieldAlert; label: string; value: string | number; detail: string; tone: string }) {
  return <article className="panel min-w-0 p-4 sm:p-5"><div className="flex min-h-11 items-start justify-between gap-2"><span className="text-sm font-semibold leading-5 text-slate-600">{label}</span><div className={`metric-icon metric-${tone}`} aria-hidden="true"><Icon size={17} /></div></div><p className="mt-3 break-words text-2xl font-bold leading-tight text-slate-900" title={String(value)}>{value}</p><p className="mt-2 text-xs leading-5 text-slate-600">{detail}</p></article>;
}

function Shortcut({ icon: Icon, label, onClick }: { icon: typeof ShieldAlert; label: string; onClick: () => void }) {
  return <button type="button" onClick={onClick} className="flex min-h-12 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-left text-xs font-semibold leading-4 text-slate-700 transition-colors hover:border-teal-300 hover:bg-teal-50 hover:text-teal-900 focus-visible:ring-2 focus-visible:ring-teal-700 sm:text-sm"><Icon size={16} className="shrink-0 text-teal-800" aria-hidden="true" /><span>{label}</span></button>;
}

function Empty({ text }: { text: string }) { return <p role="status" className="text-sm leading-6 text-slate-600">{text}</p>; }
