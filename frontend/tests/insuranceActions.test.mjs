import assert from 'node:assert/strict';
import test from 'node:test';
import { PendingInsuranceActions, insuranceScope, insuranceDraftKey, readInsuranceDraft, writeInsuranceDraft, emptyInsuranceFields, validateInsuranceDraft } from '../src/utils/insuranceActions.ts';
import { createInsuranceIncident, updateInsuranceDraft, saveInsuranceAssessment, submitInsuranceReview, fetchInsuranceDraft, listInsuranceIncidents } from '../src/api/client.ts';

const storage = () => {
  const records = new Map();
  return { getItem: key => records.get(key) ?? null, setItem: (key, value) => records.set(key, value), removeItem: key => records.delete(key), records };
};
const input = () => ({ incident_id: 'SYNTHETIC-INC-1', ...emptyInsuranceFields('synthetic-observation') });

for (const operation of ['create', 'update', 'assessment', 'review']) {
  test(`${operation}: real client lost response after commit deduplicates across refresh`, async t => {
    const tab = storage();
    let actions = new PendingInsuranceActions(tab);
    const scope = insuranceScope('officer-1', 'incident-1', operation);
    const body = operation === 'review' ? { decision: 'reviewed', note: 'Synthetic review', evidence_reference: null } : input();
    const records = new Map();
    let lose = true;
    t.mock.method(globalThis, 'fetch', async (_url, options) => {
      const request = JSON.parse(options.body);
      const key = request.idempotency_key;
      if (!records.has(key)) records.set(key, { id: records.size + 1, incident_id: 'SYNTHETIC-INC-1' });
      if (lose) { lose = false; throw new TypeError('Response lost after server commit'); }
      return Response.json(records.get(key));
    });
    const submit = key => operation === 'create' ? createInsuranceIncident(body, key)
      : operation === 'update' ? updateInsuranceDraft('incident-1', { ...body, expected_revision: 1 }, key)
        : operation === 'assessment' ? saveInsuranceAssessment('incident-1', 1, key)
          : submitInsuranceReview('assessment-1', body, key);
    await assert.rejects(actions.run(scope, body, submit));
    actions = new PendingInsuranceActions(tab);
    assert.deepEqual(actions.pending(scope), body);
    const recovered = await actions.run(scope, actions.pending(scope), submit);
    assert.equal(recovered.id, 1);
    assert.equal(records.size, 1);
    assert.equal(actions.pending(scope), null);
  });
}

test('changed payload, incident, revision, account and explicit cancellation rotate keys', async () => {
  const actions = new PendingInsuranceActions(storage());
  const keys = [];
  const lose = async key => { keys.push(key); throw new Error('lost'); };
  for (const [user, incident, revision, note] of [['A', 'i1', 1, 'A'], ['A', 'i1', 1, 'B'], ['A', 'i1', 2, 'B'], ['A', 'i2', 2, 'B'], ['B', 'i2', 2, 'B']]) {
    await assert.rejects(actions.run(insuranceScope(user, incident, 'update'), { revision, note }, lose));
  }
  actions.cancel(insuranceScope('B', 'i2', 'update'));
  await assert.rejects(actions.run(insuranceScope('B', 'i2', 'update'), { revision: 2, note: 'B' }, lose));
  assert.equal(new Set(keys).size, 6);
});

test('concurrent duplicate submissions are blocked before a second request', async () => {
  const actions = new PendingInsuranceActions();
  let resolve;
  const first = actions.run('same', {}, () => new Promise(done => { resolve = done; }));
  await assert.rejects(actions.run('same', {}, async () => assert.fail('duplicate request')), /already in progress/);
  while (!resolve) await new Promise(done => setImmediate(done));
  resolve('confirmed');
  assert.equal(await first, 'confirmed');
});

test('draft recovery is isolated by officer, incident and revision', () => {
  const tab = storage();
  const key = insuranceDraftKey('officerA', 'incidentA', 1);
  writeInsuranceDraft(key, { note: 'A', amount: '12345678901234567890.01' }, tab);
  assert.equal(readInsuranceDraft(key, {}, tab).note, 'A');
  for (const different of [insuranceDraftKey('officerB', 'incidentA', 1), insuranceDraftKey('officerA', 'incidentB', 1), insuranceDraftKey('officerA', 'incidentA', 2)]) {
    assert.deepEqual(readInsuranceDraft(different, {}, tab), {});
  }
});

test('financial precision, missing and zero remain distinct; dates are never inferred', () => {
  const form = input();
  form.financials = { ...form.financials, basis: 'recorded', source_reference: 'synthetic statement', medical_cost: '12345678901234567890.01', other_cost: '0' };
  const result = validateInsuranceDraft(form);
  assert.deepEqual(result.errors, {});
  assert.equal(result.fields.financials.medical_cost, '12345678901234567890.01');
  assert.equal(result.fields.financials.other_cost, '0');
  assert.equal(result.fields.financials.property_damage_cost, null);
  assert.equal(result.fields.incident_occurred_at, null);
  assert.deepEqual(result.fields.severity_evidence, []);
});

test('attribution, incident identifiers and timezone are validated', () => {
  const form = input();
  form.incident_id = 'not a valid ID';
  form.incident_occurred_at = '2026-11-29T09:30';
  form.severity_evidence = [{ reported_severity: 'minor', source_reference: '' }];
  const { errors } = validateInsuranceDraft(form);
  assert.ok(errors.incident_id);
  assert.ok(errors.incident_occurred_at);
  assert.ok(errors['severity_evidence.0.source_reference']);
});

test('stale conflict preserves pending request and original key; never silently rebases', async () => {
  const tab = storage();
  let actions = new PendingInsuranceActions(tab);
  const keys = [];
  const body = { expected_revision: 1, financials: { currency: 'INR' } };
  const conflict = async key => { keys.push(key); throw new Error('409 stale revision'); };
  await assert.rejects(actions.run('update', body, conflict));
  actions = new PendingInsuranceActions(tab);
  assert.equal(actions.pending('update').expected_revision, 1);
  await assert.rejects(actions.run('update', actions.pending('update'), conflict));
  assert.equal(keys[0], keys[1]);
});

test('failed acknowledgement GET retains key even when POST response succeeded', async () => {
  const actions = new PendingInsuranceActions(storage());
  const keys = [];
  await assert.rejects(actions.run('create', input(), async key => { keys.push(key); throw new Error('GET after POST failed'); }));
  await actions.run('create', input(), async key => { keys.push(key); return 'reopened'; });
  assert.equal(keys[0], keys[1]);
});

test('discovery encodes filters and reopen retains decimal strings and revision', async t => {
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.equal(options.method, 'GET');
    if (url.includes('?')) { assert.ok(url.includes('q=A%26B')); assert.ok(url.includes('offset=10')); return Response.json({ items: [], total: 0 }); }
    assert.equal(url, '/insurance/incidents/INC%3A1');
    return Response.json({ incident_id: 'INC:1', draft_revision: 4, financials: { medical_cost: '0.10' } });
  });
  await listInsuranceIncidents({ q: 'A&B', offset: 10 });
  const reopened = await fetchInsuranceDraft('INC:1');
  assert.equal(reopened.draft_revision, 4);
  assert.equal(reopened.financials.medical_cost, '0.10');
});

test('malformed or incompatible tab drafts do not replace a valid form', () => {
  const tab = storage();
  const fallback = input();
  for (const bytes of ['{broken', '{"financials":{}}', '{"severity_evidence":[null]}']) {
    tab.setItem('draft', bytes);
    assert.deepEqual(readInsuranceDraft('draft', fallback, tab), fallback);
  }
});

test('payload property ordering does not rotate an unchanged pending key', async () => {
  const actions = new PendingInsuranceActions(storage());
  const keys = [];
  const lose = async key => { keys.push(key); throw new Error('lost'); };
  await assert.rejects(actions.run('same', { incident: 'A', revision: 1 }, lose));
  await assert.rejects(actions.run('same', { revision: 1, incident: 'A' }, lose));
  assert.equal(keys[0], keys[1]);
});

test('persistence client surfaces authorization, revision conflict and malformed-response errors', async t => {
  for (const status of [401, 403, 409, 422, 503]) {
    // 401 uses the existing application's session-expired event contract.
    const previous = globalThis.window;
    if (status === 401) globalThis.window = { localStorage: { getItem: () => null, removeItem: () => {} }, dispatchEvent: () => {} };
    t.mock.method(globalThis, 'fetch', async () => Response.json({ detail: 'Synthetic API error' }, { status }));
    await assert.rejects(fetchInsuranceDraft('synthetic'), error => error.status === status);
    t.mock.restoreAll();
    if (previous === undefined) delete globalThis.window; else globalThis.window = previous;
  }
  t.mock.method(globalThis, 'fetch', async () => new Response('{bad', { headers: { 'Content-Type': 'application/json' } }));
  await assert.rejects(fetchInsuranceDraft('synthetic'), /invalid JSON/);
});
