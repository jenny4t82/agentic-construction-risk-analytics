import type { InsuranceAssessment } from '../types';

export function savedReportModel(assessment: InsuranceAssessment) {
  const snapshot = assessment.report_snapshot;
  const evaluation = snapshot.compliance?.latest_evaluation;
  return {
    incidentTime: assessment.input_snapshot.incident_occurred_at ?? snapshot.insurance_report.occurred_at ?? null,
    observationTime: snapshot.observation?.observed_at ?? null,
    checks: (evaluation?.results ?? []).map(row => {
      const ids = row.snapshot?.detected_hazard_ids;
      const legacyId = row.snapshot?.detected_hazard_id;
      return {
        ...row,
        original: row.original_automated_outcome ?? row.result ?? 'Unavailable / legacy',
        effective: row.effective_outcome ?? 'Unavailable / legacy',
        findingIds: Array.isArray(ids) ? ids.filter((id): id is number => typeof id === 'number') : typeof legacyId === 'number' ? [legacyId] : [],
      };
    }),
  };
}
