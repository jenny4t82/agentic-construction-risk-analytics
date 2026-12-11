// Create 3 demo Safety Officer accounts through the app's own API (synthetic university project data).
//
// Uses the same calls as the app: POST /auth/signup (server hashes and validates the password and
// always assigns role "user"), then PATCH /auth/users/{user_id}/role to "safety_officer" (Admin only).
// Existing accounts are NEVER changed: an email that already exists is skipped, and one that exists
// with a different role is reported as "needs attention" and left as it is. Never deletes anything.
// Passwords and tokens are never printed, logged or written to disk.
//
// Default is a DRY RUN. Pass --apply to create accounts. Safe to re-run.
// Requires the backend to include GET /admin/users (Admin Users tab change).
//
// Usage (PowerShell, backend running on http://127.0.0.1:8000):
//   $env:SEED_EMAIL = '...'; $env:SEED_PASSWORD = '...'      # an Admin account
//   $env:DEMO_USER_PASSWORD = '...'                           # password for the new accounts (8+ characters)
//   node scripts/create_demo_users.mjs            # dry run
//   node scripts/create_demo_users.mjs --apply    # real run
// Optional: $env:SEED_API = 'http://127.0.0.1:8000'

import { pathToFileURL } from 'node:url';

export const DEMO_OFFICERS = ['officer.one@safesite.local', 'officer.two@safesite.local', 'officer.three@safesite.local'];
const TARGET_ROLE = 'safety_officer';
const ROLE_LABELS = { user: 'user', safety_officer: 'safety_officer', admin: 'admin' };

class Stop extends Error {}

/** Runs the script; returns the exit code. Everything it needs is passed in, so tests can fake fetch and capture output. */
export async function run({ argv = process.argv.slice(2), env = process.env, fetchImpl = globalThis.fetch, out = console.log, err = console.error } = {}) {
  const secrets = [env.SEED_PASSWORD, env.DEMO_USER_PASSWORD].filter(value => typeof value === 'string' && value.length > 0);
  // Last line of defence: no secret value can reach the terminal, even inside a server message.
  const redact = text => secrets.reduce((result, secret) => result.split(secret).join('[redacted]'), String(text));
  const say = text => out(redact(text));
  try {
    await main({ argv, env, fetchImpl, say, addSecret: value => secrets.push(value) });
    return 0;
  } catch (error) {
    err(redact(error instanceof Stop ? `ERROR: ${error.message}` : `ERROR: unexpected failure (${error?.name ?? 'Error'}). Nothing further was sent.`));
    return 1;
  }
}

async function main({ argv, env, fetchImpl, say, addSecret }) {
  const unknownArgs = argv.filter(arg => arg !== '--apply');
  if (unknownArgs.length) throw new Stop(`Unknown argument(s): ${unknownArgs.join(' ')}. Only --apply is accepted.`);
  const apply = argv.includes('--apply');
  const api = (env.SEED_API ?? 'http://127.0.0.1:8000').replace(/\/+$/, '');
  const adminEmail = env.SEED_EMAIL;
  const adminPassword = env.SEED_PASSWORD;
  const demoPassword = env.DEMO_USER_PASSWORD;
  if (!adminEmail || !adminPassword) throw new Stop('Set SEED_EMAIL and SEED_PASSWORD (an Admin account) for this terminal session.');
  if (!demoPassword) throw new Stop('Set DEMO_USER_PASSWORD (password for the new demo accounts) for this terminal session.');
  // Same limits as the backend: at least 8 characters, at most 1024 UTF-8 bytes.
  if ([...demoPassword].length < 8) throw new Stop('DEMO_USER_PASSWORD is too short: it needs at least 8 characters.');
  if (Buffer.byteLength(demoPassword, 'utf8') > 1024) throw new Stop('DEMO_USER_PASSWORD is too long: at most 1024 UTF-8 bytes.');

  async function request(path, { method = 'GET', token, body } = {}) {
    const headers = { Accept: 'application/json' };
    if (token) headers.Authorization = `Bearer ${token}`;
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    let response;
    try {
      response = await fetchImpl(`${api}${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
    } catch {
      throw new Stop(`Cannot reach the backend at ${api}. Is it running?`);
    }
    let data = null;
    try { data = await response.json(); } catch { /* non-JSON body */ }
    return { status: response.status, ok: response.ok, data };
  }
  const detail = result => typeof result.data?.detail === 'string' ? result.data.detail : `HTTP ${result.status}`;

  async function listAccounts(token) {
    const result = await request('/admin/users', { token });
    if (result.status === 404) throw new Stop('GET /admin/users was not found (404). Restart the backend with the Admin Users change, then rerun. Nothing was created.');
    if (result.status === 401 || result.status === 403) throw new Stop(`This account cannot list users (${detail(result)}). An Admin account is required.`);
    if (!result.ok || !Array.isArray(result.data?.users)) throw new Stop(`Could not list users (${detail(result)}). Nothing was created.`);
    return new Map(result.data.users.filter(row => typeof row?.email === 'string').map(row => [row.email.toLowerCase(), row]));
  }

  say(apply ? '*** APPLY MODE: demo Safety Officer accounts WILL be created ***' : 'DRY RUN: nothing will be created (use --apply).');
  say(`Backend: ${api}  (check this is the backend and database you mean)\n`);

  const login = await request('/auth/login', { method: 'POST', body: { email: adminEmail, password: adminPassword } });
  if (!login.ok || typeof login.data?.access_token !== 'string') throw new Stop(`Login failed (${detail(login)}).`);
  const token = login.data.access_token;
  addSecret(token);

  const me = await request('/auth/me', { token });
  if (!me.ok || typeof me.data?.role !== 'string') throw new Stop(`Could not read the logged-in account (${detail(me)}).`);
  if (me.data.role !== 'admin') throw new Stop(`The logged-in account is not an Admin (role: ${ROLE_LABELS[me.data.role] ?? 'unknown'}). Nothing was read or created.`);

  const existing = await listAccounts(token);
  const steps = DEMO_OFFICERS.map(email => {
    const account = existing.get(email);
    if (!account) return { email, action: 'create', note: 'sign up, then set role safety_officer' };
    if (account.role === TARGET_ROLE) return { email, action: 'skip', note: 'already exists as safety_officer' };
    return { email, action: 'needs attention', note: `exists with role ${ROLE_LABELS[account.role] ?? 'unknown'}; left unchanged` };
  });

  say(`${'Email'.padEnd(30)} ${'Action'.padEnd(16)} Detail`);
  for (const step of steps) say(`${step.email.padEnd(30)} ${step.action.padEnd(16)} ${step.note}`);
  const tally = action => steps.filter(step => step.action === action).length;
  say(`\nTotals: create ${tally('create')}, skip ${tally('skip')}, needs attention ${tally('needs attention')}. Existing accounts changed: 0. Deleted: 0.`);

  if (!apply) { say('\nDry run complete. Only the login and read-only requests were sent; no account was created or changed.'); return; }

  for (const step of steps) {
    if (step.action !== 'create') { say(`${step.email} ${step.action} (${step.note})`); continue; }
    const created = await request('/auth/signup', { method: 'POST', body: { email: step.email, password: demoPassword } });
    if (created.status === 409) { say(`${step.email} skipped: it was created by someone else after the check; left unchanged.`); continue; }
    if (!created.ok || typeof created.data?.user_id !== 'string') throw new Stop(`${step.email}: sign-up failed (${detail(created)}). Accounts already created above are kept; rerunning is safe.`);
    const userId = created.data.user_id;
    const promoted = await request(`/auth/users/${encodeURIComponent(userId)}/role`, { method: 'PATCH', token, body: { role: TARGET_ROLE } });
    if (!promoted.ok || promoted.data?.role !== TARGET_ROLE) {
      throw new Stop(`${step.email} was created (user id ${userId}) but setting its role failed (${detail(promoted)}). It is left as role user; `
        + 'a rerun will report it as "needs attention". Set its role with PATCH /auth/users/{user_id}/role.');
    }
    say(`${step.email} CREATED and set to safety_officer (user id ${userId})`);
  }

  const after = await listAccounts(token);
  say('\nFinal state:');
  for (const email of DEMO_OFFICERS) {
    const account = after.get(email);
    say(`${email.padEnd(30)} ${account ? `${ROLE_LABELS[account.role] ?? 'unknown'}${account.is_active === false ? ' (deactivated)' : ''}` : 'not found'}`);
  }
  say('\nDone. No existing account was changed and nothing was deleted.');
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.exitCode = await run();
}
