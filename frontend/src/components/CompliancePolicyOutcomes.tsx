import { useState } from 'react';
import type { ComplianceAnalytics } from '../types';
import type { ChartDatum } from '../utils/ledger/tones';
import { toneStyle } from '../utils/ledger/tones';
import { policyOutcomeBreakdown } from '../utils/complianceSummary';
import { StackedBar } from './ledger';

const shareLabel = (share: number) => `${share.toLocaleString(undefined, { maximumFractionDigits: 1 })}%`;

/** "Saved policy outcomes": rate, one stacked bar of the four statuses, four tiles and N/A outside the bar. */
export function CompliancePolicyOutcomes({ data }: { data: ComplianceAnalytics }) {
  const [selected, setSelected] = useState<string | null>(null);
  const breakdown = policyOutcomeBreakdown(data);
  if (!breakdown) return <section className="panel p-5" aria-label="Saved policy outcomes">
    <h3 className="font-bold">Saved policy outcomes</h3>
    <p role="status" className="com-outcomes-muted">Not available. The analytics response has no usable policy-check statistics, so no counts are shown (not 0).</p>
  </section>;
  const { rate, rateNumerator, rateDenominator, segments, barTotal, notApplicable } = breakdown;
  const chart: ChartDatum[] = segments.map(segment => ({ key: segment.key, label: segment.label, value: segment.value, tone: segment.tone, hatched: segment.hatched,
    tooltip: `${segment.label}: ${segment.value.toLocaleString()} policy checks, ${shareLabel(segment.share)} of ${barTotal.toLocaleString()}.${segment.notCompliant ? ' Not compliant.' : ''} N/A is excluded.` }));
  return <section className="panel com-outcomes p-5" aria-labelledby="com-outcomes-title">
    <header>
      <h3 id="com-outcomes-title" className="font-bold">Saved policy outcomes</h3>
      <p className="com-outcomes-muted">Policy checks in each observation's latest saved evaluation, not observations.</p>
    </header>
    <div className="com-outcomes-rate">
      <p className="com-outcomes-rate-label">Compliance rate</p>
      <p className="com-outcomes-rate-value">{rate === null ? 'Not available' : `${rate}%`}</p>
      <p className="com-outcomes-muted">
        {rate === null
          ? 'No applicable checks are resolved yet (Compliant + Non-compliant is 0), so there is no rate.'
          : `Compliant ÷ resolved applicable checks (Compliant + Non-compliant): ${rateNumerator.toLocaleString()} of ${rateDenominator.toLocaleString()}.`}
        {' '}Needs verification, Not checked and N/A never count as compliant.
      </p>
    </div>
    <div className="ledger">
      <StackedBar data={chart} selectedKey={selected} onSelect={setSelected} semanticColors
        ariaLabel="Saved policy outcomes by status" unitLabel="policy checks" population={`${barTotal.toLocaleString()} policy checks, N/A excluded`}
        emptyMessage="No saved policy checks yet. This is a recorded count, not missing data." />
    </div>
    <dl className="com-outcomes-tiles">
      {segments.map(segment => <div key={segment.key} className="com-outcomes-tile" data-status={segment.key}>
        <dt><span className="com-summary-swatch" style={toneStyle(segment.tone, segment.hatched)} aria-hidden="true" />{segment.label}</dt>
        <dd className="com-outcomes-count">{segment.value.toLocaleString()}</dd>
        <dd className="com-outcomes-muted">{shareLabel(segment.share)} of bar{segment.notCompliant ? ' · not compliant' : ''}</dd>
      </div>)}
    </dl>
    <p className="com-outcomes-na">N/A: {notApplicable.toLocaleString()} policy checks (excluded, not compliant).</p>
  </section>;
}
