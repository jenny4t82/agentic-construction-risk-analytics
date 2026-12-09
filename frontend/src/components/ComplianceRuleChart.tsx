import { useState } from 'react';
import type { ComplianceAnalytics } from '../types';
import type { ChartDatum } from '../utils/ledger/tones';
import { ruleLabels } from '../utils/complianceDashboard';
import { ChartFrame, HBarChart } from './ledger';

/** Non-compliant results per automatic PPE rule. Analytics only breaks down C001, C003 and C004. */
export function ComplianceRuleChart({ data }: { data: ComplianceAnalytics }) {
  const [selected, setSelected] = useState<string | null>(null);
  const missing = Object.keys(ruleLabels).filter(id => !data.rules[id]);
  const chart: ChartDatum[] = Object.entries(ruleLabels).flatMap(([id, label]) => {
    const rule = data.rules[id];
    if (!rule) return [];
    return [{ key: id, label: `${id} - ${label}`, value: rule.NON_COMPLIANT, tone: 'critical' as const,
      tooltip: `${id} ${label}: ${rule.NON_COMPLIANT} non-compliant of ${rule.total} supported rule-result rows. Also ${rule.UNCERTAIN} uncertain or not checked (backend combines them for these rules; not compliant) and ${rule.COMPLIANT} compliant.` }];
  });
  const scope = `Exact work area ${data.scope.work_area ?? 'all'}; observation start ${data.scope.start ?? 'unbounded'}; exclusive end ${data.scope.end ?? 'unbounded'}. Latest saved evaluation per observation.`;
  return <div className="ledger com-01-chart-shell">
    <ChartFrame title="Non-compliant results by PPE rule" subtitle="Supported rule-result rows, not observations or workers"
      scopeText={scope} state={chart.length === 0 ? 'unavailable' : 'ready'} data={chart} unitLabel="rule-result rows"
      population="Latest supported saved evaluations" actions={selected && <button type="button" className="button-secondary" onClick={() => setSelected(null)}>Clear selection</button>}>
      <HBarChart data={chart} selectedKey={selected} onSelect={setSelected} semanticColors ariaLabel="Non-compliant results by PPE rule"
        unitLabel="rule-result rows" population="Latest supported saved evaluations" emptyMessage="No non-compliant results for these rules in this scope. This is a recorded count, not missing data." />
    </ChartFrame>
    {missing.length > 0 && <p className="com-summary-note" role="status">{missing.join(', ')} data unavailable in this response; no zero has been inferred.</p>}
    <p className="com-summary-note">Only the three automatic PPE rules are broken down by the analytics endpoint. The nine manual policies (C002, C005 to C012) have no per-policy counts, so they are not charted here.</p>
  </div>;
}
