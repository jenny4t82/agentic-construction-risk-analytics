import { PendingComplianceActions } from './complianceActions.ts';
import { buildInsurancePreviewInput } from './insurancePreview.ts';
import type { InsuranceCreateInput, InsuranceDraftFields } from '../types';

type TabStorage = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;
const canonical = (value: unknown): unknown => Array.isArray(value) ? value.map(canonical)
  : value && typeof value === 'object' ? Object.fromEntries(Object.entries(value).sort(([a], [b]) => a.localeCompare(b)).map(([key, item]) => [key, canonical(item)])) : value;

export const insuranceScope = (user: string, incident: string, action: string) => JSON.stringify(['insurance', user, incident, action]);
export const insuranceDraftKey = (user: string, incident: string, revision: number | string) => JSON.stringify(['safesite.insurance.draft', user, incident, revision]);

/** Same key lifecycle as Compliance. Payload recovery stays in this tab only. */
export class PendingInsuranceActions {
  private actions: PendingComplianceActions;
  private storage?: TabStorage;
  private inputs = new Map<string, unknown>();
  constructor(storage?: TabStorage) { this.storage = storage; this.actions = new PendingComplianceActions(storage); }
  get busy() { return this.actions.busy; }
  pending<T>(scope: string): T | null {
    if (this.inputs.has(scope)) return this.inputs.get(scope) as T;
    try {
      if (!this.storage?.getItem(`safesite.compliance.pending:${scope}`)) return null;
      const value = JSON.parse(this.storage.getItem(`safesite.insurance.input:${scope}`) ?? 'null');
      return value && typeof value === 'object' && !Array.isArray(value) ? value as T : null;
    } catch { return null; }
  }
  cancel(scope: string) {
    this.actions.cancel(scope); this.inputs.delete(scope);
    try { this.storage?.removeItem(`safesite.insurance.input:${scope}`); } catch { /* Memory fallback. */ }
  }
  async run<T>(scope: string, payload: unknown, submit: (key: string) => Promise<T>): Promise<T> {
    if (this.busy) throw new Error('An Insurance action is already in progress.');
    const normalized = canonical(payload);
    this.inputs.set(scope, normalized);
    try { this.storage?.setItem(`safesite.insurance.input:${scope}`, JSON.stringify(normalized)); } catch { /* Memory fallback. */ }
    const result = await this.actions.run(scope, normalized, submit);
    this.cancel(scope);
    return result;
  }
}

export function tabStorage(): Storage | undefined {
  try { return window.sessionStorage; } catch { return undefined; }
}
export function readInsuranceDraft<T>(key: string, fallback: T, storage = tabStorage()): T {
  try {
    const saved = JSON.parse(storage?.getItem(key) ?? 'null');
    const compatible = (value: unknown, template: unknown): boolean => {
      if (template === null) return value === null || typeof value === 'string';
      if (Array.isArray(template)) return Array.isArray(value) && value.every(item => item && typeof item === 'object' && typeof item.source_reference === 'string' && typeof item.reported_severity === 'string');
      if (template && typeof template === 'object') return Boolean(value && typeof value === 'object' && Object.entries(template).every(([field, example]) => compatible((value as Record<string, unknown>)[field], example)));
      return typeof value === typeof template;
    };
    if (saved && typeof saved === 'object' && JSON.stringify(saved).length < 100000 && compatible(saved, fallback)) return saved as T;
  } catch { /* Invalid/unavailable tab storage. */ }
  return fallback;
}
export function writeInsuranceDraft(key: string, value: unknown, storage = tabStorage()) {
  try { storage?.setItem(key, JSON.stringify(value)); } catch { /* Edits remain in memory. */ }
}
export function discardInsuranceDraft(key: string, storage = tabStorage()) {
  try { storage?.removeItem(key); } catch { /* No saved draft. */ }
}

export const emptyInsuranceFields = (observation: string): InsuranceDraftFields => ({
  observation_id: observation || null, incident_occurred_at: null, severity_evidence: [],
  financials: { currency: 'USD', basis: null, source_reference: null, medical_cost: null, property_damage_cost: null, business_interruption_cost: null, other_cost: null },
});

export function validateInsuranceDraft(input: InsuranceCreateInput) {
  const first = input.severity_evidence[0];
  const { errors, payload } = buildInsurancePreviewInput({
    observationId: input.observation_id ?? '', incidentId: input.incident_id,
    severity: first?.reported_severity ?? '', injurySource: first?.source_reference ?? '',
    currency: input.financials.currency, basis: input.financials.basis ?? '', financialSource: input.financials.source_reference ?? '',
    costs: { medical_cost: input.financials.medical_cost ?? '', property_damage_cost: input.financials.property_damage_cost ?? '',
      business_interruption_cost: input.financials.business_interruption_cost ?? '', other_cost: input.financials.other_cost ?? '' },
  });
  if (!/^[A-Za-z0-9._:-]{1,128}$/.test(input.incident_id.trim())) errors.incident_id = 'Use 1–128 letters, digits, dots, underscores, colons or hyphens.';
  const occurred = input.incident_occurred_at?.trim() || null;
  if (occurred && (!/(Z|[+-]\d{2}:\d{2})$/i.test(occurred) || !Number.isFinite(Date.parse(occurred)))) errors.incident_occurred_at = 'Use an ISO date/time with timezone, or leave unknown.';
  if (input.severity_evidence.length > 20) errors.severity_evidence = 'Use at most 20 attributed statements.';
  input.severity_evidence.forEach((item, index) => {
    if (!item.source_reference.trim() || item.source_reference.length > 2000) errors[`severity_evidence.${index}.source_reference`] = 'Each injury statement needs a source reference (up to 2,000 characters).';
  });
  const fields: InsuranceCreateInput = {
    incident_id: payload.incident_id, observation_id: input.observation_id?.trim() || null,
    incident_occurred_at: occurred, financials: payload.financials,
    severity_evidence: input.severity_evidence.map(item => ({ ...item, source_reference: item.source_reference.trim() })),
  };
  return { errors, fields };
}
