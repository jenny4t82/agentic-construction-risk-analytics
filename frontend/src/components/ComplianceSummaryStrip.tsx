import type { ComplianceAnalytics } from '../types';
import { toneStyle } from '../utils/ledger/tones';
import { complianceSummary, summaryValueLabel } from '../utils/complianceSummary';

/** Headline counts above the tabs. Missing data reads "Not available", never 0. */
export function ComplianceSummaryStrip({ data, loading, error }: { data: ComplianceAnalytics | null; loading: boolean; error: string | null }) {
  const tiles = complianceSummary(data);
  const scope = data ? `Work area: ${data.scope.work_area ?? 'all'}. Observations from ${data.scope.start?.slice(0, 10) ?? 'any date'} to before ${data.scope.end?.slice(0, 10) ?? 'any date'}.` : null;
  return <section className="com-summary" aria-labelledby="com-summary-title" aria-busy={loading}>
    <header className="com-summary-header">
      <h3 id="com-summary-title">Policy check status</h3>
      <p>Counts are policy checks (one per policy in each observation's latest saved evaluation), not observations, findings, alerts or workers. N/A checks are excluded.{scope && <> {scope}</>}</p>
    </header>
    {error && <p className="com-summary-note" role="status">Analytics unavailable, so these counts are not shown. No zero has been inferred.</p>}
    {!loading && !error && data && !data.performance && <p className="com-summary-note" role="status">This analytics response has no policy-check statistics, so these counts are not available.</p>}
    <dl className="com-summary-tiles">
      {tiles.map(tile => <div key={tile.key} className="com-summary-tile" data-status={tile.key}>
        <dt><span className="com-summary-swatch" style={toneStyle(tile.tone)} aria-hidden="true" />{tile.label}</dt>
        <dd className={tile.value === null ? 'com-summary-value is-missing' : 'com-summary-value'}>{loading ? 'Loading...' : summaryValueLabel(tile.value)}</dd>
        <dd className="com-summary-counts">{tile.counts}</dd>
      </div>)}
    </dl>
  </section>;
}
