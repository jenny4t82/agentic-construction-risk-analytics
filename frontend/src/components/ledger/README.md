# Evidence Ledger foundation (UI-01)

These are controlled presentational components, not replacements for mounted pages.

## Integration boundary

UI-01 introduced the standalone [gallery entry](../../ledgerGalleryMain.tsx) and [ledger.css](../../styles/ledger.css). UI-02 deliberately imports this stylesheet for AppShell chrome and Overview. The shell keeps its legacy main content outside a `.ledger` ancestor, so existing agent pages retain their styles. Global stylesheet, API contracts and auth remain unchanged. Importing the barrel alone does not mount anything. Do not copy fixture data into application pages. Chart selections now retain full opacity, with cobalt outlines/tint/weight and accessible pressed states.

Fonts fall back to system stacks; no webfont request is made. Semantic colors and domain label/tone helpers live in [tones.ts](../../utils/ledger/tones.ts). Do not duplicate or use display tones as policy decisions. Moderate was darkened from the reference to pass graphical contrast.

## Controlled usage

- `Panel` takes `as`, `variant`, `aria-labelledby` and content. `PageHeader` defaults to h2; explicitly request h1 only if the page owns that heading. No component creates a main landmark.
- `KpiCard` accepts an explicit state and always-visible unit. Supply the six explanation fields; keep `openId` and `onOpenChange` in the parent to permit only one disclosure at a time. Null data is unavailable, not zero. Optional retry/explore callbacks do not imply API or routing behavior.
- Charts require integer-count `ChartDatum[]`, `selectedKey`, `onSelect`, population/unit/accessible labels and empty copy. A second selection clears the same key. All zero rows remain in legends; zero segments are absent from the stack. Negative, fractional, nonfinite or unsafe counts are rejected.
- Put a chart in `ChartFrame` to get scope, loading/error/unavailable/empty states, live result count and an exact-value table alternative. Donuts are only appropriate for true part-to-whole populations.
- `useChartTooltip` plus `ChartTooltipLayer` share one fixed tooltip between a chart's marks and legend. Caller supplies complete plain-language tooltip text. Escape, blur and outside pointer interaction dismiss it.
- Filters/chips expose only controlled values and callbacks. No API filter interpretation is embedded. DataTable requires a caption and stable row/column keys.
- `LedgerDrawer` reuses the existing modal focus helper. A stable parent close callback is recommended. Its caller owns whether it is open and what review semantics mean.

See the task-specific [verification report](../../../../reports/ui-01-evidence-ledger-20261204/README.md) for actual executed checks and browser-tool limitations.
