import { percentage, type ComplianceStatistics } from '../utils/complianceStatistics';

export function ComplianceStatisticsPanel({ statistics: s }: { statistics: ComplianceStatistics }) {
  const groups = {
    'Compliance outcomes': { Compliant: s.outcomes.COMPLIANT, 'Non-compliant': s.outcomes.NON_COMPLIANT, 'Needs verification': s.outcomes.UNCERTAIN, 'Not checked': s.outcomes.NOT_CHECKED },
    Applicability: { Applicable: s.applicability.verified_applicable, 'Not applicable': s.applicability.not_applicable, 'Unverified applicability': s.applicability.unverified },
    'Performance indicators': { 'Compliance rate': percentage(s.compliance_rate), 'Resolved applicable checks': s.resolved_applicable, 'Applicable policies awaiting assessment': s.awaiting_assessment, 'Verification coverage': percentage(s.verification_coverage) },
  };
  return <section aria-label="Compliance performance statistics" className="space-y-3">
    {Object.entries(groups).map(([title, counts]) => <div key={title}><h4 className="font-bold">{title}</h4><dl className="grid gap-2 sm:grid-cols-4">{Object.entries(counts).map(([label, value]) => <div className="rounded border p-3" key={label}><dt>{label}</dt><dd className="font-bold">{value}</dd></div>)}</dl></div>)}
    <p className="text-xs">Compliance rate = Compliant / resolved applicable checks. Verification coverage = resolved applicable checks / all verified-applicable policies. Needs verification, Not checked, N/A and unverified applicability never count as compliant. This is not legal certification.</p>
  </section>;
}
