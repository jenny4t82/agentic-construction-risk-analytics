import { useEffect, useId, useRef, useState } from 'react';
import type { ChartDatum } from '../../utils/ledger/tones';

/** One fixed tooltip per chart, shared by its marks and legend. */
export function useChartTooltip() {
  const id = useId(); const [tip, setTip] = useState<{ text: string; x: number; y: number } | null>(null);
  const owner = useRef<Element | null>(null);
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') setTip(null); };
    const outside = (e: PointerEvent) => { if (!owner.current?.contains(e.target as Node)) setTip(null); };
    window.addEventListener('keydown', key); window.addEventListener('pointerdown', outside);
    return () => { window.removeEventListener('keydown', key); window.removeEventListener('pointerdown', outside); };
  }, []);
  const show = (element: Element, datum: ChartDatum) => { const r = element.getBoundingClientRect(); owner.current = element; setTip({ text: datum.tooltip, x: Math.max(8, Math.min(r.left, window.innerWidth - 328)), y: Math.max(8, Math.min(r.bottom + 8, window.innerHeight - 170)) }); };
  return { id, tip, hide: () => setTip(null), show };
}
