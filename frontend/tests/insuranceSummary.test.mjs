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
const { insuranceCountTiles, insuranceMoneyLines, insuranceBasisLabel, amountLabel } = await import('../src/utils/insuranceSummary.ts');
const { InsuranceSummaryStrip } = await import('../src/components/InsuranceSummaryStrip.tsx');
const { InsuranceDashboardPage } = await import('../src/components/InsuranceDashboardPage.tsx');

const currency = (code, basis, total, subtotal) => ({ currency: code, basis, assessed_incidents: 3, complete: 1, partial: 1, missing: 1, subtotal_contributors: 2, known_component_subtotal: subtotal, complete_exposure_contributors: 1, complete_exposure_total: total });
const fixture = () => ({
  schema_version: 'insurance-analytics-v1',
  scope: { work_area: null, start: null, end: null, timestamp_basis: 'insurance_incident_drafts.created_at', interval: 'x', ownership: 'all_permitted_incidents', latest_assessment: 'x', latest_review: 'x', financial_unit: 'x', review_status: 'all' },
  incidents: { total: 8, with_assessment: 5, without_assessment: 3, with_any_review_history: 2, with_latest_review_history: 1, with_incomplete_or_unavailable_latest: 1 },
  assessments: { historical_versions: 9, latest: 5, unsupported_report: 0, unavailable_report: 0, saved_review_required: 2, saved_review_not_required: 3, saved_review_requirement_unavailable: 0 },
  severity: { none_reported: 1, minor: 1, moderate: 1, serious: 1, fatal: 0, unknown: 1, unavailable: 0 },
  severity_evidence_status: { verified: 1, reported_unverified: 1, conflicting: 1, unknown: 1, unavailable: 1 },
  reviews: { reviewed: 1, more_information_required: 1, unreviewed: 0, unavailable: 3, latest_assessment_review_records: 2 },
  financial: { complete: 1, partial: 2, missing: 1, unavailable: 1 },
  currencies: [currency('USD', 'hypothetical', '1200.00', '1500.50'), currency('INR', 'recorded', null, '300'), currency('EUR', null, '0', null)],
});

test('count tiles come from analytics; explicit zero stays zero, missing is null', () => {
  assert.deepEqual(insuranceCountTiles(fixture()).map(t => t.value), [8, 5, 9, 0]);
  assert.ok(insuranceCountTiles(null).every(t => t.value === null));
  const bad = fixture(); bad.incidents.total = -2; delete bad.reviews;
  const tiles = insuranceCountTiles(bad);
  assert.equal(tiles[0].value, null); assert.equal(tiles[3].value, null);
});
test('money lines stay one per currency and basis, exact strings, never summed', () => {
  const lines = insuranceMoneyLines(fixture());
  assert.equal(lines.length, 3);
  assert.deepEqual(lines.map(l => [l.currency, l.completeExposureTotal]), [['USD', '1200.00'], ['INR', null], ['EUR', '0']]);
  assert.equal(insuranceMoneyLines(null), null);
  assert.equal(insuranceBasisLabel('hypothetical'), 'hypothetical');
  assert.match(insuranceBasisLabel('recorded'), /not verified/);
  assert.equal(amountLabel(null), 'Not available'); assert.equal(amountLabel('0'), '0');
});
test('strip labels hypothetical money, shows no combined total and never says payout as an amount', () => {
  const html = renderToStaticMarkup(createElement(InsuranceSummaryStrip, { data: fixture(), loading: false, error: null }));
  assert.match(html, /USD - hypothetical/); assert.match(html, /INR - recorded \(attributed, not verified\)/); assert.match(html, /EUR - unspecified basis/);
  assert.match(html, /1200\.00/); assert.doesNotMatch(html, /1500\.50.*1500\.50/); assert.doesNotMatch(html, /2700|1800\.50/);
  assert.match(html, /Never added across currencies/); assert.match(html, /Not a payout/);
  assert.match(html, />Not available</);
});
test('failed analytics shows every figure as Not available, not zero', () => {
  const html = renderToStaticMarkup(createElement(InsuranceSummaryStrip, { data: null, loading: false, error: 'x' }));
  assert.equal((html.match(/>Not available</g) ?? []).length, 5);
  assert.doesNotMatch(html, />0</);
});
test('page renders Analytics then Incidents tabs; analytics is a tab, not a closed details', () => {
  const html = renderToStaticMarkup(createElement(InsuranceDashboardPage, { user: { user_id: 'u1', role: 'admin', email: 'a@example.test', display_name: 'A' } }));
  assert.equal((html.match(/role="tab"/g) ?? []).length, 2);
  for (const label of ['>Incidents<', '>Analytics<', 'Incident and assessment summary', 'Saved assessment reports', 'Go to incidents', 'New incident', '01 / Record facts']) assert.ok(html.includes(label), label);
  assert.equal((html.match(/role="tabpanel"[^>]*hidden=""/g) ?? []).length, 1);
  assert.ok(html.indexOf('>Analytics<') < html.indexOf('>Incidents<'));
  const source = readFileSync(new URL('../src/components/InsuranceDashboardPage.tsx', import.meta.url), 'utf8');
  assert.doesNotMatch(source, /<details[^>]*aria-label="Insurance analytics"/);
  assert.match(source, /\.has\('assessment_id'\)\) return <InsuranceIncidentWorkspace user=\{user\} \/>/);
});

const { insuranceInitialTab } = await import('../src/utils/insuranceDashboard.ts');
test('Analytics is the default Insurance tab; drawer links open Incidents; New incident stays in the header', () => {
  const html = renderToStaticMarkup(createElement(InsuranceDashboardPage, { user: { user_id: 'u1', role: 'admin', email: 'a@example.test', display_name: 'A' } }));
  assert.match(html, /role="tab" aria-selected="true"[^>]*>Analytics</);
  assert.match(html, /role="tabpanel"(?![^>]*hidden)[^>]*><section[^>]*aria-label="Insurance analytics"/);
  const header = html.slice(html.indexOf('<header class="insurance-heading"'), html.indexOf('</header>'));
  assert.match(header, />New incident</);
  assert.equal(insuranceInitialTab(''), 'analytics');
  assert.equal(insuranceInitialTab('#incident-review'), 'analytics');
  for (const hash of ['#incident-review?incident_id=I-1', '#incident-review?observation_id=OBS-1&step=insurance', '#incident-review?new=abc'])
    assert.equal(insuranceInitialTab(hash), 'incidents', hash);
  assert.equal(insuranceInitialTab('#compliance?observation_id=OBS-1'), 'analytics');
});
