// Create 8 labeled DEMO DATA Insurance incidents with saved assessments (synthetic university project data).
//
// Uses the same calls as the UI: POST /insurance/incidents (draft revision 1), then
// POST /insurance/incidents/{id}/assessments. Each incident links to a real existing observation.
// Money is hypothetical, one currency per incident, fixed values; unknown components stay null (never 0).
// Never creates Insurance reviews (assessments stay unreviewed). Never writes Compliance data.
//
// Default is a DRY RUN. Pass --apply to save.
//
// Usage (PowerShell, backend running on http://127.0.0.1:8000):
//   $env:SEED_EMAIL = '...'; $env:SEED_PASSWORD = '...'
//   node scripts/seed_insurance_demo_incidents.mjs            # dry run
//   node scripts/seed_insurance_demo_incidents.mjs --apply    # real run
// Optional: $env:SEED_API = 'http://127.0.0.1:8000'

const API = (process.env.SEED_API ?? 'http://127.0.0.1:8000').replace(/\/+$/, '');
const APPLY = process.argv.includes('--apply');
const PROTECTED_ID = 'GF-M3-OBS-01';
const PAGE_SIZE = 100;
const KEY_PREFIX = 'demo-ins-v1';
const SEVERITY_TEXT = 'DEMO DATA: synthetic injury statement for internship demo; no real person.';
const COST_TEXT = 'DEMO DATA: hypothetical cost estimate, synthetic.';

// Fixed plan. null = unknown (never 0). Completeness follows from which components are present.
const PLAN = [
  { id: 'DEMO-DATA-INC-01', severity: 'none_reported', currency: 'INR', costs: ['1500.00', '8000.00', '5000.00', '1000.00'] },
  { id: 'DEMO-DATA-INC-02', severity: 'minor', currency: 'INR', costs: ['4500.00', '12000.00', '6000.00', '1500.00'] },
  { id: 'DEMO-DATA-INC-03', severity: 'minor', currency: 'INR', costs: ['3000.00', '9500.00', null, null] },
  { id: 'DEMO-DATA-INC-04', severity: 'moderate', currency: 'INR', costs: ['18000.00', '25000.00', '15000.00', '4000.00'] },
  { id: 'DEMO-DATA-INC-05', severity: 'moderate', currency: 'INR', costs: [null, null, null, null] },
  { id: 'DEMO-DATA-INC-06', severity: 'serious', currency: 'USD', costs: ['850.00', '1200.00', null, null] },
  { id: 'DEMO-DATA-INC-07', severity: 'serious', currency: 'USD', costs: ['1200.00', '2500.00', '900.00', '300.00'] },
  { id: 'DEMO-DATA-INC-08', severity: 'none_reported', currency: 'INR', costs: [null, null, null, null] },
];
const COST_FIELDS = ['medical_cost', 'property_damage_cost', 'business_interruption_cost', 'other_cost'];

const unknownArgs = process.argv.slice(2).filter(arg => arg !== '--apply');
if (unknownArgs.length) fail(`Unknown argument(s): ${unknownArgs.join(' ')}. Only --apply is accepted.`);

const email = process.env.SEED_EMAIL;
const password = process.env.SEED_PASSWORD;
if (!email || !password) fail('Set SEED_EMAIL and SEED_PASSWORD (Safety Manager account) for this terminal session.');

function fail(message) {
  console.error(`ERROR: ${message}`);
  process.exit(1);
}

const completeness = plan => plan.costs.every(value => value === null) ? 'missing' : plan.costs.some(value => value === null) ? 'partial' : 'complete';

function financials(plan) {
  const anyAmount = plan.costs.some(value => value !== null);
  return {
    currency: plan.currency, basis: 'hypothetical', source_reference: anyAmount ? COST_TEXT : null,
    ...Object.fromEntries(COST_FIELDS.map((field, index) => [field, plan.costs[index]])),
  };
}

const severityEvidence = plan => [{ source_reference: SEVERITY_TEXT, reported_severity: plan.severity }];

// Compare a saved draft with the plan, ignoring the observation and time (chosen at creation).
function draftMatchesPlan(draft, plan) {
  const evidence = Array.isArray(draft.severity_evidence) ? draft.severity_evidence : [];
  if (evidence.length !== 1 || evidence[0].source_reference !== SEVERITY_TEXT || evidence[0].reported_severity !== plan.severity) return false;
  const saved = draft.financials ?? {};
  const expected = financials(plan);
  const sameAmount = (a, b) => (a === null || a === undefined) ? (b === null) : (b !== null && Number(a) === Number(b));
  return saved.currency === expected.currency && saved.basis === expected.basis
    && (saved.source_reference ?? null) === expected.source_reference
    && COST_FIELDS.every(field => sameAmount(saved[field], expected[field]));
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

async function listAll(token, path, label) {
  const items = [];
  let offset = 0;
  let total = null;
  for (;;) {
    const separator = path.includes('?') ? '&' : '?';
    const result = await request(`${path}${separator}limit=${PAGE_SIZE}&offset=${offset}`, { token });
    if (result.status === 401 || result.status === 403) fail(`This account cannot read ${label} (Safety Manager required).`);
    if (!result.ok || !Array.isArray(result.data?.items)) fail(`Could not list ${label} (${detail(result)}).`);
    total = result.data.total;
    items.push(...result.data.items);
    offset += result.data.items.length;
    if (result.data.items.length === 0 || offset >= total) break;
  }
  if (items.length !== total) fail(`Listed ${items.length} ${label} but backend reported ${total}; stopping.`);
  return items;
}

async function assessmentCount(token, incidentId) {
  const result = await request(`/insurance/incidents/${encodeURIComponent(incidentId)}/assessments?limit=1`, { token });
  if (!result.ok || !Array.isArray(result.data?.items)) fail(`Could not check assessments for ${incidentId} (${detail(result)}).`);
  return result.data.items.length;
}

async function main() {
  console.log(APPLY ? '*** APPLY MODE: DEMO DATA incidents and assessments WILL be saved ***' : 'DRY RUN: nothing will be saved (use --apply).');
  console.log(`Backend: ${API}\n`);
  const token = await login();

  const incidents = await listAll(token, '/insurance/incidents', 'Insurance incidents');
  const byId = new Map(incidents.map(item => [item.incident_id, item]));
  const linked = new Set(incidents.map(item => item.observation_id).filter(Boolean));
  console.log(`Existing Insurance incidents visible to this account: ${incidents.length} (DEMO-DATA: ${incidents.filter(item => item.incident_id.startsWith('DEMO-DATA-')).length})`);

  const observations = (await listAll(token, '/compliance/observations?workflow=all', 'observations')).map(item => item.observation);
  const candidates = observations
    .filter(obs => obs?.observation_id && obs.observation_id !== PROTECTED_ID && typeof obs.work_area === 'string' && obs.work_area.trim() && !linked.has(obs.observation_id))
    .sort((a, b) => a.observation_id.localeCompare(b.observation_id));
  const observationById = new Map(observations.map(obs => [obs.observation_id, obs]));

  const steps = [];
  let next = 0;
  for (const plan of PLAN) {
    const existing = byId.get(plan.id);
    if (existing) {
      if (!draftMatchesPlan(existing, plan)) fail(`${plan.id} exists but its content differs from the plan; stopping without changes.`);
      const assessed = await assessmentCount(token, plan.id) > 0;
      steps.push({ plan, observation: observationById.get(existing.observation_id) ?? { observation_id: existing.observation_id, work_area: '?' },
        revision: existing.draft_revision, action: assessed ? 'skip (already assessed)' : 'assess only' });
      continue;
    }
    const observation = candidates[next];
    if (!observation) fail('Not enough real observations with a work area and no Insurance incident; stopping.');
    next += 1;
    steps.push({ plan, observation, revision: 1, action: 'create + assess' });
  }

  console.log(`\n${'ID'.padEnd(18)} ${'Observation'.padEnd(24)} ${'Work area'.padEnd(10)} ${'Severity'.padEnd(14)} ${'Finance'.padEnd(17)} Action`);
  for (const step of steps) {
    console.log(`${step.plan.id.padEnd(18)} ${String(step.observation.observation_id).padEnd(24)} ${String(step.observation.work_area).padEnd(10)} ${step.plan.severity.padEnd(14)} ${`${completeness(step.plan)} ${step.plan.currency}`.padEnd(17)} ${step.action}`);
  }
  const tally = action => steps.filter(step => step.action === action).length;
  console.log(`\nTotals: create+assess ${tally('create + assess')}, assess only ${tally('assess only')}, skip ${tally('skip (already assessed)')}. Insurance reviews created: 0. Compliance writes: 0.`);

  if (!APPLY) { console.log('\nDry run complete. No requests that change data were sent.'); return; }

  for (const step of steps) {
    const { plan } = step;
    if (step.action.startsWith('skip')) { console.log(`${plan.id} skipped (already assessed)`); continue; }
    let revision = step.revision;
    if (step.action === 'create + assess') {
      const body = {
        incident_id: plan.id, idempotency_key: `${KEY_PREFIX}:create:${plan.id}`,
        observation_id: step.observation.observation_id,
        incident_occurred_at: step.observation.observed_at ?? null,
        severity_evidence: severityEvidence(plan), financials: financials(plan),
      };
      const created = await request('/insurance/incidents', { method: 'POST', token, body });
      if (!created.ok || created.data?.incident_id !== plan.id) fail(`${plan.id}: create failed (${detail(created)}). Rerunning is safe.`);
      revision = created.data.revision_number;
      console.log(`${plan.id} CREATED draft revision ${revision} linked to ${step.observation.observation_id}`);
    }
    const assessed = await request(`/insurance/incidents/${encodeURIComponent(plan.id)}/assessments`, {
      method: 'POST', token, body: { expected_draft_revision: revision, idempotency_key: `${KEY_PREFIX}:assess:${plan.id}` },
    });
    if (!assessed.ok || !assessed.data?.assessment_id) fail(`${plan.id}: assessment failed (${detail(assessed)}). Rerunning is safe.`);
    console.log(`${plan.id} ASSESSED ${assessed.data.assessment_id} (version ${assessed.data.assessment_version ?? '?'}, unreviewed)`);
  }
  console.log('\nDone. No Insurance reviews and no Compliance data were written.');
}

await main();
