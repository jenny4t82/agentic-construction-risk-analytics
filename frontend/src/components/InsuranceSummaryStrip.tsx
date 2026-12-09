import type { InsuranceAnalytics } from '../types';
import { amountLabel, countLabel, insuranceCountTiles, insuranceMoneyLines } from '../utils/insuranceSummary';

/** Headline counts above the tabs. Missing data reads "Not available", never 0. Money stays per currency and basis. */
export function InsuranceSummaryStrip({ data, loading, error }: { data: InsuranceAnalytics | null; loading: boolean; error: string | null }) {
  const tiles = insuranceCountTiles(data);
  const money = insuranceMoneyLines(data);
  const scope = data ? `Work area: ${data.scope.work_area ?? 'all'}. Incidents created from ${data.scope.start?.slice(0, 10) ?? 'any date'} to before ${data.scope.end?.slice(0, 10) ?? 'any date'}.` : null;
  return <section className="ins-summary" aria-labelledby="ins-summary-title" aria-busy={loading}>
    <header className="ins-summary-header">
      <h3 id="ins-summary-title">Incident and assessment summary</h3>
      <p>Counts of saved incidents and saved assessments. No claim, payout, coverage or liability decision is made.{scope && <> {scope}</>}</p>
    </header>
    {error && <p className="ins-summary-note" role="status">Analytics unavailable, so these figures are not shown. No zero has been inferred.</p>}
    <dl className="ins-summary-tiles">
      {tiles.map(tile => <div key={tile.key} className="ins-summary-tile">
        <dt>{tile.label}</dt>
        <dd className={tile.value === null ? 'ins-summary-value is-missing' : 'ins-summary-value'}>{loading ? 'Loading...' : countLabel(tile.value)}</dd>
        <dd className="ins-summary-counts">{tile.counts}</dd>
      </div>)}
      <div className="ins-summary-tile ins-summary-money">
        <dt>Saved financial figures by currency</dt>
        {loading ? <dd className="ins-summary-value is-missing">Loading...</dd>
          : money === null || money.length === 0 ? <dd className="ins-summary-value is-missing">Not available</dd>
          : <dd><ul className="ins-summary-money-list">{money.map(line => <li key={line.key}>
            <strong>{line.currency} - {line.basis}</strong>
            <span>Complete-exposure total: <b className="tabular-nums">{amountLabel(line.completeExposureTotal)}</b> ({line.completeContributors} of {line.assessedIncidents} incidents)</span>
            <span>Known-component subtotal: <b className="tabular-nums">{amountLabel(line.knownComponentSubtotal)}</b> ({line.subtotalContributors} of {line.assessedIncidents} incidents)</span>
          </li>)}</ul></dd>}
        <dd className="ins-summary-counts">One line per currency and basis. Never added across currencies, never converted. Not a payout.</dd>
      </div>
    </dl>
  </section>;
}
