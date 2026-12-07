import assert from 'node:assert/strict';
import test from 'node:test';
import { buildInsurancePreviewInput, insuranceValidationError } from '../src/utils/insurancePreview.ts';
import { previewInsuranceObservation } from '../src/api/client.ts';

const input = (changes = {}) => ({
  observationId: 'synthetic-observation', incidentId: 'DEMO-INC-001', severity: '', injurySource: '',
  currency: 'INR', basis: 'hypothetical', financialSource: 'Synthetic mentor demo — not actual losses',
  costs: { medical_cost: '1250.50', property_damage_cost: '200.00', business_interruption_cost: '0', other_cost: '49.50' },
  ...changes,
});

test('demo form builds exact decimal strings and explicit zero values', () => {
  const { errors, payload } = buildInsurancePreviewInput(input());
  assert.deepEqual(errors, {});
  assert.equal(payload.financials.medical_cost, '1250.50');
  assert.equal(payload.financials.business_interruption_cost, '0');
  assert.deepEqual(payload.severity_evidence, []);
});
test('zero-expense inputs remain explicit; blanks remain null', () => {
  for (const amount of ['0', '']) {
    const costs = Object.fromEntries(Object.keys(input().costs).map(key => [key, amount]));
    const { errors, payload } = buildInsurancePreviewInput(input({ costs }));
    assert.deepEqual(errors, {});
    assert.equal(payload.financials.other_cost, amount === '' ? null : '0');
  }
});
test('zero still requires basis and source, while entirely missing expenses do not', () => {
  const costs = Object.fromEntries(Object.keys(input().costs).map(key => [key, '0']));
  const result = buildInsurancePreviewInput(input({ costs, basis: '', financialSource: '' }));
  assert.ok(result.errors['financials.basis']);
  assert.ok(result.errors['financials.source_reference']);
  assert.deepEqual(buildInsurancePreviewInput(input({ basis: '', financialSource: '', costs: { medical_cost: '', property_damage_cost: '', business_interruption_cost: '', other_cost: '' } })).errors, {});
});
test('invalid expenses and currency have field-specific errors', () => {
  for (const amount of ['-1', 'NaN', 'Infinity', '1,000', '₹200']) {
    const { errors } = buildInsurancePreviewInput(input({ currency: '12', costs: { ...input().costs, medical_cost: amount } }));
    assert.ok(errors['financials.medical_cost']);
    assert.ok(errors['financials.currency']);
  }
});
test('injury statements need their own source and cannot assert verification', () => {
  assert.ok(buildInsurancePreviewInput(input({ severity: 'minor' })).errors['severity_evidence.0.source_reference']);
  const { errors, payload } = buildInsurancePreviewInput(input({ severity: 'minor', injurySource: 'Synthetic injury scenario' }));
  assert.deepEqual(errors, {});
  assert.deepEqual(payload.severity_evidence, [{ reported_severity: 'minor', source_reference: 'Synthetic injury scenario' }]);
});
test('incident references stay distinct and precision is never converted through Number', () => {
  assert.ok(buildInsurancePreviewInput(input({ incidentId: 'synthetic-observation' })).errors.incident_id);
  assert.equal(buildInsurancePreviewInput(input({ costs: { ...input().costs, medical_cost: '12345678901234567890.01' } })).payload.financials.medical_cost, '12345678901234567890.01');
});
test('FastAPI validation arrays preserve field labels without echoing input/context', () => {
  const error = insuranceValidationError({ detail: [{ loc: ['body', 'financials', 'currency'], msg: 'Use three letters', input: 'private', ctx: { secret: 'hidden' } }] });
  assert.deepEqual(error.fields, { 'financials.currency': 'Use three letters' });
  assert.equal(error.message, 'Currency: Use three letters');
});
test('domain validation strings identify the expense field', () => {
  assert.ok(insuranceValidationError({ detail: 'cost values require a source reference' }).fields['financials.source_reference']);
  assert.ok(insuranceValidationError({ detail: 'medical_cost cannot be negative' }).fields['financials.medical_cost']);
});
test('retrieval failures use safe fixed messages rather than preview or server detail', () => {
  for (const code of ['schema_unavailable', 'persistence_unavailable', 'retrieval_failed', 'response_unavailable']) {
    const error = insuranceValidationError({ detail: { code, message: 'private SQL and credentials' } });
    assert.deepEqual(error.fields, {});
    assert.doesNotMatch(error.message, /private|preview/);
    assert.match(error.message, /administrator/);
  }
});
test('preview client sends only non-persistent preview and retains field errors', async t => {
  const payload = buildInsurancePreviewInput(input()).payload;
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.equal(url, '/insurance/observations/synthetic%20observation/preview');
    assert.equal(options.method, 'POST');
    assert.deepEqual(JSON.parse(options.body), payload);
    return new Response(JSON.stringify({ detail: [{ loc: ['body', 'financials', 'currency'], msg: 'Invalid currency' }] }), { status: 422, headers: { 'Content-Type': 'application/json' } });
  });
  await assert.rejects(previewInsuranceObservation('synthetic observation', payload), error => error.status === 422 && error.fieldErrors['financials.currency'] === 'Invalid currency' && error.message.includes('Currency:'));
});
test('HTML/proxy failures give a connection explanation, not a JSON parsing exception', async t => {
  t.mock.method(globalThis, 'fetch', async () => new Response('<!doctype html>', { status: 404, headers: { 'Content-Type': 'text/html' } }));
  await assert.rejects(previewInsuranceObservation('synthetic', buildInsurancePreviewInput(input()).payload), /non-JSON response.*proxy/);
});
