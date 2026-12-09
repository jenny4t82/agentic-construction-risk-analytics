import type { CompliancePolicy, WorkAreaPolicyAssignment } from '../types/index.ts';

export type PolicyDraft = {
  applicability: 'unassigned' | 'applicable' | 'not_applicable';
  source_reference: string;
  components: string;
  expected_assignment_id?: number | null;
};
export type SelectionItem = Pick<WorkAreaPolicyAssignment,
  'work_area' | 'rule_id' | 'applicability' | 'source_reference' | 'required_components'> & {
  expected_assignment_id: number | null;
};

export function policyDraft(assignment?: WorkAreaPolicyAssignment): PolicyDraft {
  return {
    applicability: assignment?.applicability ?? 'unassigned',
    source_reference: assignment?.source_reference ?? '',
    components: assignment?.required_components?.join(', ') ?? '',
  };
}

export function selectionItems(area: string, policies: CompliancePolicy[], assignments: WorkAreaPolicyAssignment[], drafts: Record<string, PolicyDraft>): SelectionItem[] {
  if (!area) throw new Error('Select an existing work area.');
  return policies.flatMap(policy => {
    const prior = assignments.find(item => item.work_area === area && item.rule_id === policy.rule_id && item.policy_version === policy.policy_version);
    const draft = drafts[policy.rule_id] ?? policyDraft(prior);
    if (draft.applicability === 'unassigned') {
      if (prior) throw new Error(`${policy.rule_id}: a saved assignment cannot be removed. Choose an explicit decision.`);
      return [];
    }
    const components = policy.rule_id === 'C002' && draft.components.trim()
      ? draft.components.split(',').map(value => value.trim()) : null;
    const source = draft.source_reference.trim();
    if (source.length < 3) throw new Error(`${policy.rule_id}: provide a policy reference and justification for the decision (at least 3 characters).`);
    if (components && (components.some(value => !value) || new Set(components.map(value => value.toLowerCase())).size !== components.length || components.length > 20)) {
      throw new Error('PPE kit components must be non-empty, unique entries (maximum 20).');
    }
    if (prior && prior.applicability === draft.applicability && prior.source_reference === source && JSON.stringify(prior.required_components) === JSON.stringify(components)) return [];
    return [{ work_area: area, rule_id: policy.rule_id, applicability: draft.applicability,
      source_reference: source, required_components: components,
      expected_assignment_id: draft.expected_assignment_id === undefined ? prior?.assignment_id ?? null : draft.expected_assignment_id }];
  });
}

/** Keep an uncertain request immutable so Retry sends exactly the original batch. */
export class PolicySelectionSave {
  pending: SelectionItem[] | null = null;
  busy = false;
  async run(items: SelectionItem[], submit: (items: SelectionItem[]) => Promise<{ items: WorkAreaPolicyAssignment[]; total: number }>) {
    if (this.busy) throw new Error('A selection save is already in progress.');
    this.pending ??= structuredClone(items);
    this.busy = true;
    try {
      const response = await submit(structuredClone(this.pending));
      if (response.total !== this.pending.length || response.items.length !== this.pending.length || this.pending.some(item => !response.items.some(row =>
        row.rule_id === item.rule_id && row.work_area === item.work_area && row.applicability === item.applicability &&
        row.source_reference === item.source_reference && JSON.stringify(row.required_components) === JSON.stringify(item.required_components)))) {
        throw new Error('Selection acknowledgement is incomplete. No complete-save claim can be made; retry or reload.');
      }
      this.pending = null;
      return response;
    } finally { this.busy = false; }
  }
}
