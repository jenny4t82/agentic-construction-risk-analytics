import assert from 'node:assert/strict';
import test from 'node:test';
import { policyDraft, selectionItems, PolicySelectionSave } from '../src/utils/policySelection.ts';
import { catalogueReviewInput } from '../src/utils/catalogueReview.ts';

const policies = Array.from({length:12}, (_, i) => ({rule_id:`C${String(i+1).padStart(3,'0')}`, policy_version:'fixture-v1'}));
const assignment = (rule='C001', area='North') => ({assignment_id:1, rule_id:rule, work_area:area, policy_version:'fixture-v1', applicability:'applicable', verification_state:'verified', revision:2, source_reference:'Synthetic site reference', required_components:null});
const draft = (applicability='applicable') => ({applicability, source_reference:'Synthetic inspected policy and justification', components:''});
test('all twelve independent choices preserve unresolved policies; explicit N/A is a decision', () => {
  assert.equal(policies.length,12);
  const items=selectionItems('North',policies,[],{C001:draft(),C005:draft('not_applicable')});
  assert.equal(items.length,2); assert.deepEqual(items.map(item=>item.applicability),['applicable','not_applicable']);
  assert.ok(items.every(item=>item.expected_assignment_id===null && !('verification_state' in item)));
  assert.deepEqual(selectionItems('North',policies,[],{}),[]);
  assert.equal(policyDraft().applicability,'unassigned');
});
test('saved assignment cannot be deselected, rewritten or implicitly made N/A', () => {
  const prior=assignment(), before=structuredClone(prior);
  assert.throws(()=>selectionItems('North',policies,[prior],{C001:draft('unassigned')}),/cannot be removed/);
  assert.deepEqual(selectionItems('North',policies,[prior],{}),[]);
  const changed=selectionItems('North',policies,[prior],{C001:draft('not_applicable')});
  assert.equal(changed[0].expected_assignment_id,1); assert.equal(changed[0].applicability,'not_applicable');
  assert.deepEqual(prior,before);
});
test('work-area configurations are independent and blank decision sources are rejected', () => {
  const north=assignment();
  assert.equal(selectionItems('South',policies,[north],{C001:draft()})[0].expected_assignment_id,null);
  assert.throws(()=>selectionItems('',policies,[],{}),/existing work area/);
  assert.throws(()=>selectionItems('North',policies,[],{C005:{...draft('not_applicable'),source_reference:' '}}),/justification/);
});
test('configured C002 components use explicit unique entries, not invented defaults', () => {
  const items=selectionItems('North',policies,[],{C002:{...draft(),components:'helmet, vest'}});
  assert.deepEqual(items[0].required_components,['helmet','vest']);
  assert.throws(()=>selectionItems('North',policies,[],{C002:{...draft(),components:'helmet, Helmet'}}),/unique/);
  assert.throws(()=>selectionItems('North',policies,[],{C002:{...draft(),components:'helmet,'}}),/unique/);
});
test('refresh during editing cannot silently advance the expected revision', () => {
  const newer={...assignment(),assignment_id:3,revision:3};
  const items=selectionItems('North',policies,[newer],{C001:{...draft('not_applicable'),expected_assignment_id:1}});
  assert.equal(items[0].expected_assignment_id,1);
  const formerlyUnassigned=selectionItems('North',policies,[newer],{C001:{...draft('not_applicable'),expected_assignment_id:null}});
  assert.equal(formerlyUnassigned[0].expected_assignment_id,null);
});
test('lost response retains original batch; retry does not substitute new edits or claim partial success', async () => {
  const save=new PolicySelectionSave(); const items=selectionItems('North',policies,[],{C001:draft()});
  const original=structuredClone(items); let writes=0; let stored; let lose=true;
  const submit=async request=>{
    assert.deepEqual(request,original);
    stored??=(writes++,{items:request.map((item)=>({...item,...assignment(),source_reference:item.source_reference})),total:1});
    if(lose){lose=false;throw Error('lost response');} return stored;
  };
  await assert.rejects(save.run(items,submit),/lost response/); assert.deepEqual(save.pending,original);
  await assert.rejects(save.run([],async()=>({items:[],total:0})),/incomplete/); assert.ok(save.pending);
  await save.run([],submit); assert.equal(writes,1); assert.equal(save.pending,null);
});
test('parallel clicks cannot issue concurrent saves', async () => {
  const save=new PolicySelectionSave(); let resolve;
  const items=selectionItems('North',policies,[],{C001:draft()});
  const first=save.run(items,()=>new Promise(done=>{resolve=done;}));
  await assert.rejects(save.run(items,()=>{throw Error('must not run');}),/already in progress/);
  resolve({items:items.map(item=>({...assignment(),...item})),total:1});await first;
});
const result = (rule='C005',automatic=false) => ({rule_id:rule,applicability_state:'Applicable',snapshot:{automatic_assessment_supported:automatic,original_status:automatic?'NON_COMPLIANT':'NOT_CHECKED'},review_history:[]});
test('manual definitive checks require evidence and verified applicability; unresolved cannot become compliant', () => {
  const row=result(), original=structuredClone(row);
  assert.throws(()=>catalogueReviewInput(row,'COMPLIANT','Inspected',''),/evidence/);
  assert.throws(()=>catalogueReviewInput({...row,applicability_state:'Unverified'},'COMPLIANT','Inspected','photo'),/applicability/);
  assert.throws(()=>catalogueReviewInput({...row,applicability_state:'Non-applicable'},'COMPLIANT','Inspected','photo'),/N\/A/);
  assert.equal(catalogueReviewInput(row,'COMPLIANT','Inspected','photo').review_kind,'manual_assessment');
  assert.equal(catalogueReviewInput(row,'NOT_CHECKED','Awaiting inspection','').compliance_status,'NOT_CHECKED');
  assert.deepEqual(row,original);
});
test('automatic C001/C003/C004 corrections use positive inspection; original AI result remains intact', () => {
  for(const rule of ['C001','C003','C004']) {
    const row=result(rule,true), before=structuredClone(row);
    const review=catalogueReviewInput(row,'COMPLIANT','Inspected retained image','fixture:photo');
    assert.equal(review.review_kind,'positive_inspection');assert.equal(review.inspection_result,'confirmed_present');assert.deepEqual(row,before);
  }
  assert.throws(()=>catalogueReviewInput(result('C002'),'COMPLIANT','Inspected','photo'),/components/);
});
