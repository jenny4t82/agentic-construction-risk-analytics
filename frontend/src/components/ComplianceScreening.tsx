import type { ComplianceChecklist } from '../types';
import { DemoPPEScreening } from './DemoPPEScreening';
export function ComplianceScreening({ checklist }: { checklist: ComplianceChecklist }) {
  return <div className="mt-4"><DemoPPEScreening checklist={checklist} /></div>;
}
