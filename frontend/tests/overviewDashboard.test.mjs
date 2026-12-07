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

const M=await import('../src/utils/overviewDashboard.ts');
const {tones}=await import('../src/utils/ledger/tones.ts');
const row=(name,n)=>({work_area:name,violation_count:n,observation_count:n,individual_alert_count:n,unresolved_individual_alert_count:n,safety_case_count:1,alert_status_counts:{open:n,acknowledged:0,resolved:0,dismissed:0},overall_observation_risk_distribution:{Low:n},provisional_observation_count:0,violation_metrics:[{violation_type:'missing_safety_helmet',count:n}]});
const fixture=()=>({total_violations:3,unique_observation_count:3,individual_alert_count:4,all_unresolved_alert_count:3,safety_case_count:2,alert_status_counts:{open:2,acknowledged:1,resolved:1,dismissed:0},overall_observation_risk_distribution:{Low:1,pending:1,incomplete:1},provisional_observation_count:1,violations_by_work_area:[row('A',1),row('B',2)]});
test('scoped queries retain server total population and newest limited ordering',()=>{assert.deepEqual(M.overviewQuery({workArea:'B',start:'a',end:'b'}),{risk:'All',sort:'newest',limit:5,offset:0,work_area:'B',start:'a',end:'b'});});
test('date bounds are explicit UTC and reversed range rejected',()=>{assert.equal(M.overviewDates('2026-12-01T10:00','').start,new Date('2026-12-01T10:00').toISOString());assert.throws(()=>M.overviewDates('bad',''));assert.throws(()=>M.overviewDates('2026-12-03T10:00','2026-12-02T10:00'));});
test('global canonical alerts include legacy siblings distinct from cases',()=>{const v=M.scopeAnalytics(fixture(),'');assert.equal(v.alertCount,4);assert.equal(v.unresolved,3);assert.equal(v.cases,2);});
test('area cross-filter uses complete server area row not recent records',()=>{const v=M.scopeAnalytics(fixture(),'B');assert.equal(v.findingCount,2);assert.equal(v.observationCount,2);assert.equal(v.alertCount,2);});
test('missing response stays unavailable; absence from complete area response is zero',()=>{assert.equal(M.scopeAnalytics(null,'A'),null);assert.equal(M.scopeAnalytics(fixture(),'absent').findingCount,0);});
test('category totals reconcile globally and selected area',()=>{assert.equal(M.categoryData(fixture(),'')[0].value,3);assert.equal(M.categoryData(fixture(),'B')[0].value,2);});
test('inconsistent or incomplete category data is unavailable',()=>{const d=fixture();d.violations_by_work_area[0].violation_metrics=[];assert.equal(M.categoryData(d,''),null);d.violations_by_work_area[0].violation_metrics=null;assert.equal(M.categoryData(d,''),null);});
test('work-area ranking retains comparison rows and does not mutate data',()=>{const d=fixture(),before=JSON.stringify(d);assert.deepEqual(M.areaData(d.violations_by_work_area).map(r=>r.key),['B','A']);assert.equal(JSON.stringify(d),before);});
test('unknown area group is not fabricated as an exact saved-label filter',()=>{assert.equal(M.areaData([row('Unspecified',1)])[0].disabled,true);});
test('pending and incomplete risk remain hatched pending tones, never Low',()=>{const rows=M.riskData({Low:1,pending:2,incomplete:3},'observations');assert.equal(rows[1].tone,'pending');assert.equal(rows[2].tone,'pending');assert.equal(M.reconciles(rows,6),true);assert.equal(M.reconciles(rows,5),false);});
test('stored decision rejects malformed metadata without calculating a new decision',()=>{assert.equal(M.storedDecision(null),null);assert.equal(M.storedDecision({safety_decision:{outcome:'safe'}}),null);const d={outcome:'pending',reason:'Missing inputs',priority:'review',policy_version:'v1',supporting_evidence:[],risk_band:null};assert.deepEqual(M.storedDecision({safety_decision:d}),d);});
test('chart selection preserves full opacity and accessible pressed state',()=>{const src=readFileSync(new URL('../src/components/ledger/Charts.tsx',import.meta.url),'utf8');assert.match(src,/opacity: 1/);assert.doesNotMatch(src,/\.35/);assert.match(src,/'aria-pressed': props.selectedKey === d.key/);assert.ok(tones.ai.fill);});

test('invalid aggregate schemas are rejected without displaying inferred zeros',()=>{assert.throws(()=>M.validateOverviewAnalytics(null));const d=fixture();assert.throws(()=>M.validateOverviewAnalytics(d));d.risk_level_distribution={High:3};assert.equal(M.validateOverviewAnalytics(d),d);d.violations_by_work_area[0].violation_count=-1;assert.throws(()=>M.validateOverviewAnalytics(d));});
