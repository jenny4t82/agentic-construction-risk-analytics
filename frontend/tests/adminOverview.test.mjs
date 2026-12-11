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
const { adminTiles, tileValueLabel, complianceStatusChart, alertStatusChart, landingPage, observationBandChart, workAreaFindingChart, findingRiskChart } = await import('../src/utils/adminOverview.ts');
const { AdminOverviewView, adminLoaders } = await import('../src/components/AdminOverviewPage.tsx');
const { isAppPage, appSectionOptions } = await import('../src/types/navigation.ts');

const empty = { observations: null, cases: null, zones: null, complianceAnalytics: null, complianceOverview: null, insurance: null };
const full = () => ({
  observations: { total: 45 },
  cases: { total_cases: 12, total_alerts: 19 },
  zones: { alert_status_counts: { open: 7, acknowledged: 3, resolved: 8, dismissed: 1 } },
  complianceAnalytics: { observations: { total: 45, evaluated: 43 }, catalogue_statuses: { COMPLIANT: 40, NON_COMPLIANT: 32, UNCERTAIN: 60, NOT_CHECKED: 0, NOT_APPLICABLE: 300 } },
  complianceOverview: { saved_evaluation_count: 87, review_pending_result_count: 55 },
  insurance: { incidents: { total: 13, with_assessment: 12 }, assessments: { historical_versions: 14 } },
});
const value = (tiles, key) => tileValueLabel(tiles.find(tile => tile.key === key));

test('missing sources read "Not available", never 0; there is no Reporting Agent tile', () => {
  const tiles = adminTiles(empty);
  for (const tile of tiles) assert.equal(tileValueLabel(tile), 'Not available', tile.key);
  assert.ok(!tiles.some(tile => tile.key === 'reports' || tile.agent === 'Reporting Agent'));
  assert.ok(!tiles.some(tile => tileValueLabel(tile) === '0'));
});

test('observations, Safety Cases and alerts stay separate tiles; real zeros are shown', () => {
  const sources = full();
  const tiles = adminTiles(sources);
  assert.equal(value(tiles, 'observations'), '45');
  assert.equal(value(tiles, 'cases'), '12');
  assert.equal(value(tiles, 'alerts'), '19');
  assert.equal(value(tiles, 'evaluated'), '43 of 45');
  assert.equal(value(tiles, 'assessed-incidents'), '12 of 13');
  sources.zones.alert_status_counts.open = 0;
  assert.equal(value(adminTiles(sources), 'open-alerts'), '0');
});

test('invalid numbers are rejected rather than shown', () => {
  const sources = full();
  sources.observations.total = -1;
  sources.complianceAnalytics.observations.evaluated = 99;
  const tiles = adminTiles(sources);
  assert.equal(value(tiles, 'observations'), 'Not available');
  assert.equal(value(tiles, 'evaluated'), 'Not available');
});

test('compliance chart keeps four statuses separate and N/A outside the chart', () => {
  const chart = complianceStatusChart(full().complianceAnalytics);
  assert.deepEqual(chart.data.map(d => [d.key, d.tone]), [['COMPLIANT', 'low'], ['NON_COMPLIANT', 'critical'], ['UNCERTAIN', 'uncertain'], ['NOT_CHECKED', 'pending']]);
  assert.equal(chart.notApplicable, 300);
  assert.ok(chart.data.every(d => d.tooltip.length > 0));
  assert.equal(complianceStatusChart(null), null);
  assert.equal(complianceStatusChart({ catalogue_statuses: { COMPLIANT: 1 } }), null);
});

test('alert chart uses the four alert states only', () => {
  assert.deepEqual(alertStatusChart(full().zones).map(d => d.value), [7, 3, 8, 1]);
  assert.equal(alertStatusChart(null), null);
});

test('view renders totals and charts without record links; the "Not recorded yet" panel is absent', () => {
  const html = renderToStaticMarkup(createElement(AdminOverviewView, { sources: richSources(), loading: false }));
  for (const text of ['Admin overview', 'Observations recorded', 'Safety Cases', 'Open alerts', 'Compliance policy checks by status', 'Alerts by status'])
    assert.ok(html.includes(text), `missing ${text}`);
  assert.ok(!html.includes('adm-not-recorded'));
  assert.doesNotMatch(html, /Not recorded yet|Agent runs, durations and errors|Users and logins|Trends over time/);
  assert.doesNotMatch(html, /<a\s|<img\s/);
});

test('view shows "Not available" when every source failed', () => {
  const html = renderToStaticMarkup(createElement(AdminOverviewView, { sources: empty, loading: false }));
  assert.match(html, /Not available/);
  assert.doesNotMatch(html, /adm-value">0</);
});

test('page source is read-only, has no role controls and no record navigation', () => {
  const page = readFileSync(new URL('../src/components/AdminOverviewPage.tsx', import.meta.url), 'utf8');
  const util = readFileSync(new URL('../src/utils/adminOverview.ts', import.meta.url), 'utf8');
  for (const source of [page, util]) {
    assert.doesNotMatch(source, /method:\s*'(POST|PUT|PATCH|DELETE)'/);
    assert.doesNotMatch(source, /\/role|onNavigate|window\.location|href=/);
  }
});

test('admin route and sidebar are admin-only; landing-page options unchanged', () => {
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  const shell = readFileSync(new URL('../src/components/AppShell.tsx', import.meta.url), 'utf8');
  assert.ok(app.includes("section === 'admin' && (user.role === 'admin' ? <AdminOverviewPage feedback={<AdminFeedbackPanel />} users={<AdminUsersPanel />} /> :"));
  assert.ok(shell.includes("user.role === 'admin' ? [...groups, adminGroup] : groups"));
  assert.equal(isAppPage('admin'), true);
  assert.ok(!appSectionOptions.some(option => option.id === 'admin'));
  const frontend = [app, shell].join('\n');
  assert.doesNotMatch(frontend, /users\/.*\/role/);
});

// Complete analytics fixtures, copied from the Compliance and Insurance dashboard tests, so the reused panels render fully.
const complianceResult=()=>({total:3,verified_applicable:2,unknown_applicability:1,not_applicable:0,unavailable:0,with_review_history:1,unresolved:2,COMPLIANT:1,NON_COMPLIANT:1,UNCERTAIN:1});
const complianceFixture=()=>({schema_version:'compliance-analytics-v1',scope:{work_area:null,start:null,end:null},observations:{total:125,evaluated:12,not_checked:113,supported_evaluated:10,legacy_only:2,unavailable:1},evaluations:{latest:12,with_review_history:4,with_unresolved_supported_results:8},supported_results:{...complianceResult(),unsupported:24},supported_outcomes:{COMPLIANT:7,NON_COMPLIANT:9,UNCERTAIN:11},applicable_outcomes:{COMPLIANT:1,NON_COMPLIANT:1,UNCERTAIN:2},rules:{C001:complianceResult(),C003:complianceResult(),C004:complianceResult()},compliance_rate:50,compliance_rate_numerator:1,compliance_rate_denominator:2});
const insuranceFixture=()=>({schema_version:'insurance-analytics-v1',scope:{work_area:null,start:null,end:null,timestamp_basis:'insurance_incident_drafts.created_at',interval:'start inclusive, end exclusive',ownership:'owned_incidents',latest_assessment:'version desc',latest_review:'created_at desc',financial_unit:'currency and basis separated',review_status:'all'},incidents:{total:9,with_assessment:7,without_assessment:2,with_any_review_history:4,with_latest_review_history:3,with_incomplete_or_unavailable_latest:6},assessments:{historical_versions:15,latest:7,unsupported_report:1,unavailable_report:1,saved_review_required:6,saved_review_not_required:0,saved_review_requirement_unavailable:1},severity:{none_reported:1,minor:1,moderate:1,serious:1,fatal:1,unknown:1,unavailable:1},severity_evidence_status:{verified:1,reported_unverified:3,conflicting:1,unknown:1,unavailable:1},reviews:{reviewed:2,more_information_required:1,unreviewed:3,unavailable:1,latest_assessment_review_records:5},financial:{complete:2,partial:2,missing:2,unavailable:1},currencies:[{currency:'USD',basis:'recorded',assessed_incidents:3,complete:1,partial:1,missing:1,subtotal_contributors:2,known_component_subtotal:'123456789012345678901234567890.123456789',complete_exposure_contributors:1,complete_exposure_total:'0'},{currency:'USD',basis:'hypothetical',assessed_incidents:2,complete:1,partial:1,missing:0,subtotal_contributors:2,known_component_subtotal:'80.10',complete_exposure_contributors:1,complete_exposure_total:'50.00'},{currency:'INR',basis:null,assessed_incidents:1,complete:0,partial:0,missing:1,subtotal_contributors:0,known_component_subtotal:null,complete_exposure_contributors:0,complete_exposure_total:null}]});
const richSources = () => {
  const sources = full();
  sources.complianceAnalytics = { ...complianceFixture(), catalogue_statuses: full().complianceAnalytics.catalogue_statuses };
  sources.insurance = insuranceFixture();
  sources.observations.observation_counts = { Low: 10, Moderate: 8, High: 6, Critical: 2, Pending: 4 };
  sources.zones.violations_by_work_area = [{ work_area: 'Zone A', violation_count: 5 }, { work_area: 'Zone B', violation_count: 9 }];
  sources.zones.risk_level_distribution = { Low: 3, Moderate: 4, High: 5, Critical: 1, pending: 1 };
  return sources;
};

test('admins land on the Admin overview; other roles keep their saved landing page', () => {
  assert.equal(landingPage('admin', 'overview'), 'admin');
  assert.equal(landingPage('admin', 'compliance'), 'admin');
  assert.equal(landingPage('user', 'compliance'), 'compliance');
  assert.equal(landingPage('safety_officer', 'overview'), 'overview');
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  // An explicit page in the URL still wins over the landing choice.
  assert.ok(app.includes('explicitPageFromLocation() ?? landingPage(user.role, loadUserPreferences(user.user_id).preferences.defaultLandingPage)'));
});

test('Safety charts use real counts, keep Pending apart from Low, and are null when missing', () => {
  const sources = richSources();
  const bands = observationBandChart(sources.observations);
  assert.deepEqual(bands.map(d => [d.key, d.value]), [['Critical', 2], ['High', 6], ['Moderate', 8], ['Low', 10], ['Pending', 4]]);
  assert.equal(bands.find(d => d.key === 'Pending').tone, 'pending');
  assert.deepEqual(workAreaFindingChart(sources.zones).map(d => d.key), ['Zone B', 'Zone A']);
  assert.equal(findingRiskChart(sources.zones).find(d => d.key === 'pending').tone, 'pending');
  for (const chart of [observationBandChart(null), workAreaFindingChart(null), findingRiskChart(null), observationBandChart({}), findingRiskChart({ risk_level_distribution: { Low: 1 } })])
    assert.equal(chart, null);
});

test('agent sections render in order: Safety, Compliance, Insurance; the Reporting Agent section is absent', () => {
  const html = renderToStaticMarkup(createElement(AdminOverviewView, { sources: richSources(), loading: false }));
  const positions = ['adm-safety-title', 'adm-compliance-title', 'adm-insurance-title'].map(id => html.indexOf(`id="${id}"`));
  assert.ok(positions.every(p => p >= 0));
  assert.deepEqual([...positions].sort((a, b) => a - b), positions);
  assert.ok(!html.includes('adm-reporting-title'));
  assert.doesNotMatch(html, /Reporting Agent|Report runs are not stored anywhere/);
  // Nothing follows the three agent sections except the feedback slot: no "Not recorded yet" panel.
  assert.ok(!html.includes('adm-not-recorded-title'));
  const sections = [...html.matchAll(/<h3 id="(adm-[a-z-]+-title)"/g)].map(match => match[1]);
  assert.deepEqual(sections, ['adm-safety-title', 'adm-compliance-title', 'adm-insurance-title']);
  for (const text of ['Observations by risk band', 'Findings by work area', 'Finding risk level distribution', 'Alerts by status'])
    assert.ok(html.includes(text), `missing ${text}`);
});

test('one failed source shows "Not available" for its section only; others still render', () => {
  const sources = richSources();
  sources.insurance = null;
  const html = renderToStaticMarkup(createElement(AdminOverviewView, { sources, loading: false }));
  assert.match(html, /Insurance analytics: Not available/);
  assert.ok(html.includes('Observations by risk band'));
  assert.ok(html.includes('Compliance policy checks by status'));
  assert.doesNotMatch(html, /Compliance analytics: Not available/);
});

test('sections load independently: one still loading does not hide the others', () => {
  const html = renderToStaticMarkup(createElement(AdminOverviewView, { sources: { ...richSources(), insurance: null }, loading: { insurance: true } }));
  assert.match(html, /Loading Insurance analytics/);
  assert.ok(html.includes('45'));
});

test('Insurance with no incidents shows its own empty state, not the "create below" prompt', () => {
  const sources = richSources();
  sources.insurance = { incidents: { total: 0, with_assessment: 0 }, assessments: { historical_versions: 0 } };
  const html = renderToStaticMarkup(createElement(AdminOverviewView, { sources, loading: false }));
  assert.match(html, /No incidents in scope/);
  assert.doesNotMatch(html, /below/);
});

test('admin page shows no record links, registers or images', () => {
  const html = renderToStaticMarkup(createElement(AdminOverviewView, { sources: richSources(), loading: false }));
  assert.doesNotMatch(html, /<a\s|<img\s|href=/);
  assert.doesNotMatch(html, /Open saved records|Incident register|Saved records/i);
  const page = readFileSync(new URL('../src/components/AdminOverviewPage.tsx', import.meta.url), 'utf8');
  assert.doesNotMatch(page, /InsuranceIncidentWorkspace|ObservationHistory|PolicyCatalogue|ComplianceManagementPanels|openRecords/);
});

test('page makes exactly 8 requests on load: 6 aggregate sources plus the feedback summary and the user list', () => {
  assert.deepEqual(Object.keys(adminLoaders), ['observations', 'cases', 'zones', 'complianceAnalytics', 'complianceOverview', 'insurance']);
  const panel = readFileSync(new URL('../src/components/AdminFeedbackPanel.tsx', import.meta.url), 'utf8');
  assert.equal((panel.match(/fetchAdminFeedback\(/g) ?? []).length, 1);
  const users = readFileSync(new URL('../src/components/AdminUsersPanel.tsx', import.meta.url), 'utf8');
  assert.equal((users.match(/fetchAdminUsers\(/g) ?? []).length, 1);
});

test('with a Users slot the admin page shows Overview and Users tabs; Overview content is unchanged', () => {
  const html = renderToStaticMarkup(createElement(AdminOverviewView, { sources: richSources(), loading: false, users: createElement('p', null, 'USERS-SLOT') }));
  assert.match(html, /role="tablist"/);
  assert.match(html, /role="tab"[^>]*aria-selected="true"[^>]*>Overview</);
  assert.match(html, /role="tab"[^>]*aria-selected="false"[^>]*>Users</);
  assert.ok(html.includes('USERS-SLOT'));
  for (const text of ['Observations recorded', 'Safety Cases', 'Compliance policy checks by status', 'Alerts by status']) assert.ok(html.includes(text), `missing ${text}`);
  // The Users panel is present but hidden until its tab is chosen.
  assert.match(html, /role="tabpanel"[^>]*hidden=""[^>]*><p>USERS-SLOT/);
});

test('without a Users slot the admin page renders as before, with no tabs', () => {
  const html = renderToStaticMarkup(createElement(AdminOverviewView, { sources: richSources(), loading: false }));
  assert.doesNotMatch(html, /role="tablist"/);
  assert.ok(html.includes('Observations recorded'));
});
