import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync, existsSync } from 'node:fs';
import { registerHooks } from 'node:module';
import ts from 'typescript';

// Execute actual component handlers without a backend or a DOM package.
// This models hook state/lifetimes, not React scheduling, focus or layout.
let current;
globalThis.__evidenceHooks = {
  useState(initial) {
    const h = current, i = h.cursor++;
    if (!(i in h.slots)) h.slots[i] = typeof initial === 'function' ? initial() : initial;
    return [h.slots[i], value => { h.slots[i] = typeof value === 'function' ? value(h.slots[i]) : value; }];
  },
  useRef(initial) { const h = current, i = h.cursor++; return h.slots[i] ??= { current: initial }; },
  useCallback(fn) { current.cursor++; return fn; },
  useEffect(fn) { current.cursor++; if (current.first) current.effects.push(fn); },
};
registerHooks({
  resolve(specifier, context, next) {
    try { return next(specifier, context); } catch (error) {
      if (specifier.startsWith('.') && context.parentURL) for (const suffix of ['.ts', '.tsx', '/index.ts']) {
        const url = new URL(specifier + suffix, context.parentURL);
        if (existsSync(url)) return { url: url.href, shortCircuit: true };
      }
      throw error;
    }
  },
  load(url, context, next) {
    if (/\.(ts|tsx)$/.test(url) && url.includes('/frontend/src/')) {
      let source = readFileSync(new URL(url), 'utf8');
      if (/\/(ObservationEvidenceViewer|IncidentReportPrintView)\.tsx$/.test(url)) {
        source = source.replace(/import \{ ([^}]+) \} from 'react';/, 'const { $1 } = globalThis.__evidenceHooks;')
          .replace("import { useModalFocus } from '../utils/useModalFocus';", 'const useModalFocus = () => {};')
          .replace('function ObservationEvidenceSession(', 'export function ObservationEvidenceSession(')
          .replace('function ReportEvidence(', 'export function ReportEvidence(');
      }
      return { format: 'module', shortCircuit: true, source: ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2023, jsx: ts.JsxEmit.ReactJSX } }).outputText };
    }
    return next(url, context);
  },
});
const { loadEvidenceSession, captureAvailability, evidenceFailure, evidenceStatusLabel } = await import('../src/utils/evidenceSession.ts');
const { ApiError, fetchObservationImage } = await import('../src/api/client.ts');
const { ObservationEvidenceSession, ObservationEvidenceViewer } = await import('../src/components/ObservationEvidenceViewer.tsx');
const { ReportEvidence, IncidentReportPrintView } = await import('../src/components/IncidentReportPrintView.tsx');
const { assessment } = await import('../../reports/insurance-ins1-workspace-20261205/fixtures.mjs');
const tick = () => new Promise(resolve => setImmediate(resolve));
const deferred = () => { let resolve, reject; const promise = new Promise((a,b) => { resolve=a; reject=b; }); return { promise, resolve, reject }; };
function mount(component, props) {
  const h = { slots: [], cursor: 0, effects: [], first: true, cleanups: [], tree: null };
  h.render = () => { current=h; h.cursor=0; h.tree=component(props); return h.tree; };
  h.render(); h.first=false; h.cleanups=h.effects.map(fn=>fn());
  h.dispose = () => h.cleanups.forEach(fn=>fn?.());
  return h;
}
function nodes(value) {
  if (!value || typeof value !== 'object') return [];
  if (Array.isArray(value)) return value.flatMap(nodes);
  return [value, ...nodes(value.props?.children)];
}
function text(value) {
  if (value == null || typeof value === 'boolean') return '';
  if (typeof value !== 'object') return String(value);
  if (Array.isArray(value)) return value.map(text).join('');
  return text(value.props?.children);
}
function image(h, variant) { return nodes(h.tree).find(n=>n.type==='img' && n.props.alt.toLowerCase().includes(variant==='original'?'original':'overlay')); }

test('capture true, false and missing/legacy status remain distinct', () => {
  assert.equal(captureAvailability(true), 'Captured as available');
  assert.equal(captureAvailability(false), 'Not captured as available');
  for (const value of [undefined, null, 'true', 1]) assert.equal(captureAvailability(value), 'Capture status unknown');
});
for (const [code,state] of [[401,'authentication_required'],[403,'access_denied'],[404,'unavailable'],[500,'unavailable'],[503,'unavailable']]) {
  test(`HTTP ${code} preserves status and supported failure classification`, async () => {
    const outcomes={};
    const dispose=loadEvidenceSession('A', async()=>{ throw new ApiError(code,'synthetic'); }, ()=>assert.fail('no image'), ()=>{}, ()=>{}, (v,result)=>outcomes[v]=result);
    await tick(); assert.deepEqual(outcomes.original, {state,status:code}); assert.deepEqual(outcomes.annotated,outcomes.original); dispose();
    if (code===401) assert.match(evidenceStatusLabel(state),/Authentication required or session expired/);
    if (code===403) assert.match(evidenceStatusLabel(state),/Access denied/);
  });
}
test('network and blob failures are neutral, never deletion or private ownership', () => {
  for (const error of [new TypeError('network'),new Error('blob'),null]) assert.equal(evidenceFailure(error).state,'unavailable');
  assert.doesNotMatch(evidenceStatusLabel('unavailable'),/deleted|retained|private/);
});
for (const good of ['original','annotated','both']) {
  test(`${good} succeeds independently; disposal releases successful URLs`, async () => {
    const images={},failures={},revoked=[];
    const dispose=loadEvidenceSession('A',async(id,v)=>{if(good!=='both'&&good!==v)throw new ApiError(404,'missing');return 'blob:'+v;},(v,url)=>images[v]=url,()=>{},url=>revoked.push(url),(v,f)=>failures[v]=f);
    await tick();assert.equal(Object.keys(images).length,good==='both'?2:1);
    if(good!=='both')assert.equal(failures[good==='original'?'annotated':'original'].state,'unavailable');
    dispose();dispose();assert.equal(revoked.length,Object.keys(images).length);
  });
}
test('stale deliveries after replacement/unmount are revoked, not delivered', async () => {
  const old=deferred(),fresh={},revoked=[];let signal;
  const dispose=loadEvidenceSession('old',async(id,v,s)=>{signal=s;return old.promise;},()=>assert.fail('stale delivery'),()=>assert.fail('stale completion'),url=>revoked.push(url));
  dispose();assert.equal(signal.aborted,true);
  const end=loadEvidenceSession('fresh',async(id,v)=>'blob:fresh-'+v,(v,url)=>fresh[v]=url,()=>{},url=>revoked.push(url));
  old.resolve('blob:late');await tick();assert.equal(Object.keys(fresh).length,2);assert.equal(revoked.filter(v=>v==='blob:late').length,2);end();
});
test('client aborted during blob read does not allocate a late object URL', async t => {
  const body=deferred(),controller=new AbortController();let allocations=0;
  t.mock.method(globalThis,'fetch',async()=>({ok:true,blob:()=>body.promise}));
  t.mock.method(URL,'createObjectURL',()=>{allocations++;return 'blob:late';});
  const request=fetchObservationImage('old','original',controller.signal);await tick();controller.abort();body.resolve(new Blob(['synthetic']));
  await assert.rejects(request,{name:'AbortError'});assert.equal(allocations,0);
});
test('blob and object URL creation errors are reported per variant', async t => {
  t.mock.method(globalThis,'fetch',async()=>({ok:true,blob:async()=>{throw Error('blob read');}}));
  await assert.rejects(fetchObservationImage('A','original'),/blob read/);
  globalThis.fetch=async()=>({ok:true,blob:async()=>new Blob(['image'])});
  t.mock.method(URL,'createObjectURL',()=>{throw Error('allocation');});
  await assert.rejects(fetchObservationImage('A','annotated'),/allocation/);
});
test('viewer only marks decoded images available; decode error affects one variant', async t => {
  const revoked=[];t.mock.method(globalThis,'fetch',async()=>Response.json({}));
  let counter=0;t.mock.method(URL,'createObjectURL',()=>`blob:test-${++counter}`);t.mock.method(URL,'revokeObjectURL',url=>revoked.push(url));
  const h=mount(ObservationEvidenceSession,{observationId:'A',capturedAvailability:{original:true,annotated:false}});await tick();h.render();
  assert.doesNotMatch(text(h.tree),/Available now/);assert.match(text(h.tree),/Checking image rendering/);
  const original=image(h,'original');original.props.onLoad({currentTarget:{src:original.props.src,naturalWidth:20,naturalHeight:20}});h.render();
  assert.match(text(h.tree),/Available now/);image(h,'annotated').props.onError();h.render();
  assert.ok(image(h,'original'));assert.equal(image(h,'annotated'),undefined);assert.match(text(h.tree),/Image unavailable now/);
  assert.match(text(h.tree),/Captured as available/);assert.match(text(h.tree),/Not captured as available/);h.dispose();assert.equal(revoked.length,2);
});
test('zero-dimension image and late decode events cannot establish availability', async t => {
  t.mock.method(globalThis,'fetch',async()=>Response.json({}));let i=0;t.mock.method(URL,'createObjectURL',()=>`blob:zero-${++i}`);t.mock.method(URL,'revokeObjectURL',()=>{});
  const h=mount(ObservationEvidenceSession,{observationId:'A'});await tick();h.render();const img=image(h,'original');
  img.props.onLoad({currentTarget:{src:img.props.src,naturalWidth:0,naturalHeight:0}});h.render();assert.equal(image(h,'original'),undefined);
  h.dispose();const before=JSON.stringify(h.slots);img.props.onLoad({currentTarget:{src:img.props.src,naturalWidth:20,naturalHeight:20}});assert.equal(JSON.stringify(h.slots),before);
});
test('no linked evidence is distinct from a linked observation with failed retrieval', () => {
  assert.match(text(ObservationEvidenceViewer({observationId:''})),/No linked evidence/);
  assert.equal(ObservationEvidenceViewer({observationId:'linked'}).props.observationId,'linked');
  const saved=structuredClone(assessment);saved.observation_id=null;saved.report_snapshot.observation=null;saved.report_snapshot.evidence={references:[]};
  assert.match(text(IncidentReportPrintView({assessment:saved})),/No linked evidence/);
  saved.observation_id='linked';assert.doesNotMatch(text(IncidentReportPrintView({assessment:saved})),/No linked evidence/);
});
test('report uses shared guarded viewer on demand and keeps controls outside print content', () => {
  const h=mount(ReportEvidence,{observationId:'A',capturedAvailability:{original:true}});
  assert.match(h.tree.props.className,/no-print/);assert.equal(nodes(h.tree).some(n=>n.type===ObservationEvidenceViewer),false);
  nodes(h.tree).find(n=>n.type==='button').props.onClick();h.render();const viewer=nodes(h.tree).find(n=>n.type===ObservationEvidenceViewer);
  assert.deepEqual(viewer.props.capturedAvailability,{original:true});assert.equal(viewer.props.observationId,'A');
  nodes(h.tree).find(n=>n.type==='button').props.onClick();h.render();assert.equal(nodes(h.tree).some(n=>n.type===ObservationEvidenceViewer),false);h.dispose();
});
test('report viewer unmount rejects late image fetches and revokes both URLs', async t => {
  const response=deferred(),revoked=[];t.mock.method(globalThis,'fetch',()=>response.promise);let allocated=0;
  t.mock.method(URL,'createObjectURL',()=>`blob:report-${++allocated}`);t.mock.method(URL,'revokeObjectURL',url=>revoked.push(url));
  const h=mount(ObservationEvidenceSession,{observationId:'report'});h.dispose();response.resolve(Response.json({}));await tick();
  assert.equal(allocated,0);assert.deepEqual(revoked,[]);
});
test('all shared Safety, Compliance and Insurance viewer consumers retain the observation-only interface', () => {
  const files=['ObservationRow','ReportsPage','SafetyCaseDetailDrawer','ZoneObservationDrawer','PolicyChecklistPage','ComplianceManagementPanels','DemoPPEScreening','ConsolidatedReportPreview','InsuranceIncidentWorkspace'];
  for(const name of files){const source=readFileSync(new URL(`../src/components/${name}.tsx`,import.meta.url),'utf8');assert.match(source,/<ObservationEvidenceViewer[^>]*observationId=/);}
});

for (const [code,label] of [[401,'Authentication required or session expired (401)'],[403,'Access denied (403)'],[404,'Image unavailable now'],[503,'Image unavailable now']]) {
  test(`viewer consumes real client HTTP ${code} independently from the other image`, async t => {
    const previousWindow=globalThis.window;
    globalThis.window={localStorage:{getItem:()=>null,removeItem:()=>{}},dispatchEvent:()=>{}};
    t.after(()=>{if(previousWindow===undefined)delete globalThis.window;else globalThis.window=previousWindow;});
    t.mock.method(globalThis,'fetch',async url=>url.endsWith('/original')?Response.json({detail:'synthetic'},{status:code}):Response.json({}));
    t.mock.method(URL,'createObjectURL',()=>`blob:other-${code}`);t.mock.method(URL,'revokeObjectURL',()=>{});
    const h=mount(ObservationEvidenceSession,{observationId:'A'});await tick();h.render();
    const annotated=image(h,'annotated');annotated.props.onLoad({currentTarget:{src:annotated.props.src,naturalWidth:10,naturalHeight:10}});h.render();
    assert.ok(text(h.tree).includes(label));assert.match(text(h.tree),/Available now/);assert.equal(image(h,'original'),undefined);h.dispose();
  });
}
test('each successful variant is available only after its own decode even while another request is pending', async t => {
  const pending=deferred();t.mock.method(globalThis,'fetch',async url=>url.endsWith('/annotated')?pending.promise:Response.json({}));
  let i=0;t.mock.method(URL,'createObjectURL',()=>`blob:independent-${++i}`);t.mock.method(URL,'revokeObjectURL',()=>{});
  const h=mount(ObservationEvidenceSession,{observationId:'A'});await tick();h.render();const original=image(h,'original');
  original.props.onLoad({currentTarget:{src:original.props.src,naturalWidth:10,naturalHeight:10}});h.render();
  assert.match(text(h.tree),/Available now/);assert.match(text(h.tree),/Loading current image/);
  pending.resolve(Response.json({}));await tick();h.render();const annotated=image(h,'annotated');
  assert.equal((text(h.tree).match(/Available now/g)||[]).length,1);
  annotated.props.onLoad({currentTarget:{src:annotated.props.src,naturalWidth:10,naturalHeight:10}});h.render();assert.equal((text(h.tree).match(/Available now/g)||[]).length,2);h.dispose();
});
test('legacy report captures are unknown and never imply absent linked evidence', () => {
  const saved=structuredClone(assessment);delete saved.report_snapshot.evidence.original_available;delete saved.report_snapshot.evidence.annotated_available;
  const content=text(IncidentReportPrintView({assessment:saved}));assert.match(content,/Capture status unknown/);assert.doesNotMatch(content,/No linked evidence/);
});
