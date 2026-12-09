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
    // AppShell imports stylesheets; load them as empty modules so the shell can be rendered here.
    if (url.endsWith('.css')) return { format: 'module', shortCircuit: true, source: '' };
    if (/\.(ts|tsx)$/.test(url) && url.includes('/frontend/src/')) return { format: 'module', shortCircuit: true, source: ts.transpileModule(readFileSync(new URL(url), 'utf8'), { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2023, jsx: ts.JsxEmit.ReactJSX } }).outputText };
    return next(url, context);
  },
});
const { createElement } = await import('react');
const { renderToStaticMarkup } = await import('react-dom/server');
const { isAdminFeedbackSummary, submitFeedback, fetchAdminFeedback, pageFeedbackTarget, feedbackTargets, showsFeedbackControl } = await import('../src/api/feedback.ts');
const { AppShell } = await import('../src/components/AppShell.tsx');
const { appSectionOptions } = await import('../src/types/navigation.ts');
const { FeedbackControl } = await import('../src/components/FeedbackControl.tsx');
const { AdminFeedbackView, feedbackCharts } = await import('../src/components/AdminFeedbackPanel.tsx');

const summary = () => ({
  total: 3, day_window_days: 30,
  by_category: { satisfied: 2, area_to_improve: 0, not_satisfied: 1, problem_not_addressed: 0 },
  by_target: { overview: 0, safety_agent: 1, observations: 0, cases_and_alerts: 0, work_areas: 0, recurrence: 0, compliance: 1, insurance: 1, reporting: 0, profile: 0, settings: 0, admin: 0 },
  by_day: [{ day: '2026-12-09', count: 3 }],
  recent: [{ feedback_id: 3, user_id: 'u-1', category: 'satisfied', target: 'compliance', comment: 'Clear', created_at: '2026-12-09T10:00:00+00:00' }],
});

test('feedback control offers the four categories, a 500-character comment and no user fields', () => {
  const html = renderToStaticMarkup(createElement(FeedbackControl, { target: 'compliance' }));
  for (const label of ['Feedback', 'Satisfied', 'Area to improve', 'Not satisfied', 'Problem not addressed', 'How is the Compliance page working for you?'])
    assert.ok(html.includes(label), label);
  assert.match(html, /maxLength="500"/);
  assert.doesNotMatch(html, /<details[^>]*open/);
  assert.doesNotMatch(html, /email/i);
});

test('summary validation rejects incomplete data instead of reading it as zero', () => {
  assert.equal(isAdminFeedbackSummary(summary()), true);
  const broken = summary(); delete broken.by_category.not_satisfied;
  assert.equal(isAdminFeedbackSummary(broken), false);
  assert.equal(isAdminFeedbackSummary(null), false);
});

test('charts keep categories and pages separate with text labels', () => {
  const charts = feedbackCharts(summary());
  assert.deepEqual(charts.byCategory.map(d => [d.label, d.value]), [['Satisfied', 2], ['Area to improve', 0], ['Not satisfied', 1], ['Problem not addressed', 0]]);
  assert.equal(charts.byTarget.find(d => d.key === 'safety_agent').value, 1);
  assert.deepEqual(charts.byDay.map(d => d.label), ['2026-12-09']);
});

test('admin view shows "No feedback yet" when empty and "unavailable" on error, never a 0 tile', () => {
  const empty = { ...summary(), total: 0, by_day: [], recent: [],
    by_category: { satisfied: 0, area_to_improve: 0, not_satisfied: 0, problem_not_addressed: 0 },
    by_target: Object.fromEntries(feedbackTargets.map(item => [item.id, 0])) };
  assert.match(renderToStaticMarkup(createElement(AdminFeedbackView, { load: { state: 'ready', data: empty } })), /No feedback yet/);
  const failed = renderToStaticMarkup(createElement(AdminFeedbackView, { load: { state: 'error', message: 'Admin role required' } }));
  assert.match(failed, /Feedback unavailable/);
  assert.match(failed, /Not available/);
});

test('admin view lists recent comments with category, page and user id only', () => {
  const html = renderToStaticMarkup(createElement(AdminFeedbackView, { load: { state: 'ready', data: summary() } }));
  for (const text of ['Feedback by category', 'Feedback by agent or page', 'Feedback by day', 'Most recent comments', 'Clear', 'user u-1'])
    assert.ok(html.includes(text), text);
  assert.doesNotMatch(html, /<a\s|<img\s/);
});

test('client posts to /feedback without a user id and reads /admin/feedback', async t => {
  const calls = [];
  t.mock.method(globalThis, 'fetch', async (url, init = {}) => {
    calls.push({ url: String(url), method: init.method ?? 'GET', body: init.body });
    if (String(url).endsWith('/feedback') && init.method === 'POST') return Response.json({ feedback_id: 1, user_id: 'u-1', category: 'satisfied', target: 'reporting', comment: null, created_at: '2026-12-09T10:00:00+00:00' }, { status: 201 });
    return Response.json(summary());
  });
  await submitFeedback({ category: 'satisfied', target: 'reporting', comment: '   ' });
  assert.deepEqual(JSON.parse(calls[0].body), { category: 'satisfied', target: 'reporting', comment: null });
  assert.equal((await fetchAdminFeedback()).total, 3);
  assert.ok(calls[1].url.endsWith('/admin/feedback'));
});

test('one global feedback control lives in the app shell; no per-page copies remain', () => {
  const read = path => readFileSync(new URL(path, import.meta.url), 'utf8');
  const shell = read('../src/components/AppShell.tsx');
  assert.ok(shell.includes('{showsFeedbackControl(user.role) && <FeedbackControl key={activeSection} target={pageFeedbackTarget(activeSection)} />}'));
  for (const page of ['../src/App.tsx', '../src/components/ComplianceDashboardPage.tsx', '../src/components/InsuranceDashboardPage.tsx', '../src/components/ReportsPage.tsx'])
    assert.ok(!read(page).includes('FeedbackControl'), page);
});

test('every app page maps to one allowed feedback page name, matching the backend list', () => {
  const pages = [...appSectionOptions.map(option => option.id), 'profile', 'settings', 'admin'];
  const allowed = new Set(feedbackTargets.map(item => item.id));
  for (const page of pages) assert.ok(allowed.has(pageFeedbackTarget(page)), page);
  assert.equal(new Set(pages.map(pageFeedbackTarget)).size, pages.length);
  assert.deepEqual([...allowed].sort(), ['admin', 'cases_and_alerts', 'compliance', 'insurance', 'observations', 'overview', 'profile', 'recurrence', 'reporting', 'safety_agent', 'settings', 'work_areas']);
  const backend = readFileSync(new URL('../../backend/app/db_models.py', import.meta.url), 'utf8');
  for (const id of allowed) assert.ok(backend.includes(`'${id}'`), id);
});

test('dev server proxies the feedback and admin API paths to the backend', () => {
  const vite = readFileSync(new URL('../vite.config.ts', import.meta.url), 'utf8');
  for (const path of ["'/feedback'", "'/admin'"]) assert.ok(vite.includes(path), path);
});

test('top-bar Feedback control is shown for user and safety_officer, hidden for admin', t => {
  // AppShell reads window.matchMedia once for its desktop layout; give the render a minimal stand-in.
  const hadWindow = 'window' in globalThis;
  if (!hadWindow) globalThis.window = { matchMedia: () => ({ matches: true, addEventListener() {}, removeEventListener() {} }) };
  t.after(() => { if (!hadWindow) delete globalThis.window; });
  const render = role => renderToStaticMarkup(createElement(AppShell, {
    activeSection: 'compliance', onNavigate: () => {}, onLogout: () => {}, isSidebarCollapsed: false, onSidebarCollapsedChange: () => {},
    user: { user_id: `u-${role}`, email: `${role}@example.test`, role, display_name: role },
  }, createElement('p', null, 'page content')));
  for (const role of ['user', 'safety_officer']) {
    const html = render(role);
    assert.match(html, /class="fb-control"/, role);
    assert.match(html, />Feedback</, role);
  }
  const admin = render('admin');
  assert.doesNotMatch(admin, /fb-control|>Feedback</);
  assert.match(admin, /page content/);
  assert.match(admin, /Admin overview/); // the rest of the shell is unchanged for admins
  assert.equal(showsFeedbackControl('admin'), false);
  assert.equal(showsFeedbackControl('safety_officer'), true);
  assert.equal(showsFeedbackControl('user'), true);
});
