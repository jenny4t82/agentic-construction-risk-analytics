import { ClipboardList, FileCheck2, FileQuestion, ScanSearch } from 'lucide-react';
const icons = { incidents: ClipboardList, assessed: FileCheck2, unassessed: FileQuestion, incomplete: ScanSearch };
/** Large and compact compositions share the same explicit counting-unit contract. */
export function InsuranceKpi({ label, value, detail, kind, compact = false }: { label: string; value: number; detail: string; kind: keyof typeof icons; compact?: boolean }) {
  const Icon = icons[kind];
  return <article className={`panel insurance-kpi ${compact ? 'is-compact' : ''}`}><span className="insurance-kpi-icon" aria-hidden="true"><Icon size={21}/></span><h3>{label}</h3><p className="insurance-kpi-value">{value}</p><p className="insurance-kpi-detail">{detail}</p></article>;
}
