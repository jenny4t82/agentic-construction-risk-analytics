import test from 'node:test';
import assert from 'node:assert/strict';
import { complianceStatistics, percentage, isComplianceStatistics } from '../src/utils/complianceStatistics.ts';
const row=(id,status,applies='Applicable')=>({rule_id:id,compliance_status:status,applicability_state:applies});
test('resolved-only rate and applicable-only coverage with all exclusions',()=>{
 const s=complianceStatistics([[row('C001','Compliant'),row('C003','Non-compliant'),row('C005','Not checked'),row('C006','Needs verification'),row('C008','Compliant','Non-applicable'),row('C009','Compliant','Unverified')]]);
 assert.equal(s.compliance_rate,50);assert.equal(s.verification_coverage,50);assert.equal(s.resolved_applicable,2);assert.equal(s.awaiting_assessment,2);
 assert.deepEqual(s.outcomes,{COMPLIANT:1,NON_COMPLIANT:1,UNCERTAIN:2,NOT_CHECKED:1});
 assert.deepEqual(s.applicability,{verified_applicable:4,not_applicable:1,unverified:1});
});
test('43 unresolved twelve-policy previews are a workload, not 0% compliance',()=>{
 const s=complianceStatistics(Array.from({length:43},()=>Array.from({length:12},(_,i)=>row(`C${String(i+1).padStart(3,'0')}`,'Needs verification','Unverified'))));
 assert.equal(s.outcomes.UNCERTAIN,516);assert.equal(s.applicability.unverified,516);assert.equal(s.compliance_rate,null);assert.equal(s.verification_coverage,null);assert.equal(percentage(s.compliance_rate),'Not available');
});
test('applicable but unresolved has zero coverage and unavailable rate',()=>{
 const s=complianceStatistics([[row('C005','Not checked')]]);assert.equal(s.compliance_rate,null);assert.equal(s.verification_coverage,0);assert.equal(s.awaiting_assessment,1);
});
test('deduplicates a current observation but counts checks from separate observations',()=>{
 const r=row('C001','Compliant');const s=complianceStatistics([[r,r],[r]]);assert.equal(s.resolved_applicable,2);assert.equal(s.compliance_rate,100);
});
test('effective review fields do not mutate original snapshot',()=>{
 const r={...row('C005','Compliant'),snapshot:{original_status:'NOT_CHECKED'},review_history:[{compliance_status:'COMPLIANT'}]};const before=JSON.stringify(r);
 assert.equal(complianceStatistics([[r]]).outcomes.COMPLIANT,1);assert.equal(JSON.stringify(r),before);
});
test('empty source is unavailable; genuine resolved failure is 0%',()=>{
 assert.equal(percentage(complianceStatistics([]).verification_coverage),'Not available');assert.equal(percentage(complianceStatistics([[row('C001','Non-compliant')]]).compliance_rate),'0%');
});
test('malformed performance responses fail closed',()=>{
 const valid=complianceStatistics([[row('C001','Compliant')]]);assert.equal(isComplianceStatistics(valid),true);
 assert.equal(isComplianceStatistics({...valid,resolved_applicable:4}),false);assert.equal(isComplianceStatistics({}),false);
});
