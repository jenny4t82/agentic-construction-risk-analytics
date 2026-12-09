// Save AUTOMATED Compliance evaluations.
//
// Plain mode: observations that have no saved evaluation yet (key seed-v1).
// --reevaluate: observations whose latest evaluation has no review and is older
//   than the latest policy verification in their work area (key seed-v2).
//
// Default is a DRY RUN: it only lists what it would save and sends no save request.
// Pass --apply to save. Never creates human reviews. Never calls /insurance.
//
// Usage (PowerShell, backend running on http://127.0.0.1:8000):
//   $env:SEED_EMAIL = '...'; $env:SEED_PASSWORD = '...'
//   node scripts/seed_compliance_evaluations.mjs                          # dry run, first evaluations
//   node scripts/seed_compliance_evaluations.mjs --apply                  # save first evaluations
//   node scripts/seed_compliance_evaluations.mjs --reevaluate             # dry run, re-evaluation
//   node scripts/seed_compliance_evaluations.mjs --reevaluate --apply     # save re-evaluations
//   ... --reevaluate --work-area "Zone A" --work-area "Zone B"            # optional area filter
// Optional: $env:SEED_API = 'http://127.0.0.1:8000'

import { createHash } from 'node:crypto';

const API = (process.env.SEED_API ?? 'http://127.0.0.1:8000').replace(/\/+$/, '');
const PROTECTED_ID = 'GF-M3-OBS-01'; // must never be touched
const PAGE_SIZE = 100; // backend maximum
const POLICY_VERSION = 'milestone3-policy-demo-v3'; // backend POLICY_VERSION used by evaluations

function fail(message) {
  console.error(`ERROR: ${message}`);
  process.exit(1);
}

// ---- arguments ----
let APPLY = false, REEVALUATE = false;
const areaFilter = [];
{
  const args = process.argv.slice(2);
  for (let i = 0; i < args.length; i += 1) {
    if (args[i] === '--apply') APPLY = true;
    else if (args[i] === '--reevaluate') REEVALUATE = true;
    else if (args[i] === '--work-area') {
      const value = args[i + 1];
      if (!value || value.startsWith('--')) fail('--work-area needs a work-area name, for example --work-area "Zone A".');
      areaFilter.push(value); i += 1;
    } else fail(`Unknown argument: ${args[i]}. Accepted: --apply, --reevaluate, --work-area "<name>".`);
  }
  if (areaFilter.length && !REEVALUATE) fail('--work-area is only accepted together with --reevaluate.');
}

const email = process.env.SEED_EMAIL;
const password = process.env.SEED_PASSWORD;
if (!email || !password) fail('Set SEED_EMAIL and SEED_PASSWORD (Safety Manager account) for this terminal session.');

// Same comparison as the backend's _work_area_key: collapse whitespace, ignore case.
const areaKey = value => (typeof value === 'string' ? value.split(/\s+/).filter(Boolean).join(' ').toLowerCase() : '');
const filterKeys = new Set(areaFilter.map(areaKey));

// Deterministic per observation and mode: a rerun by the same user returns the existing evaluation.
function idempotencyKey(prefix, observationId) {
  return `${prefix}:${createHash('sha256').update(observationId, 'utf8').digest('hex').slice(0, 48)}`;
}

async function request(path, { method = 'GET', token, body } = {}) {
  const headers = { Accept: 'application/json' };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  let response;
  try {
    response = await fetch(`${API}${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    fail(`Cannot reach the backend at ${API}. Is it running?`);
  }
  let data = null;
  try { data = await response.json(); } catch { /* non-JSON body */ }
  return { status: response.status, ok: response.ok, data };
}

function detail(result) {
  const value = result.data?.detail;
  return typeof value === 'string' ? value : `HTTP ${result.status}`;
}

async function login() {
  const result = await request('/auth/login', { method: 'POST', body: { email, password } });
  if (!result.ok || typeof result.data?.access_token !== 'string') fail(`Login failed (${detail(result)}).`);
  return result.data.access_token;
}

// Collect the full list for one workflow state BEFORE any save, so saving cannot shift the paging.
async function listByWorkflow(token, workflow) {
  const items = [];
  let offset = 0;
  let total = null;
  for (;;) {
    const result = await request(`/compliance/observations?workflow=${workflow}&limit=${PAGE_SIZE}&offset=${offset}`, { token });
    if (result.status === 401 || result.status === 403) fail('This account is not allowed to use Compliance (Safety Manager required).');
    if (!result.ok || !Array.isArray(result.data?.items)) fail(`Could not list observations (${detail(result)}).`);
    total = result.data.total;
    for (const item of result.data.items) {
      const id = item?.observation?.observation_id;
      if (typeof id !== 'string' || !id) fail('An observation in the list has no observation_id; stopping.');
      if (item.workflow_status !== workflow) fail(`Observation ${id} is not "${workflow}"; stopping.`);
      items.push(item);
    }
    offset += result.data.items.length;
    if (result.data.items.length === 0 || offset >= total) break;
  }
  if (items.length !== total) fail(`Listed ${items.length} observations but backend reported ${total}; stopping.`);
  const ids = items.map(item => item.observation.observation_id);
  if (new Set(ids).size !== ids.length) fail('Duplicate observation IDs in the list; stopping.');
  return items;
}

async function savedEvaluationCount(token, observationId) {
  const result = await request(`/compliance/evaluations?observation_id=${encodeURIComponent(observationId)}&limit=1`, { token });
  if (!result.ok || typeof result.data?.total !== 'number') fail(`Could not check saved evaluations for ${observationId} (${detail(result)}).`);
  return result.data.total;
}

async function currentQueueItem(token, observationId) {
  const result = await request(`/compliance/observations?observation_id=${encodeURIComponent(observationId)}&limit=1`, { token });
  if (!result.ok || !Array.isArray(result.data?.items)) fail(`Could not re-check ${observationId} (${detail(result)}).`);
  return result.data.items[0] ?? null;
}

// Latest verification time among the area's current, verified policy rows; null if none.
async function latestVerification(token, area, cache) {
  const key = areaKey(area);
  if (cache.has(key)) return cache.get(key);
  const result = await request(`/compliance/work-area-policies?work_area=${encodeURIComponent(area)}`, { token });
  if (!result.ok || !Array.isArray(result.data?.items)) fail(`Could not load policy settings for ${area} (${detail(result)}).`);
  const times = result.data.items
    .filter(row => row.policy_version === POLICY_VERSION && row.verification_state === 'verified' && row.verified_at)
    .map(row => Date.parse(row.verified_at))
    .filter(Number.isFinite);
  const latest = times.length ? Math.max(...times) : null;
  cache.set(key, latest);
  return latest;
}

async function save(token, prefix, observationId) {
  return request(`/compliance/observations/${encodeURIComponent(observationId)}/evaluations`, {
    method: 'POST', token, body: { idempotency_key: idempotencyKey(prefix, observationId) },
  });
}

// Records one save outcome; stops on anything other than success or 422.
function recordSave(label, result, counts) {
  if (result.ok && result.data?.evaluation_id) {
    console.log(`${label} SAVED ${result.data.evaluation_id} (${result.data.evaluation_status ?? 'status n/a'})`);
    counts.saved += 1;
  } else if (result.status === 422) {
    console.log(`${label} FAILED ${detail(result)} (continuing)`);
    counts.failed += 1;
  } else {
    console.log(`${label} FAILED ${detail(result)}`);
    fail('Unexpected error; stopped. Already saved items are kept. Rerunning is safe.');
  }
}

const labelFor = (id, area) => `${id.padEnd(28)} ${String(area ?? '(none)').padEnd(24)}`;

async function firstEvaluations(token) {
  const items = await listByWorkflow(token, 'not_checked');
  if (items.some(item => item.observation.observation_id === PROTECTED_ID)) fail(`${PROTECTED_ID} appears as not checked. It should already have an evaluation; stopping.`);
  console.log(`Observations with no saved evaluation: ${items.length}\n`);
  const counts = { wouldSave: 0, saved: 0, skipped: 0, failed: 0 };
  for (const item of items) {
    const id = item.observation.observation_id;
    const label = labelFor(id, item.observation.work_area);
    const existing = await savedEvaluationCount(token, id);
    if (existing > 0) { console.log(`${label} SKIP already has ${existing} saved evaluation(s)`); counts.skipped += 1; continue; }
    if (!APPLY) { console.log(`${label} would save automated evaluation`); counts.wouldSave += 1; continue; }
    recordSave(label, await save(token, 'seed-v1', id), counts);
  }
  return counts;
}

async function reevaluations(token) {
  const items = await listByWorkflow(token, 'evaluated'); // latest evaluation exists and has no review
  if (items.some(item => item.observation.observation_id === PROTECTED_ID)) fail(`${PROTECTED_ID} appears as evaluated without reviews. It must stay untouched; stopping.`);
  console.log(`Observations whose latest evaluation has no review: ${items.length}`);
  if (areaFilter.length) console.log(`Work-area filter: ${areaFilter.map(area => JSON.stringify(area)).join(', ')}`);
  console.log('');
  const counts = { wouldSave: 0, saved: 0, skipped: 0, failed: 0 };
  const perArea = new Map();
  const tally = (area, field) => {
    const key = area ?? '(none)';
    if (!perArea.has(key)) perArea.set(key, { would: 0, saved: 0, skipped: 0 });
    perArea.get(key)[field] += 1;
  };
  const verificationCache = new Map();
  for (const item of items) {
    const id = item.observation.observation_id;
    const area = item.observation.work_area ?? null;
    const latest = item.latest_evaluation;
    const evaluatedAt = latest?.evaluated_at ? Date.parse(latest.evaluated_at) : NaN;
    const label = `${labelFor(id, area)} ${String(latest?.evaluated_at ?? 'n/a').slice(0, 19).padEnd(20)}`;
    const skip = reason => { console.log(`${label} SKIP ${reason}`); counts.skipped += 1; tally(area, 'skipped'); };

    if (!areaKey(area)) { skip('no work area (nothing would change)'); continue; }
    if (filterKeys.size && !filterKeys.has(areaKey(area))) { skip('outside --work-area filter'); continue; }
    if (!latest?.evaluation_id || !Number.isFinite(evaluatedAt)) { skip('latest evaluation time unavailable'); continue; }
    const verifiedAt = await latestVerification(token, area, verificationCache);
    if (verifiedAt === null) { skip('no verified policy settings in this area'); continue; }
    if (evaluatedAt >= verifiedAt) { skip('already reflects current settings'); continue; }
    if (!APPLY) { console.log(`${label} would re-evaluate`); counts.wouldSave += 1; tally(area, 'would'); continue; }

    // Re-check just before saving: still unreviewed and unchanged since the list was read.
    const now = await currentQueueItem(token, id);
    if (!now || now.workflow_status !== 'evaluated' || now.latest_evaluation?.evaluation_id !== latest.evaluation_id) {
      skip('changed since listing (now reviewed or re-evaluated)'); continue;
    }
    const before = counts.saved;
    recordSave(label, await save(token, 'seed-v2', id), counts);
    if (counts.saved > before) tally(area, 'saved');
  }
  console.log('\nPer work area');
  for (const [area, value] of perArea) {
    console.log(`  ${area.padEnd(24)} ${APPLY ? `saved ${value.saved}` : `would re-evaluate ${value.would}`}, skipped ${value.skipped}`);
  }
  return counts;
}

async function main() {
  const mode = REEVALUATE ? 're-evaluation' : 'first evaluations';
  console.log(APPLY ? `*** APPLY MODE (${mode}): automated evaluations WILL be saved ***` : `DRY RUN (${mode}): nothing will be saved (use --apply to save).`);
  console.log(`Backend: ${API}`);
  const token = await login();
  const counts = REEVALUATE ? await reevaluations(token) : await firstEvaluations(token);

  console.log('\nSummary');
  if (APPLY) console.log(`  saved:   ${counts.saved}`);
  else console.log(`  would ${REEVALUATE ? 're-evaluate' : 'save'}: ${counts.wouldSave}`);
  console.log(`  skipped: ${counts.skipped}`);
  if (APPLY) console.log(`  failed:  ${counts.failed}`);
  console.log('  human reviews created: 0 (this script never creates reviews)');
  if (APPLY && counts.failed) process.exitCode = 2;
}

await main();
