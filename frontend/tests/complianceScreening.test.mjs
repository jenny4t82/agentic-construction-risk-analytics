import assert from 'node:assert/strict';
import test from 'node:test';
import { groupComplianceResults } from '../src/utils/complianceScreening.ts';

const result = (overrides = {}) => ({
  rule_id: 'C001', detected_hazard_id: null, applicability: 'unknown',
  result: 'Needs Review', evidence_references: [{ kind: 'observation_evidence' }],
  ...overrides,
});

test('backend matches stay prominent for all three supported PPE rules without changing decisions', () => {
  const results = ['C001', 'C003', 'C004'].map((rule_id, index) => result({ rule_id, detected_hazard_id: index + 1 }));
  const before = structuredClone(results);
  assert.deepEqual(groupComplianceResults(results, 'none').automatic, results);
  assert.deepEqual(results, before);
});

test('Violation, Needs Review and Not Applicable are retained verbatim on matched findings', () => {
  const results = ['Violation', 'Needs Review', 'Not Applicable'].map(value => result({ result: value, detected_hazard_id: 7 }));
  assert.deepEqual(groupComplianceResults(results, 'none').automatic.map(item => item.result), ['Violation', 'Needs Review', 'Not Applicable']);
});

test('a verified manual policy remains visible without a detection', () => {
  const item = result({ rule_id: 'C012', applicability: 'applicable', evidence_references: [{ kind: 'verified_policy_assignment', assignment_id: 9 }] });
  assert.deepEqual(groupComplianceResults([item], 'none').relevant, [item]);
});

test('positive manual evidence and verified non-applicability are never unrelated', () => {
  const results = [result({ result: 'Pass', evidence_references: [{ kind: 'manual_inspection_fixture' }] }), result({ applicability: 'not_applicable' })];
  assert.deepEqual(groupComplianceResults(results, 'none').relevant, results);
});

test('any saved history conservatively retains other policies, including older evidence', () => {
  const item = result();
  assert.deepEqual(groupComplianceResults([item], 'present').relevant, [item]);
});

test('loading or failed history cannot classify a policy as unrelated', () => {
  assert.equal(groupComplianceResults([result()], 'unknown').other.length, 0);
});

test('only nonmatched policies without applicability, evidence or history are collapsed', () => {
  const item = result({ rule_id: 'C002' });
  assert.deepEqual(groupComplianceResults([item], 'none'), { automatic: [], relevant: [], other: [item] });
});

test('empty results and multiple findings preserve cardinality and ordering', () => {
  assert.deepEqual(groupComplianceResults([], 'none'), { automatic: [], relevant: [], other: [] });
  const items = [result({ detected_hazard_id: 9 }), result({ detected_hazard_id: 3 })];
  assert.deepEqual(groupComplianceResults(items, 'none').automatic, items);
});
