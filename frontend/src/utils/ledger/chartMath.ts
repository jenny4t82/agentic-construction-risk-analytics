/** Counts are validated, never rounded or mutated by presentation math. */
export function total(values: readonly number[]): number { validate(values); const sum = values.reduce((a, b) => a + b, 0); if (!Number.isSafeInteger(sum)) throw new RangeError('Chart total exceeds safe integer precision'); return sum; }
export function maximum(values: readonly number[]): number { validate(values); return Math.max(0, ...values); }
function validate(values: readonly number[]) { if (values.some(v => !Number.isSafeInteger(v) || v < 0)) throw new RangeError('Chart counts must be non-negative safe integers'); }
export function percentage(value: number, denominator: number): number { return denominator > 0 ? 100 * value / denominator : 0; }
export function widths(values: readonly number[], basis: 'total' | 'max' = 'total'): number[] { const n = basis === 'max' ? maximum(values) : total(values); return values.map(v => percentage(v, n)); }
export function roundedPercentage(value: number, denominator: number, digits = 1): string { return percentage(value, denominator).toFixed(digits); }
export function donutArcs(values: readonly number[]) {
  const shares = widths(values); let start = 0;
  return shares.map(share => { const angle = share * 3.6; const arc = { start, end: start + angle, angle, share }; start += angle; return arc; });
}
