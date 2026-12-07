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

const {MobileFinancialGroups}=await import('../src/components/InsuranceDashboardPage.tsx');
const {complianceWorkflowLabel}=await import('../src/utils/complianceDashboard.ts');
const {appSectionOptions,appPageLabel}=await import('../src/types/navigation.ts');
const rows=[{currency:'USD',basis:'recorded',assessed_incidents:3,complete:1,partial:1,missing:1,subtotal_contributors:2,known_component_subtotal:'123456789012345678901234567890.123456789',complete_exposure_contributors:1,complete_exposure_total:'0'},{currency:'USD',basis:'hypothetical',assessed_incidents:1,complete:0,partial:1,missing:0,subtotal_contributors:1,known_component_subtotal:'0.00',complete_exposure_contributors:0,complete_exposure_total:null},{currency:'INR',basis:null,assessed_incidents:1,complete:0,partial:0,missing:1,subtotal_contributors:0,known_component_subtotal:null,complete_exposure_contributors:0,complete_exposure_total:null}];
const render=()=>renderToStaticMarkup(createElement(MobileFinancialGroups,{rows}));
test('mobile groups separate every currency and basis with descriptive headings',()=>{const html=render();assert.equal((html.match(/<article/g)||[]).length,3);for(const label of ['USD / Recorded / attributed','USD / Hypothetical','INR / Unspecified basis'])assert.ok(html.includes(label));});
test('mobile amounts preserve decimal strings and distinguish null from zero',()=>{const html=render();for(const value of ['123456789012345678901234567890.123456789','>0</dd>','>0.00</dd>','>N/A</dd>'])assert.ok(html.includes(value));});
test('every mobile amount carries currency and basis in its descriptive term',()=>{const html=render();for(const label of ['Known-component subtotal (USD / Recorded / attributed)','Complete-exposure total (INR / Unspecified basis)'])assert.ok(html.includes(label));});
test('financial coverage and contributor populations stay explicit',()=>{const html=render();for(const text of ['3 assessed incidents','1 complete; 1 partial; 1 missing','2 / 3 incidents contributed known components','1 / 3 incidents contributed complete inputs'])assert.ok(html.includes(text));});
test('mobile financial rendering does not mutate source strings',()=>{const before=JSON.stringify(rows);render();assert.equal(JSON.stringify(rows),before);});
test('partial reviews never imply completed review',()=>{assert.equal(complianceWorkflowLabel({results:[{review_history:[{}]},{review_history:[]}]},true),'Has review history');assert.equal(complianceWorkflowLabel(null,false),'Evaluation data unavailable');assert.equal(complianceWorkflowLabel(null,true),'Not Checked');});
test('navigation keeps all original route identifiers and correct observation label',()=>{assert.deepEqual(appSectionOptions.map(x=>x.id),['overview','analysis','incidents','alerts','zones','recurrence','reports','compliance','incident-review']);assert.equal(appPageLabel('incidents'),'Safety Observations');});
