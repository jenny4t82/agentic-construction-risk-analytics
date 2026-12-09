import { useEffect, useState } from 'react';
import { categoryLabel, fetchAdminFeedback, feedbackCategories, feedbackTargets, targetLabel, type AdminFeedbackSummary } from '../api/feedback';
import type { ChartDatum } from '../utils/ledger/tones';
import { ChartFrame, DonutChart, HBarChart } from './ledger';

const categoryTones = { satisfied: 'low', area_to_improve: 'moderate', not_satisfied: 'high', problem_not_addressed: 'critical' } as const;
export type FeedbackLoad = { state: 'loading' } | { state: 'error'; message: string } | { state: 'ready'; data: AdminFeedbackSummary };

/** Loads the admin-only feedback summary. A failure reads "unavailable", never zero. */
export function AdminFeedbackPanel() {
  const [load, setLoad] = useState<FeedbackLoad>({ state: 'loading' });
  useEffect(() => {
    let active = true;
    fetchAdminFeedback()
      .then(data => { if (active) setLoad({ state: 'ready', data }); })
      .catch(reason => { if (active) setLoad({ state: 'error', message: reason instanceof Error ? reason.message : 'Feedback summary unavailable.' }); });
    return () => { active = false; };
  }, []);
  return <AdminFeedbackView load={load} />;
}

export function feedbackCharts(data: AdminFeedbackSummary) {
  const byCategory: ChartDatum[] = feedbackCategories.map(item => ({ key: item.id, label: item.label, value: data.by_category[item.id], tone: categoryTones[item.id],
    tooltip: `${data.by_category[item.id]} feedback entries marked "${item.label}".` }));
  const byTarget: ChartDatum[] = feedbackTargets.map(item => ({ key: item.id, label: item.label, value: data.by_target[item.id], tone: 'neutral' as const,
    tooltip: `${data.by_target[item.id]} feedback entries about ${item.label}.` }));
  const byDay: ChartDatum[] = data.by_day.map(item => ({ key: item.day, label: item.day, value: item.count, tone: 'neutral' as const,
    tooltip: `${item.count} feedback entries on ${item.day} (UTC).` }));
  return { byCategory, byTarget, byDay };
}

export function AdminFeedbackView({ load }: { load: FeedbackLoad }) {
  const [categorySelection, setCategorySelection] = useState<string | null>(null);
  const [targetSelection, setTargetSelection] = useState<string | null>(null);
  const [daySelection, setDaySelection] = useState<string | null>(null);
  const frameState = load.state === 'loading' ? 'loading' as const : load.state === 'error' ? 'unavailable' as const : 'ready' as const;
  const charts = load.state === 'ready' ? feedbackCharts(load.data) : null;
  const total = load.state === 'ready' ? load.data.total : null;
  const dayWindow = load.state === 'ready' ? load.data.day_window_days : 30;
  return <section className="adm-feedback space-y-4" aria-labelledby="adm-feedback-title" aria-busy={load.state === 'loading'}>
    <header>
      <h3 id="adm-feedback-title" className="adm-section-title">User feedback</h3>
      <p className="adm-note">{load.state === 'error' ? `Feedback unavailable, so nothing is shown here (not 0). ${load.message}`
        : total === null ? 'Loading feedback...' : total === 0 ? 'No feedback yet.' : `${total} feedback entries in total. Each entry is one user's rating of one page.`}</p>
    </header>
    <div className="adm-charts">
      <div className="ledger">
        <ChartFrame title="Feedback by category" scopeText="All feedback entries." state={frameState} data={charts?.byCategory ?? []} unitLabel="entries" population="All feedback">
          {charts && <DonutChart data={charts.byCategory} selectedKey={categorySelection} onSelect={setCategorySelection} semanticColors
            ariaLabel="Feedback by category" unitLabel="entries" population="All feedback" emptyMessage="No feedback yet." />}
        </ChartFrame>
      </div>
      <div className="ledger">
        <ChartFrame title="Feedback by agent or page" scopeText="All feedback entries." state={frameState} data={charts?.byTarget ?? []} unitLabel="entries" population="All feedback">
          {charts && <HBarChart data={charts.byTarget} selectedKey={targetSelection} onSelect={setTargetSelection}
            ariaLabel="Feedback by agent or page" unitLabel="entries" population="All feedback" emptyMessage="No feedback yet." />}
        </ChartFrame>
      </div>
      <div className="ledger">
        <ChartFrame title="Feedback by day" subtitle={`Last ${dayWindow} days, UTC. Only days with feedback are listed.`} scopeText={`Feedback from the last ${dayWindow} days.`}
          state={frameState} data={charts?.byDay ?? []} unitLabel="entries" population={`Last ${dayWindow} days`}>
          {charts && (charts.byDay.length === 0 ? <p className="ledger-hatch">No feedback in the last {dayWindow} days.</p>
            : <HBarChart data={charts.byDay} selectedKey={daySelection} onSelect={setDaySelection}
              ariaLabel="Feedback by day" unitLabel="entries" population={`Last ${dayWindow} days`} emptyMessage="No feedback in this period." />)}
        </ChartFrame>
      </div>
    </div>
    <div className="adm-recent">
      <h4 className="adm-agent-title">Most recent comments (newest first)</h4>
      {load.state !== 'ready' ? <p className="adm-note">{load.state === 'loading' ? 'Loading...' : 'Not available.'}</p>
        : load.data.recent.length === 0 ? <p className="adm-note">No feedback yet.</p>
        : <ol className="adm-recent-list">{load.data.recent.map(entry => <li key={entry.feedback_id}>
          <p className="adm-recent-meta"><strong>{categoryLabel(entry.category)}</strong> · {targetLabel(entry.target)} · {entry.created_at.slice(0, 16).replace('T', ' ')} UTC · user {entry.user_id}</p>
          <p>{entry.comment ?? <span className="adm-note">No comment.</span>}</p>
        </li>)}</ol>}
    </div>
  </section>;
}
