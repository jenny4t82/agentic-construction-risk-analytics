import test from 'node:test';
import assert from 'node:assert/strict';
import { savedReportModel } from '../src/utils/insuranceReport.ts';
const fixture = () => ({ input_snapshot: { incident_occurred_at: null }, report_snapshot: { insurance_report: { occurred_at: null }, observation: { observed_at: '2026-01-01' }, compliance: { latest_evaluation: { results: [
  { evaluation_result_id: 1, rule_id: 'C001', original_automated_outcome: 'UNCERTAIN', effective_outcome: 'COMPLIANT', snapshot: { detected_hazard_ids: [] } },
  { evaluation_result_id: 2, rule_id: 'C003', original_automated_outcome: 'NON_COMPLIANT', effective_outcome: 'UNCERTAIN', snapshot: { detected_hazard_ids: [7, 8] } },
] } } } });
test('affirmative check visible without detector finding', () => { const model = savedReportModel(fixture()); assert.equal(model.checks.length, 2); assert.equal(model.checks[0].effective, 'COMPLIANT'); assert.equal(model.checks[0].original, 'UNCERTAIN'); });
test('plural and legacy finding references supported', () => { const a = fixture(); assert.deepEqual(savedReportModel(a).checks[1].findingIds, [7,8]); a.report_snapshot.compliance.latest_evaluation.results[1].snapshot = {detected_hazard_id: 9}; assert.deepEqual(savedReportModel(a).checks[1].findingIds, [9]); });
test('observation time never replaces incident time', () => { const model = savedReportModel(fixture()); assert.equal(model.incidentTime, null); assert.equal(model.observationTime, '2026-01-01'); });
test('legacy outcomes not reinterpreted', () => { const a = fixture(); delete a.report_snapshot.compliance.latest_evaluation.results[0].effective_outcome; assert.equal(savedReportModel(a).checks[0].effective, 'Unavailable / legacy'); });
test('missing compliance never implies pass', () => { const a = fixture(); a.report_snapshot.compliance.latest_evaluation = null; assert.deepEqual(savedReportModel(a).checks, []); });
test('rendering does not mutate inputs', () => { const a = fixture(); const before = JSON.stringify(a); savedReportModel(a); assert.equal(JSON.stringify(a), before); });
