import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { loadEvidenceSession } from '../src/utils/evidenceSession.ts';
import { canReviewAgents, createRequestGate, observationRiskLabel, recentObservationFilters, requestFailure } from '../src/utils/overview.ts';
const tick = () => new Promise(resolve => setImmediate(resolve));
function harness() {
  const pending = new Map(); const revoked = []; const sessions = [];
  const fetch = (id, variant) => new Promise((resolve, reject) => pending.set(`${id}:${variant}`, { resolve, reject }));
  const open = id => {
    const state = { images: {}, loading: true };
    const dispose = loadEvidenceSession(id, fetch, (variant, url) => { state.images[variant] = url; }, () => { state.loading = false; }, url => revoked.push(url));
    sessions.push({ state, dispose }); return sessions.at(-1);
  };
  const resolve = id => ['original', 'annotated'].forEach(v => pending.get(`${id}:${v}`).resolve(`${id}-${v}`));
  const reject = id => ['original', 'annotated'].forEach(v => pending.get(`${id}:${v}`).reject(new Error('Unavailable')));
  return { open, resolve, reject, revoked };
}
test('switching observations starts with empty images and fresh loading', async () => {
  const h = harness(); const a = h.open('A'); h.resolve('A'); await tick(); a.dispose();
  const b = h.open('B'); assert.deepEqual(b.state, { images: {}, loading: true });
  h.resolve('B'); await tick(); assert.equal(b.state.images.original, 'B-original');
  assert.deepEqual(h.revoked.sort(), ['A-annotated', 'A-original']); b.dispose();
});
test('new image request failure never uses old evidence', async () => {
  const h = harness(); const a = h.open('A'); h.resolve('A'); await tick(); a.dispose();
  const b = h.open('B'); h.reject('B'); await tick(); assert.deepEqual(b.state, { images: {}, loading: false }); b.dispose();
});
test('old requests completing after a selection change are revoked, not delivered', async () => {
  const h = harness(); const a = h.open('A'); a.dispose(); const b = h.open('B');
  h.resolve('B'); h.resolve('A'); await tick();
  assert.deepEqual(a.state.images, {}); assert.equal(b.state.images.original, 'B-original');
  assert.equal(h.revoked.length, 2); b.dispose();
});
test('record without images remains empty after a record with both images', async () => {
  const h = harness(); const a = h.open('with-images'); h.resolve('with-images'); await tick(); a.dispose();
  const b = h.open('no-images'); h.reject('no-images'); await tick(); assert.deepEqual(b.state.images, {}); assert.equal(b.state.loading, false); b.dispose();
});
test('rapid navigation only delivers final selection, including returning to same ID', async () => {
  const h = harness(); const a = h.open('A'); a.dispose(); const b = h.open('B'); b.dispose();
  h.resolve('A'); h.resolve('B'); const last = h.open('A'); h.resolve('A'); await tick();
  assert.deepEqual(a.state.images, {}); assert.deepEqual(b.state.images, {});
  assert.equal(last.state.images.original, 'A-original'); last.dispose();
});
test('viewer resets all React image/loading/zoom state by observation key', () => {
  const source = readFileSync(new URL('../src/components/ObservationEvidenceViewer.tsx', import.meta.url), 'utf8');
  assert.match(source, /ObservationEvidenceSession key=\{observationId\}/);
  assert.match(source, /onError=\{\(\) => markUnavailable\('original'\)\}/);
});
test('recent request is limited, unfiltered and server ordered', () => {
  assert.deepEqual(recentObservationFilters, { risk: 'All', sort: 'newest', limit: 5, offset: 0 });
});
test('all saved metric uses server total, not returned page length', () => {
  const source = readFileSync(new URL('../src/components/OverviewPage.tsx', import.meta.url), 'utf8');
  const kpis=readFileSync(new URL('../src/components/OverviewKpis.tsx',import.meta.url),'utf8'); assert.match(kpis,/label: 'Saved observations', value: observations.data\?\.total/);
  assert.match(kpis,/Observations with supported findings/);
  assert.match(source,/Risk distribution across individual findings/);
  assert.doesNotMatch(source, /AI evidence spotlight|Recent saved observations|overview-area/);
});
for (const [status, band, expected] of [['assessed', 'Critical', 'Critical observation risk'], ['pending', null, 'Assessment pending'], ['provisional', 'High', 'High risk - provisional; pending assessments'], ['incomplete', null, 'Incomplete assessment evidence'], ['no_supported_findings', null, 'No supported findings; safety not verified']]) {
  test(`risk presentation: ${status}`, () => assert.equal(observationRiskLabel({ overall_risk_status: status, overall_risk_band: band }), expected));
}
test('only managers receive restricted agent shortcuts', () => {
  assert.equal(canReviewAgents('user'), false); assert.equal(canReviewAgents('admin'), true); assert.equal(canReviewAgents('safety_officer'), true);
});
test('restricted, expired, unavailable and error states stay distinct', () => {
  assert.match(requestFailure({ status: 403 }), /Restricted/); assert.match(requestFailure({ status: 401 }), /sign in/);
  assert.match(requestFailure({ status: 503 }), /unavailable/); assert.match(requestFailure(new Error()), /Unable/);
});
test('late refresh responses and responses after unmount are rejected', () => {
  const gate = createRequestGate(); const old = gate.next(); const current = gate.next();
  assert.equal(gate.isCurrent(old), false); assert.equal(gate.isCurrent(current), true);
  gate.invalidate(); assert.equal(gate.isCurrent(current), false);
});
test('independent Overview fetches and all existing Safety destinations remain present', () => {
  const source = readFileSync(new URL('../src/components/OverviewPage.tsx', import.meta.url), 'utf8');
  const navigation=readFileSync(new URL('../src/components/AppShell.tsx',import.meta.url),'utf8'); for (const route of ['analysis','incidents','alerts','zones','recurrence','reports']) assert.ok(navigation.includes("'"+route+"'"));
  assert.ok(!source.includes('Promise.all('));
  for (const loader of ['loadAnalytics','loadAlerts','loadObservations']) assert.ok(source.includes(loader)); assert.ok(source.includes('useOverviewResource'));
});
