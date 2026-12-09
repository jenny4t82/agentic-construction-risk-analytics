"""Synthetic SQLite-only Insurance analytics and authorization regressions."""
import os
os.environ['DATABASE_URL'] = ''
os.environ['TEST_DATABASE_URL'] = ''
import copy
import unittest
from datetime import datetime, timezone, timedelta
from uuid import UUID
from unittest.mock import patch
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from backend.tests import test_insurance_persistence as fixtures
from app.auth import get_current_user
from app.database import get_db
from app.db_models import UserAccount, InsuranceAssessmentSnapshot, InsuranceIncidentDraft, InsuranceHumanReview
from app.main import app
from app.insurance_analytics import insurance_analytics


class InsuranceAnalyticsTests(unittest.TestCase):
    observation_id = fixtures.InsurancePersistenceApiTests.observation_id
    setUp = fixtures.InsurancePersistenceApiTests.setUp
    tearDown = fixtures.InsurancePersistenceApiTests.tearDown
    _draft_body = fixtures.InsurancePersistenceApiTests._draft_body
    _counts = fixtures.InsurancePersistenceApiTests._counts

    def incident(self, reference='analytics-incident', **changes):
        body = self._draft_body(incident_id=reference, idempotency_key=f'create-{reference}', **changes)
        response = self.client.post('/insurance/incidents', json=body)
        self.assertEqual(response.status_code,201,response.text)
        return reference

    def save(self, reference='analytics-incident', key='assessment-analytics-001'):
        response = self.client.post(f'/insurance/incidents/{reference}/assessments',json={
            'expected_draft_revision':1,'idempotency_key':key})
        self.assertEqual(response.status_code,201,response.text)
        return response.json()

    def review(self, saved, decision='reviewed', key='review-analytics-001'):
        response=self.client.post(f"/insurance/assessments/{saved['assessment_id']}/reviews",json={
            'decision':decision,'note':'Synthetic human review only','idempotency_key':key})
        self.assertEqual(response.status_code,201,response.text)
        return response.json()

    def analytics(self, **filters):
        response=self.client.get('/insurance/analytics',params=filters)
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def test_generated_precision_survives_saved_snapshot_and_analytics(self):
        from app.insurance_analytics import _financial_block
        cases = [
            ("precision-recorded", "USD", "recorded", {
                "medical_cost": "123456789012345678901234567890.123456789",
                "property_damage_cost": "0.000000001", "business_interruption_cost": "2.10", "other_cost": "0",
            }, "123456789012345678901234567892.223456790"),
            ("precision-exponents", "INR", "hypothetical", {
                "medical_cost": "1E+80", "property_damage_cost": "1E-40",
                "business_interruption_cost": "0", "other_cost": "0",
            }, "1" + "0" * 80 + "." + "0" * 39 + "1"),
        ]
        for reference, currency, basis, costs, expected in cases:
            with self.subTest(reference=reference):
                self.incident(reference, financials={"currency": currency, "basis": basis,
                    "source_reference": "fixture:exact-generation", **costs})
                saved = self.save(reference, key=f"assessment-{reference}")
                exposure = saved["report_snapshot"]["insurance_report"]["exposure"]
                self.assertEqual(exposure["known_subtotal"], expected)
                self.assertEqual(exposure["total_exposure"], expected)
                self.assertIsNotNone(_financial_block(exposure))
                retrieved = self.client.get(f"/insurance/assessments/{saved['assessment_id']}").json()
                self.assertEqual(retrieved["report_snapshot"]["insurance_report"]["exposure"], exposure)
                stored = self.session.get(InsuranceAssessmentSnapshot, UUID(saved["assessment_id"]))
                self.assertEqual(stored.report_snapshot["insurance_report"]["exposure"], exposure)
        groups = self.analytics()["currencies"]
        self.assertEqual(len(groups), 2)
        by_basis = {(group["currency"], group["basis"]): group for group in groups}
        for _, currency, basis, _, expected in cases:
            self.assertEqual(by_basis[currency, basis]["complete_exposure_total"], expected)
            self.assertEqual(by_basis[currency, basis]["known_component_subtotal"], expected)

    def mutate_report(self, saved, change):
        row=self.session.get(InsuranceAssessmentSnapshot,UUID(saved['assessment_id']))
        report=copy.deepcopy(row.report_snapshot)
        change(report)
        row.report_snapshot=report
        self.session.commit()

    def test_empty_and_unassessed_incident(self):
        data=self.analytics()
        self.assertEqual(data['incidents']['total'],0)
        self.assertEqual(data['currencies'],[])
        self.incident()
        data=self.analytics()
        self.assertEqual(data['incidents']['without_assessment'],1)
        self.assertEqual(sum(data['severity'].values()),0)
        self.assertEqual(sum(data['financial'].values()),0)
        self.assertEqual(data['reviews']['unreviewed'],0)

    def test_one_saved_assessment_and_frozen_report_readonly(self):
        self.incident(); saved=self.save(); before=self._counts()
        data=self.analytics()
        self.assertEqual(data['incidents']['with_assessment'],1)
        self.assertEqual(data['severity']['moderate'],1)
        self.assertEqual(data['financial']['partial'],1)
        self.assertEqual(data['currencies'][0]['known_component_subtotal'],'125.10')
        self.assertIsNone(data['currencies'][0]['complete_exposure_total'])
        self.assertEqual(self._counts(),before)
        retrieved=self.client.get(f"/insurance/assessments/{saved['assessment_id']}").json()
        self.assertEqual(retrieved['report_snapshot'],saved['report_snapshot'])

    def test_latest_version_not_timestamp_and_history_exclusion(self):
        self.incident(); first=self.save(); second=self.save(key='assessment-analytics-002')
        original=copy.deepcopy(first['report_snapshot'])
        row=self.session.get(InsuranceAssessmentSnapshot,UUID(first['assessment_id']))
        row.created_at=datetime(2030,1,1,tzinfo=timezone.utc)
        self.session.commit()
        self.mutate_report(second,lambda report:report['insurance_report']['severity'].update(severity='fatal'))
        data=self.analytics()
        self.assertEqual(data['assessments']['historical_versions'],2)
        self.assertEqual(data['assessments']['latest'],1)
        self.assertEqual(data['severity']['fatal'],1)
        self.assertEqual(data['severity']['moderate'],0)
        self.session.refresh(row); self.assertEqual(row.report_snapshot,original)

    def test_review_history_on_old_version_not_current_status(self):
        self.incident(); first=self.save(); self.review(first)
        self.save(key='assessment-analytics-002')
        data=self.analytics()
        self.assertEqual(data['incidents']['with_any_review_history'],1)
        self.assertEqual(data['incidents']['with_latest_review_history'],0)
        self.assertEqual(data['reviews']['unreviewed'],1)
        self.assertEqual(data['reviews']['reviewed'],0)

    def test_latest_review_precedence_and_frozen_requirement(self):
        self.incident(); saved=self.save(); self.review(saved)
        self.review(saved,'more_information_required',key='review-analytics-002')
        data=self.analytics()
        self.assertEqual(data['reviews']['more_information_required'],1)
        self.assertEqual(data['reviews']['reviewed'],0)
        self.assertEqual(data['reviews']['latest_assessment_review_records'],2)
        self.assertEqual(data['assessments']['saved_review_required'],1)

    def test_severity_categories_saved_not_risk_bands(self):
        for severity in ['none_reported','minor','moderate','serious','fatal','unknown']:
            ref=self.incident('severity-'+severity,severity_evidence=[{'source_reference':'fixture','reported_severity':severity}])
            self.save(ref,key='save-'+ref)
        data=self.analytics()
        for severity in ['none_reported','minor','moderate','serious','fatal','unknown']:
            self.assertEqual(data['severity'][severity],1)
        self.assertEqual(data['severity_evidence_status']['reported_unverified'],5)
        self.assertEqual(data['severity_evidence_status']['unknown'],1)

    def test_missing_and_unsupported_report_are_not_low_or_unassessed(self):
        self.incident(); saved=self.save()
        self.mutate_report(saved,lambda report:report.pop('insurance_report'))
        data=self.analytics()
        self.assertEqual(data['assessments']['unavailable_report'],1)
        self.assertEqual(data['incidents']['without_assessment'],0)
        self.assertEqual(data['severity']['unavailable'],1)
        self.assertEqual(data['financial']['unavailable'],1)
        self.assertEqual(data['currencies'],[])
        self.mutate_report(saved,lambda report:report.update(insurance_report={'schema_version':'legacy'}))
        self.assertEqual(self.analytics()['assessments']['unsupported_report'],1)

    def test_unknown_and_missing_severity_distinct(self):
        self.incident(severity_evidence=[]); saved=self.save()
        self.assertEqual(self.analytics()['severity']['unknown'],1)
        self.mutate_report(saved,lambda report:report['insurance_report'].pop('severity'))
        data=self.analytics()
        self.assertEqual(data['severity']['unavailable'],1)
        self.assertEqual(data['severity']['unknown'],0)
        self.assertEqual(data['incidents']['with_incomplete_or_unavailable_latest'],1)

    def test_explicit_zero_complete_and_missing_amounts(self):
        financials={'currency':'USD','basis':'recorded','source_reference':'fixture',
                    'medical_cost':'0','property_damage_cost':'0','business_interruption_cost':'0','other_cost':'0'}
        self.incident('zero',financials=financials);self.save('zero','save-zero-001')
        self.incident('missing',financials={'currency':'USD'});self.save('missing','save-missing-001')
        data=self.analytics()
        self.assertEqual(data['financial']['complete'],1)
        self.assertEqual(data['financial']['missing'],1)
        zero=next(row for row in data['currencies'] if row['basis']=='recorded')
        missing=next(row for row in data['currencies'] if row['basis'] is None)
        self.assertEqual(zero['known_component_subtotal'],'0')
        self.assertEqual(zero['complete_exposure_total'],'0')
        self.assertIsNone(missing['known_component_subtotal'])
        self.assertEqual(missing['subtotal_contributors'],0)

    def test_multiple_currencies_and_bases_never_combined(self):
        for ref,currency,basis,amount in [('a','USD','recorded','0.10'),('b','INR','recorded','0.20'),('c','USD','hypothetical','0.30')]:
            self.incident(ref,financials={'currency':currency,'basis':basis,'source_reference':'fixture','medical_cost':amount})
            self.save(ref,'assessment-'+ref)
        data=self.analytics()
        self.assertEqual(len(data['currencies']),3)
        self.assertEqual({(row['currency'],row['basis']):row['known_component_subtotal'] for row in data['currencies']},
                         {('USD','recorded'):'0.10',('INR','recorded'):'0.20',('USD','hypothetical'):'0.30'})

    def test_known_partial_subtotal_is_not_complete_exposure(self):
        self.incident('partial',financials={'currency':'USD','basis':'recorded','source_reference':'fixture','medical_cost':'12.50'})
        self.save('partial','assessment-partial')
        self.incident('complete',financials={'currency':'USD','basis':'recorded','source_reference':'fixture',
            'medical_cost':'20','property_damage_cost':'10','business_interruption_cost':'0','other_cost':'5'})
        self.save('complete','assessment-complete')
        group=self.analytics()['currencies'][0]
        self.assertEqual(group['known_component_subtotal'],'47.50')
        self.assertEqual(group['subtotal_contributors'],2)
        self.assertEqual(group['complete_exposure_total'],'35')
        self.assertEqual(group['complete_exposure_contributors'],1)
        self.assertEqual(group['partial'],1)

    def test_financial_aggregate_does_not_round_beyond_28_digits(self):
        for ref,amount in [('a','123456789012345678901234567890.123456789'),('b','0.000000001')]:
            self.incident(ref);saved=self.save(ref,'assessment-'+ref)
            def update(report, amount=amount):
                exposure=report['insurance_report']['exposure']
                exposure['components'][0]['amount']=amount
                exposure['known_subtotal']=amount
            self.mutate_report(saved,update)
        data=self.analytics()
        self.assertEqual(data['currencies'][0]['known_component_subtotal'],'123456789012345678901234567890.123456790')

    def test_inconsistent_monetary_snapshot_is_unavailable_not_repaired(self):
        self.incident();saved=self.save()
        for invalid in ['999.99',0,'NaN','-1']:
            self.mutate_report(saved,lambda report:report['insurance_report']['exposure'].update(known_subtotal=invalid))
            data=self.analytics()
            self.assertEqual(data['financial']['unavailable'],1)
            self.assertEqual(data['currencies'],[])

    def test_two_officers_and_admin_ownership_sql_scope(self):
        other=UserAccount(user_id='other-officer',email='other@test.invalid',password_hash='unused',role='safety_officer',is_active=True)
        admin=UserAccount(user_id='analytics-admin',email='admin@test.invalid',password_hash='unused',role='admin',is_active=True)
        self.session.add_all([other,admin]);self.session.commit()
        self.incident('officer-one');self.save('officer-one','assessment-one')
        self.actor=other;self.incident('officer-two',financials={'currency':'INR','basis':'recorded','source_reference':'fixture','medical_cost':'50'},
            severity_evidence=[{'source_reference':'fixture','reported_severity':'fatal'}]);self.save('officer-two','assessment-two')
        data=self.analytics()
        self.assertEqual(data['incidents']['total'],1)
        self.assertEqual(data['currencies'][0]['currency'],'INR')
        self.assertEqual(data['severity']['fatal'],1)
        self.actor=self.officer;data=self.analytics()
        self.assertEqual(data['incidents']['total'],1)
        self.assertEqual(data['currencies'][0]['currency'],'USD')
        self.assertEqual(data['severity']['fatal'],0)
        self.actor=admin;self.assertEqual(self.analytics()['incidents']['total'],2)
        self.assertEqual(self.analytics()['assessments']['historical_versions'],2)
        self.actor=self.regular;self.assertEqual(self.client.get('/insurance/analytics').status_code,403)
        app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.client.get('/insurance/analytics').status_code,401)

    def test_filters_use_registration_time_and_current_observation_work_area(self):
        self.incident();self.save()
        draft=self.session.get(InsuranceIncidentDraft,'analytics-incident')
        draft.created_at=datetime(2026,11,25,8,tzinfo=timezone.utc);self.session.commit()
        self.assertEqual(self.analytics(work_area='Synthetic Zone',start='2026-11-25T08:00:00Z',end='2026-11-25T08:01:00Z')['incidents']['total'],1)
        self.assertEqual(self.analytics(end='2026-11-25T08:00:00Z')['incidents']['total'],0)
        self.assertEqual(self.analytics(work_area='Other area')['incidents']['total'],0)
        self.assertEqual(self.client.get('/insurance/analytics?start=2026-11-25').status_code,422)
        self.assertEqual(self.client.get('/insurance/analytics?start=2026-11-26T00:00:00Z&end=2026-11-25T00:00:00Z').status_code,422)

    def test_latest_review_status_filter_keeps_unassessed_separate(self):
        self.incident('unassessed-review-filter')
        self.incident('reviewed-review-filter')
        saved = self.save('reviewed-review-filter', 'reviewed-filter-assessment')
        self.review(saved, key='reviewed-filter-review')
        unassessed = self.analytics(review_status='unassessed')
        reviewed = self.analytics(review_status='reviewed')
        self.assertEqual(unassessed['incidents']['total'], 1)
        self.assertEqual(unassessed['incidents']['without_assessment'], 1)
        self.assertEqual(reviewed['incidents']['total'], 1)
        self.assertEqual(reviewed['reviews']['reviewed'], 1)
        self.assertEqual(self.client.get('/insurance/analytics?review_status=invalid').status_code, 422)

    def test_more_than_discovery_page_and_one_read_statement(self):
        for index in range(25):self.incident(f'bulk-{index}')
        self.assertEqual(len(self.client.get('/insurance/incidents?limit=2').json()['items']),2)
        statements=[]
        def record(*args):statements.append(args[2])
        event.listen(self.engine,'before_cursor_execute',record)
        try:data=insurance_analytics(self.session,self.officer)
        finally:event.remove(self.engine,'before_cursor_execute',record)
        self.assertEqual(data['incidents']['total'],25)
        self.assertEqual(len(statements),1)
        self.assertTrue(statements[0].lstrip().startswith('WITH'))

    def test_duplicate_save_and_review_do_not_inflate_analytics(self):
        self.incident();saved=self.save();self.save();self.review(saved);self.review(saved)
        data=self.analytics()
        self.assertEqual(data['assessments']['historical_versions'],1)
        self.assertEqual(data['reviews']['latest_assessment_review_records'],1)

    def test_database_absence_and_lookup_errors(self):
        with patch('app.main.insurance_analytics',side_effect=OperationalError('fixture',{},Exception())):
            self.assertEqual(self.client.get('/insurance/analytics').status_code,503)
        app.dependency_overrides[get_db]=lambda:None
        self.assertEqual(self.client.get('/insurance/analytics').status_code,503)

    def test_mutable_draft_update_does_not_recalculate_saved_snapshot(self):
        self.incident();self.save();before=self.analytics()
        response=self.client.put('/insurance/incidents/analytics-incident/draft',json={
            'expected_revision':1,'idempotency_key':'update-after-snapshot','financials':{'currency':'INR'},'severity_evidence':[]})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(self.analytics(),before)

    def test_review_timestamp_ties_use_review_id(self):
        self.incident();saved=self.save()
        first=self.review(saved)
        second=self.review(saved,'more_information_required','review-second-001')
        for record in (first,second):
            row=self.session.get(InsuranceHumanReview,record['review_id'])
            row.created_at=datetime(2026,12,1,tzinfo=timezone.utc)
        self.session.commit()
        self.assertEqual(self.analytics()['reviews']['more_information_required'],1)

    def test_unlinked_incident_is_not_assumed_to_have_a_work_area(self):
        self.incident(observation_id=None)
        self.assertEqual(self.analytics()['incidents']['total'],1)
        self.assertEqual(self.analytics(work_area='Synthetic Zone')['incidents']['total'],0)

    def test_malformed_financial_component_shape_is_unavailable(self):
        self.incident();saved=self.save()
        self.mutate_report(saved,lambda report:report['insurance_report']['exposure']['components'][0].update(name=['bad']))
        self.assertEqual(self.analytics()['financial']['unavailable'],1)

    def test_missing_severity_status_is_incomplete_not_verified(self):
        self.incident();saved=self.save()
        self.mutate_report(saved,lambda report:report['insurance_report']['severity'].pop('status'))
        data=self.analytics()
        self.assertEqual(data['severity']['moderate'],1)
        self.assertEqual(data['severity_evidence_status']['unavailable'],1)
        self.assertEqual(data['incidents']['with_incomplete_or_unavailable_latest'],1)

    def test_future_rule_versions_are_unavailable_without_reinterpretation(self):
        self.incident();saved=self.save()
        row=self.session.get(InsuranceAssessmentSnapshot,UUID(saved['assessment_id']))
        row.severity_rule_version='future-rule';row.exposure_rule_version='future-rule'
        self.session.commit()
        data=self.analytics()
        self.assertEqual(data['severity']['unavailable'],1)
        self.assertEqual(data['financial']['unavailable'],1)

if __name__=='__main__':unittest.main()
