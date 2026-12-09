// Record labeled DEMO DATA reviews on saved Compliance results (synthetic university project data).
//
// Scope: each observation's LATEST evaluation only; C001, C003, C004 only; verified-applicable,
// review-required results with no existing review. GF-M3-OBS-01 is skipped entirely.
//   - Detected violation (snapshot outcome NON_COMPLIANT): confirm Non-compliant (decision "approved").
//   - Nothing detected (UNCERTAIN, no detected hazards): synthetic positive inspection -> Compliant.
//   - Possible violation (UNCERTAIN with detected hazards): never reviewed, never Compliant.
// A stable hash of the result id picks the sample; the rest stay awaiting review. Detected violations:
// fixed 60%. "Nothing detected" (UNCERTAIN, no detected hazards): --sample-percent N (default 60, 0-100).
//
// Default is a DRY RUN. Pass --apply to save. Never touches /insurance. Manual-only policies are never reviewed.
//
// Usage (PowerShell, backend running on http://127.0.0.1:8000):
//   $env:SEED_EMAIL = '...'; $env:SEED_PASSWORD = '...'
//   node scripts/seed_compliance_demo_reviews.mjs            # dry run
//   node scripts/seed_compliance_demo_reviews.mjs --apply    # real run
// Optional: $env:SEED_API = 'http://127.0.0.1:8000'

import { createHash } from 'node:crypto';

const API = (process.env.SEED_API ?? 'http://127.0.0.1:8000').replace(/\/+$/, '');
const APPLY = process.argv.includes('--apply');
const PROTECTED_ID = 'GF-M3-OBS-01';
const PAGE_SIZE = 100;
const CATALOGUE_VERSION = 'safesite-catalogue-check-v1';
const AUTOMATIC_RULES = new Set(['C001', 'C003', 'C004']);
const DETECTED_SAMPLE_PERCENT = 60; // unchanged; not affected by --sample-percent
const NOTHING_DETECTED_SAMPLE_PERCENT = samplePercentArg(); // only the "nothing detected" group
const KEY_PREFIX = 'demo-review-v1';

function samplePercentArg() {
  const args = process.argv.slice(2);
  const at = args.indexOf('--sample-percent');
  if (at === -1) return 60;
  const raw = args[at + 1];
  if (raw === undefined || !/^\d+$/.test(raw) || Number(raw) > 100) fail('--sample-percent needs a whole number from 0 to 100.');
  if (args.indexOf('--sample-percent', at + 1) !== -1) fail('--sample-percent given more than once.');
  return Number(raw);
}
const unknownArgs = process.argv.slice(2).filter((arg, i, all) => arg !== '--apply' && arg !== '--sample-percent' && all[i - 1] !== '--sample-percent');
if (unknownArgs.length) fail(`Unknown argument(s): ${unknownArgs.join(' ')}. Accepted: --apply, --sample-percent N.`);

const email = process.env.SEED_EMAIL;
const password = process.env.SEED_PASSWORD;
if (!email || !password) fail('Set SEED_EMAIL and SEED_PASSWORD (Safety Manager account) for this terminal session.');

function fail(message) {
  console.error(`ERROR: ${message}`);
  process.exit(1);
}

const digest = text => createHash('sha256').update(text, 'utf8').digest('hex');
const selected = (resultId, percent) => parseInt(digest(`${KEY_PREFIX}:${resultId}`).slice(0, 8), 16) % 100 < percent;
const reviewKey = resultId => `${KEY_PREFIX}:${resultId}`;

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

async function listObservations(token) {
  const items = [];
  let offset = 0;
  let total = null;
  for (;;) {
    const result = await request(`/compliance/observations?workflow=all&limit=${PAGE_SIZE}&offset=${offset}`, { token });
    if (result.status === 401 || result.status === 403) fail('This account is not allowed to use Compliance (Safety Manager required).');
    if (!result.ok || !Array.isArray(result.data?.items)) fail(`Could not list observations (${detail(result)}).`);
    total = result.data.total;
    items.push(...result.data.items);
    offset += result.data.items.length;
    if (result.data.items.length === 0 || offset >= total) break;
  }
  if (items.length !== total) fail(`Listed ${items.length} observations but backend reported ${total}; stopping.`);
  return items;
}

async function loadEvaluation(token, evaluationId) {
  const result = await request(`/compliance/evaluations/${encodeURIComponent(evaluationId)}`, { token });
  if (!result.ok || !Array.isArray(result.data?.results)) fail(`Could not load evaluation ${evaluationId} (${detail(result)}).`);
  return result.data;
}

async function reviewCount(token, resultId) {
  const result = await request(`/compliance/evaluation-results/${resultId}/reviews`, { token });
  if (!result.ok || typeof result.data?.total !== 'number') fail(`Could not check reviews for result ${resultId} (${detail(result)}).`);
  return result.data.total;
}

// Returns { group, action, body? } for one result. Group names are used in the summary.
function classify(observationId, check) {
  const snapshot = check.snapshot && typeof check.snapshot === 'object' ? check.snapshot : {};
  if (check.policy_version !== CATALOGUE_VERSION) return { group: 'skip: not a twelve-policy result' };
  if (!AUTOMATIC_RULES.has(check.rule_id)) return { group: 'skip: manual-only policy (out of scope)' };
  if (snapshot.applicability !== 'verified_applicable') return { group: 'skip: not verified applicable (N/A or unverified)' };
  if (check.review_required !== true) return { group: 'skip: not marked for review' };
  if (Array.isArray(check.review_history) && check.review_history.length) return { group: 'skip: already reviewed' };

  const hazards = Array.isArray(snapshot.detected_hazard_ids) ? snapshot.detected_hazard_ids : null;
  const subject = `${observationId}/${check.rule_id}`;
  if (snapshot.outcome === 'NON_COMPLIANT') {
    const group = 'detected violation';
    if (!selected(check.evaluation_result_id, DETECTED_SAMPLE_PERCENT)) return { group, action: 'leave awaiting review (not sampled)' };
    return { group, action: 'confirm Non-compliant', body: {
      idempotency_key: reviewKey(check.evaluation_result_id), review_kind: 'decision', decision: 'approved',
      note: 'DEMO DATA: synthetic review. Detected violation confirmed for demo.',
      evidence_reference: `DEMO DATA: detector evidence ${subject} hazards ${hazards && hazards.length ? hazards.join(',') : 'n/a'}`,
    } };
  }
  if (snapshot.outcome === 'UNCERTAIN' && hazards !== null && hazards.length === 0) {
    const group = 'nothing detected';
    if (!selected(check.evaluation_result_id, NOTHING_DETECTED_SAMPLE_PERCENT)) return { group, action: 'leave awaiting review (not sampled)' };
    return { group, action: 'mark Compliant (synthetic positive inspection)', body: {
      idempotency_key: reviewKey(check.evaluation_result_id), review_kind: 'positive_inspection', inspection_result: 'confirmed_present',
      note: `DEMO DATA: synthetic review. Positive inspection recorded for demo; no violation detected for ${check.rule_id} in ${observationId}.`,
      evidence_reference: `DEMO DATA: synthetic inspection reference ${subject}`,
    } };
  }
  if (snapshot.outcome === 'UNCERTAIN') return { group: 'possible violation', action: 'leave (never Compliant)' };
  return { group: `skip: unexpected outcome ${String(snapshot.outcome)}` };
}

async function main() {
  console.log(APPLY ? '*** APPLY MODE: DEMO DATA reviews WILL be saved ***' : 'DRY RUN: nothing will be saved (use --apply).');
  console.log(`Sample: nothing detected ${NOTHING_DETECTED_SAMPLE_PERCENT}% (--sample-percent); detected violation ${DETECTED_SAMPLE_PERCENT}% (fixed).`);
  console.log(`Backend: ${API}\n`);
  const token = await login();
  const observations = await listObservations(token);

  const rows = [];
  let excludedProtected = 0, notChecked = 0;
  for (const item of observations) {
    const id = item?.observation?.observation_id;
    if (id === PROTECTED_ID) { excludedProtected += 1; continue; }
    if (!item.latest_evaluation?.evaluation_id) { notChecked += 1; continue; }
    const evaluation = await loadEvaluation(token, item.latest_evaluation.evaluation_id);
    if (evaluation.observation_id !== id) fail(`Evaluation ${evaluation.evaluation_id} does not belong to ${id}; stopping.`);
    for (const check of evaluation.results) rows.push({ observationId: id, check, ...classify(id, check) });
  }

  const shown = rows.filter(row => row.action);
  console.log(`${'Observation'.padEnd(26)} ${'Rule'.padEnd(5)} ${'Result'.padEnd(8)} ${'Snapshot'.padEnd(14)} ${'Group'.padEnd(19)} ${'Sampled'.padEnd(8)} Action`);
  for (const row of shown) {
    const percent = row.group === 'nothing detected' ? NOTHING_DETECTED_SAMPLE_PERCENT : DETECTED_SAMPLE_PERCENT;
    const sampled = row.group === 'possible violation' ? '-' : selected(row.check.evaluation_result_id, percent) ? 'yes' : 'no';
    console.log(`${row.observationId.padEnd(26)} ${row.check.rule_id.padEnd(5)} ${String(row.check.evaluation_result_id).padEnd(8)} ${String(row.check.snapshot?.outcome).padEnd(14)} ${row.group.padEnd(19)} ${sampled.padEnd(8)} ${APPLY && row.body ? '' : 'would '}${row.action}`);
  }

  const count = (group, withBody) => rows.filter(row => row.group === group && (withBody === undefined || Boolean(row.body) === withBody)).length;
  console.log('\nEligible');
  console.log(`  detected violation: ${count('detected violation')} (confirm Non-compliant ${count('detected violation', true)}, leave ${count('detected violation', false)})`);
  console.log(`  nothing detected:   ${count('nothing detected')} (mark Compliant ${count('nothing detected', true)}, leave ${count('nothing detected', false)})`);
  console.log(`  possible violation: ${count('possible violation')} (all left; never Compliant)`);
  console.log('Skipped');
  const skipGroups = [...new Set(rows.filter(row => !row.action).map(row => row.group))].sort();
  for (const group of skipGroups) console.log(`  ${group}: ${rows.filter(row => row.group === group).length}`);
  console.log(`  observations not checked: ${notChecked}; ${PROTECTED_ID} excluded: ${excludedProtected}`);

  if (!APPLY) { console.log('\nDry run complete. No reviews were sent.'); return; }

  let saved = 0, skipped = 0;
  for (const row of rows.filter(item => item.body)) {
    const label = `${row.observationId} ${row.check.rule_id} result ${row.check.evaluation_result_id}`;
    if (await reviewCount(token, row.check.evaluation_result_id) > 0) { console.log(`${label} SKIP review appeared since listing`); skipped += 1; continue; }
    const result = await request(`/compliance/evaluation-results/${row.check.evaluation_result_id}/reviews`, { method: 'POST', token, body: row.body });
    if (!result.ok) { console.log(`${label} FAILED ${detail(result)}`); fail('Stopped. Reviews already saved are kept. Rerunning is safe.'); }
    console.log(`${label} SAVED review ${result.data?.review_id ?? ''} (${row.action})`);
    saved += 1;
  }
  console.log(`\nDone. Reviews saved: ${saved}; skipped: ${skipped}. Insurance was not touched.`);
}

await main();
