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
const {ComplianceAnalyticsPanels,ComplianceDashboardPage,ComplianceDetailedStatistics}=await import('../src/components/ComplianceDashboardPage.tsx');
const {ComplianceManagementPanels,PolicyCatalogue}=await import('../src/components/ComplianceManagementPanels.tsx');
const {CatalogueEvaluation,CataloguePreview}=await import('../src/components/CatalogueEvaluation.tsx');
const {WorkAreaPolicySelection}=await import('../src/components/WorkAreaPolicySelection.tsx');
const {analyticsFilters,rateLabel,rateExclusions,complianceObservationTarget,analyticsError,isComplianceAnalytics}=await import('../src/utils/complianceDashboard.ts');
const {createRequestGate}=await import('../src/utils/overview.ts');
const {fetchComplianceAnalytics}=await import('../src/api/client.ts');

test('work-area editor renders twelve canonical selectable policies without implicit verification',()=>{
 const policies=Array.from({length:12},(_,i)=>({rule_id:`C${String(i+1).padStart(3,'0')}`,name:`Canonical policy ${i+1}`,requirement:`Canonical description ${i+1}`,policy_version:'fixture',automatic_assessment_supported:[0,2,3].includes(i),applicable_conditions:'Recorded applicability conditions',evidence_expectations:'Inspection reference'}));
 const html=renderToStaticMarkup(createElement(WorkAreaPolicySelection,{policies,assignments:[],areas:['Synthetic North'],loading:false,onSaved:async()=>{}}));
 for(const policy of policies){assert.ok(html.includes(policy.name));assert.ok(html.includes(policy.requirement));assert.ok(html.includes(`aria-label="${policy.rule_id} applicability"`));}
 assert.equal((html.match(/Automatic PPE support \+ human review/g)??[]).length,3);
 assert.equal((html.match(/Manual verification only/g)??[]).length,9);
 assert.match(html,/Save policy selection/);assert.match(html,/Unassigned \/ unresolved/);assert.match(html,/Not applicable — explicit decision/);
 assert.doesNotMatch(html,/Verify new revision/);
});

test('complete saved catalogue renders twelve policies and separate applicability/status without invented detectors',()=>{
 const statuses=['Compliant','Non-compliant','Needs verification','Not checked'];
 const evaluation={evaluation_id:'synthetic-evaluation',observation_id:'synthetic-observation',policy_version:'safesite-catalogue-check-v1',results:Array.from({length:12},(_,i)=>({evaluation_result_id:i+1,rule_id:`C${String(i+1).padStart(3,'0')}`,applicability_state:i===4?'Non-applicable':i===5?'Unverified':'Applicable',compliance_status:statuses[i%4],snapshot:{automatic_assessment_supported:[0,2,3].includes(i),original_status:'NOT_CHECKED',outcome:'UNCERTAIN',reason:'Saved synthetic evidence',evidence_references:[]},review_history:[]}))};
 const html=renderToStaticMarkup(createElement(CatalogueEvaluation,{evaluation,onUpdated:()=>{}}));
 for(let i=1;i<=12;i++)assert.match(html,new RegExp(`C${String(i).padStart(3,'0')}`));
 for(const status of statuses)assert.ok(html.includes(status));
 assert.match(html,/N\/A — not counted as compliant/);assert.match(html,/Unverified/);
 assert.equal((html.match(/Manual verification only — no automatic detector/g)??[]).length,9);
 assert.equal((html.match(/Save manual verification/g)??[]).length,11);
 assert.match(html,/Reviewer and timestamp are recorded by the server/);
});
test('complete catalogue preview is explicitly unsaved and cannot submit human verdicts',()=>{
 const checks=Array.from({length:12},(_,i)=>({rule_id:`C${String(i+1).padStart(3,'0')}`,applicability_state:i===4?'Non-applicable':'Unverified',compliance_status:'Needs verification',automatic_assessment_supported:[0,2,3].includes(i)}));
 const html=renderToStaticMarkup(createElement(CataloguePreview,{checks}));
 assert.match(html,/Unsaved complete catalogue preview/);assert.match(html,/This is not a saved evaluation/);
 assert.match(html,/C012/);assert.match(html,/N\/A/);assert.doesNotMatch(html,/<form|Save manual verification/);
});
test('Safety Officer and Admin share catalogue/configuration UI; ordinary role is excluded',()=>{
 const render=role=>renderToStaticMarkup(createElement(ComplianceManagementPanels,{role,policies:[]}));
 assert.equal(render('safety_officer'),render('admin'));
 assert.equal(render('user'),'');
 assert.match(render('safety_officer'),/self-verification permitted/);
});
test('manual API uses the existing authenticated append-only review route and preserves errors',async t=>{
 const {submitComplianceReview}=await import('../src/api/client.ts');
 t.mock.method(globalThis,'fetch',async(url,init)=>{assert.equal(url,'/compliance/evaluation-results/42/reviews');const input=JSON.parse(init.body);assert.equal(input.review_kind,'manual_assessment');assert.equal(input.compliance_status,'COMPLIANT');return Response.json({detail:'Verify applicability first'},{status:422});});
 await assert.rejects(submitComplianceReview(42,{review_kind:'manual_assessment',compliance_status:'COMPLIANT',note:'Synthetic check',evidence_reference:'synthetic evidence',idempotency_key:'synthetic-manual-review'}),error=>error.status===422);
});
const result=()=>({total:3,verified_applicable:2,unknown_applicability:1,not_applicable:0,unavailable:0,with_review_history:1,unresolved:2,COMPLIANT:1,NON_COMPLIANT:1,UNCERTAIN:1});
const fixture=()=>({schema_version:'compliance-analytics-v1',scope:{work_area:null,start:null,end:null},observations:{total:125,evaluated:12,not_checked:113,supported_evaluated:10,legacy_only:2,unavailable:1},evaluations:{latest:12,with_review_history:4,with_unresolved_supported_results:8},supported_results:{...result(),unsupported:24},supported_outcomes:{COMPLIANT:7,NON_COMPLIANT:9,UNCERTAIN:11},applicable_outcomes:{COMPLIANT:1,NON_COMPLIANT:1,UNCERTAIN:2},rules:{C001:result(),C003:result(),C004:result()},compliance_rate:50,compliance_rate_numerator:1,compliance_rate_denominator:2});
const render=data=>renderToStaticMarkup(createElement(ComplianceAnalyticsPanels,{data}));

test('full catalogue performance renders four outcomes, separate applicability and unavailable indicators',async()=>{
 const {complianceStatistics}=await import('../src/utils/complianceStatistics.ts');
 const data=fixture();data.performance=complianceStatistics([[{rule_id:'C005',applicability_state:'Unverified',compliance_status:'Needs verification'}]]);
 // The statistics boxes now sit in the collapsed "Detailed statistics" disclosure below the charts.
 const html=render(data)+renderToStaticMarkup(createElement(ComplianceDetailedStatistics,{data}));
 for(const text of ['Compliance outcomes','Not checked','Needs verification','Unverified applicability','Resolved applicable checks','Applicable policies awaiting assessment','Verification coverage','Not available'])assert.ok(html.includes(text));
 assert.doesNotMatch(html,/>0%</);assert.doesNotMatch(html,/three backend outcomes/);
});
test('rendered summary preserves all three backend outcomes and rule-result labels',()=>{
 const html=render(fixture());for(const [label,count]of [['Compliant',7],['Non-compliant',9],['Uncertain',11]])assert.ok(html.includes(`${label}: ${count} rule-result rows`));assert.match(html,/not observations or workers/);assert.match(html,/View as table/);
});
test('null rate renders Not available, explicit zero remains 0%',()=>{
 assert.equal(rateLabel(null),'Not available');assert.equal(rateLabel(0),'0%');const data=fixture();data.compliance_rate=null;data.compliance_rate_numerator=0;data.compliance_rate_denominator=0;assert.match(render(data),/>Not available</);assert.doesNotMatch(render(data),/>0%</);
});
test('backend percentage and exact numerator denominator are preserved',()=>{
 const data=fixture();data.compliance_rate=42.12;const html=render(data);assert.match(html,/42.12%/);assert.match(html,/>1 \/ 2</);assert.match(html,/Compliant \/ \(Compliant \+ Non-compliant\)/);
});
test('rate exclusions and unknown applicability counts remain visible',()=>{
 for(const text of ['UNCERTAIN','unavailable','unsupported','non-applicable','verified-applicable','not site-wide legal compliance'])assert.ok(rateExclusions.includes(text));assert.match(render(fixture()),/unknown applicability: 1/);
});
test('three rule charts expose numeric accessible alternatives',()=>{
 const html=render(fixture());for(const rule of ['C001','C003','C004']){ assert.ok(html.includes(`aria-label="${rule} effective outcome distribution"`));assert.ok(html.includes(`${rule} outcomes:`)); }assert.match(html,/Face Mask/);assert.match(html,/2 unresolved/);
});
test('legacy-only and unavailable coverage are separate from Not Checked',()=>{
 const html=render(fixture());for(const label of ['Not Checked','All saved observations in scope'])assert.ok(html.includes(label));
});
test('review history does not mean fully resolved or approved',()=>{
 const html=render(fixture());assert.match(html,/Results with review history/);assert.match(html,/Unresolved supported results/);assert.match(html,/does not imply resolution/);
});
test('empty scope and no evaluations display distinct messages',()=>{
 const data=fixture();data.observations.total=0;assert.match(render(data),/No saved observations in this scope/);data.observations.total=12;data.evaluations.latest=0;assert.match(render(data),/No saved Compliance evaluations/);
});
test('empty and unavailable rule groups are explicit',()=>{
 const data=fixture();data.rules.C001.total=0;for(const key of ['COMPLIANT','NON_COMPLIANT','UNCERTAIN'])data.rules.C001[key]=0;delete data.rules.C003;assert.match(render(data),/No effective outcomes for this rule/);assert.match(render(data),/C003 data unavailable/);
});
test('ordinary user cannot mount analytics or operational workspace',()=>{
 const html=renderToStaticMarkup(createElement(ComplianceDashboardPage,{role:'user'}));assert.match(html,/requires Safety Officer/);assert.doesNotMatch(html,/Analytics scope|Save Evaluation/);
});
test('filters preserve exact work-area whitespace and serialize timezone-aware dates',()=>{
 const f=analyticsFilters(' North Tower ','2026-12-01T08:15','2026-12-02T09:30');assert.equal(f.work_area,' North Tower ');assert.equal(f.start,new Date('2026-12-01T08:15').toISOString());assert.match(f.end,/Z$/);assert.deepEqual(analyticsFilters('','',''),{});
});
test('invalid timestamps and non-increasing ranges fail validation',()=>{
 assert.throws(()=>analyticsFilters('','bad',''),/valid/);assert.throws(()=>analyticsFilters('','2026-12-02T10:00','2026-12-02T10:00'),/precede/);assert.throws(()=>analyticsFilters('','2026-12-03T10:00','2026-12-02T10:00'),/precede/);
});
test('out-of-order filtered responses cannot replace current state',async()=>{
 const gate=createRequestGate();let complete;let state='loading';const id=gate.next();const old=new Promise(resolve=>{complete=resolve;}).then(()=>{if(gate.isCurrent(id))state='old';});gate.next();state='current';complete();await old;assert.equal(state,'current');gate.invalidate();assert.equal(gate.isCurrent(id),false);
});
test('deep links support records outside first 100 and reject ambiguous identifiers',()=>{
 assert.equal(complianceObservationTarget('#compliance?observation_id=outside-first-100'),'outside-first-100');assert.equal(complianceObservationTarget('#compliance?observation_id=obs%2FA%20B'),'obs/A B');assert.equal(complianceObservationTarget('#compliance'),null);assert.equal(complianceObservationTarget('#incidents?observation_id=x'),null);for(const hash of ['#compliance?observation_id=','#compliance?observation_id=a&observation_id=b','#compliance?observation_id=%00'])assert.throws(()=>complianceObservationTarget(hash),/Invalid/);
});
test('401,403,404 and network errors distinguish session permission and unavailable data',()=>{
 assert.match(analyticsError({status:401}),/session expired/);assert.match(analyticsError({status:403}),/Permission denied/);assert.match(analyticsError({status:404}),/not found or is inaccessible/);assert.match(analyticsError(new Error()),/unavailable/);
});
test('schema rejects incomplete responses and invalid counts instead of zero filling',()=>{
 assert.equal(isComplianceAnalytics(fixture()),true);assert.equal(isComplianceAnalytics({}),false);const missing=fixture();delete missing.supported_results;assert.equal(isComplianceAnalytics(missing),false);const invalid=fixture();invalid.supported_outcomes.COMPLIANT=-1;assert.equal(isComplianceAnalytics(invalid),false);
});
test('analytics client uses read-only GET and retains exact filters and failure status',async()=>{
 const original=globalThis.fetch;let request;try{
 globalThis.fetch=async(url,options)=>{request={url,options};return new Response(JSON.stringify(fixture()),{status:200,headers:{'content-type':'application/json'}});};
 const data=await fetchComplianceAnalytics({work_area:' North Tower ',start:'2026-12-01T00:00:00Z'});assert.equal(data.observations.total,125);const url=new URL(request.url,'http://fixture');assert.equal(url.pathname,'/compliance/analytics');assert.equal(url.searchParams.get('work_area'),' North Tower ');assert.ok(!request.options?.method||request.options.method==='GET');
 globalThis.fetch=async()=>new Response(JSON.stringify({detail:'Forbidden'}),{status:403});await assert.rejects(fetchComplianceAnalytics(),e=>e.status===403);
 globalThis.fetch=async()=>new Response('{}',{status:200});await assert.rejects(fetchComplianceAnalytics(),e=>e.status===502);
 }finally{globalThis.fetch=original;}
});
test('workspace actions and confirmed-save refresh wiring remain intact',()=>{
 const w=readFileSync(new URL('../src/components/PolicyChecklistPage.tsx',import.meta.url),'utf8');for(const action of ['Run Compliance Check','Save Evaluation','View Saved Evaluation','recordInspection','submitComplianceReview','PendingComplianceActions','ObservationEvidenceViewer'])assert.ok(w.includes(action));assert.equal((w.match(/onSaved\?\.\(\)/g)??[]).length,4);assert.match(w,/observation_id: id, risk: 'All', limit: 1/);assert.match(w,/generation !== linkGeneration.current/);
 const d=readFileSync(new URL('../src/components/ComplianceDashboardPage.tsx',import.meta.url),'utf8');assert.doesNotMatch(d,/compliance-scope-title/);assert.match(d,/gate.invalidate\(\)/);assert.match(d,/PolicyChecklistPage onSaved=\{reload\}/);assert.match(d,/aria-busy=\{loading\}/);assert.match(d,/role="alert"/);assert.match(d,/role="status"/);
});

test('deep-linked saved evaluation status is independent of queue membership and lookup failures', async()=>{
 const {complianceWorkflowLabel}=await import('../src/utils/complianceDashboard.ts');
 assert.equal(complianceWorkflowLabel({results:[]},true),'Evaluated');
 assert.equal(complianceWorkflowLabel({results:[{review_history:[{decision:'more_evidence'}]}]},true),'Has review history');
 assert.equal(complianceWorkflowLabel(null,false),'Evaluation data unavailable');
 assert.equal(complianceWorkflowLabel(null,true),'Not Checked');
 const source=readFileSync(new URL('../src/components/PolicyChecklistPage.tsx',import.meta.url),'utf8');
 assert.match(source,/selectedEvaluation\?\.observation_id === id \? selectedEvaluation : null/);
});
test('authorized static page renders scoped controls, loading and retained workspace without effects',()=>{
 for(const role of ['admin','safety_officer']){
 const html=renderToStaticMarkup(createElement(ComplianceDashboardPage,{role}));
 for(const label of ['Compliance intelligence','Loading Compliance analytics','Evaluation and review workspace'])assert.ok(html.includes(label));
 assert.match(html,/aria-busy="true"/);assert.doesNotMatch(html,/compliance-scope-title/);
 }
});
test('policy catalogue separates supported automatic rules from manual entries',()=>{
 const policy=(rule_id,automatic_assessment_supported,operational)=>({rule_id,name:`Policy ${rule_id}`,requirement:'Evidence-led requirement',evidence_expectations:'Inspect retained observation evidence',configuration_status:'unverified',verified_assignment_count:0,unverified_assignment_count:1,automatic_assessment_supported,operational});
 const html=renderToStaticMarkup(createElement(PolicyCatalogue,{policies:[policy('C001',true,true),policy('C003',true,true),policy('C004',true,true),policy('C002',false,false)]}));
 assert.match(html,/Complete twelve-policy catalogue/);assert.match(html,/Manual verification policies/);assert.equal((html.match(/Automatic PPE \+ manual review<\/span>/g)??[]).length,3);assert.match(html,/C002.*manual verification/si);assert.match(html,/Configuration: unverified/);
});
test('saved evaluation register and evidence drawer use existing API and retry-safe review path',()=>{
 const m=readFileSync(new URL('../src/components/ComplianceManagementPanels.tsx',import.meta.url),'utf8');
 for(const item of ['fetchComplianceEvaluations','fetchComplianceEvaluation','LedgerDrawer','ObservationEvidenceViewer','Original saved outcome','Effective reviewed outcome','Append-only review history','recordTotal','recordOffset'])assert.ok(m.includes(item));
 assert.match(m,/href=\{`#compliance\?observation_id=/);assert.match(m,/PendingComplianceActions/);assert.match(m,/submitComplianceReview/);assert.match(m,/reviewActions\.run/);assert.doesNotMatch(m,/randomUUID|saveComplianceEvaluation/);
 const w=readFileSync(new URL('../src/components/PolicyChecklistPage.tsx',import.meta.url),'utf8');assert.match(w,/PendingComplianceActions/);assert.match(w,/submitComplianceReview/);assert.match(w,/saveComplianceEvaluation/);
});
test('responsive composition retains chart and drawer alternatives at tablet and phone widths',()=>{
 const css=readFileSync(new URL('../src/components/complianceDashboard.css',import.meta.url),'utf8');
 assert.match(css,/\.com-01-chart-grid\s*\{[^}]*grid-template-columns:minmax\(0,1\.2fr\) minmax\(0,\.8fr\)/);assert.match(css,/@media \(max-width:1000px\)/);assert.match(css,/@media \(max-width:560px\)/);assert.match(css,/\.com-01-drawer-summary\s*\{\s*grid-template-columns:1fr/);
 const html=render(fixture());assert.match(html,/View as table/);assert.match(html,/aria-label="Effective supported PPE outcomes"/);assert.match(html,/Observation evaluation coverage/);
});
