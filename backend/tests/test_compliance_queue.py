"""Compliance discovery on synthetic SQLite only; no production decisions evaluated."""
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from backend.tests import test_compliance_persistence as fixtures
from app.auth import get_current_user
from app.database import get_db
from app.main import app
from app.db_models import Observation, DetectedHazardRecord, ComplianceEvaluation, ComplianceEvaluationResult, ComplianceReview, UserAccount


class ComplianceQueueTests(unittest.TestCase):
    setUp = fixtures.CompliancePersistenceTests.setUp
    tearDown = fixtures.CompliancePersistenceTests.tearDown

    def populate(self, count):
        stamp = datetime(2026, 12, 1, tzinfo=timezone.utc)
        for index in range(count):
            row = Observation(observation_id=f"queue-{index:04}", observed_at=stamp,
                              source="synthetic", work_area="North" if index % 2 else "South")
            row.detected_hazards.append(DetectedHazardRecord(hazard_type="missing_safety_helmet", source_label="no_helmet"))
            self.session.add(row)
        self.session.commit()

    def evaluation(self, observation_id, *, version=0, legacy=False, reviewed=False):
        row = ComplianceEvaluation(observation_id=observation_id, work_area="North",
            policy_version="legacy-12-rule" if legacy else "safesite-ppe-check-v1",
            evaluation_status="needs_review", idempotency_key=f"{observation_id}-{version}",
            request_fingerprint="synthetic", created_by_user_id=self.officer.user_id,
            evaluated_at=datetime(2026, 12, 2, tzinfo=timezone.utc) + timedelta(seconds=version),
            event_snapshot={"original": "preserve"})
        self.session.add(row); self.session.flush()
        check = ComplianceEvaluationResult(evaluation_id=row.evaluation_id, rule_id="C001",
            policy_version=row.policy_version, check_id="C001", result="Needs Review",
            review_required=True, snapshot={"outcome": "UNCERTAIN"})
        self.session.add(check); self.session.flush()
        if reviewed:
            self.session.add(ComplianceReview(evaluation_result_id=check.evaluation_result_id,
                reviewer_user_id=self.officer.user_id, decision="rejected", note="Retain original history",
                idempotency_key=f"review-{observation_id}-{version}", request_fingerprint="synthetic"))
        self.session.commit()
        return row

    def page(self, **params):
        response = self.client.get('/compliance/observations', params=params)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_empty_one_partial_full_and_large_populations(self):
        # The existing baseline fixture belongs to another work area.
        for size in (0, 1, 24, 25, 150, 350):
            with self.subTest(size=size):
                area = f"size-{size}"
                for index in range(size):
                    self.session.add(Observation(observation_id=f"{area}-{index:04}", source="synthetic",
                        observed_at=datetime(2026, 12, 1, tzinfo=timezone.utc), work_area=area))
                self.session.commit()
                ids = []
                for offset in range(0, max(size, 1), 25):
                    page = self.page(work_area=area, offset=offset, limit=25)
                    self.assertEqual(page['total'], size)
                    self.assertLessEqual(len(page['items']), 25)
                    ids.extend(item['observation']['observation_id'] for item in page['items'])
                self.assertEqual(len(set(ids)), size)
                self.assertEqual(ids, sorted(ids, reverse=True))
                self.assertEqual(self.page(work_area=area, offset=size)['items'], [])

    def test_exact_lookup_beyond_initial_100_and_250(self):
        self.populate(350)
        first = self.page()['items']
        self.assertNotIn('queue-0000', [item['observation']['observation_id'] for item in first])
        page = self.page(observation_id='queue-0000')
        self.assertEqual(page['total'], 1)
        self.assertEqual(page['items'][0]['observation']['observation_id'], 'queue-0000')
        self.assertEqual(self.page(observation_id='does-not-exist')['total'], 0)

    def test_latest_evaluation_controls_workflow_not_older_review(self):
        old = self.evaluation(self.observation.observation_id, version=0, reviewed=True, legacy=True)
        latest = self.evaluation(self.observation.observation_id, version=1)
        item = self.page()['items'][0]
        self.assertEqual(item['latest_evaluation']['evaluation_id'], str(latest.evaluation_id))
        self.assertEqual(item['workflow_status'], 'evaluated')
        self.assertEqual(self.page(workflow='reviewed')['total'], 0)
        self.assertEqual(self.page(workflow='evaluated')['total'], 1)
        self.session.refresh(old)
        self.assertEqual(old.event_snapshot, {'original': 'preserve'})

    def test_legacy_metadata_is_not_reinterpreted_and_history_not_downloaded(self):
        self.evaluation(self.observation.observation_id, legacy=True, reviewed=True)
        page = self.page(workflow='reviewed')
        self.assertEqual(page['total'], 1)
        self.assertEqual(page['items'][0]['latest_evaluation']['policy_version'], 'legacy-12-rule')
        self.assertNotIn('review_history', str(page))
        self.assertNotIn('UNCERTAIN', str(page))
        self.assertNotIn('Retain original history', str(page))
        self.assertEqual(self.page(workflow='not_checked')['total'], 0)

    def test_missing_evaluation_is_not_checked_and_pending_risk_is_preserved(self):
        item = self.page()['items'][0]
        self.assertIsNone(item['latest_evaluation'])
        self.assertEqual(item['workflow_status'], 'not_checked')
        self.assertEqual(item['observation']['overall_risk_status'], 'incomplete')
        self.assertIsNone(item['observation']['overall_risk_band'])

    def test_filters_apply_before_pagination_and_use_observation_dates(self):
        self.populate(150)
        data = self.page(work_area='North', limit=25, offset=25,
                         start='2026-12-01T00:00:00Z', end='2026-12-02T00:00:00Z')
        self.assertEqual(data['total'], 75)
        self.assertEqual(len(data['items']), 25)
        self.assertTrue(all(item['observation']['work_area'] == 'North' for item in data['items']))
        self.assertEqual(self.page(start='2026-12-02T00:00:00Z')['total'], 0)

    def test_page_hydration_query_count_is_constant_with_fresh_sessions(self):
        self.populate(350)
        def database():
            with Session(self.engine) as session:
                yield session
        app.dependency_overrides[get_db] = database
        counts = []
        for limit in (1, 25, 100):
            queries = []
            def capture(_connection, _cursor, sql, *_args):
                queries.append(sql)
            event.listen(self.engine, 'before_cursor_execute', capture)
            try:
                page = self.page(limit=limit)
                self.assertEqual(len(page['items']), limit)
                self.assertEqual(page['total'], 351)
            finally:
                event.remove(self.engine, 'before_cursor_execute', capture)
            counts.append(len(queries))
            self.assertTrue(all(query.lstrip().upper().startswith('SELECT') for query in queries))
            self.assertFalse(any('compliance_reviews.note' in query for query in queries))
        self.assertEqual(counts, [4, 4, 4])

    def test_authorization_and_invalid_parameters(self):
        self.current_user = self.admin
        self.assertEqual(self.client.get('/compliance/observations').status_code, 200)
        self.current_user = UserAccount(user_id='ordinary', email='ordinary@example.invalid', role='user', password_hash='unused')
        self.assertEqual(self.client.get('/compliance/observations').status_code, 403)
        app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.client.get('/compliance/observations').status_code, 401)
        app.dependency_overrides[get_current_user] = lambda: self.officer
        for params in ({'limit':101}, {'offset':-1}, {'workflow':'COMPLIANT'}, {'start':'2026-12-01T00:00:00'},
                       {'start':'2026-12-02T00:00:00Z','end':'2026-12-01T00:00:00Z'}):
            self.assertEqual(self.client.get('/compliance/observations', params=params).status_code, 422)

    def test_failure_is_unavailable_not_not_checked(self):
        with patch.object(self.session, 'execute', side_effect=OperationalError('fixture', {}, Exception('synthetic'))):
            self.assertEqual(self.client.get('/compliance/observations').status_code, 500)
        app.dependency_overrides[get_db] = lambda: None
        self.assertEqual(self.client.get('/compliance/observations').status_code, 503)
