import type { ReactNode } from 'react';

const DEMO_DATA_MEANING = 'Synthetic records are labeled DEMO DATA';

/** Compact header badge; the full meaning stays available as its accessible name and tooltip. */
export function DemoDataBadge() {
  return <span className="dash-demo-badge" title={DEMO_DATA_MEANING} aria-label={DEMO_DATA_MEANING}>DEMO DATA</span>;
}

/**
 * Closed-by-default disclosure around existing filter controls. Layout only: the
 * children keep their own state and handlers. A text pill shows when filters apply.
 */
export function DashboardFilterDisclosure({ activeCount, label, children }: { activeCount: number; label: string; children: ReactNode }) {
  return <details className="dash-filters" aria-label={label}>
    <summary className="dash-filters-summary">
      <span className="dash-filters-title">Filters</span>
      {activeCount > 0
        ? <span className="dash-filters-active">Filters active ({activeCount})</span>
        : <span className="dash-filters-none">None applied</span>}
    </summary>
    <div className="dash-filters-body">{children}</div>
  </details>;
}
