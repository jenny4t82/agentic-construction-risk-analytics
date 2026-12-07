export type StatisticsCheck = { rule_id: string; applicability_state?: string; compliance_status?: string };
export type ComplianceStatistics = {
  outcomes: Record<'COMPLIANT' | 'NON_COMPLIANT' | 'UNCERTAIN' | 'NOT_CHECKED', number>;
  applicability: { verified_applicable: number; not_applicable: number; unverified: number };
  resolved_applicable: number; awaiting_assessment: number;
  compliance_rate: number | null; verification_coverage: number | null;
};
export const percentage = (value: number | null) => value === null ? 'Not available' : `${value}%`;
export function isComplianceStatistics(value: unknown): value is ComplianceStatistics {
  if (!value || typeof value !== 'object') return false;
  const s = value as ComplianceStatistics;
  const count = (n: unknown) => typeof n === 'number' && Number.isSafeInteger(n) && n >= 0;
  if (!s.outcomes || !s.applicability || !['COMPLIANT', 'NON_COMPLIANT', 'UNCERTAIN', 'NOT_CHECKED'].every(k => count(s.outcomes[k as keyof typeof s.outcomes])) ||
      !['verified_applicable', 'not_applicable', 'unverified'].every(k => count(s.applicability[k as keyof typeof s.applicability])) ||
      !count(s.resolved_applicable) || !count(s.awaiting_assessment)) return false;
  const percent = (n: unknown) => n === null || typeof n === 'number' && Number.isFinite(n) && n >= 0 && n <= 100;
  return percent(s.compliance_rate) && percent(s.verification_coverage) &&
    s.resolved_applicable === s.outcomes.COMPLIANT + s.outcomes.NON_COMPLIANT &&
    s.awaiting_assessment + s.resolved_applicable === s.applicability.verified_applicable &&
    (s.compliance_rate === null) === (s.resolved_applicable === 0) &&
    (s.verification_coverage === null) === (s.applicability.verified_applicable === 0);
}
/** Each input group is one observation's current preview or selected saved evaluation. */
export function complianceStatistics(groups: StatisticsCheck[][]): ComplianceStatistics {
  const outcomes = { COMPLIANT: 0, NON_COMPLIANT: 0, UNCERTAIN: 0, NOT_CHECKED: 0 };
  const applicability = { verified_applicable: 0, not_applicable: 0, unverified: 0 };
  let resolved = 0;
  for (const checks of groups) {
    const seen = new Set<string>();
    for (const check of checks) {
      if (seen.has(check.rule_id)) continue;
      seen.add(check.rule_id);
      if (check.applicability_state === 'Non-applicable') { applicability.not_applicable++; continue; }
      if (check.applicability_state !== 'Applicable') { applicability.unverified++; outcomes.UNCERTAIN++; continue; }
      applicability.verified_applicable++;
      switch (check.compliance_status) {
        case 'Compliant': outcomes.COMPLIANT++; resolved++; break;
        case 'Non-compliant': outcomes.NON_COMPLIANT++; resolved++; break;
        case 'Not checked': outcomes.NOT_CHECKED++; break;
        default: outcomes.UNCERTAIN++;
      }
    }
  }
  const percent = (n: number, d: number) => d ? Math.round(10000 * n / d) / 100 : null;
  return { outcomes, applicability, resolved_applicable: resolved,
    awaiting_assessment: applicability.verified_applicable - resolved,
    compliance_rate: percent(outcomes.COMPLIANT, resolved),
    verification_coverage: percent(resolved, applicability.verified_applicable) };
}
