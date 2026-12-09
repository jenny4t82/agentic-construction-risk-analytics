import type { ComplianceReviewInput } from '../api/client.ts';
import type { ComplianceEvaluationResult } from '../types/index.ts';

type ReviewStatus = 'COMPLIANT' | 'NON_COMPLIANT' | 'UNCERTAIN' | 'NOT_CHECKED';
type WithoutKey<T> = T extends unknown ? Omit<T, 'idempotency_key'> : never;
export function catalogueReviewInput(row: ComplianceEvaluationResult, status: ReviewStatus, note: string, evidence: string): WithoutKey<ComplianceReviewInput> {
  const snapshot = row.snapshot as unknown as Record<string, unknown>;
  const definitive = status === 'COMPLIANT' || status === 'NON_COMPLIANT';
  if (note.trim().length < 3) throw new Error('Provide inspection notes.');
  if (row.applicability_state === 'Non-applicable') throw new Error('N/A cannot be reviewed as compliant.');
  if (definitive && (row.applicability_state !== 'Applicable' || !evidence.trim())) throw new Error('Definitive outcomes require verified applicability and inspection evidence.');
  if (row.rule_id === 'C002' && status === 'COMPLIANT' && (!Array.isArray(snapshot.required_components) || !snapshot.required_components.length)) throw new Error('Configure PPE kit components and save a new evaluation first.');
  if (snapshot.automatic_assessment_supported && status !== 'NOT_CHECKED') {
    if (!evidence.trim()) throw new Error('Positive inspection requires an evidence reference.');
    return { review_kind: 'positive_inspection', inspection_result: status === 'COMPLIANT' ? 'confirmed_present' : status === 'NON_COMPLIANT' ? 'observed_absent' : 'inconclusive', note: note.trim(), evidence_reference: evidence.trim() };
  }
  return { review_kind: 'manual_assessment', compliance_status: status, note: note.trim(), evidence_reference: evidence.trim() || undefined };
}
