import { useState } from 'react';
import { ChartFrame, DonutChart, HBarChart } from './ledger';
import type { ChartDatum } from '../utils/ledger/tones';
export function InsuranceAnalyticsChart({ title, description, data, population, scope, donut = false }: { title: string; description: string; data: ChartDatum[]; population: string; scope: string; donut?: boolean }) {
  const [selected, select] = useState<string | null>(null);
  const Chart = donut ? DonutChart : HBarChart;
  return <div className="ledger insurance-chart"><ChartFrame title={title} subtitle={description} scopeText={scope} data={data} unitLabel="records" population={population} state="ready" actions={selected && <button type="button" onClick={() => select(null)}>Clear selection</button>}><Chart semanticColors data={data} selectedKey={selected} onSelect={select} ariaLabel={title} unitLabel="records" population={population} emptyMessage="No records in this chart population."/><p className="ledger-secondary">Selection highlights a category only; it does not change API filters.</p></ChartFrame></div>;
}
