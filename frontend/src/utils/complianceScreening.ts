import type { ComplianceChecklistResult } from '../types';

// Presentation only: matching and decisions have already been made by the API.
export function groupComplianceResults(results: ComplianceChecklistResult[], history: 'none' | 'present' | 'unknown') {
  const automatic: ComplianceChecklistResult[] = [];
  const relevant: ComplianceChecklistResult[] = [];
  const other: ComplianceChecklistResult[] = [];
  for (const result of results) {
    if (result.detected_hazard_id != null) automatic.push(result);
    else if (history !== 'none' || result.applicability !== 'unknown' || result.evidence_references.some(ref => ref.kind !== 'observation_evidence')) relevant.push(result);
    else other.push(result);
  }
  return { automatic, relevant, other };
}
