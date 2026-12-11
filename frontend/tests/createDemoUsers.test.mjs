import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';

// The script never touches a real backend here: every request goes to the fake below.
const { run, DEMO_OFFICERS } = await import('../../scripts/create_demo_users.mjs');

const SEED_PASSWORD = 'Seed-Admin-Secret-91';
const DEMO_PASSWORD = 'Demo-Officer-Secret-47';
const TOKEN = 'tok.FAKE-JWT-abc123.sig';
const env = (extra = {}) => ({ SEED_EMAIL: 'admin@safesite.local', SEED_PASSWORD, DEMO_USER_PASSWORD: DEMO_PASSWORD, SEED_API: 'http://fake.test', ...extra });

/** In-memory backend with the same routes, status codes and response shapes the script relies on. */
function fakeBackend({ accounts = [], meRole = 'admin', usersStatus = 200, failPromoteFor = null, raceEmail = null } = {}) {
  const state = new Map(accounts.map((account, index) => [account.email, { user_id: `existing-${index}`, is_active: true, created_at: '2026-10-01T00:00:00+00:00', ...account }]));
  const calls = [];
  let next = 1;
  const json = (status, body) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
  const fetchImpl = async (url, init = {}) => {
    const method = init.method ?? 'GET';
    const path = new URL(url).pathname;
    const body = init.body ? JSON.parse(init.body) : undefined;
    calls.push({ method, path, body, auth: init.headers?.Authorization ?? null });
    const authed = init.headers?.Authorization === `Bearer ${TOKEN}`;
    if (method === 'POST' && path === '/auth/login') return body.password === SEED_PASSWORD ? json(200, { access_token: TOKEN, token_type: 'bearer' }) : json(401, { detail: 'Invalid email or password' });
    if (method === 'GET' && path === '/auth/me') return authed ? json(200, { user_id: 'admin-id', email: 'admin@safesite.local', role: meRole }) : json(401, { detail: 'Authentication required' });
    if (method === 'GET' && path === '/admin/users') {
      if (usersStatus !== 200) return json(usersStatus, { detail: usersStatus === 404 ? 'Not Found' : 'Admin role required' });
      if (raceEmail && !state.has(raceEmail) && calls.filter(c => c.path === '/admin/users').length === 1) {
        // The account appears right after the script's check, as if created by someone else.
        queueMicrotask(() => state.set(raceEmail, { user_id: 'race-id', email: raceEmail, role: 'user', is_active: true, created_at: null }));
      }
      const users = [...state.values()];
      return json(200, { total: users.length, active: users.length, inactive: 0, by_role: { user: 0, safety_officer: 0, admin: 0 }, users });
    }
    if (method === 'POST' && path === '/auth/signup') {
      if (state.has(body.email)) return json(409, { detail: 'Account already exists' });
      const account = { user_id: `new-${next++}`, email: body.email, role: 'user', is_active: true, created_at: '2026-12-11T00:00:00+00:00' };
      state.set(body.email, account);
      return json(201, { user_id: account.user_id, email: account.email, role: account.role });
    }
    const roleMatch = path.match(/^\/auth\/users\/([^/]+)\/role$/);
    if (method === 'PATCH' && roleMatch) {
      if (!authed) return json(401, { detail: 'Authentication required' });
      const account = [...state.values()].find(a => a.user_id === decodeURIComponent(roleMatch[1]));
      if (!account) return json(404, { detail: 'User not found' });
      if (account.email === failPromoteFor) return json(500, { detail: 'Internal error' });
      account.role = body.role;
      return json(200, { user_id: account.user_id, email: account.email, role: account.role });
    }
    return json(404, { detail: 'Not Found' });
  };
  return { fetchImpl, calls, state };
}

async function exec(backend, { argv = [], environment = env() } = {}) {
  const lines = [];
  const code = await run({ argv, env: environment, fetchImpl: backend.fetchImpl, out: line => lines.push(String(line)), err: line => lines.push(String(line)) });
  return { code, output: lines.join('\n') };
}

const writes = calls => calls.filter(c => c.method !== 'GET' && !(c.method === 'POST' && c.path === '/auth/login'));
const assertNoSecrets = output => {
  for (const secret of [SEED_PASSWORD, DEMO_PASSWORD, TOKEN]) assert.ok(!output.includes(secret), `output leaked ${secret}`);
};

test('the plan is exactly the three officer emails', () => {
  assert.deepEqual(DEMO_OFFICERS, ['officer.one@safesite.local', 'officer.two@safesite.local', 'officer.three@safesite.local']);
});

test('dry run sends no POST other than login and no PATCH, and reports create / skip / needs attention', async () => {
  const backend = fakeBackend({ accounts: [
    { email: 'officer.one@safesite.local', role: 'safety_officer' },
    { email: 'officer.two@safesite.local', role: 'user' },
  ] });
  const { code, output } = await exec(backend);
  assert.equal(code, 0, output);
  assert.deepEqual(writes(backend.calls), []);
  assert.ok(!backend.calls.some(c => c.method === 'PATCH'));
  assert.deepEqual(backend.calls.map(c => `${c.method} ${c.path}`), ['POST /auth/login', 'GET /auth/me', 'GET /admin/users']);
  assert.match(output, /DRY RUN/);
  assert.match(output, /officer\.one@safesite\.local\s+skip\s+already exists as safety_officer/);
  assert.match(output, /officer\.two@safesite\.local\s+needs attention\s+exists with role user; left unchanged/);
  assert.match(output, /officer\.three@safesite\.local\s+create/);
  assert.match(output, /Totals: create 1, skip 1, needs attention 1\. Existing accounts changed: 0\. Deleted: 0\./);
  assertNoSecrets(output);
});

test('apply creates only missing accounts, promotes only those, and never touches existing ones', async () => {
  const backend = fakeBackend({ accounts: [
    { email: 'officer.one@safesite.local', role: 'safety_officer' },
    { email: 'officer.two@safesite.local', role: 'user' },
  ] });
  const { code, output } = await exec(backend, { argv: ['--apply'] });
  assert.equal(code, 0, output);
  const w = writes(backend.calls);
  assert.deepEqual(w.map(c => `${c.method} ${c.path}`), ['POST /auth/signup', 'PATCH /auth/users/new-1/role']);
  assert.deepEqual(w[0].body, { email: 'officer.three@safesite.local', password: DEMO_PASSWORD });
  assert.equal(w[0].auth, null, 'sign-up is sent without the admin token');
  assert.deepEqual(w[1].body, { role: 'safety_officer' });
  assert.equal(backend.state.get('officer.two@safesite.local').role, 'user', 'existing "user" account is left unchanged');
  assert.equal(backend.state.get('officer.three@safesite.local').role, 'safety_officer');
  assert.ok(!backend.calls.some(c => c.method === 'DELETE'));
  assert.match(output, /officer\.three@safesite\.local CREATED and set to safety_officer/);
  assert.match(output, /Final state:/);
  assertNoSecrets(output);
});

test('re-running after apply changes nothing', async () => {
  const backend = fakeBackend();
  assert.equal((await exec(backend, { argv: ['--apply'] })).code, 0);
  assert.equal(writes(backend.calls).length, 6);
  backend.calls.length = 0;
  const { code, output } = await exec(backend, { argv: ['--apply'] });
  assert.equal(code, 0, output);
  assert.deepEqual(writes(backend.calls), []);
  assert.match(output, /Totals: create 0, skip 3, needs attention 0/);
});

test('stops when the logged-in account is not an admin, before listing or writing anything', async () => {
  for (const role of ['safety_officer', 'user']) {
    const backend = fakeBackend({ meRole: role });
    const { code, output } = await exec(backend, { argv: ['--apply'] });
    assert.equal(code, 1);
    assert.match(output, new RegExp(`ERROR: The logged-in account is not an Admin \\(role: ${role}\\)`));
    assert.ok(!backend.calls.some(c => c.path === '/admin/users'));
    assert.deepEqual(writes(backend.calls), []);
    assertNoSecrets(output);
  }
});

test('404 from GET /admin/users stops with a clear message and creates nothing', async () => {
  const backend = fakeBackend({ usersStatus: 404 });
  const { code, output } = await exec(backend, { argv: ['--apply'] });
  assert.equal(code, 1);
  assert.match(output, /ERROR: GET \/admin\/users was not found \(404\)\. Restart the backend with the Admin Users change, then rerun\. Nothing was created\./);
  assert.deepEqual(writes(backend.calls), []);
  assertNoSecrets(output);
});

test('403 from GET /admin/users stops without writing', async () => {
  const backend = fakeBackend({ usersStatus: 403 });
  const { code, output } = await exec(backend, { argv: ['--apply'] });
  assert.equal(code, 1);
  assert.match(output, /cannot list users/);
  assert.deepEqual(writes(backend.calls), []);
});

test('missing or invalid inputs stop before any request is sent', async () => {
  const cases = [
    [env({ SEED_EMAIL: '' }), [], /SEED_EMAIL and SEED_PASSWORD/],
    [env({ SEED_PASSWORD: undefined }), [], /SEED_EMAIL and SEED_PASSWORD/],
    [env({ DEMO_USER_PASSWORD: undefined }), [], /Set DEMO_USER_PASSWORD/],
    [env({ DEMO_USER_PASSWORD: 'short7!' }), [], /DEMO_USER_PASSWORD is too short/],
    [env({ DEMO_USER_PASSWORD: 'x'.repeat(1025) }), [], /DEMO_USER_PASSWORD is too long/],
    [env(), ['--force'], /Unknown argument\(s\): --force/],
  ];
  for (const [environment, argv, message] of cases) {
    const backend = fakeBackend();
    const { code, output } = await exec(backend, { argv, environment });
    assert.equal(code, 1, String(message));
    assert.match(output, message);
    assert.equal(backend.calls.length, 0, 'no request sent');
    assert.ok(!output.includes('short7!'));
    assertNoSecrets(output);
  }
});

test('wrong admin password: login fails and no secret is printed', async () => {
  const backend = fakeBackend();
  const { code, output } = await exec(backend, { environment: env({ SEED_PASSWORD: 'Wrong-Secret-000' }) });
  assert.equal(code, 1);
  assert.match(output, /Login failed \(Invalid email or password\)/);
  assert.ok(!output.includes('Wrong-Secret-000'));
});

test('an account created by someone else after the check is skipped, not promoted', async () => {
  const backend = fakeBackend({ raceEmail: 'officer.two@safesite.local' });
  const { code, output } = await exec(backend, { argv: ['--apply'] });
  assert.equal(code, 0, output);
  assert.match(output, /officer\.two@safesite\.local skipped: it was created by someone else after the check; left unchanged\./);
  assert.equal(backend.state.get('officer.two@safesite.local').role, 'user');
  assert.ok(!backend.calls.some(c => c.method === 'PATCH' && c.path === '/auth/users/race-id/role'));
});

test('a failed promotion stops, names the account and says it is left as user', async () => {
  const backend = fakeBackend({ failPromoteFor: 'officer.two@safesite.local' });
  const { code, output } = await exec(backend, { argv: ['--apply'] });
  assert.equal(code, 1);
  assert.match(output, /officer\.two@safesite\.local was created \(user id new-2\) but setting its role failed \(Internal error\)\. It is left as role user/);
  assert.ok(!backend.calls.some(c => c.body?.email === 'officer.three@safesite.local'), 'stops before the next account');
  assertNoSecrets(output);
  // A rerun then reports it as needing attention and does not promote it (strict skip).
  backend.calls.length = 0;
  const rerun = await exec(fakeBackend({ accounts: [...backend.state.values()] }));
  assert.match(rerun.output, /officer\.two@safesite\.local\s+needs attention\s+exists with role user/);
});

test('secrets echoed back by the server are redacted', async () => {
  const backend = fakeBackend();
  const original = backend.fetchImpl;
  backend.fetchImpl = async (url, init) => new URL(url).pathname === '/auth/signup'
    ? new Response(JSON.stringify({ detail: `bad password ${DEMO_PASSWORD}` }), { status: 422 })
    : original(url, init);
  const { code, output } = await exec(backend, { argv: ['--apply'] });
  assert.equal(code, 1);
  assert.match(output, /sign-up failed \(bad password \[redacted\]\)/);
  assertNoSecrets(output);
});

test('script source has no hard-coded password and no SQL or delete calls', () => {
  // Usage comments show '...' placeholders; only code is checked.
  const source = readFileSync(new URL('../../scripts/create_demo_users.mjs', import.meta.url), 'utf8').replace(/^\s*\/\/.*$/gm, '');
  assert.doesNotMatch(source, /password\s*[:=]\s*['"`][^'"`]+['"`]/i);
  assert.doesNotMatch(source, /method:\s*'DELETE'|\bINSERT\b|\bUPDATE\s+\w+\s+SET\b|psycopg|pg\b/);
  assert.doesNotMatch(source, /writeFile|appendFile|console\.log\([^)]*(password|token)/i);
});
