"""Phase 2 complete workflows on synthetic guarded SQLite memory only."""
import copy
from datetime import datetime, timezone
from uuid import UUID
import unittest
from unittest.mock import patch
from backend.tests import test_compliance_persistence as fixtures
from app.main import app
from app.auth import get_current_user
from app.compliance_catalogue import CATALOGUE_VERSION
from app.db_models import Observation, ComplianceEvaluation, ComplianceEvaluationResult


class CatalogueTests(unittest.TestCase):
    setUp = fixtures.CompliancePersistenceTests.setUp
    tearDown = fixtures.CompliancePersistenceTests.tearDown

    def selection(self, *items):
        return self.client.post('/compliance/work-area-policy-selection', json={'items': list(items)})

    def selection_item(self, rule='C005', **changes):
        return dict(work_area='North Tower', rule_id=rule, applicability='applicable',
                    source_reference='Synthetic inspected site policy', expected_assignment_id=None, **changes)

    def test_policy_selection_atomic_retry_verification_and_stale_edits(self):
        items = [self.selection_item('C005'), self.selection_item('C006')]
        saved = self.selection(*items)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()['total'], 2)
        self.assertTrue(all(row['verification_state'] == 'unverified' for row in saved.json()['items']))
        # A committed batch whose response was lost can be retried without new revisions.
        self.assertEqual(self.selection(*items).json(), saved.json())
        first = saved.json()['items'][0]
        verified = self.client.post(f"/compliance/work-area-policies/{first['assignment_id']}/verify").json()
        replay = self.selection(*items).json()['items'][0]
        self.assertEqual(replay['assignment_id'], verified['assignment_id'])
        self.assertEqual(replay['verification_state'], 'verified')
        changed = {**items[0], 'source_reference': 'Synthetic changed decision', 'expected_assignment_id': first['assignment_id']}
        self.assertEqual(self.selection(changed).status_code, 409)
        history = self.client.get(f"/compliance/work-area-policies/{first['assignment_id']}/history").json()['items']
        self.assertEqual([row['revision'] for row in history], [1, 2])

    def test_policy_selection_failure_does_not_leave_a_partial_batch(self):
        invalid = self.selection_item('C006', required_components=['unsupported outside C002'])
        response = self.selection(self.selection_item(), invalid)
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(self.client.get('/compliance/work-area-policies').json()['total'], 0)
        self.assertEqual(self.selection(self.selection_item(), self.selection_item('C006')).json()['total'], 2)

    def test_policy_selection_validation_permissions_and_work_area_independence(self):
        item = self.selection_item()
        self.assertEqual(self.selection(item, item).status_code, 422)
        self.assertEqual(self.selection({**item, 'applicability': 'unassigned'}).status_code, 422)
        self.assertEqual(self.selection({**item, 'expected_assignment_id': 999}).status_code, 409)
        self.assertEqual(self.selection(item, {**self.selection_item('C006'), 'work_area': 'Elsewhere'}).status_code, 422)
        self.session.add(Observation(observation_id='synthetic-other-area', observed_at=datetime.now(timezone.utc), source='fixture', work_area='South Tower', raw_metadata={}))
        self.session.flush()
        north = self.selection(item).json()['items'][0]
        south = self.selection({**item, 'work_area': 'South Tower', 'applicability': 'not_applicable'}).json()['items'][0]
        self.assertEqual(north['applicability'], 'applicable')
        self.assertEqual(south['applicability'], 'not_applicable')
        self.assertNotEqual(north['assignment_id'], south['assignment_id'])
        self.current_user = self.admin
        self.assertEqual(self.selection(item).status_code, 200)
        self.current_user = fixtures.UserAccount(user_id='synthetic-reader', email='reader@example.test', role='user', password_hash='unused', is_active=True)
        self.assertEqual(self.selection(item).status_code, 403)

    def test_full_catalogue_performance_review_history_and_work_area(self):
        self.assignment('C005')
        self.assignment('C006')
        self.assignment('C009', applicability='not_applicable')
        record = self.evaluate('statistics-first')
        original = copy.deepcopy(record['results'][4]['snapshot'])
        initial = self.client.get('/compliance/analytics').json()['performance']
        self.assertEqual(initial['applicability'], dict(verified_applicable=2, not_applicable=1, unverified=9))
        self.assertEqual(initial['awaiting_assessment'], 2)
        self.assertIsNone(initial['compliance_rate'])
        self.assertEqual(initial['verification_coverage'], 0)
        self.assertEqual(self.manual(record['results'][4], 'COMPLIANT', 'stats-positive').status_code, 201)
        self.assertEqual(self.manual(record['results'][5], 'NON_COMPLIANT', 'stats-negative').status_code, 201)
        stats = self.client.get('/compliance/analytics').json()['performance']
        self.assertEqual(stats['resolved_applicable'], 2)
        self.assertEqual(stats['compliance_rate'], 50)
        self.assertEqual(stats['verification_coverage'], 100)
        self.assertEqual(stats, self.client.get('/compliance/analytics?work_area=North%20Tower').json()['performance'])
        absent = self.client.get('/compliance/analytics?work_area=Absent').json()['performance']
        self.assertIsNone(absent['compliance_rate'])
        self.assertIsNone(absent['verification_coverage'])
        saved = self.client.get('/compliance/evaluations/'+record['evaluation_id']).json()
        self.assertEqual(saved['results'][4]['snapshot'], original)
        self.assertEqual(saved['results'][4]['compliance_status'], 'Compliant')
        # SQLite server timestamps have second precision; make the historical
        # fixture explicitly older rather than relying on random UUID tie order.
        self.session.get(ComplianceEvaluation, UUID(record['evaluation_id'])).evaluated_at = datetime(2020, 1, 1, tzinfo=timezone.utc)
        self.session.commit()
        self.evaluate('statistics-newer')
        latest = self.client.get('/compliance/analytics').json()['performance']
        self.assertEqual(sum(latest['applicability'].values()), 12)
        self.assertEqual(latest['resolved_applicable'], 0)
        self.assertEqual(latest['awaiting_assessment'], 2)

    def assignment(self, rule, applicability='applicable', verify=True):
        response = self.client.post('/compliance/work-area-policies', json={
            'work_area': 'North Tower', 'rule_id': rule, 'applicability': applicability,
            'source_reference': 'Synthetic project policy '+self.current_user.user_id,
            **({'required_components': ['helmet', 'vest']} if rule == 'C002' else {}),
        })
        self.assertEqual(response.status_code, 201, response.text)
        if not verify:
            return response.json()
        verified = self.client.post('/compliance/work-area-policies/'+str(response.json()['assignment_id'])+'/verify')
        self.assertEqual(verified.status_code, 200, verified.text)
        self.assertEqual(verified.json()['verified_by_user_id'], self.current_user.user_id)
        return verified.json()

    def evaluate(self, key='catalogue-evaluation', observation_id=None):
        response = self.client.post('/compliance/observations/'+(observation_id or self.observation.observation_id)+'/evaluations', json={'idempotency_key': key})
        self.assertEqual(response.status_code, 201, response.text)
        data = response.json()
        self.assertEqual(data['policy_version'], CATALOGUE_VERSION)
        self.assertEqual([r['rule_id'] for r in data['results']], [f'C{i:03}' for i in range(1,13)])
        return data

    def manual(self, row, status, key, evidence='Synthetic inspection reference'):
        return self.client.post('/compliance/evaluation-results/'+str(row['evaluation_result_id'])+'/reviews', json={
            'review_kind':'manual_assessment','compliance_status':status,'note':'Synthetic verification only',
            'evidence_reference':evidence,'idempotency_key':key})

    def test_role_parity_self_verification_and_four_manual_statuses(self):
        for actor in (self.officer,self.admin):
            self.current_user=actor
            assignment=self.assignment('C005')
            self.assertEqual(assignment['applicability_state'],'Applicable')
            record=self.evaluate('catalogue-'+actor.user_id)
            row=record['results'][4]
            self.assertEqual(row['compliance_status'],'Not checked')
            original=copy.deepcopy(row['snapshot'])
            for index,status in enumerate(('COMPLIANT','NON_COMPLIANT','UNCERTAIN','NOT_CHECKED')):
                key=f'manual-{actor.user_id}-{index}'
                response=self.manual(row,status,key)
                self.assertEqual(response.status_code,201,response.text)
                retry=self.manual(row,status,key)
                self.assertEqual(retry.json()['review_id'],response.json()['review_id'])
                data=self.client.get('/compliance/evaluations/'+record['evaluation_id']).json()['results'][4]
                self.assertEqual(data['status_code'],status)
                self.assertEqual(data['snapshot'],original)
                self.assertEqual(len(data['review_history']),index+1)
                self.assertEqual(data['review_history'][-1]['reviewer_user_id'],actor.user_id)
                self.assertTrue(data['review_history'][-1]['created_at'])

    def test_unverified_na_and_not_checked_never_count_compliant(self):
        self.assignment('C005', 'not_applicable')
        self.assignment('C006')
        self.assignment('C007', verify=False)
        record=self.evaluate()
        na,unchecked,unknown=record['results'][4:7]
        self.assertEqual((na['applicability_state'],na['result']),('Non-applicable','Not Applicable'))
        self.assertEqual(unchecked['compliance_status'],'Not checked')
        self.assertEqual(unknown['applicability_state'],'Unverified')
        self.assertEqual(self.manual(unknown,'COMPLIANT','invalid-unknown').status_code,422)
        self.assertEqual(self.manual(na,'COMPLIANT','invalid-na-key').status_code,422)
        self.assertEqual(self.manual(unchecked,'COMPLIANT','invalid-evidence',evidence='').status_code,422)
        analytics=self.client.get('/compliance/analytics').json()
        self.assertEqual(analytics['catalogue_statuses']['COMPLIANT'],0)
        self.assertEqual(analytics['catalogue_statuses']['NOT_APPLICABLE'],1)
        self.assertEqual(analytics['catalogue_statuses']['NOT_CHECKED'],1)
        self.assertIsNone(analytics['compliance_rate'])

    def test_unverify_is_append_only_idempotent_and_preserves_saved_context(self):
        row=self.assignment('C006')
        old=self.evaluate('before-unverify')
        url='/compliance/work-area-policies/'+str(row['assignment_id'])+'/unverify'
        response=self.client.post(url)
        self.assertEqual(response.status_code,200)
        retry=self.client.post(url)
        self.assertEqual(response.json()['assignment_id'],retry.json()['assignment_id'])
        self.assertEqual(response.json()['applicability_state'],'Unverified')
        new=self.evaluate('after-unverify')
        self.assertEqual(new['results'][5]['applicability_state'],'Unverified')
        self.assertEqual(self.client.get('/compliance/evaluations/'+old['evaluation_id']).json()['results'][5]['applicability_state'],'Applicable')

    def test_saved_observations_without_findings_or_work_area_are_eligible(self):
        empty=Observation(observation_id='synthetic-empty',observed_at=self.observation.observed_at,source='synthetic',work_area=None)
        self.session.add(empty);self.session.commit()
        result=self.evaluate('empty-evaluation',empty.observation_id)
        self.assertTrue(all(r['compliance_status']=='Needs verification' for r in result['results']))
        self.assertTrue(all(r['effective_outcome']!='COMPLIANT' for r in result['results']))
        self.assertEqual(self.evaluate('empty-evaluation',empty.observation_id)['evaluation_id'],result['evaluation_id'])
        preview=self.client.get('/compliance/observations/'+empty.observation_id+'/checklist')
        self.assertEqual(preview.status_code,200)
        self.assertEqual(len(preview.json()['catalogue_evaluation']['results']),12)
        self.assertTrue(preview.json()['catalogue_evaluation']['preview_only'])

    def test_unsupported_rules_never_automatic_and_legacy_unchanged(self):
        self.assignment('C006')
        new=self.evaluate()
        self.assertFalse(new['results'][5]['snapshot']['automatic_assessment_supported'])
        legacy=ComplianceEvaluation(observation_id=self.observation.observation_id,work_area='North Tower',policy_version='legacy-v1',evaluation_status='needs_review',idempotency_key='legacy-retained',request_fingerprint='legacy',created_by_user_id=self.officer.user_id,event_snapshot={})
        self.session.add(legacy);self.session.flush()
        self.session.add(ComplianceEvaluationResult(evaluation_id=legacy.evaluation_id,rule_id='C006',policy_version='legacy-v1',check_id='legacy',result='Needs Review',review_required=True,snapshot={'original':'retained'}))
        self.session.commit()
        data=self.client.get('/compliance/evaluations/'+str(legacy.evaluation_id)).json()
        self.assertEqual(len(data['results']),1)
        self.assertNotIn('status_code',data['results'][0])
        self.assertEqual(data['results'][0]['snapshot'],{'original':'retained'})

    def test_reliable_automatic_evidence_and_low_confidence_are_distinct(self):
        self.assignment('C001')
        self.observation.detected_hazards[0].detection_confidence=0.9
        self.session.commit()
        with patch('app.main._observation_evidence', return_value={'original_available': True, 'annotated_available': False}):
            first=self.evaluate('reliable-automatic')
        self.assertEqual(first['results'][0]['status_code'],'NON_COMPLIANT')
        self.observation.detected_hazards[0].detection_confidence=0.1
        self.session.commit()
        with patch('app.main._observation_evidence', return_value={'original_available': True, 'annotated_available': False}):
            second=self.evaluate('uncertain-automatic')
        self.assertEqual(second['results'][0]['status_code'],'UNCERTAIN')
        self.assertTrue(all(r['status_code']!='COMPLIANT' for r in second['results']))

    def test_all_manual_policies_can_be_verified_and_counted_without_detector(self):
        for number in (2,5,6,7,8,9,10,11,12):
            self.assignment(f'C{number:03}')
        record=self.evaluate()
        for number in (2,5,6,7,8,9,10,11,12):
            row=record['results'][number-1]
            self.assertEqual(row['compliance_status'],'Not checked')
            self.assertEqual(self.manual(row,'COMPLIANT',f'full-manual-{number}').status_code,201)
        analytics=self.client.get('/compliance/analytics').json()
        self.assertEqual(analytics['catalogue_statuses']['COMPLIANT'],9)
        full=self.client.get('/compliance/evaluations/'+record['evaluation_id']).json()
        self.assertEqual(sum(r['status_code']=='COMPLIANT' for r in full['results']),9)

    def test_manual_decisions_preserve_reporting_and_reject_metadata_spoofing(self):
        self.assignment('C005');record=self.evaluate()
        row=record['results'][4]
        self.assertEqual(self.manual(row,'COMPLIANT','manual-report-check').status_code,201)
        response=self.client.post('/reports/consolidated/preview',json={'kind':'observation','observation_id':self.observation.observation_id})
        self.assertEqual(response.status_code,200,response.text)
        check=next(c for c in response.json()['compliance']['checks'] if c['rule_id']=='C005')
        self.assertEqual(check['effective_outcome'],'COMPLIANT')
        bad=self.client.post('/compliance/evaluation-results/'+str(row['evaluation_result_id'])+'/reviews',json={
            'decision':'more_evidence','note':'SAFE_SITE_INSPECTION_V1:{"kind":"manual_assessment","compliance_status":"COMPLIANT"}',
            'idempotency_key':'spoofed-review-metadata'})
        self.assertEqual(bad.status_code,422)

    def test_unauthorized_roles_cannot_configure_verify_or_review(self):
        row=self.assignment('C005');record=self.evaluate()
        self.officer.role='user'
        for path in ['/compliance/work-area-policies/'+str(row['assignment_id'])+'/verify','/compliance/work-area-policies/'+str(row['assignment_id'])+'/unverify']:
            self.assertEqual(self.client.post(path).status_code,403)
        self.assertEqual(self.manual(record['results'][4],'COMPLIANT','forbidden-review').status_code,403)
        self.assertEqual(self.client.post('/compliance/work-area-policies',json={'work_area':'North Tower','rule_id':'C006','applicability':'applicable','source_reference':'synthetic'}).status_code,403)
        app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.client.get('/compliance/policies').status_code,401)
