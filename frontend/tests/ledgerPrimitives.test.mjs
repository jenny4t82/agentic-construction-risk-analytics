import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync, existsSync, readdirSync } from 'node:fs';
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

const {createElement:h}=await import('react');
const {renderToStaticMarkup:render}=await import('react-dom/server');
const L=await import('../src/components/ledger/index.ts');
const T=await import('../src/utils/ledger/tones.ts');
const props={id:'fixture',label:'Fixture count',value:0,unit:'finding rows',state:'ready',openId:'fixture',onOpenChange:()=>{},explanation:{definition:'Saved findings',calculation:'Count rows',population:'Findings not workers',scope:'Fixture only',source:'Synthetic',limitations:'Not safety verification'}};
const datum=(value=0)=>({key:'zero',label:'Zero finding',value,tone:'pending',tooltip:'Zero fixture findings, not workers.'});
const chart={data:[datum()],selectedKey:null,onSelect:()=>{},ariaLabel:'Fixture chart',unitLabel:'findings',population:'Fixture findings not workers',emptyMessage:'Zero fixture findings; safety unverified'};
const html=(C,p)=>render(h(C,p));
test('KPI zero remains exact and unit visible',()=>{const s=html(L.KpiCard,props);assert.match(s,/>0<\/div>/);assert.match(s,/finding rows/);});
test('unavailable KPI never becomes zero and N/A is separate',()=>{const a=html(L.KpiCard,{...props,state:'unavailable',value:null});assert.match(a,/Unavailable/);assert.doesNotMatch(a,/>0</);assert.match(html(L.KpiCard,{...props,state:'not-applicable'}),/N\/A/);});
test('KPI loading and error states distinct',()=>{assert.match(html(L.KpiCard,{...props,state:'loading'}),/aria-busy="true"/);assert.match(html(L.KpiCard,{...props,state:'error'}),/role="alert"/);});
test('explanation disclosure controls a region with all six fields',()=>{const s=html(L.KpiCard,props);assert.match(s,/aria-expanded="true" aria-controls=/);assert.match(s,/role="region"/);for(const field of ['Definition','Calculation','Population','Scope','Source','Limitations'])assert.match(s,new RegExp('<dt>'+field+'</dt>'));});
test('closed explanation is hidden and controlled by parent',()=>{assert.match(html(L.KpiCard,{...props,openId:null}),/aria-expanded="false"/);assert.match(html(L.KpiCard,{...props,openId:null}),/hidden=""/);});
test('chart marks and legends expose actual interactive controls',()=>{const s=html(L.HBarChart,chart);assert.match(s,/type="button"/);assert.match(s,/aria-pressed="false"/);assert.match(s,/Zero finding/);assert.match(html(L.DonutChart,{...chart,data:[datum(2)]}),/role="button" tabindex="0"/);});
test('all-zero stack is hatched with explicit copy and zero in legend',()=>{const s=html(L.StackedBar,chart);assert.match(s,/ledger-empty-bar/);assert.match(s,/safety unverified/);assert.match(s,/<strong>0<\/strong>/);});
test('pending donut segments use hatching patterns',()=>{assert.match(html(L.DonutChart,{...chart,data:[datum(3)]}),/<pattern/);assert.match(html(L.DonutChart,{...chart,data:[datum(3)]}),/stroke="url\(#/);});
test('ChartFrame gives controlled table alternative and scope',()=>{const s=html(L.ChartFrame,{...chart,title:'Fixture',scopeText:'Zone B',state:'ready'});assert.match(s,/View as table/);assert.match(s,/Scope: Zone B/);assert.match(s,/aria-expanded="false"/);assert.match(s,/aria-live="polite"/);});
test('domain helpers preserve pending, Not Checked and uncertain meanings',()=>{assert.equal(T.riskStatus(null).tone,'pending');assert.equal(T.riskStatus('pending').tone,'pending');assert.equal(T.complianceStatus('Not Checked').tone,'pending');assert.equal(T.complianceStatus('UNCERTAIN').tone,'uncertain');assert.equal(T.complianceStatus('COMPLIANT').tone,'low');assert.equal(T.complianceStatus('NON_COMPLIANT').tone,'critical');});
test('uncertain uses amber, while pending remains neutral and non-compliant crimson',()=>{assert.equal(T.tones.uncertain.fill,T.tones.moderate.fill);assert.notEqual(T.tones.pending.fill,T.tones.low.fill);assert.notEqual(T.tones.critical.fill,T.tones.uncertain.fill);});
test('all semantic fills pass AA text and graphical contrast',()=>{for(const t of Object.values(T.tones)){assert.ok(T.contrastRatio(t.fill,t.text)>=4.5);assert.ok(T.contrastRatio(t.fill,'#FAFAF8')>=3);}});
test('DataTable has caption and scoped numeric headers',()=>{const s=html(L.DataTable,{caption:'Fixture records',columns:[{key:'n',label:'Count',numeric:true}],rows:[{key:'row',cells:{n:0}}]});assert.match(s,/<caption>Fixture records<\/caption>/);assert.match(s,/scope="col"/);assert.match(s,/ledger-numeric/);});
test('primitives never render an extra main landmark',()=>{for(const [C,p] of [[L.Panel,{children:'Fixture'}],[L.PageHeader,{title:'Fixture'}],[L.KpiCard,props],[L.ChartFrame,{...chart,title:'Chart',state:'ready',scopeText:'Fixture'}]])assert.doesNotMatch(html(C,p),/<main/);});
test('ledger has no auth, API or router imports; global stylesheet uses shared theme tokens',()=>{for(const dir of ['../src/components/ledger/','../src/utils/ledger/']){for(const f of (requireFiles(dir)))assert.doesNotMatch(readFileSync(new URL(dir+f,import.meta.url),'utf8'),/from\s+['"][^'"]*(?:api\/|auth\/|router)/);}const global=readFileSync(new URL('../src/index.css',import.meta.url),'utf8');assert.match(global,/--ss-jade: #3C6852/);assert.match(global,/--ss-page: #F3F6F0/);});
function requireFiles(dir){return readdirSync(new URL(dir,import.meta.url)).filter(f=>/\.tsx?$/.test(f));}
test('selected charts keep selected and unselected exact labels at full opacity',()=>{const s=html(L.HBarChart,{...chart,data:[datum(2),{...datum(3),key:'other',label:'Other'}],selectedKey:'zero'});assert.match(s,/data-selected="true"/);assert.match(s,/data-selected="false"/);assert.doesNotMatch(s,/opacity:0\.35/);assert.match(s,/aria-pressed="true"/);assert.match(s,/<strong>3<\/strong>/);});
test('unavailable KPI offers explicit retry without becoming zero',()=>{const s=html(L.KpiCard,{...props,state:'unavailable',value:null,onRetry:()=>{}});assert.match(s,/>Retry<\/button>/);assert.match(s,/Unavailable/);assert.doesNotMatch(s,/>0</);});
test('restricted KPI is distinguishable from unavailable and genuine zero',()=>{const s=html(L.KpiCard,{...props,state:'restricted',value:null});assert.match(s,/Restricted/);assert.doesNotMatch(s,/Unavailable|>0</);});
