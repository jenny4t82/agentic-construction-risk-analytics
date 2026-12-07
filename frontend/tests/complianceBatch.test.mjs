import test from 'node:test';
import assert from 'node:assert/strict';
import { previewAllObservations, batchError } from '../src/utils/complianceBatch.ts';
const checks = () => Array.from({length:12}, (_,i)=>({rule_id:`C${String(i+1).padStart(3,'0')}`,applicability_state:['Applicable','Non-applicable','Unverified'][i%3],compliance_status:['Non-compliant','Not checked','Needs verification'][i%3],automatic_assessment_supported:[0,2,3].includes(i)}));
const checklist = async id => ({observation_id:id,preview_only:true,catalogue_evaluation:{results:checks()}});
const run = api => previewAllObservations(api,()=>{},new AbortController().signal);
const page = (ids,total=ids.length,offset=0) => ({items:ids.map(id=>({observation:{observation_id:id}})),total,offset,limit:100});
test('retrieves multiple pages and twelve untouched policy results per observation',async()=>{
 const offsets=[]; const s=await run({page:async f=>{offsets.push(f.offset);return f.offset===0?page(['a','b'],3):page(['c'],3,2);},checklist});
 assert.deepEqual(offsets,[0,2]);assert.equal(s.complete,true);assert.equal(s.rows.length,3);
 assert.deepEqual(s.rows[0].checklist.catalogue_evaluation.results,checks());
});
test('partial failure and disappearance preserve successful previews',async()=>{
 const s=await run({page:async()=>page(['a','b','c']),checklist:async id=>{if(id==='b')throw {status:503};if(id==='c')throw {status:404};return checklist(id);}});
 assert.deepEqual(s.rows.map(r=>r.state),['evaluated','failed','skipped']);assert.match(s.rows[1].reason,/Database/);
});
test('empty available source is distinct from unavailable discovery',async()=>{
 const empty=await run({page:async()=>page([]),checklist});assert.equal(empty.total,0);assert.equal(empty.complete,true);
 for(const error of [new TypeError('fetch failed'),{status:503}]){const s=await run({page:async()=>{throw error;},checklist});assert.equal(s.total,null);assert.equal(s.complete,false);assert.ok(s.error);assert.equal(s.rows.length,0);}
});
test('duplicates and changing totals never claim complete; known observations still preview',async()=>{
 const s=await run({page:async f=>f.offset===0?page(['a'],2):page(['a'],2,1),checklist});
 assert.equal(s.complete,false);assert.equal(s.rows.length,1);assert.ok(s.error);
 const changed=await run({page:async f=>f.offset===0?page(['a'],2):page(['b'],3,1),checklist});assert.equal(changed.complete,false);
});
test('repeated preview requests do not save or mutate snapshots/reviews',async()=>{
 const original={...(await checklist('a')),review_history:[{outcome:'COMPLIANT'}]}; const before=JSON.stringify(original);
 const api={page:async()=>page(['a']),checklist:async()=>original};
 assert.deepEqual((await run(api)).rows,(await run(api)).rows);assert.equal(JSON.stringify(original),before);
});
test('incomplete catalogue or wrong identity fails without fabricated results',async()=>{
 for(const value of [{...(await checklist('b'))},{observation_id:'a',preview_only:true,catalogue_evaluation:{results:checks().slice(0,3)}}]){
  const s=await run({page:async()=>page(['a']),checklist:async()=>value});assert.equal(s.rows[0].state,'failed');assert.equal(s.rows[0].checklist,undefined);
 }
});
test('cancelled run stops before discovery; safe errors distinguish boundaries',async()=>{
 const controller=new AbortController();controller.abort();let called=false;
 await previewAllObservations({page:async()=>{called=true;return page([]);},checklist},()=>{},controller.signal);assert.equal(called,false);
 assert.match(batchError(new TypeError()),/Backend unreachable/);assert.match(batchError({status:503}),/Database/);assert.match(batchError({status:403}),/permission/);
});
