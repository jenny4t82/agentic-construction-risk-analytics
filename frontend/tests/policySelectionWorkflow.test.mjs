import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync, existsSync } from 'node:fs';
import { registerHooks } from 'node:module';
import ts from 'typescript';

// Exercise the actual JSX handlers with deterministic hooks and mocked HTTP.
// This does not claim browser layout, focus or React scheduling verification.
let current;
globalThis.__policyHooks = {
  useState(initial) {
    const h=current, index=h.cursor++;
    if (!(index in h.slots)) h.slots[index]=typeof initial==='function'?initial():initial;
    return [h.slots[index], value=>{h.slots[index]=typeof value==='function'?value(h.slots[index]):value;}];
  },
  useRef(initial) {const h=current,index=h.cursor++;return h.slots[index]??={current:initial};},
};
registerHooks({
  resolve(specifier, context, next) {
    try {return next(specifier,context);} catch(error) {
      if(specifier.startsWith('.')&&context.parentURL) for(const suffix of ['.ts','.tsx','/index.ts']) {
        const url=new URL(specifier+suffix,context.parentURL);if(existsSync(url))return {url:url.href,shortCircuit:true};
      }
      throw error;
    }
  },
  load(url,context,next) {
    if(/\.(ts|tsx)$/.test(url)&&url.includes('/frontend/src/')) {
      let source=readFileSync(new URL(url),'utf8');
      if(url.endsWith('/WorkAreaPolicySelection.tsx'))source=source.replace("import { useRef, useState } from 'react';",'const {useRef,useState}=globalThis.__policyHooks;');
      return {format:'module',shortCircuit:true,source:ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2023,jsx:ts.JsxEmit.ReactJSX}}).outputText};
    }
    return next(url,context);
  },
});
const {WorkAreaPolicySelection}=await import('../src/components/WorkAreaPolicySelection.tsx');
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function nodes(value) {
  if(!value||typeof value!=='object')return [];
  if(Array.isArray(value))return value.flatMap(nodes);
  return [value,...nodes(value.props?.children)];
}
function text(value) {
  if(value==null||typeof value==='boolean')return '';
  if(typeof value!=='object')return String(value);
  return Array.isArray(value)?value.map(text).join(''):text(value.props?.children);
}
const policies=Array.from({length:12},(_,i)=>({rule_id:`C${String(i+1).padStart(3,'0')}`,name:`Synthetic policy ${i+1}`,requirement:'Synthetic policy requirement',policy_version:'fixture-v1',automatic_assessment_supported:[0,2,3].includes(i)}));
function mount(props) {
  const h={slots:[],cursor:0,tree:null};
  h.render=()=>{current=h;h.cursor=0;h.tree=WorkAreaPolicySelection(props);};h.render();return h;
}
const button=(h,label)=>nodes(h.tree).find(node=>node.type==='button'&&text(node)===label);
const card=(h,rule)=>nodes(h.tree).find(node=>node.type==='article'&&text(node).startsWith(rule));
function choose(h,rule,value) {
  nodes(card(h,rule)).find(node=>node.type==='select').props.onChange({target:{value}});h.render();
}
function source(h,rule,value) {
  nodes(card(h,rule)).find(node=>node.type==='input').props.onChange({target:{value}});h.render();
}

test('actual editor saves only selected decisions, then verifies explicitly and retains history controls',async t=>{
  const calls=[];
  const props={policies,assignments:[],areas:['North','South'],loading:false,onSaved:async()=>{}};
  t.mock.method(globalThis,'fetch',async(url,init)=>{
    calls.push({url,body:init.body&&JSON.parse(init.body)});
    if(url==='/compliance/work-area-policy-selection') {
      props.assignments=JSON.parse(init.body).items.map((item,i)=>({...item,assignment_id:i+1,revision:1,policy_version:'fixture-v1',verification_state:'unverified',configured_at:'2026-12-07T00:00:00Z'}));
      return Response.json({items:props.assignments,total:props.assignments.length});
    }
    if(url==='/compliance/work-area-policies/1/verify') {
      props.assignments[0]={...props.assignments[0],assignment_id:3,revision:2,verification_state:'verified'};
      return Response.json(props.assignments[0]);
    }
    throw Error('Unexpected API call');
  });
  const h=mount(props);
  nodes(h.tree).find(node=>node.type==='select').props.onChange({target:{value:'North'}});h.render();
  choose(h,'C001','applicable');source(h,'C001','Synthetic helmet policy reference');
  choose(h,'C005','not_applicable');source(h,'C005','Synthetic no-eye-hazard inspection justification');
  assert.equal(nodes(h.tree).find(node=>node.type==='select').props.disabled,true,'unsaved drafts cannot silently cross work areas');
  button(h,'Save policy selection').props.onClick();await tick();h.render();
  assert.equal(calls.length,1);assert.equal(calls[0].body.items.length,2);
  assert.deepEqual(calls[0].body.items.map(item=>item.applicability),['applicable','not_applicable']);
  assert.ok(props.assignments.every(item=>item.verification_state==='unverified'));
  assert.match(text(h.tree),/2 policy decisions acknowledged/);
  const first=card(h,'C001');
  assert.equal(nodes(first).find(node=>node.type==='option'&&node.props.value==='unassigned').props.disabled,true);
  nodes(first).find(node=>node.type==='button'&&text(node)==='Verify new revision').props.onClick();await tick();h.render();
  assert.equal(calls[1].url,'/compliance/work-area-policies/1/verify');
  assert.equal(props.assignments[0].revision,2);assert.match(text(card(h,'C001')),/View configuration history/);
  assert.match(text(card(h,'C006')),/Unassigned \/ unresolved/);
});

test('actual editor failure shows no success and retry sends the same immutable request',async t=>{
  const calls=[];let fail=true;
  t.mock.method(globalThis,'fetch',async(url,init)=>{
    const body=JSON.parse(init.body);calls.push(body);
    if(fail){fail=false;throw new TypeError('Simulated lost response');}
    return Response.json({items:body.items.map(item=>({...item,assignment_id:1,revision:1,verification_state:'unverified'})),total:body.items.length});
  });
  const h=mount({policies,assignments:[],areas:['North'],loading:false,onSaved:async()=>{}});
  nodes(h.tree).find(node=>node.type==='select').props.onChange({target:{value:'North'}});h.render();
  choose(h,'C005','applicable');source(h,'C005','Synthetic policy reference');
  button(h,'Save policy selection').props.onClick();await tick();h.render();
  assert.doesNotMatch(text(h.tree),/decisions acknowledged/);assert.match(text(h.tree),/unconfirmed/);
  assert.equal(nodes(h.tree).find(node=>node.type==='select').props.disabled,true);
  button(h,'Retry original policy selection').props.onClick();await tick();h.render();
  assert.deepEqual(calls[1],calls[0]);assert.match(text(h.tree),/1 policy decisions acknowledged/);
});
