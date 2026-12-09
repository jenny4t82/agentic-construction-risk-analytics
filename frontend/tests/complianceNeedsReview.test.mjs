import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync, existsSync } from 'node:fs';
import { registerHooks } from 'node:module';
import ts from 'typescript';
// Compile TS/TSX in memory for static rendering, matching the other frontend tests.
registerHooks({
  resolve(specifier, context, next) {
    try { return next(specifier, context); } catch (error) {
      if (specifier.startsWith('.') && context.parentURL) for (const suffix of ['.ts', '.tsx', '/index.ts']) {
        const url = new URL(specifier + suffix, context.parentURL); if (existsSync(url)) return { url: url.href, shortCircuit: true };
      }
      throw error;
    }
  },
  load(url, context, next) {
    if (/\.(ts|tsx)$/.test(url) && url.includes('/frontend/src/')) return { format: 'module', shortCircuit: true, source: ts.transpileModule(readFileSync(new URL(url), 'utf8'), { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2023, jsx: ts.JsxEmit.ReactJSX } }).outputText };
    return next(url, context);
  },
});
const { createElement } = await import('react');
const { renderToStaticMarkup } = await import('react-dom/server');
const M = await import('../src/utils/complianceNeedsReview.ts');
const { complianceResultTarget, complianceObservationTarget } = await import('../src/utils/complianceDashboard.ts');
const { NeedsReviewView } = await import('../src/components/ComplianceNeedsReview.tsx');

const observation = (id, observedAt, workArea = 'Zone A') => ({ observation_id: id, observed_at: observedAt, work_area: workArea });
let nextId = 1;
const result = (rule, status, extra = {}) => ({
  evaluation_result_id: nextId++, rule_id: rule, status_code: status, applicability_state: 'Applicable', review_history: [],
  snapshot: { detected_hazard_ids: [] }, ...extra,
});
const evaluation = (id, observationId, results, version = M.NEEDS_REVIEW_VERSION) => ({ evaluation_id: id, observation_id: observationId, policy_version: version, results });

const entries = () => {
  nextId = 1;
  return [
    { observation: observation('OBS-OLD', '2026-01-01T00:00:00Z', 'Zone B'), evaluation: evaluation('E1', 'OBS-OLD', [
      result('C001', 'UNCERTAIN'), // nothing detected
      result('C003', 'UNCERTAIN', { snapshot: { detected_hazard_ids: [7, 8] } }), // possible violation
      result('C004', 'COMPLIANT'), result('C002', 'UNCERTAIN'), result('C005', 'UNCERTAIN'),
    ]) },
    { observation: observation('OBS-NEW', '2026-02-01T00:00:00Z'), evaluation: evaluation('E2', 'OBS-NEW', [
      result('C001', 'UNCERTAIN', { snapshot: { detected_hazard_ids: [3] } }),
      result('C003', 'NON_COMPLIANT'), result('C004', 'NOT_CHECKED'),
      result('C004', 'UNCERTAIN', { applicability_state: 'Unverified' }),
    ]) },
    { observation: observation('OBS-NA', '2026-03-01T00:00:00Z', null), evaluation: evaluation('E3', 'OBS-NA', [
      result('C004', 'UNCERTAIN', { snapshot: {}, review_history: [{ review_id: 1, inspection_result: 'inconclusive' }] }),
    ]) },
    { observation: observation('OBS-LEGACY', '2026-03-02T00:00:00Z'), evaluation: evaluation('E4', 'OBS-LEGACY', [result('C001', 'UNCERTAIN')], 'safesite-ppe-check-v1') },
    { observation: observation('OBS-FAIL', '2026-03-03T00:00:00Z'), evaluation: null },
  ];
};

test('only Uncertain C001/C003/C004 with verified applicability are queued; others are counted, never zero', () => {
  const summary = M.needsReviewRows(entries());
  assert.deepEqual(summary.rows.map(row => `${row.observationId}/${row.ruleId}`), ['OBS-NEW/C001', 'OBS-OLD/C003', 'OBS-OLD/C001', 'OBS-NA/C004']);
  assert.equal(summary.unverifiedApplicability, 1);
  assert.equal(summary.olderFormat, 1);
  assert.equal(summary.failed, 1);
});

test('why uncertain comes from saved detections; missing data is "unavailable", not guessed', () => {
  const rows = M.needsReviewRows(entries()).rows;
  const by = key => rows.find(row => `${row.observationId}/${row.ruleId}` === key);
  assert.equal(by('OBS-OLD/C003').reason, 'possible_violation'); assert.equal(by('OBS-OLD/C003').detections, 2);
  assert.equal(by('OBS-OLD/C001').reason, 'nothing_detected');
  assert.equal(by('OBS-NA/C004').reason, 'unavailable'); assert.equal(by('OBS-NA/C004').detections, null);
  assert.equal(by('OBS-NA/C004').inconclusive, true);
});

test('possible violations sort first, then nothing detected, then unavailable; newest first within a group', () => {
  const rows = M.needsReviewRows(entries()).rows;
  assert.deepEqual(rows.map(row => row.reason), ['possible_violation', 'possible_violation', 'nothing_detected', 'unavailable']);
  assert.equal(rows[0].observationId, 'OBS-NEW');
});

test('filters by rule, work area (including no work area) and reason', () => {
  const rows = M.needsReviewRows(entries()).rows;
  const f = changes => M.filterNeedsReview(rows, { ...M.emptyNeedsReviewFilters, ...changes }).map(row => `${row.observationId}/${row.ruleId}`);
  assert.deepEqual(f({ rule: 'C001' }), ['OBS-NEW/C001', 'OBS-OLD/C001']);
  assert.deepEqual(f({ workArea: 'Zone B' }), ['OBS-OLD/C003', 'OBS-OLD/C001']);
  assert.deepEqual(f({ workArea: M.NO_WORK_AREA }), ['OBS-NA/C004']);
  assert.deepEqual(f({ reason: 'nothing_detected' }), ['OBS-OLD/C001']);
  assert.deepEqual(M.needsReviewWorkAreas(rows), ['Zone A', 'Zone B', M.NO_WORK_AREA]);
});

test('loader pages the queue, loads evaluations, reuses known ones and counts failures', async () => {
  const items = Array.from({ length: 5 }, (_, i) => ({ observation: observation(`O${i}`, '2026-01-01T00:00:00Z'), latest_evaluation: i === 4 ? null : { evaluation_id: `E${i}` }, workflow_status: i === 4 ? 'not_checked' : 'evaluated' }));
  const queueCalls = [], evaluationCalls = [];
  const fetchers = {
    queue: async filters => { queueCalls.push(filters); return { items: items.slice(filters.offset, filters.offset + filters.limit), total: items.length, limit: filters.limit, offset: filters.offset }; },
    evaluation: async id => { evaluationCalls.push(id); if (id === 'E2') throw new Error('boom'); return evaluation(id, 'x', []); },
  };
  const loaded = await M.loadNeedsReviewEntries(fetchers);
  assert.equal(queueCalls.length, 1); assert.equal(queueCalls[0].workflow, 'all');
  assert.equal(loaded.length, 4); assert.equal(loaded.filter(entry => entry.evaluation === null).length, 1);
  evaluationCalls.length = 0;
  const known = new Map(loaded.filter(entry => entry.evaluation).map(entry => [entry.evaluation.evaluation_id, entry.evaluation]));
  await M.loadNeedsReviewEntries(fetchers, { known, refetch: new Set(['E1']) });
  assert.deepEqual(evaluationCalls.sort(), ['E1', 'E2']);
});

test('Open review uses the existing observation link plus the result id', () => {
  const link = M.needsReviewLink({ observationId: 'OBS 1', resultId: 42 });
  assert.equal(link, 'compliance?observation_id=OBS%201&result_id=42');
  assert.equal(complianceObservationTarget(`#${link}`), 'OBS 1');
  assert.equal(complianceResultTarget(`#${link}`), 42);
  for (const bad of ['#compliance?observation_id=X', '#compliance?result_id=0', '#compliance?result_id=abc', '#compliance?result_id=1&result_id=2', '#incident-review?result_id=3'])
    assert.equal(complianceResultTarget(bad), null, bad);
});

test('queue view shows the count, filters, reasons and one Open review per row; no bulk or approve controls', () => {
  const summary = M.needsReviewRows(entries());
  const html = renderToStaticMarkup(createElement(NeedsReviewView, { summary, loading: false, progress: null, error: null, onOpen: () => {}, onRefresh: () => {} }));
  assert.match(html, /<strong>4<\/strong> remaining/);
  for (const text of ['Possible violation detected', 'Nothing detected, awaiting inspection', 'Reason unavailable', 'earlier inspection inconclusive', 'C003 · High-visibility vest', 'No work area', 'Fix in Records and policies', 'older format', 'could not be loaded'])
    assert.ok(html.includes(text), text);
  assert.equal((html.match(/>Open review</g) ?? []).length, 4);
  assert.doesNotMatch(html, /type="checkbox"/);
  // The only controls are Refresh and one Open review per row: nothing can approve or mark results in bulk.
  const buttons = [...html.matchAll(/<button[^>]*>([^<]*)<\/button>/g)].map(match => match[1]);
  assert.deepEqual([...new Set(buttons)].sort(), ['Open review', 'Refresh']);
  assert.doesNotMatch(html, /<textarea|<form/);
});

test('failed or loading queue never shows a 0 count', () => {
  const failed = renderToStaticMarkup(createElement(NeedsReviewView, { summary: null, loading: false, progress: null, error: 'Compliance data unavailable.', onOpen: () => {}, onRefresh: () => {} }));
  assert.match(failed, /Remaining count not available/); assert.doesNotMatch(failed, />0</);
  const loading = renderToStaticMarkup(createElement(NeedsReviewView, { summary: null, loading: true, progress: { loaded: 3, total: 45 }, error: null, onOpen: () => {}, onRefresh: () => {} }));
  assert.match(loading, /Loading saved evaluations: 3 of 45/);
});

test('review panel wiring: evidence gets focus, the target is marked, the form and its rules are unchanged', () => {
  const page = readFileSync(new URL('../src/components/PolicyChecklistPage.tsx', import.meta.url), 'utf8');
  const catalogue = readFileSync(new URL('../src/components/CatalogueEvaluation.tsx', import.meta.url), 'utf8');
  const queue = readFileSync(new URL('../src/components/ComplianceNeedsReview.tsx', import.meta.url), 'utf8');
  assert.match(page, /getElementById\('compliance-selected-evidence'\)/);
  assert.match(page, /id="compliance-selected-evidence" tabIndex=\{-1\}/);
  assert.match(catalogue, /Opened from Needs review/);
  assert.match(catalogue, /<details><summary>Record manual verification<\/summary>/); // still closed by default
  assert.match(catalogue, /catalogueReviewInput\(row, status, note, evidence\)/);
  assert.doesNotMatch(queue, /submitComplianceReview|method:/);
  const dashboard = readFileSync(new URL('../src/components/ComplianceDashboardPage.tsx', import.meta.url), 'utf8');
  assert.ok(dashboard.indexOf('<ComplianceNeedsReview revision={revision} />') < dashboard.indexOf('<ComplianceBatchPanel />'));
});
