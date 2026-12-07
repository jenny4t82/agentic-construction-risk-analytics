import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync, existsSync } from 'node:fs';
import { registerHooks } from 'node:module';
import ts from 'typescript';
globalThis.window={localStorage:{getItem:()=>null},sessionStorage:{getItem:()=>null,setItem:()=>{},removeItem:()=>{}}};
let slots=[],cursor=0,effects=[],first=true,api={},tree,location="";
const hooks={useState(initial){const i=cursor++;if(!(i in slots))slots[i]=typeof initial==='function'?initial():initial;return [slots[i],value=>{slots[i]=typeof value==='function'?value(slots[i]):value;}];},useRef(initial){const i=cursor++;return slots[i]??(slots[i]={current:initial});},useEffect(effect){cursor++;if(first)effects.push(effect);},useCallback(fn){cursor++;return fn;},useSyncExternalStore(){cursor++;return location || '#incident-review?incident_id=fixture';}};
globalThis.__insuranceHooks=hooks;globalThis.__insuranceApi=new Proxy({}, {get:(_,key)=> (...args)=>api[key](...args)});
const names=['ApiError','createInsuranceIncident','fetchComplianceEvaluation','fetchComplianceEvaluations','fetchInsuranceAssessment','fetchInsuranceAssessmentPage','fetchInsuranceDraft','fetchInsuranceDraftRevisionPage','listInsuranceIncidents','previewInsuranceObservation','queryObservations','saveInsuranceAssessment','submitInsuranceReview','updateInsuranceDraft'];
registerHooks({resolve(specifier,context,next){try{return next(specifier,context);}catch(error){if(specifier.startsWith('.')&&context.parentURL)for(const suffix of ['.ts','.tsx','/index.ts']){const url=new URL(specifier+suffix,context.parentURL);if(existsSync(url))return {url:url.href,shortCircuit:true};}throw error;}},load(url,context,next){if(/\.(ts|tsx)$/.test(url)&&url.includes('/frontend/src/')){let source=readFileSync(new URL(url),'utf8');if(url.endsWith('/InsuranceIncidentWorkspace.tsx')){source=source.replace(/import \{ ([^}]+) \} from 'react';/, 'const { $1 } = globalThis.__insuranceHooks;').replace(/import \{[^\n]+from '\.\.\/api\/client';/,`const { ${names.filter(n=>n!=='ApiError').join(',')} } = globalThis.__insuranceApi; class ApiError extends Error {status=0;}`).replace('function IncidentWorkspace(', 'export function IncidentWorkspace(');}return {format:'module',shortCircuit:true,source:ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2023,jsx:ts.JsxEmit.ReactJSX}}).outputText};}return next(url,context);}});
const {IncidentWorkspace,InsuranceIncidentWorkspace}=await import('../src/components/InsuranceIncidentWorkspace.tsx');
const {fetchInsuranceDraftRevisionPage,fetchInsuranceAssessmentPage,fetchInsuranceAssessments}=await import('../src/api/client.ts');
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const waitFor=async predicate=>{for(let attempt=0;attempt<100&&!predicate();attempt++)await new Promise(resolve=>setTimeout(resolve,5));assert.ok(predicate(),'asynchronous action completed');};
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};};
const page=(items,more=false,before=null)=>({items,limit:20,has_more:more,next_before:before});
const summary=n=>({assessment_id:`a${n}`,assessment_version:n,draft_revision_number:1,review_count:0});
const detail=n=>({...summary(n),incident_id:'fixture',review_history:[],input_snapshot:{},report_snapshot:{}});
const revision=n=>({draft_revision_id:n,revision_number:n,draft_snapshot:{}});
const props={user:{user_id:'u',role:'admin'},incidentId:'fixture',observationId:'',newKey:'new'};
function render(){cursor=0;tree=IncidentWorkspace(props);return tree;}
function nodes(value){if(!value||typeof value!=='object')return [];if(Array.isArray(value))return value.flatMap(nodes);return [value,...nodes(value.props?.children)];}
function text(value){if(value==null||typeof value==='boolean')return '';if(typeof value!=='object')return String(value);if(Array.isArray(value))return value.map(text).join('');return text(value.props?.children);}
function button(label){return nodes(tree).find(n=>n.type==='button'&&text(n)===label);}
function selected(){return nodes(tree).find(n=>typeof n.type==='function'&&n.type.name==='InsuranceReviewEditor')?.props;}
async function init(overrides={}){slots=[];cursor=0;effects=[];first=true;location='';api={queryObservations:async()=>({items:[],total:0}),fetchInsuranceDraft:async()=>({incident_id:'fixture',draft_revision:1}),fetchInsuranceDraftRevisionPage:async()=>page([revision(3)],true,3),fetchInsuranceAssessmentPage:async()=>page([summary(3)],true,3),fetchInsuranceAssessment:async id=>detail(Number(id.slice(1))),...overrides};render();first=false;effects.forEach(fn=>fn());await tick();render();}
test('real API methods send explicit initial limits and strict older boundary; legacy remains unchanged',async t=>{const urls=[];t.mock.method(globalThis,'fetch',async url=>{urls.push(url);return Response.json(page([]));});await fetchInsuranceDraftRevisionPage('x/y');await fetchInsuranceAssessmentPage('x/y');await fetchInsuranceDraftRevisionPage('x/y',6);await fetchInsuranceAssessmentPage('x/y',4);await fetchInsuranceAssessments('x/y');assert.deepEqual(urls.map(u=>u.slice(u.indexOf('/insurance'))),['/insurance/incidents/x%2Fy/draft-revisions?limit=20','/insurance/incidents/x%2Fy/assessments?limit=20','/insurance/incidents/x%2Fy/draft-revisions?limit=20&before=6','/insurance/incidents/x%2Fy/assessments?limit=20&before=4','/insurance/incidents/x%2Fy/assessments']);});
test('older assessment page is single-flight, deduplicated, ordered and preserves full selected details',async()=>{const pending=deferred();const calls=[];await init({fetchInsuranceAssessmentPage:async(id,before)=>{calls.push(before);return before===undefined?page([summary(3)],true,3):pending.promise;}});assert.equal(selected().assessment.assessment_id,'a3');const click=button('Load older assessments').props.onClick;click();click();render();assert.equal(button('Load older assessments').props.disabled,true);assert.deepEqual(calls,[undefined,3]);pending.resolve(page([summary(3),summary(2),summary(1)]));await tick();render();assert.deepEqual(nodes(tree).filter(n=>n.type==='button'&&text(n).startsWith('Open assessment')).map(text),['Open assessment v3','Open assessment v2','Open assessment v1']);assert.equal(selected().assessment.assessment_id,'a3');assert.deepEqual(selected().assessment.review_history,[]);});
test('revision failure retains records and boundary, retry appends descending without duplicates',async()=>{let fail=true;const calls=[];await init({fetchInsuranceDraftRevisionPage:async(id,before)=>{calls.push(before);if(before===undefined)return page([revision(3)],true,3);if(fail)throw Error('offline');return page([revision(3),revision(2),revision(1)]);}});button('Load older revisions').props.onClick();await tick();render();assert.match(text(tree),/Revision 3/);assert.match(text(tree),/offline/);fail=false;button('Retry revisions').props.onClick();await tick();render();assert.deepEqual(calls,[undefined,3,3]);assert.deepEqual(nodes(tree).filter(n=>n.type==='summary'&&text(n).startsWith('Revision ')).map(n=>text(n).match(/Revision (\d)/)[1]),['3','2','1']);});
test('initial errors are not empty histories, retry success displays empty states',async()=>{await init({fetchInsuranceAssessmentPage:async()=>{throw Error('offline');},fetchInsuranceDraftRevisionPage:async()=>{throw Error('offline');}});assert.equal(nodes(tree).some(n=>n.props?.title==='No saved assessments'),false);assert.equal(nodes(tree).some(n=>n.props?.title==='No saved draft revisions'),false);api.fetchInsuranceAssessmentPage=async()=>page([]);api.fetchInsuranceDraftRevisionPage=async()=>page([]);button('Retry assessments').props.onClick();button('Retry revisions').props.onClick();await tick();render();assert.equal(nodes(tree).some(n=>n.props?.title==='No saved assessments'),true);assert.equal(nodes(tree).some(n=>n.props?.title==='No saved draft revisions'),true);});
test('summary selection fetches full detail and late selection response cannot overwrite newer selection',async()=>{const a=deferred(),b=deferred();const ids=[];await init({fetchInsuranceAssessmentPage:async()=>page([summary(3),summary(2),summary(1)]),fetchInsuranceAssessment:async id=>{ids.push(id);return id==='a3'?detail(3):id==='a2'?a.promise:b.promise;}});button('Open assessment v2').props.onClick();render();button('Open assessment v1').props.onClick();b.resolve(detail(1));await tick();render();assert.equal(selected().assessment.assessment_id,'a1');a.resolve(detail(2));await tick();render();assert.equal(selected().assessment.assessment_id,'a1');assert.deepEqual(ids,['a3','a2','a1']);});
test('review completion for old assessment does not restore selection',async()=>{await init({fetchInsuranceAssessmentPage:async()=>page([summary(3),summary(2)])});const oldCallback=selected().onSaved;button('Open assessment v2').props.onClick();await tick();render();oldCallback({...detail(3),review_history:[{note:'old review'}]});render();assert.equal(selected().assessment.assessment_id,'a2');});
test('assessment save refreshes first page and preserves new full selection',async()=>{const calls=[];await init({fetchInsuranceAssessmentPage:async(id,before)=>{calls.push(before);return page([summary(3)],true,3);},saveInsuranceAssessment:async()=>detail(4)});button('Save Insurance Assessment').props.onClick();await waitFor(()=>calls.length===2);render();assert.deepEqual(calls,[undefined,undefined]);assert.equal(selected().assessment.assessment_id,'a4');});
test('historical report deep link bypasses loaded summaries',()=>{location='#incident-review?incident_id=fixture&assessment_id=historical';cursor=0;const report=InsuranceIncidentWorkspace({user:props.user});assert.equal(report.props.assessmentId,'historical');assert.equal(report.props.incidentId,'fixture');});

test('assessment older-page failure retains selected detail and retries the same boundary',async()=>{
  let fail=true;const calls=[];
  await init({fetchInsuranceAssessmentPage:async(id,before)=>{calls.push(before);if(before===undefined)return page([summary(3)],true,3);if(fail)throw Error('temporary');return page([summary(2)]);}});
  button('Load older assessments').props.onClick();await tick();render();
  assert.equal(selected().assessment.assessment_id,'a3');assert.ok(button('Open assessment v3'));
  fail=false;button('Retry assessments').props.onClick();await tick();render();
  assert.deepEqual(calls,[undefined,3,3]);assert.ok(button('Open assessment v2'));assert.equal(selected().assessment.assessment_id,'a3');
});
test('first-page refresh failure retries first page rather than using an old boundary',async()=>{
  const calls=[];let fail=false;
  await init({fetchInsuranceDraftRevisionPage:async(id,before)=>{calls.push(before);if(fail)throw Error('temporary');return page([revision(3)],true,3);}});
  fail=true;button('Refresh revisions').props.onClick();await tick();render();assert.match(text(tree),/Revision 3/);
  fail=false;button('Retry revisions').props.onClick();await tick();render();assert.deepEqual(calls,[undefined,undefined,undefined]);
});
test('pending initial responses show loading but never an empty history',async()=>{
  const pending=deferred();await init({fetchInsuranceAssessmentPage:()=>pending.promise,fetchInsuranceDraftRevisionPage:()=>pending.promise});
  assert.match(text(tree),/Loading assessments/);assert.match(text(tree),/Loading revisions/);
  assert.equal(nodes(tree).some(n=>n.props?.title==='No saved assessments'),false);
  assert.equal(button('Refresh assessments').props.disabled,true);
  pending.resolve(page([]));await tick();render();assert.equal(nodes(tree).some(n=>n.props?.title==='No saved assessments'),true);
});
test('save supersedes in-flight older traversal and refresh boundary belongs to new first page',async()=>{
  const older=deferred();const calls=[];let refreshed=false;
  await init({fetchInsuranceAssessmentPage:async(id,before)=>{calls.push(before);return before===undefined?page([summary(refreshed?4:3)],true,refreshed?4:3):older.promise;},saveInsuranceAssessment:async()=>{refreshed=true;return detail(4);}});
  button('Load older assessments').props.onClick();render();button('Save Insurance Assessment').props.onClick();await waitFor(()=>calls.length===3);render();
  older.resolve(page([summary(2)]));await tick();render();
  assert.deepEqual(calls,[undefined,3,undefined]);assert.equal(selected().assessment.assessment_id,'a4');assert.ok(button('Open assessment v4'));assert.equal(button('Open assessment v2'),undefined);
});
