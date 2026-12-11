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
    if (url.endsWith('.css')) return { format: 'module', shortCircuit: true, source: '' };
    if (/\.(ts|tsx)$/.test(url) && url.includes('/frontend/src/')) return { format: 'module', shortCircuit: true, source: ts.transpileModule(readFileSync(new URL(url), 'utf8'), { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2023, jsx: ts.JsxEmit.ReactJSX } }).outputText };
    return next(url, context);
  },
});
const { createElement } = await import('react');
const { renderToStaticMarkup } = await import('react-dom/server');
const { isAdminUsersSummary, fetchAdminUsers, filterUsersByEmail, registeredDate, roleDisplayLabel, userGroupCounts } = await import('../src/api/adminUsers.ts');
const { AdminUsersView } = await import('../src/components/AdminUsersPanel.tsx');

const summary = () => ({
  total: 4, active: 3, inactive: 1,
  by_role: { user: 2, safety_officer: 1, admin: 1 },
  users: [
    { user_id: 'u1', email: 'worker@example.com', role: 'user', is_active: true, created_at: '2026-10-01T09:30:00+00:00' },
    { user_id: 'u2', email: 'former@example.com', role: 'user', is_active: false, created_at: '2026-10-02T09:30:00+00:00' },
    { user_id: 'u3', email: 'officer@example.com', role: 'safety_officer', is_active: true, created_at: '2026-10-03T09:30:00+00:00' },
    { user_id: 'u4', email: 'admin@example.com', role: 'admin', is_active: true, created_at: '2026-10-04T09:30:00+00:00' },
  ],
});
const render = (load, initialSearch) => renderToStaticMarkup(createElement(AdminUsersView, { load, initialSearch }));
const tile = (html, label) => html.match(new RegExp(`<dt>${label}</dt><dd class="([^"]+)">([^<]*)<`))?.slice(1);
const cellsFor = (html, email) => [...(html.match(new RegExp(`<tr><td[^>]*>${email.replace('.', '\\.')}</td>(.*?)</tr>`))?.[1] ?? '').matchAll(/<td[^>]*>([^<]*)<\/td>/g)].map(m => m[1]);

test('tiles are Total users, Safety officers (user + safety_officer) and Admin only', () => {
  const html = render({ state: 'ready', data: summary() });
  assert.deepEqual([...html.matchAll(/<dt>([^<]+)<\/dt>/g)].map(m => m[1]), ['Total users', 'Safety officers', 'Admin']);
  assert.deepEqual(tile(html, 'Total users'), ['adm-value', '4']);
  assert.deepEqual(tile(html, 'Safety officers'), ['adm-value', '3']);
  assert.deepEqual(tile(html, 'Admin'), ['adm-value', '1']);
  assert.ok(html.includes('3 active, 1 deactivated'));
  assert.doesNotMatch(html, /<dt>User<\/dt>|<dt>Safety Officer<\/dt>/);
});

test('Role column shows "Safety Officer" for user and safety_officer, "Admin" for admin; other columns kept', () => {
  const html = render({ state: 'ready', data: summary() });
  for (const header of ['Email', 'Role', 'Registered', 'Status']) assert.match(html, new RegExp(`<th scope="col"[^>]*>${header}</th>`));
  assert.deepEqual(cellsFor(html, 'worker@example.com'), ['Safety Officer', '2026-10-01', 'Active']);
  assert.deepEqual(cellsFor(html, 'former@example.com'), ['Safety Officer', '2026-10-02', 'Deactivated']);
  assert.deepEqual(cellsFor(html, 'officer@example.com'), ['Safety Officer', '2026-10-03', 'Active']);
  assert.deepEqual(cellsFor(html, 'admin@example.com'), ['Admin', '2026-10-04', 'Active']);
  assert.doesNotMatch(html, /safety_officer|<td[^>]*>User<\/td>/);
  assert.ok(html.includes('User accounts (4 of 4)'));
});

test('failure reads "Not available", never 0, and shows no table', () => {
  const html = render({ state: 'error', message: 'Admin role required' });
  for (const label of ['Total users', 'Safety officers', 'Admin']) assert.deepEqual(tile(html, label), ['adm-value is-missing', 'Not available'], label);
  assert.doesNotMatch(html, /adm-value">0</);
  assert.doesNotMatch(html, /<table/);
  assert.ok(html.includes('Admin role required'));
});

test('a missing role count makes its group "Not available", not 0', () => {
  assert.deepEqual(userGroupCounts({ user: 2, safety_officer: 1, admin: 1 }), { safetyOfficers: 3, admin: 1 });
  assert.deepEqual(userGroupCounts({ user: 2, admin: 1 }), { safetyOfficers: null, admin: 1 });
  assert.deepEqual(userGroupCounts({ safety_officer: 1, admin: 1 }), { safetyOfficers: null, admin: 1 });
  assert.deepEqual(userGroupCounts({ user: 2, safety_officer: 1 }), { safetyOfficers: 3, admin: null });
  assert.deepEqual(userGroupCounts({ user: -1, safety_officer: 1, admin: 'x' }), { safetyOfficers: null, admin: null });
  assert.deepEqual(userGroupCounts(null), { safetyOfficers: null, admin: null });
  const partial = { ...summary(), by_role: { user: 2, admin: 1 } };
  const html = render({ state: 'ready', data: partial });
  assert.deepEqual(tile(html, 'Safety officers'), ['adm-value is-missing', 'Not available']);
  assert.deepEqual(tile(html, 'Admin'), ['adm-value', '1']);
  // The fetch guard rejects such a response outright, so the live page shows the failure state instead.
  assert.equal(isAdminUsersSummary(partial), false);
});

test('real zeros are shown as 0', () => {
  const data = { total: 1, active: 1, inactive: 0, by_role: { user: 0, safety_officer: 0, admin: 1 }, users: [summary().users[3]] };
  const html = render({ state: 'ready', data });
  assert.deepEqual(tile(html, 'Safety officers'), ['adm-value', '0']);
  assert.deepEqual(tile(html, 'Admin'), ['adm-value', '1']);
});

test('loading state shows Loading, not numbers', () => {
  const html = render({ state: 'loading' });
  assert.match(html, /Loading\.\.\./);
  assert.doesNotMatch(html, /adm-value">\d/);
});

test('search filters rows by email, case-insensitively; totals stay the same', () => {
  const html = render({ state: 'ready', data: summary() }, '  OFFICER ');
  assert.ok(html.includes('officer@example.com'));
  assert.ok(!html.includes('worker@example.com'));
  assert.ok(html.includes('User accounts (1 of 4)'));
  assert.deepEqual(tile(html, 'Total users'), ['adm-value', '4']);
  assert.ok(render({ state: 'ready', data: summary() }, 'nobody').includes('No accounts match'));
  assert.deepEqual(filterUsersByEmail(summary().users, '').map(row => row.user_id), ['u1', 'u2', 'u3', 'u4']);
});

test('zero accounts is a recorded count, not missing data', () => {
  const html = render({ state: 'ready', data: { total: 0, active: 0, inactive: 0, by_role: { user: 0, safety_officer: 0, admin: 0 }, users: [] } });
  assert.deepEqual(tile(html, 'Total users'), ['adm-value', '0']);
  assert.ok(html.includes('No user accounts yet'));
});

test('summary guard rejects malformed or inconsistent data', () => {
  assert.equal(isAdminUsersSummary(summary()), true);
  const bad = [
    { ...summary(), total: -1 },
    { ...summary(), active: 2 },
    { ...summary(), by_role: { user: 2, admin: 1 } },
    { ...summary(), by_role: { user: 9, safety_officer: 1, admin: 1 } },
    { ...summary(), users: [{ ...summary().users[0], role: 'owner' }] },
    null,
  ];
  for (const value of bad) assert.equal(isAdminUsersSummary(value), false);
});

test('role labels and dates are plain and never invented', () => {
  assert.equal(roleDisplayLabel('user'), 'Safety Officer');
  assert.equal(roleDisplayLabel('safety_officer'), 'Safety Officer');
  assert.equal(roleDisplayLabel('admin'), 'Admin');
  assert.equal(roleDisplayLabel('owner'), 'Unknown role');
  assert.equal(registeredDate(null), 'Not available');
  assert.equal(registeredDate('not a date'), 'Not available');
  assert.equal(registeredDate('2026-10-01T23:30:00+00:00'), '2026-10-01');
});

test('fetch calls GET /admin/users and surfaces a 403 as an error', async () => {
  const calls = [];
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async (input, init = {}) => { calls.push([String(input), init.method ?? 'GET']); return new Response(JSON.stringify(summary()), { status: 200 }); };
    assert.equal((await fetchAdminUsers()).total, 4);
    assert.deepEqual(calls, [['/admin/users', 'GET']]);
    globalThis.fetch = async () => new Response(JSON.stringify({ detail: 'Admin role required' }), { status: 403 });
    await assert.rejects(fetchAdminUsers(), /Admin role required/);
  } finally { globalThis.fetch = original; }
});

test('source is read-only and never mentions passwords or tokens', () => {
  const api = readFileSync(new URL('../src/api/adminUsers.ts', import.meta.url), 'utf8');
  const panel = readFileSync(new URL('../src/components/AdminUsersPanel.tsx', import.meta.url), 'utf8');
  // Comments may explain what is excluded; only code is checked.
  for (const source of [api, panel].map(text => text.replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, ''))) {
    assert.doesNotMatch(source, /method:\s*'(POST|PUT|PATCH|DELETE)'/);
    assert.doesNotMatch(source, /password|hash|token|\/role|deactivate\(|onNavigate|href=/i);
  }
  const html = render({ state: 'ready', data: summary() });
  assert.doesNotMatch(html, /password|token|<button/i);
});

test('Users tab is wired only inside the admin-only branch; the Feedback control stays hidden for admin', () => {
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  const shell = readFileSync(new URL('../src/components/AppShell.tsx', import.meta.url), 'utf8');
  const feedback = readFileSync(new URL('../src/api/feedback.ts', import.meta.url), 'utf8');
  assert.equal(app.match(/<AdminUsersPanel \/>/g)?.length, 1);
  assert.ok(app.includes("user.role === 'admin' ? <AdminOverviewPage feedback={<AdminFeedbackPanel />} users={<AdminUsersPanel />} /> : <p role=\"alert\" className=\"panel p-6\">Administrator access required.</p>"));
  assert.ok(shell.includes("user.role === 'admin' ? [...groups, adminGroup] : groups"));
  assert.ok(feedback.includes("export const showsFeedbackControl = (role: string): boolean => role !== 'admin';"));
});
