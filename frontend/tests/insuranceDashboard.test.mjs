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
const {createElement}=await import('react');
const {renderToStaticMarkup}=await import('react-dom/server');
const {InsuranceAnalyticsPanels,InsuranceDashboardPage}=await import('../src/components/InsuranceDashboardPage.tsx');
const {displayAmount,insuranceAnalyticsFilters,insuranceAnalyticsError,isInsuranceAnalytics,severityLabels}=await import('../src/utils/insuranceDashboard.ts');
const {createRequestGate}=await import('../src/utils/overview.ts');
const {fetchInsuranceAnalytics}=await import('../src/api/client.ts');
const {ConstructionIllustration,ConstructionEmpty}=await import('../src/components/ConstructionIllustration.tsx');
const awaitableTones=await import('../src/utils/ledger/tones.ts');
const fixture=()=>({schema_version:'insurance-analytics-v1',scope:{work_area:null,start:null,end:null,timestamp_basis:'insurance_incident_drafts.created_at',interval:'start inclusive, end exclusive',ownership:'owned_incidents',latest_assessment:'version desc',latest_review:'created_at desc',financial_unit:'currency and basis separated',review_status:'all'},incidents:{total:9,with_assessment:7,without_assessment:2,with_any_review_history:4,with_latest_review_history:3,with_incomplete_or_unavailable_latest:6},assessments:{historical_versions:15,latest:7,unsupported_report:1,unavailable_report:1,saved_review_required:6,saved_review_not_required:0,saved_review_requirement_unavailable:1},severity:{none_reported:1,minor:1,moderate:1,serious:1,fatal:1,unknown:1,unavailable:1},severity_evidence_status:{verified:1,reported_unverified:3,conflicting:1,unknown:1,unavailable:1},reviews:{reviewed:2,more_information_required:1,unreviewed:3,unavailable:1,latest_assessment_review_records:5},financial:{complete:2,partial:2,missing:2,unavailable:1},currencies:[{currency:'USD',basis:'recorded',assessed_incidents:3,complete:1,partial:1,missing:1,subtotal_contributors:2,known_component_subtotal:'123456789012345678901234567890.123456789',complete_exposure_contributors:1,complete_exposure_total:'0'},{currency:'USD',basis:'hypothetical',assessed_incidents:2,complete:1,partial:1,missing:0,subtotal_contributors:2,known_component_subtotal:'80.10',complete_exposure_contributors:1,complete_exposure_total:'50.00'},{currency:'INR',basis:null,assessed_incidents:1,complete:0,partial:0,missing:1,subtotal_contributors:0,known_component_subtotal:null,complete_exposure_contributors:0,complete_exposure_total:null}]});
const render=data=>renderToStaticMarkup(createElement(InsuranceAnalyticsPanels,{data}));
const user=role=>({user_id:'synthetic-'+role,email:'fixture@test.invalid',role});
test('incident cards use incident counts rather than version counts',()=>{
 const html=render(fixture());for(const [label,value] of [['Accessible incidents',9],['Incidents with saved assessments',7],['Incidents without saved assessments',2],['Incomplete / unavailable latest information',6]])assert.match(html,new RegExp(`${label}</h3><p[^>]*>${value}</p>`));
 assert.match(html,/not a review-required count or claim decision/);
});
test('original illustration family is local decorative and accessible through adjacent copy',()=>{
 for(const motif of ['incidents','assessment','evidence','unlinked','finance','report','review']){
  const html=renderToStaticMarkup(createElement(ConstructionIllustration,{motif}));assert.match(html,/aria-hidden="true"/);assert.match(html,/focusable="false"/);assert.doesNotMatch(html,/<image|https?:|<script/);
 }
 const html=renderToStaticMarkup(createElement(ConstructionEmpty,{motif:'incidents',title:'No incident records'}));assert.match(html,/role="status"/);assert.match(html,/No incident records/);
});
test('coverage and review charts have exact count and table alternatives without invented filters',()=>{
 const html=render(fixture());assert.match(html,/Incident assessment coverage/);assert.match(html,/With saved assessment: 7 records/);assert.match(html,/Without saved assessment: 2 records/);assert.match(html,/View as table/);assert.match(html,/Selection highlights a category only/);assert.match(html,/9 accessible incident records/);
});
test('injury severity marks serious orange fatal crimson and unknown neutral',()=>{
 const html=render(fixture());const {tones}=awaitableTones;
 for(const [label,tone] of [['Serious','high'],['Fatal','critical'],['Unknown','pending']]){assert.ok(html.includes(`${label}: 1 records`));assert.ok(html.includes(`background-color:${tones[tone].fill}`));}assert.match(html,/not Safety Agent risk bands/);
 assert.doesNotMatch(html,/ledger-frequency-chart/);
});
test('all saved versions are explicitly labeled including latest',()=>{
 const html=render(fixture());assert.match(html,/Saved assessment versions \(including latest\)/);assert.match(html,/Latest saved assessments/);assert.match(html,/>15</);assert.doesNotMatch(html,/Older versions|Superseded versions/);
});
test('exact saved injury categories include unknown and unavailable separately',()=>{
 assert.deepEqual(Object.keys(severityLabels),['none_reported','minor','moderate','serious','fatal','unknown','unavailable']);const html=render(fixture());for(const label of Object.values(severityLabels))assert.ok(html.includes(`${label}: 1 of 7 latest saved assessments`));assert.match(html,/not Safety Agent risk bands/);assert.match(html,/None reported does not establish safety/);
});
test('evidence states do not relabel unverified statements as verified',()=>{
 const html=render(fixture());assert.match(html,/Reported .* unverified: 3 of 7/);assert.match(html,/Verified \(saved evidence status\): 1 of 7/);assert.match(html,/Conflicting: 1 of 7/);assert.match(html,/not independently verified/);
});
test('current review state and older history are distinct',()=>{
 const html=render(fixture());for(const label of ['Incidents with any review history','Incidents with latest-assessment review history','Frozen assessments flagged review required','Frozen review requirement unavailable'])assert.ok(html.includes(label));assert.match(html,/Reviewed: 2 of 7/);assert.match(html,/More information required: 1 of 7/);assert.match(html,/Unreviewed: 3 of 7/);assert.match(html,/review on an older assessment does not review a newer version/);
});
test('human review and saved finances never imply claim approval',()=>{
 const html=render(fixture());assert.match(html,/not claim approval, payout authorization or verified coverage/);assert.match(html,/not payouts, settlements, premiums, coverage or liability findings/);
});
test('financial completeness uses latest-assessment denominator',()=>{
 const html=render(fixture());for(const label of ['Complete financial inputs: 2 of 7','Partial financial inputs: 2 of 7','Missing financial inputs: 2 of 7','Unavailable / inconsistent financial data: 1 of 7'])assert.ok(html.includes(label));
});
test('null money remains N/A while explicit zero and long decimal strings are unchanged',()=>{
 assert.equal(displayAmount(null),'N/A');assert.equal(displayAmount('0'),'0');assert.equal(displayAmount('0.00'),'0.00');const html=render(fixture());assert.match(html,/123456789012345678901234567890\.123456789/);assert.match(html,/>0<\/span>/);assert.match(html,/>N\/A<\/span>/);
});
test('currencies and recorded hypothetical bases render separate rows',()=>{
 const html=render(fixture());assert.match(html,/Recorded \/ attributed/);assert.match(html,/Hypothetical/);assert.match(html,/Unspecified basis/);assert.equal((html.match(/<th scope="row"/g)??[]).length,3);assert.match(html,/USD/);assert.match(html,/INR/);assert.match(html,/No currency conversion or combined portfolio total/);
});
test('known subtotal and complete exposure keep contributor denominators',()=>{
 const html=render(fixture());assert.match(html,/2 \/ 3 incidents contributed known components/);assert.match(html,/1 \/ 3 incidents contributed complete inputs/);assert.match(html,/not represent a complete portfolio exposure/);
});
test('empty population and unassessed population have separate messages',()=>{
 const data=fixture();data.incidents.total=0;assert.match(render(data),/No accessible incidents in this scope/);data.incidents.total=3;data.assessments.latest=0;assert.match(render(data),/No saved assessments in this scope/);data.currencies=[];assert.match(render(data),/Monetary values are unavailable, not zero/);
});
test('ordinary users cannot mount dashboard analytics or incident actions',()=>{
 const html=renderToStaticMarkup(createElement(InsuranceDashboardPage,{user:user('user')}));assert.match(html,/requires Safety Officer or Administrator/);assert.doesNotMatch(html,/Create Incident|Analytics scope/);
});
test('officer and Admin pages explain authorized scope and preserve workspace',()=>{
 for(const role of ['admin','safety_officer']){const html=renderToStaticMarkup(createElement(InsuranceDashboardPage,{user:user(role)}));assert.match(html,/Insurance Dashboard/);assert.match(html,/Loading Insurance analytics/);assert.match(html,/Insurance Incident Workspace/);assert.ok(html.includes(role==='admin'?'All permitted incidents':'Your owned incidents'));assert.match(html,/aria-busy="true"/);}
});
test('exact work area and creation timestamps serialize without stripping whitespace',()=>{
 const filters=insuranceAnalyticsFilters(' Area A ','2026-12-01T10:00','2026-12-02T10:00');assert.equal(filters.work_area,' Area A ');assert.equal(filters.start,new Date('2026-12-01T10:00').toISOString());assert.match(filters.end,/Z$/);assert.deepEqual(insuranceAnalyticsFilters('','',''),{});
});
test('invalid dates equal ranges and reverse ranges are rejected',()=>{
 assert.throws(()=>insuranceAnalyticsFilters('','invalid',''),/valid/);assert.throws(()=>insuranceAnalyticsFilters('','2026-12-02T10:00','2026-12-02T10:00'),/precede/);assert.throws(()=>insuranceAnalyticsFilters('','2026-12-03T10:00','2026-12-02T10:00'),/precede/);
});
test('delayed filtered requests are discarded after reset or navigation',async()=>{
 const gate=createRequestGate();const old=gate.next();let resolve;let state='loading';const pending=new Promise(done=>{resolve=done;}).then(()=>{if(gate.isCurrent(old))state='old';});gate.invalidate();const current=gate.next();state='new';resolve();await pending;assert.equal(state,'new');gate.invalidate();assert.equal(gate.isCurrent(current),false);
});
test('401 403 and network errors do not become zero counts',()=>{
 assert.match(insuranceAnalyticsError({status:401}),/session expired/);assert.match(insuranceAnalyticsError({status:403}),/Permission denied/);assert.match(insuranceAnalyticsError(new Error()),/unavailable/);
});
test('schema validation rejects missing fields versions floats and malformed money',()=>{
 assert.equal(isInsuranceAnalytics(fixture()),true);for(const data of [{},null,{...fixture(),schema_version:'future'},{...fixture(),financial:null}])assert.equal(isInsuranceAnalytics(data),false);
 const missing=fixture();delete missing.reviews.unavailable;assert.equal(isInsuranceAnalytics(missing),false);
 const numeric=fixture();numeric.currencies[0].known_component_subtotal=0;assert.equal(isInsuranceAnalytics(numeric),false);
 const invalid=fixture();invalid.currencies[0].known_component_subtotal='NaN';assert.equal(isInsuranceAnalytics(invalid),false);
 const wrongScope=fixture();wrongScope.scope.timestamp_basis='occurred_at';assert.equal(isInsuranceAnalytics(wrongScope),false);
});
test('authenticated client only reads supported filters and preserves failure status',async()=>{
 const original=globalThis.fetch;const oldWindow=globalThis.window;let request;globalThis.window={localStorage:{getItem:()=>null,removeItem:()=>{}},dispatchEvent:()=>true};try{
 globalThis.fetch=async(url,options)=>{request={url,options};return new Response(JSON.stringify(fixture()),{status:200});};const data=await fetchInsuranceAnalytics({work_area:' Area A ',start:'2026-12-01T00:00:00Z',review_status:'reviewed'});assert.equal(data.assessments.historical_versions,15);const url=new URL(request.url,'http://fixture');assert.equal(url.pathname,'/insurance/analytics');assert.equal(url.searchParams.get('work_area'),' Area A ');assert.equal(url.searchParams.get('review_status'),'reviewed');assert.equal(url.searchParams.has('owner_id'),false);assert.ok(!request.options?.method||request.options.method==='GET');
 for(const status of [401,403]){globalThis.fetch=async()=>new Response(JSON.stringify({detail:'Restricted'}),{status});await assert.rejects(fetchInsuranceAnalytics(),e=>e.status===status);}
 globalThis.fetch=async()=>new Response('{}',{status:200});await assert.rejects(fetchInsuranceAnalytics(),e=>e.status===502);
 globalThis.fetch=async()=>new Response('not json',{status:200});await assert.rejects(fetchInsuranceAnalytics(),e=>e.status===502);
 }finally{globalThis.fetch=original;if(oldWindow===undefined)delete globalThis.window;else globalThis.window=oldWindow;}
});
test('review and date filters refresh authorized analytics without adding workflow writes',()=>{
 const html=renderToStaticMarkup(createElement(InsuranceDashboardPage,{user:user('safety_officer')}));assert.match(html,/Latest assessment review/);for(const option of ['All review states','Reviewed','More information required','Unreviewed','No saved assessment','Unavailable review status'])assert.ok(html.includes(option));assert.match(html,/From/);assert.match(html,/To \(exclusive\)/);assert.match(html,/Clear filters/);
});
test('refresh reset retries and existing workflow wiring remain read-only until explicit actions',()=>{
 const source=readFileSync(new URL('../src/components/InsuranceDashboardPage.tsx',import.meta.url),'utf8');assert.doesNotMatch(source,/insurance-scope-title/);assert.match(source,/gate.invalidate\(\)/);assert.match(source,/onSaved=\{reload\}/);assert.match(source,/key=\{user.user_id\}/);assert.match(source,/\.has\('assessment_id'\)/);assert.doesNotMatch(source,/submitInsuranceReview|saveInsuranceAssessment|createInsuranceIncident/);
 const workspace=readFileSync(new URL('../src/components/InsuranceIncidentWorkspace.tsx',import.meta.url),'utf8');for(const action of ['PendingInsuranceActions','saveInsuranceAssessment','submitInsuranceReview','InsuranceDraftRevision','CurrentCompliance','SavedInsuranceReport','ObservationEvidenceViewer','Build Unsaved Preview'])assert.ok(workspace.includes(action));assert.equal((workspace.match(/onSaved\?\.\(\)/g)??[]).length,2);
});
