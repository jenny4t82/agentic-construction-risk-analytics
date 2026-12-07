import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync, existsSync } from 'node:fs';
import { registerHooks } from 'node:module';
import ts from 'typescript';
// Compile JSX in memory for static React rendering, without a server or database.
registerHooks({
  resolve(specifier, context, next) {
    try { return next(specifier, context); } catch (error) {
      if (specifier.startsWith('.') && context.parentURL) for (const suffix of ['.ts','.tsx','/index.ts']) {
        const url=new URL(specifier+suffix,context.parentURL); if(existsSync(url))return {url:url.href,shortCircuit:true};
      }
      throw error;
    }
  },
  load(url,context,next) {
    if(/\.(ts|tsx)$/.test(url)&&url.includes('/frontend/src/'))return {format:'module',shortCircuit:true,source:ts.transpileModule(readFileSync(new URL(url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2023,jsx:ts.JsxEmit.ReactJSX}}).outputText};
    return next(url,context);
  },
});
const {loadComplianceQueue, loadSelectedCompliance, COMPLIANCE_PAGE_SIZE, queueDate} = await import('../src/utils/complianceQueue.ts');
const {fetchComplianceObservationQueue} = await import('../src/api/client.ts');
const {createElement} = await import('react');
const {renderToStaticMarkup} = await import('react-dom/server');
const {PolicyChecklistPage} = await import('../src/components/PolicyChecklistPage.tsx');
const {ComplianceDashboardPage} = await import('../src/components/ComplianceDashboardPage.tsx');
const tick = () => new Promise(resolve => setImmediate(resolve));
const item = id => ({observation:{observation_id:id},workflow_status:'not_checked',latest_evaluation:null});
const page = (count=1,offset=0) => ({items:Array.from({length:Math.max(0,Math.min(25,count-offset))},(_,i)=>item(`obs-${offset+i}`)),total:count,limit:25,offset});
function request(filters, fetcher=fetchComplianceObservationQueue) {
  const states=[];
  const cancel=loadComplianceQueue(filters,fetcher,state=>states.push(state));
  return {states,cancel};
}
for(const count of [0,1,24,25,150,350]) test(`bounded actual client and queue loader: ${count} observations`,async()=>{
  const original=globalThis.fetch;const calls=[],ids=[];
  try {
    globalThis.fetch=async(url,options)=>{calls.push({url,options});const u=new URL(url,'http://synthetic');return new Response(JSON.stringify(page(count,Number(u.searchParams.get('offset')))),{headers:{'content-type':'application/json'}});};
    for(let offset=0;offset<Math.max(count,1);offset+=COMPLIANCE_PAGE_SIZE){
      const h=request({limit:COMPLIANCE_PAGE_SIZE,offset});await tick();
      const result=h.states.at(-1);assert.equal(result.error,null);assert.equal(result.page.total,count);
      assert.ok(result.page.items.length<=25);ids.push(...result.page.items.map(row=>row.observation.observation_id));h.cancel();
    }
    assert.equal(calls.length,Math.max(1,Math.ceil(count/25)));assert.equal(new Set(ids).size,count);assert.equal(ids.length,count);
    assert.ok(calls.every(call=>new URL(call.url,'http://synthetic').pathname==='/compliance/observations'));
  } finally {globalThis.fetch=original;}
});
test('client forwards exact ID, work area, workflow, dates and abort signal without normalizing meanings',async()=>{
  const original=globalThis.fetch;let captured;const controller=new AbortController();
  try{globalThis.fetch=async(url,options)=>{captured={url,options};return new Response(JSON.stringify(page()));};
    await fetchComplianceObservationQueue({observation_id:'outside-350',work_area:' North ',workflow:'reviewed',start:'2026-12-01T00:00:00Z',end:'2026-12-02T00:00:00Z',limit:25,offset:250},controller.signal);
    const q=new URL(captured.url,'http://synthetic').searchParams;assert.equal(q.get('offset'),'250');assert.equal(q.get('observation_id'),'outside-350');assert.equal(q.get('work_area'),' North ');assert.equal(q.get('workflow'),'reviewed');assert.equal(q.get('start'),'2026-12-01T00:00:00Z');assert.equal(q.get('end'),'2026-12-02T00:00:00Z');assert.equal(captured.options.signal,controller.signal);
  }finally{globalThis.fetch=original;}
});
for(const [changed,previous,next] of [
  ['page',{offset:0},{offset:25}],
  ['work area',{work_area:'North'},{work_area:'South'}],
  ['date',{start:'2026-11-01T00:00:00Z'},{start:'2026-12-01T00:00:00Z'}],
  ['workflow',{workflow:'evaluated'},{workflow:'reviewed'}],
  ['exact ID',{observation_id:'old'},{observation_id:'new'}],
])test(`late ${changed} response cannot overwrite current queue`,async()=>{
  const pending=[];const fetcher=(filters,signal)=>new Promise(resolve=>pending.push({filters,signal,resolve}));
  const old=request(previous,fetcher);await tick();old.cancel();const current=request(next,fetcher);await tick();
  assert.deepEqual(pending[1].filters,next);
  assert.equal(pending[0].signal.aborted,true);pending[1].resolve(page(150,25));await tick();pending[0].resolve(page(350,0));await tick();
  assert.equal(old.states.length,1);assert.equal(current.states.at(-1).page.offset,25);assert.equal(current.states.at(-1).page.total,150);current.cancel();
});
test('unmount before loading starts prevents the request entirely',async()=>{
  let calls=0;const h=request({},async()=>{calls++;return page();});h.cancel();await tick();assert.equal(calls,0);assert.equal(h.states.length,0);
});
test('unmount and account change discard late responses and abort in-flight requests',async()=>{
  let resolve,signal;const h=request({},(_,s)=>{signal=s;return new Promise(r=>resolve=r)});await tick();h.cancel();resolve(page());await tick();assert.equal(signal.aborted,true);assert.equal(h.states.length,1);
});
for(const status of [401,403,500,503])test(`HTTP ${status} is not converted to Not Checked or a zero total`,async()=>{
  const original=globalThis.fetch;try{globalThis.fetch=async()=>new Response('{}',{status});const h=request({});await tick();assert.equal(h.states.at(-1).page,null);assert.equal(h.states.at(-1).loading,false);assert.ok(h.states.at(-1).error);h.cancel();}finally{globalThis.fetch=original;}
});
test('malformed evaluation metadata remains unavailable',async()=>{
  const original=globalThis.fetch;try{const data=page();data.items[0].workflow_status='reviewed';globalThis.fetch=async()=>new Response(JSON.stringify(data));await assert.rejects(fetchComplianceObservationQueue(),e=>e.status===502);}finally{globalThis.fetch=original;}
});
test('duplicate rows and cross-observation summary metadata are rejected, not displayed',async()=>{
  const original=globalThis.fetch;
  try {
    const duplicate=page(2);duplicate.items[1]=duplicate.items[0];
    const mismatch=page();mismatch.items[0].workflow_status='evaluated';mismatch.items[0].latest_evaluation={evaluation_id:'v1',observation_id:'another'};
    for(const data of [duplicate,mismatch,null]){globalThis.fetch=async()=>new Response(JSON.stringify(data));await assert.rejects(fetchComplianceObservationQueue(),e=>e.status===502);}
  }finally{globalThis.fetch=original;}
});
test('retry replaces the page rather than appending duplicate rows',async()=>{
  const first=request({},async()=>page(150));await tick();first.cancel();const second=request({},async()=>page(150));await tick();assert.equal(second.states.at(-1).page.items.length,25);assert.equal(new Set(second.states.at(-1).page.items.map(row=>row.observation.observation_id)).size,25);second.cancel();
});
function selection(saved) {
  const calls=[];return {calls,api:{
    checklist:async(id,signal)=>{calls.push({kind:'checklist',id,signal});return {automatic_ppe_evaluation:{results:[]}}},
    evaluations:async(filters,signal)=>{calls.push({kind:'list',filters,signal});return {items:saved?[{observation_id:saved.observation_id,evaluation_id:saved.evaluation_id}]:[]}},
    evaluation:async(id,signal)=>{calls.push({kind:'detail',id,signal});return saved},
  }};
}
for(const policy of ['safesite-ppe-check-v1','legacy-12-rule']) test(`selected ${policy} snapshot is retrieved unchanged with bounded calls`,async()=>{
  const saved={observation_id:'A',evaluation_id:'latest-v2',policy_version:policy,results:[{rule_id:'C001',snapshot:{outcome:'UNCERTAIN'},effective_outcome:'COMPLIANT',review_history:[{decision:'more_evidence',review_kind:'positive_inspection'}]}]};const before=structuredClone(saved);const h=selection(saved);
  const result=await loadSelectedCompliance('A',h.api,new AbortController().signal);assert.deepEqual(result.saved,before);assert.deepEqual(saved,before);assert.equal(h.calls.length,3);assert.deepEqual(h.calls[1].filters,{observation_id:'A',limit:1});assert.equal(h.calls[2].id,'latest-v2');
});
test('no evaluation makes only two selected-record requests and returns null, never compliant',async()=>{
  const h=selection(null);assert.equal((await loadSelectedCompliance('A',h.api,new AbortController().signal)).saved,null);assert.equal(h.calls.length,2);
});
test('lookup failure propagates rather than becoming not checked',async()=>{
  const h=selection(null);h.api.evaluations=async()=>{throw Error('unavailable')};await assert.rejects(loadSelectedCompliance('A',h.api,new AbortController().signal),/unavailable/);
});
test('selected lookup can retry after unavailable history without retaining another version',async()=>{
  const h=selection({observation_id:'A',evaluation_id:'v2',results:[]});
  const fetch=h.api.evaluation;h.api.evaluation=async()=>{throw Error('response lost')};
  await assert.rejects(loadSelectedCompliance('A',h.api,new AbortController().signal),/response lost/);
  h.api.evaluation=fetch;const result=await loadSelectedCompliance('A',h.api,new AbortController().signal);
  assert.equal(result.saved.evaluation_id,'v2');
  const source=readFileSync(new URL('../src/components/PolicyChecklistPage.tsx',import.meta.url),'utf8');assert.match(source,/Retry selected observation/);assert.match(source,/\[selectedId, selectedRevision\]/);
});
test('wrong observation and wrong returned evaluation are rejected',async()=>{
  const h=selection({observation_id:'B',evaluation_id:'v1'});await assert.rejects(loadSelectedCompliance('A',h.api,new AbortController().signal),/another observation/);
  const second=selection({observation_id:'A',evaluation_id:'v1'});second.api.evaluation=async()=>({observation_id:'B',evaluation_id:'v1'});await assert.rejects(loadSelectedCompliance('A',second.api,new AbortController().signal),/reference mismatch/);
});
test('aborted selection does not start an evaluation detail request',async()=>{
  const controller=new AbortController();controller.abort();const h=selection({observation_id:'A',evaluation_id:'v1'});await assert.rejects(loadSelectedCompliance('A',h.api,controller.signal),e=>e.name==='AbortError');assert.equal(h.calls.length,2);
});
test('dates preserve exact UTC bounds and invalid dates fail explicitly',()=>{
  assert.equal(queueDate(''),undefined);assert.equal(queueDate('2026-12-01T00:00:00Z'),'2026-12-01T00:00:00.000Z');assert.throws(()=>queueDate('invalid'),/valid observation dates/);
});
test('rendered operational workspace has accessible bounded page and server search controls',()=>{
  const html=renderToStaticMarkup(createElement(PolicyChecklistPage));for(const label of ['Exact observation ID','Exact work area','Evaluation status','Observation start (inclusive)','Search all observations','Previous page','Next page','Matching total unavailable','Page unavailable'])assert.ok(html.includes(label));assert.match(html,/aria-label="Compliance queue pages"/);assert.doesNotMatch(html,/up to 100/);
});
test('ordinary users receive no operational queue and role changes unmount authorized content',()=>{
  const html=renderToStaticMarkup(createElement(ComplianceDashboardPage,{role:'user'}));assert.match(html,/requires Safety Officer or Administrator/);assert.doesNotMatch(html,/Observation Queue/);
  const app=readFileSync(new URL('../src/App.tsx',import.meta.url),'utf8');assert.match(app,/AuthenticatedWorkspace key=\{user.user_id\}/);
});
