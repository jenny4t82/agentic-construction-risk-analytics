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
const { complianceSummary, summaryValueLabel, policyOutcomeBreakdown } = await import('../src/utils/complianceSummary.ts');
const { CompliancePolicyOutcomes } = await import('../src/components/CompliancePolicyOutcomes.tsx');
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
test('page renders three tabs in order Analytics, Review, Records, all mounted, only Analytics visible', () => {
  const html = renderToStaticMarkup(createElement(ComplianceDashboardPage, { role: 'admin' }));
  assert.equal((html.match(/role="tab"/g) ?? []).length, 3);
  for (const label of ['>Review<', '>Analytics<', '>Records and policies<', 'Policy check status', 'Evaluation and review workspace', 'Open saved records']) assert.ok(html.includes(label), label);
  assert.equal((html.match(/role="tabpanel"/g) ?? []).length, 3);
  assert.equal((html.match(/role="tabpanel"[^>]*hidden=""/g) ?? []).length, 2);
  const order = ['>Analytics<', '>Review<', '>Records and policies<'].map(label => html.indexOf(label));
  assert.deepEqual([...order].sort((a, b) => a - b), order);
  assert.doesNotMatch(html, /â€/);
});

// Fixture with different numbers from the one above, so nothing in the card can be hard-coded to pass.
const outcomesFixture = () => {
  const data = fixture();
  data.performance = { outcomes: { COMPLIANT: 29, NON_COMPLIANT: 37, UNCERTAIN: 51, NOT_CHECKED: 3 }, applicability: { verified_applicable: 69, not_applicable: 300, unverified: 51 }, resolved_applicable: 66, awaiting_assessment: 3, compliance_rate: 43.94, verification_coverage: 95.65 };
  data.compliance_rate = 43.94;
  return data;
};

test('policy outcome breakdown uses performance, keeps N/A out of the bar and computes shares', () => {
  const b = policyOutcomeBreakdown(outcomesFixture());
  assert.equal(b.rate, 43.94);
  assert.equal(b.rateNumerator, 29);
  assert.equal(b.rateDenominator, 66);
  assert.equal(b.barTotal, 120);
  assert.equal(b.notApplicable, 300);
  assert.deepEqual(b.segments.map(x => [x.key, x.value, x.share]), [['COMPLIANT', 29, 24.2], ['NON_COMPLIANT', 37, 30.8], ['UNCERTAIN', 51, 42.5], ['NOT_CHECKED', 3, 2.5]]);
  assert.deepEqual(b.segments.map(x => x.tone), ['low', 'critical', 'uncertain', 'pending']);
  assert.deepEqual(b.segments.map(x => x.hatched), [false, false, false, true]);
  assert.deepEqual(b.segments.filter(x => x.notCompliant).map(x => x.key), ['UNCERTAIN', 'NOT_CHECKED']);
  // Ignores catalogue_statuses: performance is the strip's source.
  const other = outcomesFixture(); other.catalogue_statuses = { COMPLIANT: 999, NON_COMPLIANT: 0, UNCERTAIN: 0, NOT_CHECKED: 0, NOT_APPLICABLE: 1 };
  assert.equal(policyOutcomeBreakdown(other).segments[0].value, 29);
});

test('policy outcome breakdown is null for missing or inconsistent data, never zeros', () => {
  assert.equal(policyOutcomeBreakdown(null), null);
  const noPerformance = outcomesFixture(); noPerformance.performance = null;
  assert.equal(policyOutcomeBreakdown(noPerformance), null);
  const missingCount = outcomesFixture(); delete missingCount.performance.outcomes.NOT_CHECKED;
  assert.equal(policyOutcomeBreakdown(missingCount), null);
  const badResolved = outcomesFixture(); badResolved.performance.resolved_applicable = 10;
  assert.equal(policyOutcomeBreakdown(badResolved), null);
  const missingNa = outcomesFixture(); delete missingNa.performance.applicability.not_applicable;
  assert.equal(policyOutcomeBreakdown(missingNa), null);
});

test('outcomes card renders computed rate, x of y, shares and the separate N/A line', () => {
  const html = renderToStaticMarkup(createElement(CompliancePolicyOutcomes, { data: outcomesFixture() }));
  for (const text of ['Compliance rate', '43.94%', '29 of 66', '24.2% of bar', '30.8% of bar', '42.5% of bar', '2.5% of bar', 'N/A: 300 policy checks (excluded, not compliant).', 'Needs verification', 'Not checked'])
    assert.ok(html.includes(text), `missing ${text}`);
  assert.equal((html.match(/not compliant<\/dd>/g) ?? []).length, 2);
  assert.doesNotMatch(html, /Needs verification[^<]*compliant ✓/);
  // A second dataset changes every number: nothing is hard-coded.
  const html2 = renderToStaticMarkup(createElement(CompliancePolicyOutcomes, { data: fixture() }));
  for (const text of ['62.5%', '5 of 8', '33.3% of bar', 'N/A: 2 policy checks']) assert.ok(html2.includes(text), `missing ${text}`);
  assert.doesNotMatch(html2, /43\.94|29 of 66|N\/A: 300/);
});

test('outcomes card shows "Not available" without zeros when statistics are missing; no rate when nothing is resolved', () => {
  const data = outcomesFixture(); data.performance = null;
  const html = renderToStaticMarkup(createElement(CompliancePolicyOutcomes, { data }));
  assert.match(html, /Not available/);
  assert.doesNotMatch(html, />0</);
  const unresolved = outcomesFixture();
  Object.assign(unresolved.performance, { outcomes: { COMPLIANT: 0, NON_COMPLIANT: 0, UNCERTAIN: 4, NOT_CHECKED: 2 }, resolved_applicable: 0, compliance_rate: null });
  const html2 = renderToStaticMarkup(createElement(CompliancePolicyOutcomes, { data: unresolved }));
  assert.match(html2, /com-outcomes-rate-value">Not available</);
});

test('dashboard uses the new card and the pilot subtitle', () => {
  const page = readFileSync(new URL('../src/components/ComplianceDashboardPage.tsx', import.meta.url), 'utf8');
  assert.ok(page.includes('<CompliancePolicyOutcomes data={data} />'));
  assert.ok(page.includes('The pilot monitors four PPE policies (C001 to C004)'));
  assert.ok(!page.includes('Review all twelve policies'));
  assert.equal((page.match(/Saved policy outcomes/g) ?? []).length, 0);
});

const { complianceInitialTab } = await import('../src/utils/complianceDashboard.ts');
const { ComplianceAnalyticsPanels, ComplianceDetailedStatistics } = await import('../src/components/ComplianceDashboardPage.tsx');

test('Analytics is the default Compliance tab; an observation link opens Review', () => {
  const html = renderToStaticMarkup(createElement(ComplianceDashboardPage, { role: 'admin' }));
  assert.match(html, /role="tab" aria-selected="true"[^>]*>Analytics</);
  assert.match(html, /role="tabpanel"(?![^>]*hidden)[^>]*><section aria-label="Compliance analytics"/);
  assert.equal(complianceInitialTab(''), 'analytics');
  assert.equal(complianceInitialTab('#compliance'), 'analytics');
  assert.equal(complianceInitialTab('#compliance?observation_id=OBS-1'), 'review');
  assert.equal(complianceInitialTab('#compliance?observation_id='), 'review');
  assert.equal(complianceInitialTab('#incident-review?observation_id=OBS-1'), 'analytics');
});

test('Detailed statistics is a closed disclosure after the charts and keeps the statistics boxes', () => {
  const data = outcomesFixture();
  const panels = renderToStaticMarkup(createElement(ComplianceAnalyticsPanels, { data }));
  assert.match(panels, /Compliance outcomes/);
  assert.doesNotMatch(panels, /Compliance performance statistics/);
  const details = renderToStaticMarkup(createElement(ComplianceDetailedStatistics, { data }));
  assert.match(details, /^<details class="panel com-details"><summary[^>]*>Detailed statistics<\/summary>/);
  assert.doesNotMatch(details, /<details[^>]*open/);
  for (const text of ['Compliance performance statistics', 'Verification coverage', 'Compliance rate = Compliant / resolved applicable checks']) assert.ok(details.includes(text), text);
  const page = readFileSync(new URL('../src/components/ComplianceDashboardPage.tsx', import.meta.url), 'utf8');
  const order = ['<CompliancePolicyOutcomes data={data} />', '<ComplianceAnalyticsPanels data={data} />', '<ComplianceRuleChart data={data} />', '<ComplianceDetailedStatistics data={data} />'].map(text => page.indexOf(text));
  assert.ok(order.every(i => i >= 0)); assert.deepEqual([...order].sort((a, b) => a - b), order);
  assert.equal(renderToStaticMarkup(createElement(ComplianceDetailedStatistics, { data: { ...data, performance: null } })), '');
});
