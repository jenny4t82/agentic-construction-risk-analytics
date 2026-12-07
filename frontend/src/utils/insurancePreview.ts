import type { InsurancePreviewRequest } from '../types';

export const expenseLabels = {
  medical_cost: 'Medical expenses',
  property_damage_cost: 'Property damage',
  business_interruption_cost: 'Business interruption',
  other_cost: 'Other expenses',
};
export const insuranceFieldLabels: Record<string, string> = {
  incident_id: 'Incident reference',
  'severity_evidence.0.reported_severity': 'Reported injury severity',
  'severity_evidence.0.source_reference': 'Injury information source',
  'financials.currency': 'Currency',
  'financials.basis': 'Expense input basis',
  'financials.source_reference': 'Expense information source',
  ...Object.fromEntries(Object.entries(expenseLabels).map(([key, label]) => [`financials.${key}`, label])),
};

export function buildInsurancePreviewInput(input: {
  observationId: string; incidentId: string; severity: string; injurySource: string;
  currency: string; basis: '' | 'recorded' | 'hypothetical'; financialSource: string;
  costs: Record<keyof typeof expenseLabels, string>;
}): { errors: Record<string, string>; payload: InsurancePreviewRequest } {
  const errors: Record<string, string> = {};
  const incidentId = input.incidentId.trim();
  if (!incidentId) errors.incident_id = 'Enter an incident reference, for example INC-2026-001.';
  else if (incidentId === input.observationId) errors.incident_id = 'Use a separate incident reference, not the observation ID.';
  else if (incidentId.length > 255) errors.incident_id = 'Use at most 255 characters.';
  const severities = ['none_reported', 'minor', 'moderate', 'serious', 'fatal', 'unknown'];
  if (input.severity && !severities.includes(input.severity)) errors['severity_evidence.0.reported_severity'] = 'Select one of the listed injury severity values.';
  if (input.severity && !input.injurySource.trim()) errors['severity_evidence.0.source_reference'] = 'Identify the source of the reported injury information.';
  if (input.injurySource.trim().length > 2000) errors['severity_evidence.0.source_reference'] = 'Use at most 2,000 characters.';
  const currency = input.currency.trim().toUpperCase();
  if (!/^[A-Z]{3}$/.test(currency)) errors['financials.currency'] = 'Enter a three-letter currency code, for example INR or USD.';
  for (const [key, amount] of Object.entries(input.costs)) {
    if (amount.trim() && !/^(?:\d+(?:\.\d*)?|\.\d+)$/.test(amount.trim())) errors[`financials.${key}`] = 'Enter a non-negative amount with a decimal point if needed; omit commas and currency symbols.';
  }
  const hasCosts = Object.values(input.costs).some(value => value.trim() !== '');
  if (hasCosts && !input.basis) errors['financials.basis'] = 'Choose Recorded or Hypothetical, including when all expenses are zero.';
  if (hasCosts && !input.financialSource.trim()) errors['financials.source_reference'] = 'Provide the source of these amounts, for example an invoice reference or scenario assumptions.';
  if (input.financialSource.trim().length > 2000) errors['financials.source_reference'] = 'Use at most 2,000 characters.';
  return {
    errors,
    payload: {
      incident_id: incidentId,
      severity_evidence: input.severity ? [{ reported_severity: input.severity as InsurancePreviewRequest['severity_evidence'][number]['reported_severity'], source_reference: input.injurySource.trim() }] : [],
      financials: {
        currency, basis: input.basis || null, source_reference: input.financialSource.trim() || null,
        medical_cost: input.costs.medical_cost.trim() || null,
        property_damage_cost: input.costs.property_damage_cost.trim() || null,
        business_interruption_cost: input.costs.business_interruption_cost.trim() || null,
        other_cost: input.costs.other_cost.trim() || null,
      },
    },
  };
}

// Preserve FastAPI field locations, never echo its input values or error context.
export function insuranceValidationError(body: unknown) {
  const fields: Record<string, string> = {};
  const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : null;
  const retrievalMessages: Record<string, string> = {
    schema_unavailable: 'Required database setup is incomplete. Ask an administrator to complete approved setup before retrying.',
    persistence_unavailable: 'Database retrieval is temporarily unavailable. Retry or ask an administrator to check connectivity.',
    retrieval_failed: 'Saved information could not be retrieved. Retry or contact an administrator.',
    response_unavailable: 'Saved information could not be assembled safely. Contact an administrator.',
  };
  if (detail && typeof detail === 'object' && 'code' in detail && typeof detail.code === 'string'
      && Object.hasOwn(retrievalMessages, detail.code)) {
    return { fields, message: retrievalMessages[detail.code] };
  }
  if (Array.isArray(detail)) {
    for (const item of detail) {
      if (!item || typeof item.msg !== 'string' || !Array.isArray(item.loc)) continue;
      const field = item.loc.filter((part: unknown) => part !== 'body').join('.');
      fields[field] = item.msg;
    }
  } else if (typeof detail === 'string') {
    const amountField = Object.keys(expenseLabels).find(field => detail.startsWith(field + ' '));
    if (amountField) fields[`financials.${amountField}`] = detail;
    else if (detail.startsWith('currency ')) fields['financials.currency'] = detail;
    else if (detail === 'cost values must be labeled recorded or hypothetical') fields['financials.basis'] = 'Choose Recorded or Hypothetical for supplied amounts.';
    else if (detail === 'cost values require a source reference') fields['financials.source_reference'] = 'Provide a source reference for supplied amounts.';
    else if (detail.startsWith('incident_id ')) fields.incident_id = detail;
  }
  const message = Object.entries(fields).map(([field, error]) => `${insuranceFieldLabels[field] ?? field}: ${error}`).join(' ')
    || (typeof detail === 'string' ? detail : 'Unable to build insurance report preview.');
  return { fields, message };
}
