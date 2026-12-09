// Apply the camera-based PPE pilot policy decisions to Zone A, B, C and D.
//
// Default is a DRY RUN: it reads current settings and prints what it would save
// and verify. Pass --apply to save and verify. Without --override-verified, policies
// that are already verified are never changed. With --override-verified, a verified
// decision that differs from the plan is superseded by a NEW revision (history is kept;
// nothing is edited or deleted). Never creates reviews or evaluations. Never calls /insurance.
//
// Usage (PowerShell, backend running on http://127.0.0.1:8000):
//   $env:SEED_EMAIL = '...'; $env:SEED_PASSWORD = '...'
//   node scripts/apply_work_area_policies.mjs            # dry run
//   node scripts/apply_work_area_policies.mjs --apply    # real run
//   node scripts/apply_work_area_policies.mjs --override-verified            # dry run, may supersede verified
//   node scripts/apply_work_area_policies.mjs --override-verified --apply    # real run, may supersede verified
// Optional: $env:SEED_API = 'http://127.0.0.1:8000'

const API = (process.env.SEED_API ?? 'http://127.0.0.1:8000').replace(/\/+$/, '');
const APPLY = process.argv.includes('--apply');
const OVERRIDE_VERIFIED = process.argv.includes('--override-verified');
const POLICY_VERSION = 'milestone3-policy-demo-v3'; // backend POLICY_VERSION; only these rows drive evaluations
const TARGET_ZONES = ['Zone A', 'Zone B', 'Zone C', 'Zone D'];
const ALL_RULES = Array.from({ length: 12 }, (_, index) => `C${String(index + 1).padStart(3, '0')}`);
// Pilot scope. For the three automatic policies only, use ['C001', 'C003', 'C004'].
const APPLICABLE_RULES = new Set(['C001', 'C002', 'C003', 'C004']);
const APPLICABLE_TEXT = 'Pilot scope: PPE policies C001 to C004 are monitored.';
const NOT_APPLICABLE_TEXT = 'Out of scope for the pilot, which covers four PPE policies (C001 to C004); the other eight policies are not monitored in this deployment.';

const unknownArgs = process.argv.slice(2).filter(arg => arg !== '--apply' && arg !== '--override-verified');
if (unknownArgs.length) fail(`Unknown argument(s): ${unknownArgs.join(' ')}. Accepted: --apply, --override-verified.`);

const email = process.env.SEED_EMAIL;
const password = process.env.SEED_PASSWORD;
if (!email || !password) fail('Set SEED_EMAIL and SEED_PASSWORD (Safety Manager account) for this terminal session.');

function fail(message) {
  console.error(`ERROR: ${message}`);
  process.exit(1);
}

// Same comparison as the backend's _work_area_key: collapse whitespace, ignore case.
const areaKey = value => (typeof value === 'string' ? value.split(/\s+/).filter(Boolean).join(' ').toLowerCase() : '');

function planned(ruleId) {
  return APPLICABLE_RULES.has(ruleId)
    ? { applicability: 'applicable', source_reference: APPLICABLE_TEXT }
    : { applicability: 'not_applicable', source_reference: NOT_APPLICABLE_TEXT };
}

const matchesPlan = (row, plan) => row.applicability === plan.applicability
  && row.source_reference === plan.source_reference
  && (row.required_components ?? null) === null;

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

async function checkPolicyCatalogue(token) {
  const result = await request('/compliance/policies', { token });
  if (!result.ok || !Array.isArray(result.data)) fail(`Could not load the policy list (${detail(result)}).`);
  const ids = result.data.map(policy => policy?.rule_id).sort();
  if (JSON.stringify(ids) !== JSON.stringify(ALL_RULES)) fail(`Policy list is not exactly C001-C012 (found: ${ids.join(', ')}); stopping.`);
}

async function findTargetAreas(token) {
  const result = await request('/reports/work-areas', { token });
  if (!result.ok || !Array.isArray(result.data?.work_areas)) fail(`Could not load work areas (${detail(result)}).`);
  const wanted = new Map(TARGET_ZONES.map(zone => [areaKey(zone), zone]));
  const found = new Map();
  console.log('Work areas found:');
  for (const area of result.data.work_areas) {
    const key = areaKey(area);
    const target = wanted.get(key);
    console.log(`  ${JSON.stringify(area).padEnd(30)} ${target ? 'TARGET' : 'SKIP (not Zone A-D)'}`);
    if (!target) continue;
    if (found.has(key)) fail(`Two work areas map to ${target}; stopping.`);
    found.set(key, area);
  }
  const missing = TARGET_ZONES.filter(zone => !found.has(areaKey(zone)));
  if (missing.length) fail(`Target work area(s) not found: ${missing.join(', ')}; stopping.`);
  return TARGET_ZONES.map(zone => found.get(areaKey(zone)));
}

async function currentAssignments(token, area) {
  const result = await request(`/compliance/work-area-policies?work_area=${encodeURIComponent(area)}`, { token });
  if (!result.ok || !Array.isArray(result.data?.items)) fail(`Could not load settings for ${area} (${detail(result)}).`);
  const rows = result.data.items.filter(row => row.policy_version === POLICY_VERSION);
  const byRule = new Map();
  for (const row of rows) {
    if (byRule.has(row.rule_id)) fail(`${area}: more than one current row for ${row.rule_id}; stopping.`);
    byRule.set(row.rule_id, row);
  }
  return byRule;
}

function planArea(area, byRule) {
  const steps = [];
  for (const ruleId of ALL_RULES) {
    const plan = planned(ruleId);
    const row = byRule.get(ruleId);
    const current = row ? `${row.applicability}, ${row.verification_state}, rev ${row.revision}` : 'unassigned';
    const decision = plan.applicability === 'applicable' ? 'Applicable' : 'Not applicable';
    let action;
    if (row?.verification_state === 'verified') {
      if (matchesPlan(row, plan)) action = 'none (already verified)';
      else action = OVERRIDE_VERIFIED ? `SUPERSEDE verified rev ${row.revision}` : 'LEFT AS IS (verified, differs from plan)';
    }
    else if (row && matchesPlan(row, plan)) action = 'verify';
    else action = 'save + verify';
    steps.push({ area, ruleId, plan, row, current, decision, action });
  }
  return steps;
}

function printPlan(area, steps) {
  console.log(`\n${area}`);
  console.log(`  ${'Policy'.padEnd(7)} ${'Current'.padEnd(34)} ${'Planned'.padEnd(15)} Action`);
  for (const step of steps) console.log(`  ${step.ruleId.padEnd(7)} ${step.current.padEnd(34)} ${step.decision.padEnd(15)} ${step.action}`);
}

async function applyArea(token, area, steps) {
  const toSave = steps.filter(step => step.action === 'save + verify' || step.action.startsWith('SUPERSEDE'));
  const toVerify = new Map(steps.filter(step => step.action === 'verify').map(step => [step.ruleId, step.row.assignment_id]));
  if (toSave.length) {
    const items = toSave.map(step => ({
      work_area: area, rule_id: step.ruleId, applicability: step.plan.applicability,
      source_reference: step.plan.source_reference, required_components: null,
      expected_assignment_id: step.row ? step.row.assignment_id : null,
    }));
    const result = await request('/compliance/work-area-policy-selection', { method: 'POST', token, body: { items } });
    if (!result.ok || !Array.isArray(result.data?.items)) fail(`${area}: save failed (${detail(result)}). Nothing in this batch was saved. Rerunning is safe.`);
    for (const saved of result.data.items) {
      if (saved.verification_state === 'verified') { console.log(`  ${saved.rule_id} saved; already verified`); continue; }
      toVerify.set(saved.rule_id, saved.assignment_id);
      console.log(`  ${saved.rule_id} SAVED assignment ${saved.assignment_id} (unverified)`);
    }
  }
  for (const [ruleId, assignmentId] of toVerify) {
    const result = await request(`/compliance/work-area-policies/${assignmentId}/verify`, { method: 'POST', token });
    if (!result.ok || result.data?.verification_state !== 'verified') fail(`${area} ${ruleId}: verify failed (${detail(result)}). Rerunning is safe.`);
    console.log(`  ${ruleId} VERIFIED assignment ${result.data.assignment_id} (${result.data.applicability})`);
  }
  return { saved: toSave.length, verified: toVerify.size };
}

async function main() {
  console.log(APPLY ? '*** APPLY MODE: policy settings WILL be saved and verified ***' : 'DRY RUN: nothing will be saved or verified (use --apply).');
  console.log(OVERRIDE_VERIFIED ? '--override-verified: verified decisions that differ from the plan WILL be superseded by new revisions.' : 'Verified decisions are never changed (no --override-verified).');
  console.log(`Backend: ${API}\n`);
  const token = await login();
  await checkPolicyCatalogue(token);
  const areas = await findTargetAreas(token);

  const plans = [];
  for (const area of areas) {
    const steps = planArea(area, await currentAssignments(token, area));
    printPlan(area, steps);
    plans.push({ area, steps });
  }
  const all = plans.flatMap(plan => plan.steps);
  const count = action => all.filter(step => step.action === action).length;
  const leftAsIs = all.filter(step => step.action.startsWith('LEFT AS IS'));
  const superseded = all.filter(step => step.action.startsWith('SUPERSEDE'));

  console.log('\nPlanned totals');
  console.log(`  save + verify: ${count('save + verify')}`);
  console.log(`  verify only:   ${count('verify')}`);
  console.log(`  no change:     ${count('none (already verified)')}`);
  console.log(`  supersede:     ${superseded.length}${superseded.length ? ` (${superseded.map(step => `${step.area} ${step.ruleId} rev ${step.row.revision}`).join(', ')})` : ''}`);
  console.log(`  left as is:    ${leftAsIs.length}${leftAsIs.length ? ` (${leftAsIs.map(step => `${step.area} ${step.ruleId}`).join(', ')})` : ''}`);

  if (!APPLY) { console.log('\nDry run complete. No requests that change data were sent.'); return; }

  let saved = 0, verified = 0;
  for (const { area, steps } of plans) {
    if (!steps.some(step => step.action === 'save + verify' || step.action === 'verify' || step.action.startsWith('SUPERSEDE'))) { console.log(`\n${area}: nothing to do`); continue; }
    console.log(`\n${area}`);
    const result = await applyArea(token, area, steps);
    saved += result.saved; verified += result.verified;
  }
  console.log(`\nDone. Policies saved: ${saved}; verifications: ${verified}. Evaluations and reviews were not touched.`);
}

await main();
