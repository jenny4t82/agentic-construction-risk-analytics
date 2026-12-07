import assert from 'node:assert/strict';
import test from 'node:test';
import { PendingComplianceActions, complianceDraftKey } from '../src/utils/complianceActions.ts';

const storage = () => {
  const records = new Map();
  return { getItem: key => records.get(key) ?? null, setItem: (key, value) => records.set(key, value), removeItem: key => records.delete(key) };
};

for (const kind of ['evaluation', 'review', 'inspection']) {
  test(`${kind}: commit followed by lost response retries once with original key, including remount`, async () => {
    const session = storage();
    let actions = new PendingComplianceActions(session);
    const saved = new Map();
    let drop = true;
    const submit = async key => {
      if (!saved.has(key)) saved.set(key, { id: saved.size + 1 });
      if (drop) { drop = false; throw new TypeError('Response lost after commit'); }
      return saved.get(key);
    };
    await assert.rejects(actions.run(`${kind}:obs1:result1`, { note: 'Inspected', evidence: 'photo1' }, submit));
    actions = new PendingComplianceActions(session);
    assert.deepEqual(await actions.run(`${kind}:obs1:result1`, { note: 'Inspected', evidence: 'photo1' }, submit), { id: 1 });
    assert.equal(saved.size, 1);
    await actions.run(`${kind}:obs1:result1`, { note: 'Inspected', evidence: 'photo1' }, submit);
    assert.equal(saved.size, 2, 'Acknowledged success permits a deliberate new action');
  });
}

test('changed payload, observation, result and explicit new check receive different keys', async () => {
  const actions = new PendingComplianceActions(storage());
  const keys = [];
  const lose = async key => { keys.push(key); throw new Error('lost'); };
  await assert.rejects(actions.run('review:obs1:result1', { note: 'A' }, lose));
  await assert.rejects(actions.run('review:obs1:result1', { note: 'B' }, lose));
  await assert.rejects(actions.run('review:obs2:result1', { note: 'B' }, lose));
  await assert.rejects(actions.run('review:obs2:result2', { note: 'B' }, lose));
  actions.cancel('review:obs2:result2');
  await assert.rejects(actions.run('review:obs2:result2', { note: 'B' }, lose));
  assert.equal(new Set(keys).size, 5);
});

test('concurrent clicks are blocked synchronously before key generation or network request', async () => {
  const actions = new PendingComplianceActions();
  let finish;
  const pending = actions.run('evaluation:obs', {}, () => new Promise(resolve => { finish = resolve; }));
  await assert.rejects(actions.run('evaluation:obs', {}, async () => assert.fail('Duplicate request sent')), /already in progress/);
  while (!finish) await new Promise(resolve => setImmediate(resolve));
  finish('saved');
  assert.equal(await pending, 'saved');
});

test('failed detail reload retains the acknowledged submission key for safe recovery', async () => {
  const actions = new PendingComplianceActions();
  const keys = [];
  await assert.rejects(actions.run('review:obs:result', { note: 'A' }, async key => { keys.push(key); throw new Error('detail GET failed after POST'); }));
  await actions.run('review:obs:result', { note: 'A' }, async key => { keys.push(key); return 'reloaded'; });
  assert.equal(keys[0], keys[1]);
});

test('drafts for shared C001/C003/C004 stay isolated across observations and evaluation results', () => {
  const drafts = {};
  for (const rule of ['C001', 'C003', 'C004']) {
    const a = complianceDraftKey('obsA', 11, `${rule}:observation`);
    drafts[a] = { note: 'Only observation A', evidence: 'A-image', inspection: 'confirmed_present' };
    assert.equal(drafts[complianceDraftKey('obsB', 11, `${rule}:observation`)], undefined);
    assert.equal(drafts[complianceDraftKey('obsA', 12, `${rule}:observation`)], undefined);
    assert.equal(drafts[complianceDraftKey('obsA', 11, `${rule}:observation`)].evidence, 'A-image');
  }
});

test('unavailable storage uses memory safely; malformed stored entries are replaced', async () => {
  const unavailable = { getItem() { throw Error(); }, setItem() { throw Error(); }, removeItem() { throw Error(); } };
  const actions = new PendingComplianceActions(unavailable);
  await assert.rejects(actions.run('evaluation:obs', {}, async () => { throw Error('lost'); }));
  assert.equal(await actions.run('evaluation:obs', {}, async key => /^compliance:/.test(key)), true);
  const malformed = new PendingComplianceActions({ ...storage(), getItem: () => '{invalid-json' });
  assert.equal(await malformed.run('evaluation:obs', {}, async key => /^compliance:/.test(key)), true);
});
