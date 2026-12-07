export type LedgerTone = 'low' | 'moderate' | 'high' | 'critical' | 'pending' | 'uncertain' | 'ai' | 'neutral';
export interface ChartDatum { key: string; label: string; value: number; tone: LedgerTone; tooltip: string; hatched?: boolean; disabled?: boolean }
/** Fill/text mapping is the only semantic palette source. Moderate darkened for graphical contrast. */
export const tones: Record<LedgerTone, { fill: string; text: string }> = {
  low: { fill: '#17745C', text: '#FFFFFF' }, moderate: { fill: '#B47D16', text: '#14181B' },
  high: { fill: '#C8461C', text: '#FFFFFF' }, critical: { fill: '#A8123E', text: '#FFFFFF' },
  pending: { fill: '#6B747C', text: '#FFFFFF' }, uncertain: { fill: '#B47D16', text: '#14181B' },
  ai: { fill: '#2B59E8', text: '#FFFFFF' }, neutral: { fill: '#58626A', text: '#FFFFFF' },
};
export function toneStyle(tone: LedgerTone, hatched = false) {
  const { fill, text } = tones[tone];
  return { backgroundColor: fill, color: text, ...(tone === 'pending' || hatched ? { backgroundImage: `repeating-linear-gradient(135deg, transparent 0 4px, rgba(0,0,0,.24) 4px 8px)` } : {}) };
}
export function riskStatus(band?: string | null): { tone: LedgerTone; label: string } {
  const tone = band?.toLowerCase();
  if (tone === 'low' || tone === 'moderate' || tone === 'high' || tone === 'critical') return { tone, label: band! };
  return { tone: 'pending', label: band || 'Assessment unavailable' };
}
export function complianceStatus(outcome: string): { tone: LedgerTone; label: string } {
  if (outcome === 'COMPLIANT') return { tone: 'low', label: 'Compliant' };
  if (outcome === 'NON_COMPLIANT') return { tone: 'critical', label: 'Non-compliant' };
  if (outcome === 'UNCERTAIN') return { tone: 'uncertain', label: 'Uncertain' };
  return { tone: 'pending', label: outcome || 'Unavailable' };
}
export function alertStatus(status: string): { tone: LedgerTone; label: string } {
  return { tone: status === 'open' ? 'high' : status === 'acknowledged' ? 'moderate' : 'neutral', label: status.replaceAll('_', ' ') || 'Unavailable' };
}
export function contrastRatio(a: string, b: string): number {
  const luminance = (hex: string) => {
    const rgb = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
    return rgb[0] * .2126 + rgb[1] * .7152 + rgb[2] * .0722;
  };
  const x = luminance(a), y = luminance(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05);
}
