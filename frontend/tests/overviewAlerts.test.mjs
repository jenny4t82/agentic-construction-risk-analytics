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
const React=await import('react');
const {renderToStaticMarkup}=await import('react-dom/server');
const {OverviewKpis}=await import('../src/components/OverviewKpis.tsx');
const probes = JSON.parse(readFileSync(new URL('../../reports/model-evaluation/phase9c-0-20261203/behavior-probes.json', import.meta.url))).overview_count_population_probe;
const fixture = (states = {}, legacy = {}) => {
  const status = { open: 0, acknowledged: 0, resolved: 0, dismissed: 0, ...states };
  return { total_violations: 1, unique_observation_count: 1, risk_level_distribution: {}, safety_case_count: 1,
    individual_alert_count: Object.values(status).reduce((a,b) => a+b,0), alert_status_counts: status,
    all_unresolved_alert_count: status.open + status.acknowledged,
    unresolved_alert_count: status.open + status.acknowledged, resolved_alert_count: status.resolved, ...legacy };
};
function render(data, loading = false) {
 const resource={data,loading,error:data?null:'Data source unavailable.',updatedAt:null};
 const html=renderToStaticMarkup(React.createElement(OverviewKpis,{analytics:resource,observations:{data:{total:0,items:[]},loading:false,error:null,updatedAt:null},scope:{workArea:''},openId:'alerts',onOpenChange:()=>{},onExplore:()=>{},onRetry:()=>{}}));
 return {html,card:html.match(/<article[^>]*>(?:(?!<\/article>)[\s\S])*?<h3[^>]*>Individual alerts<\/h3>[\s\S]*?<\/article>/)[0]};
}

test('historical legacy sibling counterexample uses the same population for total and detail', () => {
  const data = fixture({}, probes.hypothetical_unmapped_legacy_sibling);
  assert.equal(data.individual_alert_count, 2); assert.equal(data.unresolved_alert_count, 1);
  assert.match(render(data).card, />2<\/div>/);
  assert.match(render(data).card, /2 unresolved/);
});
for (const [name, states, unresolved, resolved] of [
  ['no alerts', {}, 0, 0], ['one open', { open: 1 }, 1, 0],
  ['multiple alerts in one observation', { open: 2 }, 2, 0],
  ['acknowledged and resolved', { acknowledged: 2, resolved: 3 }, 2, 3],
  ['dismissed is neither unresolved nor resolved', { dismissed: 1 }, 0, 0],
]) test(name, () => {
  const data = fixture(states); const { card } = render(data);
  assert.match(card, new RegExp(`>${data.individual_alert_count}</div>`));
  assert.match(card, new RegExp(`${unresolved} unresolved`)); assert.match(card, new RegExp(`${resolved} resolved`));
});
test('mixed unsupported and supported references retain canonical resolved and unresolved siblings', () => {
  const data = fixture({ open: 2, resolved: 2 }, { unresolved_alert_count: 1, resolved_alert_count: 1 });
  const before = structuredClone(data); const { card } = render(data);
  assert.match(card, /2 unresolved/); assert.match(card, /2 resolved/); assert.deepEqual(data, before);
});
test('individual alerts remain distinct from derived observation Safety Cases', () => {
  const { html, card } = render(fixture({ open: 3 }));
  assert.match(card, />3<\/div>/); assert.match(html, /Safety Cases<\/h3><div[^>]*>1<\/div>/);
});
test('filtered and unfiltered server snapshots are not replaced by recent alert page length', () => {
  for (const count of [1, 145]) assert.match(render(fixture({ open: count })).card, new RegExp(`${count} unresolved`));
});
test('missing and loading analytics never become zero counts', () => {
  assert.match(render(null).card, /Unavailable/); assert.doesNotMatch(render(null).card, /0 unresolved/);
  assert.match(render(null,true).card, /aria-busy="true"/);
});
test('ordinary matching populations preserve existing counts', () => {
  assert.match(render(fixture({}, probes.ordinary_supported_scope)).card, /2 unresolved/);
});
test('alert explanation identifies analytics population and legacy inclusion', () => {
  assert.match(render(fixture()).card, /saved alert records/); assert.doesNotMatch(render(fixture()).card, /ledger-info/);
});
