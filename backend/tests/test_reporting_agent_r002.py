"""R002 synthetic, in-memory correctness checks; no PostgreSQL or inference."""
import copy
import hashlib
import json
import os
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4
import zlib
from io import BytesIO
from pypdf import PdfReader

from backend.tests import test_insurance_persistence as fixtures
from backend.tests import test_insurance_compliance_context as context_fixtures
from app import reporting_api, image_storage
from app.auth import get_current_user, hash_password, issue_access_token
from app.db_models import InsuranceAssessmentSnapshot, UserAccount, Observation, ComplianceReview
from app.reporting_agent import ObservationSelection, IncidentSelection, DownloadRequest
from app.reporting_service import load_authorized_report, ReportSourceError


class ConsolidatedReportingTests(unittest.TestCase):
    # Reuse ONLY the inspected SQLite setup/factories, not their test cases or
    # PostgreSQL runners. Per-test Session, engine, auth overrides are restored.
    observation_id = fixtures.InsurancePersistenceApiTests.observation_id
    setUp = fixtures.InsurancePersistenceApiTests.setUp
    tearDown = fixtures.InsurancePersistenceApiTests.tearDown
    _draft_body = fixtures.InsurancePersistenceApiTests._draft_body
    _create_draft = fixtures.InsurancePersistenceApiTests._create_draft
    _counts = fixtures.InsurancePersistenceApiTests._counts
    evaluation = context_fixtures.InsuranceComplianceContextTests.evaluation
    review = context_fixtures.InsuranceComplianceContextTests.review

    def preview(self, selection=None):
        return self.client.post('/reports/consolidated/preview', json=selection or {
            'kind': 'observation', 'observation_id': self.observation_id})

    def download(self, preview, fingerprint=None):
        return self.client.post('/reports/consolidated/download', json={
            'selection': preview['selection'],
            'expected_source_fingerprint': fingerprint or preview['source_fingerprint']})

    def saved_assessment(self, key='report-assessment-1'):
        self._create_draft()
        response = self.client.post('/insurance/incidents/synthetic-incident-001/assessments', json={
            'expected_draft_revision': 1, 'idempotency_key': key})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def incident_selection(self, assessment_id=None):
        selection = {'kind': 'incident', 'incident_id': 'synthetic-incident-001'}
        if assessment_id:
            selection['insurance_assessment_id'] = assessment_id
        return selection

    def test_observation_saved_risk_and_no_automatic_insurance(self):
        response = self.preview()
        self.assertEqual(response.status_code, 200, response.text)
        report = response.json()
        self.assertEqual(report['identity']['observation_id'], self.observation_id)
        self.assertIsNone(report['identity']['occurred_at'])
        self.assertEqual(report['site_risk']['overall_score'], 12)
        self.assertEqual(report['site_risk']['overall_band'], 'Low')
        self.assertEqual(report['insurance']['availability'], 'not_included')
        self.assertEqual(report['compliance']['availability'], 'unavailable')

    def test_positive_inspection_uses_canonical_outcome_without_rewriting(self):
        evaluation, rows = self.evaluation()
        before = copy.deepcopy(rows[0].snapshot)
        self.review(rows[0], inspection='confirmed_present')
        response = self.preview()
        self.assertEqual(response.status_code, 200, response.text)
        check = response.json()['compliance']['checks'][0]
        self.assertEqual(check['original_automated_outcome'], 'UNCERTAIN')
        self.assertEqual(check['effective_outcome'], 'COMPLIANT')
        self.assertEqual(check['reviews'][0]['reviewer_user_id'], self.officer.user_id)
        self.assertEqual(check['reviews'][0]['evidence_reference'], 'synthetic-document')
        self.assertEqual(rows[0].snapshot, before)

    def test_confirmed_and_rejected_findings_remain_distinct(self):
        _, rows = self.evaluation()
        self.review(rows[0], decision='approved')
        self.review(rows[1], decision='rejected')
        checks = self.preview().json()['compliance']['checks']
        self.assertEqual([x['effective_outcome'] for x in checks], ['NON_COMPLIANT', 'UNCERTAIN', 'UNCERTAIN'])

    def test_legacy_twelve_results_not_translated(self):
        self.evaluation(legacy=True)
        report = self.preview().json()
        self.assertEqual(report['compliance']['availability'], 'legacy_unsupported')
        self.assertEqual(len(report['compliance']['checks']), 12)
        self.assertTrue(all(x['effective_outcome'] is None for x in report['compliance']['checks']))

    def test_exact_compliance_evaluation_selection(self):
        old, _ = self.evaluation(legacy=True)
        new, _ = self.evaluation()
        report = self.preview({'kind': 'observation', 'observation_id': self.observation_id,
            'compliance_evaluation_id': str(old.evaluation_id)}).json()
        self.assertEqual(report['compliance']['evaluation_id'], str(old.evaluation_id))

    def test_missing_optional_data_does_not_create_findings(self):
        empty = Observation(observation_id='empty-saved-observation', source='synthetic',
            observed_at=self.observation.observed_at)
        self.session.add(empty)
        self.session.commit()
        loaded = load_authorized_report(self.session, self.officer,
            ObservationSelection(kind='observation', observation_id=empty.observation_id))
        self.assertIsNone(loaded.report.site_risk.overall_score)
        self.assertEqual(loaded.report.safety.findings, [])
        self.session.rollback()

    def test_invalid_latest_risk_is_incomplete_not_repaired(self):
        self.assessment.risk_band = 'Critical'
        self.session.commit()
        before = self.assessment.risk_band
        report = self.preview().json()
        self.assertIsNone(report['site_risk']['overall_score'])
        self.assertEqual(report['site_risk']['latest_findings'][0]['status'], 'incomplete')
        self.assertEqual(report['site_risk']['assessments'][0]['stored_band'], 'Critical')
        self.assertEqual(self.assessment.risk_band, before)

    def test_draft_only_does_not_generate_insurance_reasoning(self):
        self._create_draft()
        with patch('app.insurance_agent.generate_report', side_effect=AssertionError('Must not reason')):
            report = self.preview(self.incident_selection()).json()
        self.assertEqual(report['insurance']['availability'], 'unavailable')
        self.assertIsNone(report['insurance']['assessment_id'])
        self.assertEqual(report['insurance']['financials']['components'][0]['amount'], '125.10')
        self.assertIsNone(report['insurance']['financials']['total_exposure'])

    def test_saved_insurance_exact_and_latest_selection(self):
        old = self.saved_assessment()
        response = self.client.post('/insurance/incidents/synthetic-incident-001/assessments', json={
            'expected_draft_revision': 1, 'idempotency_key': 'report-assessment-2'})
        self.assertEqual(response.status_code, 201, response.text)
        newer = response.json()
        exact = self.preview(self.incident_selection(old['assessment_id']))
        self.assertEqual(exact.status_code, 200, exact.text)
        self.assertEqual(exact.json()['insurance']['assessment_id'], old['assessment_id'])
        self.assertEqual(self.preview(self.incident_selection()).json()['insurance']['assessment_id'], newer['assessment_id'])

    def test_frozen_insurance_ignores_later_compliance_and_draft(self):
        _, rows = self.evaluation()
        saved = self.saved_assessment()
        original = copy.deepcopy(saved['report_snapshot'])
        before = self.preview(self.incident_selection(saved['assessment_id'])).json()
        self.review(rows[0], inspection='confirmed_present')
        update = self._draft_body()
        update.pop('incident_id')
        response = self.client.put('/insurance/incidents/synthetic-incident-001/draft', json={
            **update, 'expected_revision': 1, 'idempotency_key': 'draft-changed',
            'financials': {'currency': 'USD', 'basis': 'recorded', 'source_reference': 'new statement', 'medical_cost': '999.00'}})
        # A later saved draft must not affect an exact historical assessment.
        self.assertEqual(response.status_code, 200, response.text)
        after = self.preview(self.incident_selection(saved['assessment_id'])).json()
        self.assertEqual(before['source_fingerprint'], after['source_fingerprint'])
        self.assertEqual(after['compliance']['checks'][0]['effective_outcome'], 'UNCERTAIN')
        self.assertEqual(after['insurance']['financials']['components'][0]['amount'], '125.10')
        self.assertEqual(self.session.get(InsuranceAssessmentSnapshot, UUID(saved['assessment_id'])).report_snapshot, original)

    def test_exact_financial_zero_and_null_strings(self):
        body = self._draft_body(financials={'currency': 'INR', 'basis': 'recorded',
            'source_reference': 'synthetic receipt', 'medical_cost': '0.00', 'other_cost': '123456789.12'})
        self.assertEqual(self.client.post('/insurance/incidents', json=body).status_code, 201)
        report = self.preview(self.incident_selection()).json()
        financial = report['insurance']['financials']
        self.assertEqual(financial['components'][0]['amount'], '0.00')
        self.assertIsNone(financial['components'][1]['amount'])
        self.assertEqual(financial['components'][3]['amount'], '123456789.12')
        self.assertEqual(financial['currency'], 'INR')
        self.assertEqual(financial['basis'], 'recorded')

    def test_cross_officer_denial_and_admin_access(self):
        saved = self.saved_assessment()
        another = UserAccount(user_id='other-report-officer', email='other-report@test.invalid',
            password_hash='unused', role='safety_officer', is_active=True)
        self.session.add(another)
        self.session.commit()
        self.actor = another
        self.assertEqual(self.preview(self.incident_selection()).status_code, 403)
        self.assertEqual(self.client.post('/reports/consolidated/download', json={
            'selection': self.incident_selection(saved['assessment_id']), 'expected_source_fingerprint': '0'*64}).status_code, 403)
        # Shared observation access remains available to managers.
        self.assertEqual(self.preview().status_code, 200)
        self.actor = self.officer
        self.officer.role = 'admin'
        self.session.commit()
        self.assertEqual(self.preview(self.incident_selection()).status_code, 200)

    def test_missing_ids_invalid_selection_and_ordinary_role(self):
        self.assertEqual(self.preview({'kind': 'observation', 'observation_id': 'absent'}).status_code, 404)
        self.assertEqual(self.preview({'kind': 'incident', 'incident_id': 'absent'}).status_code, 404)
        self.assertEqual(self.preview({'kind': 'observation', 'observation_id': ''}).status_code, 422)
        self.assertEqual(self.preview({'kind': 'observation', 'observation_id': self.observation_id,
            'financials': {'medical_cost': '100'}}).status_code, 422)
        self.actor = self.regular
        self.assertEqual(self.preview().status_code, 403)

    def test_real_jwt_authentication_and_invalid_tokens(self):
        from app.main import app
        app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.preview().status_code, 401)
        self.assertEqual(self.client.post('/reports/consolidated/preview', json={
            'kind':'observation', 'observation_id':self.observation_id}, headers={'Authorization':'Bearer invalid'}).status_code, 401)
        password = secrets.token_urlsafe(20)
        self.officer.password_hash = hash_password(password)
        self.session.commit()
        login = self.client.post('/auth/login', json={'email':self.officer.email, 'password':password})
        self.assertEqual(login.status_code, 200)
        token = login.json()['access_token']
        response = self.client.post('/reports/consolidated/preview', json={'kind':'observation',
            'observation_id':self.observation_id}, headers={'Authorization':'Bearer '+token})
        self.assertEqual(response.status_code, 200, response.text)
        self.officer.is_active = False
        self.session.commit()
        denied = self.client.post('/reports/consolidated/preview', json={'kind':'observation',
            'observation_id':self.observation_id}, headers={'Authorization':'Bearer '+token})
        self.assertEqual(denied.status_code, 401)

    def test_mismatched_evaluation_observation_rejected(self):
        evaluation, _ = self.evaluation()
        other = Observation(observation_id='other-report-observation', source='synthetic', observed_at=self.observation.observed_at)
        self.session.add(other)
        self.session.commit()
        response = self.preview({'kind':'observation', 'observation_id':other.observation_id,
            'compliance_evaluation_id':str(evaluation.evaluation_id)})
        self.assertEqual(response.status_code, 409)

    def test_source_changed_prevents_pdf(self):
        _, rows = self.evaluation()
        report = self.preview().json()
        self.review(rows[0], inspection='confirmed_present')
        with patch.object(reporting_api, 'render_consolidated_report_pdf', side_effect=AssertionError('Must not render')):
            response = self.download(report)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['detail']['code'], 'source_changed')

    def test_actual_pdf_headers_and_repeat_without_writes(self):
        self.evaluation()
        before = self._counts()
        first = self.preview().json()
        second = self.preview().json()
        self.assertEqual(first['source_fingerprint'], second['source_fingerprint'])
        response = self.download(first)
        self.assertEqual(response.status_code, 200, response.text[:100] if response.status_code != 200 else '')
        self.assertTrue(response.content.startswith(b'%PDF-'))
        self.assertIn(b'/Type /Page', response.content)
        self.assertEqual(response.headers['content-type'], 'application/pdf')
        self.assertEqual(response.headers['cache-control'], 'private, no-store')
        self.assertEqual(response.headers['x-content-type-options'], 'nosniff')
        self.assertIn('attachment; filename="SafeSite_Consolidated_', response.headers['content-disposition'])
        self.assertEqual(self._counts(), before)
        pdf = PdfReader(BytesIO(response.content))
        text = '\n'.join(page.extract_text() for page in pdf.pages)
        self.assertIn(self.observation_id, text)
        self.assertIn('Compliance evaluation and reviews', text)
        self.assertNotIn('5. Insurance information', text)
        directory = os.getenv('R002_ARTIFACT_DIR')
        if directory:
            Path(directory, 'synthetic-observation-report.pdf').write_bytes(response.content)

    def test_pdf_failure_and_lookup_failure_are_not_empty_success(self):
        preview = self.preview().json()
        with patch.object(reporting_api, 'render_consolidated_report_pdf', side_effect=RuntimeError('secret/private/path')):
            response = self.download(preview)
        self.assertEqual(response.status_code, 500)
        self.assertNotIn('secret', response.text)
        from sqlalchemy.exc import SQLAlchemyError
        with patch.object(reporting_api, 'load_authorized_report', side_effect=SQLAlchemyError('private-sql')):
            response = self.preview()
        self.assertEqual(response.status_code, 500)
        self.assertNotIn('private-sql', response.text)

    def test_existing_safety_json_and_pdf_routes_unchanged(self):
        self.assertEqual(self.client.get('/reports/safety').status_code, 200)
        response = self.client.get('/reports/safety.pdf')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b'%PDF-'))

    def test_retained_evidence_change_and_safe_local_resolver(self):
        from PIL import Image
        from io import BytesIO
        content = BytesIO()
        Image.new('RGB',(20,20),'teal').save(content,format='PNG')
        with tempfile.TemporaryDirectory() as directory, patch.object(image_storage, 'OBSERVATION_IMAGE_ROOT', Path(directory)):
            metadata = image_storage.save_observation_images(self.observation_id, content.getvalue(), 'image/png', None)
            self.observation.raw_metadata = {'image':metadata}
            self.session.commit()
            before = self.preview().json()
            self.assertEqual(before['evidence']['items'][0]['availability'], 'available')
            self.assertIsNotNone(before['evidence']['items'][0]['sha256'])
            response = self.download(before)
            self.assertEqual(response.status_code, 200, response.text[:100] if response.status_code != 200 else '')
            path, _ = image_storage.get_observation_image_path(self.observation_id,'original',metadata)
            path.write_bytes(b'unreadable synthetic image')
            self.assertEqual(self.download(before).status_code, 409)
            after = self.preview().json()
            self.assertEqual(after['evidence']['items'][0]['availability'], 'unreadable')

    def test_insurance_reviews_are_separate_read_time_history(self):
        saved = self.saved_assessment()
        before = self.preview(self.incident_selection()).json()
        response = self.client.post('/insurance/assessments/'+saved['assessment_id']+'/reviews', json={
            'decision':'reviewed', 'note':'synthetic review, not a claim approval',
            'idempotency_key':'insurance-report-review'})
        self.assertEqual(response.status_code,201,response.text)
        after = self.preview(self.incident_selection()).json()
        self.assertNotEqual(before['source_fingerprint'],after['source_fingerprint'])
        self.assertEqual(after['insurance']['reviews'][0]['decision'],'reviewed')
        self.assertEqual(after['insurance']['financials'],before['insurance']['financials'])
        self.assertEqual(self.client.get('/insurance/assessments/'+saved['assessment_id']).json()['report_snapshot'],saved['report_snapshot'])

    def test_same_exact_compliance_report_ignores_new_evaluation_version(self):
        evaluation,_=self.evaluation()
        selection={'kind':'observation','observation_id':self.observation_id,
            'compliance_evaluation_id':str(evaluation.evaluation_id)}
        before=self.preview(selection).json()
        self.evaluation(legacy=True)
        after=self.preview(selection).json()
        self.assertEqual(before['source_fingerprint'],after['source_fingerprint'])

    def test_fresh_session_retrieves_report_sources(self):
        from sqlalchemy.orm import Session
        self.evaluation()
        with Session(self.engine) as fresh:
            officer=fresh.get(UserAccount,self.officer.user_id)
            report=load_authorized_report(fresh,officer,ObservationSelection(kind='observation',observation_id=self.observation_id)).report
            self.assertEqual(report.site_risk.overall_score,12)
            self.assertEqual(len(report.compliance.checks),3)

    def test_malformed_review_notes_remain_compatible(self):
        _,rows=self.evaluation()
        self.review(rows[0],note='SAFE_SITE_INSPECTION_V1:{invalid',decision='rejected')
        check=self.preview().json()['compliance']['checks'][0]
        self.assertEqual(check['effective_outcome'],'UNCERTAIN')
        self.assertEqual(check['reviews'][0]['original_note'],'SAFE_SITE_INSPECTION_V1:{invalid')

    def test_mismatched_insurance_assessment_rejected(self):
        saved=self.saved_assessment()
        body=self._draft_body(incident_id='different-incident',idempotency_key='different-create')
        self.assertEqual(self.client.post('/insurance/incidents',json=body).status_code,201)
        response=self.preview({'kind':'incident','incident_id':'different-incident','insurance_assessment_id':saved['assessment_id']})
        self.assertEqual(response.status_code,409)

    def test_unsupported_snapshot_schema_is_not_reinterpreted(self):
        saved=self.saved_assessment()
        assessment=self.session.get(InsuranceAssessmentSnapshot,UUID(saved['assessment_id']))
        assessment.report_schema_version='unsupported-historical-schema'
        self.session.commit()  # Synthetic SQLite only; no production history touched.
        response=self.preview(self.incident_selection())
        self.assertEqual(response.status_code,200,response.text)
        report=response.json()
        self.assertEqual(report['insurance']['availability'],'legacy_unsupported')
        self.assertEqual(report['compliance']['checks'],[])
        self.assertIsNone(report['site_risk']['overall_score'])

    def test_negative_saved_financial_value_fails_closed(self):
        saved=self.saved_assessment()
        assessment=self.session.get(InsuranceAssessmentSnapshot,UUID(saved['assessment_id']))
        snapshot=copy.deepcopy(assessment.report_snapshot)
        snapshot['insurance_report']['exposure']['components'][0]['amount']='-1.00'
        assessment.report_snapshot=snapshot
        self.session.commit()
        response=self.preview(self.incident_selection())
        self.assertEqual(response.status_code,409,response.text)

    def test_unlinked_incident_draft_has_unavailable_agent_sections(self):
        body=self._draft_body(observation_id=None)
        self.assertEqual(self.client.post('/insurance/incidents',json=body).status_code,201)
        report=self.preview(self.incident_selection()).json()
        self.assertIsNone(report['identity']['observation_id'])
        self.assertEqual(report['safety']['availability'],'unavailable')
        self.assertEqual(report['compliance']['availability'],'unavailable')

    def test_expired_real_jwt_denied(self):
        from app.main import app
        app.dependency_overrides.pop(get_current_user)
        with patch('app.auth.time.time',return_value=1):
            token=issue_access_token(self.officer.user_id)
        response=self.client.post('/reports/consolidated/preview',json={
            'kind':'observation','observation_id':self.observation_id},headers={'Authorization':'Bearer '+token})
        self.assertEqual(response.status_code,401)

    def test_long_unicode_multipage_pdf_contains_expected_sources(self):
        from app.consolidated_report_pdf import render_consolidated_report_pdf, safe_report_filename
        self.evaluation()
        report=load_authorized_report(self.session,self.officer,
            ObservationSelection(kind='observation',observation_id=self.observation_id)).report
        report.limitations.extend(['Synthetic long note '+str(i)+' '+'long-identifier-'*40 for i in range(20)])
        report.identity.work_area='Synthetic zone - caf\u00e9'
        content=render_consolidated_report_pdf(report)
        pdf=PdfReader(BytesIO(content))
        text='\n'.join(page.extract_text() for page in pdf.pages)
        self.assertGreater(len(pdf.pages),2)
        self.assertIn('Synthetic long note 19',text)
        self.assertIn('caf\u00e9',text)
        self.assertIn('Source provenance',text)
        self.assertNotIn('/',safe_report_filename(report))
        directory=os.getenv('R002_ARTIFACT_DIR')
        if directory:
            Path(directory,'synthetic-multipage-report.pdf').write_bytes(content)

    def test_incident_pdf_uses_saved_financials_and_no_unsafe_pdf_actions(self):
        saved=self.saved_assessment()
        preview=self.preview(self.incident_selection(saved['assessment_id'])).json()
        response=self.download(preview)
        self.assertEqual(response.status_code,200,response.text[:100] if response.status_code!=200 else '')
        pdf=PdfReader(BytesIO(response.content))
        text='\n'.join(page.extract_text() for page in pdf.pages)
        self.assertNotIn(saved['assessment_id'],text)
        self.assertNotIn(preview['generated_by_user_id'],text)
        self.assertNotIn(preview['generation_id'],text)
        self.assertIn('Assessment version: 1',text)
        self.assertIn(saved['incident_id'],text)
        self.assertIn(self.observation_id,text)
        self.assertIn('125.10',text)
        self.assertIn('hypothetical',text.lower())
        # fpdf2 adds a harmless internal initial-page/zoom destination array.
        # It must never be an executable/URI action dictionary from user text.
        action=pdf.trailer['/Root'].get('/OpenAction')
        self.assertTrue(action is None or isinstance(action,list))
        self.assertNotIn('/AA',pdf.trailer['/Root'])
        self.assertNotIn('/Names',pdf.trailer['/Root'])
        self.assertTrue(all(not page.get('/Annots') for page in pdf.pages))
        directory=os.getenv('R002_ARTIFACT_DIR')
        if directory:
            Path(directory,'synthetic-incident-report.pdf').write_bytes(response.content)

    def test_wrong_inspection_context_rejected_without_reinterpreting(self):
        _,rows=self.evaluation()
        review=self.review(rows[0],inspection='confirmed_present')
        note=json.loads(review.note.split(':',1)[1])
        note['observation_id']='an-unrelated-observation'
        review.note='SAFE_SITE_INSPECTION_V1:'+json.dumps(note)
        self.session.commit()
        response=self.preview()
        self.assertEqual(response.status_code,409,response.text)

    def test_missing_persistence_and_unexpected_errors_are_sanitized(self):
        from app.main import app
        from app.database import get_db
        app.dependency_overrides[get_db]=lambda:None
        response=self.preview()
        self.assertEqual(response.status_code,503)
        app.dependency_overrides[get_db]=lambda:self.session
        with patch.object(reporting_api,'load_authorized_report',side_effect=RuntimeError('secret/path')):
            response=self.preview()
        self.assertEqual(response.status_code,500)
        self.assertNotIn('secret',response.text)

    def test_original_detection_boxes_and_saved_risk_explanation(self):
        self.hazard.evidence={'detections':[{'class_name':'NO-Hardhat','class_id':6,'confidence':0.9,
            'x_min':1.0,'y_min':2.0,'x_max':30.0,'y_max':40.0}]}
        self.assessment.explanation='Original saved synthetic risk explanation'
        self.session.commit()
        response=self.preview()
        self.assertEqual(response.status_code,200,response.text)
        report=response.json()
        self.assertEqual(report['safety']['findings'][0]['detection_evidence'][0]['x_max'],30.0)
        self.assertEqual(report['site_risk']['assessments'][0]['explanation'],self.assessment.explanation)


if __name__ == '__main__':
    unittest.main()
