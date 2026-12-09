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
const { complianceSummary, summaryValueLabel } = await import('../src/utils/complianceSummary.ts');
const { ComplianceSummaryStrip } = await import('../src/components/ComplianceSummaryStrip.tsx');
const { ComplianceRuleChart } = await import('../src/components/ComplianceRuleChart.tsx');
const { ComplianceDashboardPage } = await import('../src/components/ComplianceDashboardPage.tsx');

const rule = (n) => ({ total: n * 3, verified_applicable: n, unknown_applicability: 0, not_applicable: 0, unavailable: 0, with_review_history: 0, unresolved: n, COMPLIANT: n, NON_COMPLIANT: n, UNCERTAIN: n });
const fixture = () => ({
  schema_version: 'compliance-analytics-v1', scope: { work_area: null, start: null, end: null },
  observations: { total: 10, evaluated: 4, not_checked: 6, supported_evaluated: 4, legacy_only: 0, unavailable: 0 },
  evaluations: { latest: 4, with_review_history: 1, with_unresolved_supported_results: 2 },
  supported_results: { total: 9, verified_applicable: 6, unknown_applicability: 3, not_applicable: 0, unavailable: 0, with_review_history: 1, unresolved: 3, unsupported: 0 },
  applicable_outcomes: { COMPLIANT: 2, NON_COMPLIANT: 1, UNCERTAIN: 3 }, supported_outcomes: { COMPLIANT: 2, NON_COMPLIANT: 1, UNCERTAIN: 6 },
  rules: { C001: rule(1), C003: rule(2), C004: rule(0) },
  compliance_rate: 66.67, compliance_rate_numerator: 2, compliance_rate_denominator: 3,
  performance: { outcomes: { COMPLIANT: 5, NON_COMPLIANT: 3, UNCERTAIN: 7, NOT_CHECKED: 0 }, applicability: { verified_applicable: 8, not_applicable: 2, unverified: 7 }, resolved_applicable: 8, awaiting_assessment: 0, compliance_rate: 62.5, verification_coverage: 100 },
});

test('summary keeps four separate statuses with distinct tones', () => {
  const tiles = complianceSummary(fixture());
  assert.deepEqual(tiles.map(t => t.key), ['COMPLIANT', 'NON_COMPLIANT', 'UNCERTAIN', 'NOT_CHECKED']);
  assert.deepEqual(tiles.map(t => t.value), [5, 3, 7, 0]);
  assert.equal(new Set(tiles.map(t => t.tone)).size, 4);
  assert.equal(tiles.find(t => t.key === 'NOT_CHECKED').tone, 'pending');
  for (const t of tiles) assert.ok(t.counts.length > 10);
});
test('missing analytics or performance is Not available, never zero', () => {
  for (const data of [null, undefined, { ...fixture(), performance: null }]) {
    const tiles = complianceSummary(data);
    assert.ok(tiles.every(t => t.value === null));
  }
  const bad = fixture(); bad.performance.outcomes.UNCERTAIN = -1;
  assert.equal(complianceSummary(bad).find(t => t.key === 'UNCERTAIN').value, null);
  assert.equal(summaryValueLabel(null), 'Not available');
  assert.equal(summaryValueLabel(0), '0');
});
test('strip renders labels, explicit zero and unavailable states', () => {
  const html = renderToStaticMarkup(createElement(ComplianceSummaryStrip, { data: fixture(), loading: false, error: null }));
  for (const text of ['Compliant', 'Non-compliant', 'Uncertain', 'Not checked', 'not observations, findings, alerts or workers', 'Not compliant.']) assert.ok(html.includes(text), text);
  assert.match(html, />0</);
  const failed = renderToStaticMarkup(createElement(ComplianceSummaryStrip, { data: null, loading: false, error: 'x' }));
  assert.equal((failed.match(/>Not available</g) ?? []).length, 4);
  assert.doesNotMatch(failed, />0</);
});
test('rule chart only covers the three PPE rules and reports missing rules', () => {
  const data = fixture(); delete data.rules.C004;
  const html = renderToStaticMarkup(createElement(ComplianceRuleChart, { data }));
  assert.match(html, /C001 - Helmet/); assert.match(html, /C003 - Safety Vest/);
  assert.match(html, /C004 data unavailable/); assert.match(html, /nine manual policies/);
  const none = fixture(); none.rules = {};
  assert.match(renderToStaticMarkup(createElement(ComplianceRuleChart, { data: none })), /Unavailable/);
});
test('page renders three tabs with all panels mounted and only Review visible', () => {
  const html = renderToStaticMarkup(createElement(ComplianceDashboardPage, { role: 'admin' }));
  assert.equal((html.match(/role="tab"/g) ?? []).length, 3);
  for (const label of ['>Review<', '>Analytics<', '>Records and policies<', 'Policy check status', 'Evaluation and review workspace', 'Open saved records']) assert.ok(html.includes(label), label);
  assert.equal((html.match(/role="tabpanel"/g) ?? []).length, 3);
  assert.equal((html.match(/role="tabpanel"[^>]*hidden=""/g) ?? []).length, 2);
  assert.doesNotMatch(html, /â€/);
});
