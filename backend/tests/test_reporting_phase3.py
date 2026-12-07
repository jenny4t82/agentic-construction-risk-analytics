"""Observation/case reporting on guarded synthetic memory fixtures only."""
import copy
import unittest
from io import BytesIO
from unittest.mock import patch
from uuid import UUID
from pypdf import PdfReader
from backend.tests import test_reporting_agent_r002 as fixtures
from app.db_models import Observation, UserAccount, InsuranceAssessmentSnapshot, WorkAreaPolicyAssignment, SafetyRecommendation
from app.compliance import POLICY_VERSION
from app import reporting_service


class Phase3ReportingTests(unittest.TestCase):
    setUp = fixtures.ConsolidatedReportingTests.setUp
    tearDown = fixtures.ConsolidatedReportingTests.tearDown
    observation_id = fixtures.ConsolidatedReportingTests.observation_id
    _draft_body = fixtures.ConsolidatedReportingTests._draft_body
    _create_draft = fixtures.ConsolidatedReportingTests._create_draft
    _counts = fixtures.ConsolidatedReportingTests._counts
    preview = fixtures.ConsolidatedReportingTests.preview
    download = fixtures.ConsolidatedReportingTests.download
    saved_assessment = fixtures.ConsolidatedReportingTests.saved_assessment

    def test_case_selection_uses_existing_alert_group_and_invalid_case_is_404(self):
        response=self.preview({'kind':'case','observation_id':self.observation_id})
        self.assertEqual(response.status_code,200,response.text)
        report=response.json()
        self.assertEqual(report['selection']['kind'],'case')
        self.assertEqual(report['safety']['safety_case_id'],'observation:'+self.observation_id)
        self.assertEqual(self.download(report).status_code,200)
        self.session.add(Observation(observation_id='no-case',source='synthetic',observed_at=self.observation.observed_at))
        self.session.commit()
        self.assertEqual(self.preview({'kind':'case','observation_id':'no-case'}).status_code,404)
        self.assertEqual(self.preview({'kind':'observation','observation_id':'absent'}).status_code,404)

    def test_multiple_related_incidents_exact_finances_and_no_unrelated_private_records(self):
        saved=self.saved_assessment()
        self.client.post('/insurance/incidents',json=self._draft_body(incident_id='related-second',idempotency_key='related-second-create',financials={'currency':'INR','basis':'hypothetical','source_reference':'synthetic estimate','other_cost':'12345678901234567890.001'}))
        self.client.post('/insurance/incidents',json=self._draft_body(incident_id='unrelated',observation_id=None,idempotency_key='unrelated-create'))
        other=UserAccount(user_id='private-owner',email='private@test.invalid',password_hash='unused',role='safety_officer',is_active=True)
        self.session.add(other);self.session.commit();self.actor=other
        self.client.post('/insurance/incidents',json=self._draft_body(incident_id='private-related',idempotency_key='private-related-create'))
        self.actor=self.officer
        before=self._counts()
        report=self.preview().json()
        sections=report['associated_insurance']
        self.assertEqual({s['incident_id'] for s in sections},{'synthetic-incident-001','related-second'})
        full=next(s for s in sections if s['incident_id']=='synthetic-incident-001')
        self.assertEqual(full['assessment_id'],saved['assessment_id'])
        self.assertEqual(full['financials']['known_subtotal'],'125.10')
        self.assertIsNone(full['financials']['total_exposure'])
        draft=next(s for s in sections if s['incident_id']=='related-second')
        self.assertEqual(draft['availability'],'unavailable')
        self.assertEqual(draft['financials']['components'][3]['amount'],'12345678901234567890.001')
        self.assertEqual(self.download(report).status_code,200)
        self.assertEqual(self._counts(),before)
        self.officer.role='admin'
        admin=self.preview().json()
        self.assertIn('private-related',{s['incident_id'] for s in admin['associated_insurance']})
        self.assertNotIn('unrelated',{s['incident_id'] for s in admin['associated_insurance']})

    def test_absent_insurance_omitted_from_pdf_and_pending_risk_not_low(self):
        self.assessment.status='pending';self.assessment.risk_score=None;self.assessment.risk_band=None
        self.session.commit()
        report=self.preview().json()
        self.assertEqual(report['associated_insurance'],[])
        self.assertIsNone(report['site_risk']['overall_score'])
        pdf=self.download(report)
        text='\n'.join(page.extract_text() for page in PdfReader(BytesIO(pdf.content)).pages)
        self.assertNotIn('5. Insurance information',text)
        self.assertIn(self.observation_id,text)

    def test_historical_assessment_association_survives_later_draft_relink(self):
        saved=self.saved_assessment()
        changed=self.client.put('/insurance/incidents/synthetic-incident-001/draft',json={
            'expected_revision':1,'idempotency_key':'phase3-relink-draft',
            'observation_id':None,'severity_evidence':[],'financials':{'currency':'USD'}})
        self.assertEqual(changed.status_code,200,changed.text)
        report=self.preview().json()
        self.assertEqual(len(report['associated_insurance']),1)
        self.assertEqual(report['associated_insurance'][0]['assessment_id'],saved['assessment_id'])
        self.assertEqual(report['associated_insurance'][0]['financials']['known_subtotal'],'125.10')

    def test_unavailable_association_is_explicit_and_not_zero(self):
        self._create_draft()
        with patch.object(reporting_service,'_incident_sources',side_effect=reporting_service.ReportSourceError(409,'invalid_saved_source')):
            response=self.preview()
        self.assertEqual(response.status_code,200)
        section=response.json()['associated_insurance'][0]
        self.assertEqual(section['availability'],'unavailable')
        self.assertIsNone(section['financials'])
        self.assertTrue(section['limitations'])

    def test_twelve_policy_statuses_recommendations_and_stale_regeneration(self):
        for rule,applies in [('C005','applicable'),('C006','not_applicable')]:
            self.session.add(WorkAreaPolicyAssignment(work_area='Synthetic Zone',work_area_key='synthetic zone',rule_id=rule,policy_version=POLICY_VERSION,applicability=applies,source_reference='synthetic policy',revision=1,configured_by_user_id=self.officer.user_id,verification_state='verified',verified_by_user_id=self.officer.user_id))
        self.session.add(SafetyRecommendation(detected_hazard_id=self.hazard.detected_hazard_id,recommendation_text='Synthetic relevant recommendation',status='proposed'))
        self.session.commit()
        saved=self.client.post('/compliance/observations/'+self.observation_id+'/evaluations',json={'idempotency_key':'phase3-catalogue-eval'}).json()
        first=self.preview().json()
        checks={c['rule_id']:c for c in first['compliance']['checks']}
        self.assertEqual(len(checks),12)
        self.assertEqual(checks['C005']['compliance_status'],'Not checked')
        self.assertEqual(checks['C006']['applicability_state'],'Non-applicable')
        self.assertEqual(checks['C007']['compliance_status'],'Needs verification')
        self.assertEqual(len(first['safety']['recommendations']),1)
        result=saved['results'][4]
        review=self.client.post('/compliance/evaluation-results/'+str(result['evaluation_result_id'])+'/reviews',json={'review_kind':'manual_assessment','compliance_status':'COMPLIANT','note':'Synthetic fixture verification','evidence_reference':'synthetic inspection','idempotency_key':'phase3-manual-review'})
        self.assertEqual(review.status_code,201,review.text)
        self.assertEqual(self.download(first).status_code,409)
        fresh=self.preview().json()
        self.assertEqual(fresh['compliance']['checks'][4]['compliance_status'],'Compliant')
        self.assertEqual(fresh['compliance']['checks'][4]['reviews'][0]['compliance_status'],'COMPLIANT')
        self.assertEqual(self.download(fresh).status_code,200)
        self.assertEqual(self.client.get('/compliance/evaluations/'+saved['evaluation_id']).json()['results'][4]['snapshot'],result['snapshot'])
