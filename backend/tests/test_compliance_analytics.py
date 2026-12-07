"""Analytics tests reuse the verified in-memory SQLite fixture, never an application DB."""
import os
os.environ['DATABASE_URL'] = ''
os.environ['TEST_DATABASE_URL'] = ''
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from sqlalchemy.exc import OperationalError
from sqlalchemy import event
from backend.tests import test_compliance_persistence as fixtures
from app.compliance import AUTOMATIC_PPE_RULE_VERSION
from app.compliance_reviews import INSPECTION_NOTE_PREFIX
from app.db_models import ComplianceEvaluation, ComplianceEvaluationResult, ComplianceReview, Observation
from app.compliance_analytics import compliance_analytics
from app.compliance_catalogue import compliance_statistics
from app.main import app
from app.database import get_db
import json


class StatisticsTests(unittest.TestCase):
    def test_all_exclusions_and_exact_denominators(self):
        checks = [('verified_applicable', 'COMPLIANT'), ('verified_applicable', 'NON_COMPLIANT'),
                  ('verified_applicable', 'UNCERTAIN'), ('verified_applicable', 'NOT_CHECKED'),
                  ('not_applicable', 'COMPLIANT'), ('unknown', 'COMPLIANT')]
        stats = compliance_statistics(iter(checks))
        self.assertEqual(stats['compliance_rate'], 50)
        self.assertEqual(stats['verification_coverage'], 50)
        self.assertEqual(stats['resolved_applicable'], 2)
        self.assertEqual(stats['awaiting_assessment'], 2)
        self.assertEqual(stats['outcomes'], dict(COMPLIANT=1, NON_COMPLIANT=1, UNCERTAIN=2, NOT_CHECKED=1))
        self.assertEqual(stats['applicability'], dict(verified_applicable=4, not_applicable=1, unverified=1))

    def test_unresolved_workload_is_not_zero_percent_compliance(self):
        stats = compliance_statistics([('unknown', 'UNCERTAIN')] * 516)
        self.assertEqual(stats['outcomes']['UNCERTAIN'], 516)
        self.assertIsNone(stats['compliance_rate'])
        self.assertIsNone(stats['verification_coverage'])
        unresolved = compliance_statistics([('verified_applicable', 'NOT_CHECKED')])
        self.assertIsNone(unresolved['compliance_rate'])
        self.assertEqual(unresolved['verification_coverage'], 0)
        self.assertEqual(compliance_statistics([('verified_applicable', 'NON_COMPLIANT')])['compliance_rate'], 0)


class AnalyticsTests(unittest.TestCase):
    setUp = fixtures.CompliancePersistenceTests.setUp
    tearDown = fixtures.CompliancePersistenceTests.tearDown

    def evaluation(self, outcomes=('UNCERTAIN',), *, old=False, observation=None, days=0, applicability='verified_applicable'):
        row = ComplianceEvaluation(observation_id=(observation or self.observation).observation_id,
            work_area='North Tower', policy_version='legacy' if old else AUTOMATIC_PPE_RULE_VERSION,
            evaluation_status='needs_review', idempotency_key=f'e-{len(self.session.new)}-{id(outcomes)}-{days}',
            request_fingerprint='fixture', created_by_user_id=self.officer.user_id,
            evaluated_at=datetime(2026, 11, 20, 12, tzinfo=timezone.utc) + timedelta(days=days), event_snapshot={})
        self.session.add(row); self.session.flush()
        checks = []
        for index, outcome in enumerate(outcomes):
            rule = ['C001', 'C003', 'C004'][index] if index < 3 else f'C{index+2:03}'
            check = ComplianceEvaluationResult(evaluation_id=row.evaluation_id, rule_id=rule,
                policy_version='legacy' if old else AUTOMATIC_PPE_RULE_VERSION, check_id=str(index),
                result={'COMPLIANT':'Pass', 'NON_COMPLIANT':'Violation'}.get(outcome, 'Needs Review'),
                review_required=outcome != 'COMPLIANT', snapshot={'outcome':outcome, 'applicability':applicability})
            self.session.add(check); checks.append(check)
        self.session.commit()
        return row, checks

    def review(self, check, decision='more_evidence', *, inspection=None, seconds=0, note='Plain note'):
        if inspection:
            note = INSPECTION_NOTE_PREFIX + json.dumps({'kind':'positive_inspection','inspection_result':inspection})
        row = ComplianceReview(evaluation_result_id=check.evaluation_result_id, reviewer_user_id=self.officer.user_id,
            decision=decision, note=note, evidence_reference='inspection:fixture',
            idempotency_key=f'r-{check.evaluation_result_id}-{seconds}', request_fingerprint='fixture',
            created_at=datetime(2026,11,21,tzinfo=timezone.utc)+timedelta(seconds=seconds))
        self.session.add(row); self.session.commit()

    def analytics(self, **params):
        response = self.client.get('/compliance/analytics', params=params)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_empty_and_not_checked(self):
        data = self.analytics()
        self.assertEqual(data['observations']['not_checked'], 1)
        self.assertIsNone(data['compliance_rate'])
        self.assertEqual(data['compliance_rate_denominator'], 0)
        self.assertEqual(self.analytics(work_area='Absent')['observations']['total'], 0)

    def test_latest_versions_only_and_three_rules(self):
        self.evaluation(('NON_COMPLIANT',), days=-1)
        self.evaluation(('COMPLIANT','NON_COMPLIANT','UNCERTAIN'))
        data = self.analytics()
        self.assertEqual(data['evaluations']['latest'], 1)
        self.assertEqual(data['supported_outcomes'], dict(COMPLIANT=1, NON_COMPLIANT=1, UNCERTAIN=1))
        self.assertEqual(data['compliance_rate'], 50)
        self.assertEqual(data['supported_results']['total'], 3)
        self.assertEqual(data['rules']['C004']['UNCERTAIN'], 1)

    def test_positive_inspection_preserves_automated_snapshot(self):
        _, checks = self.evaluation()
        original = dict(checks[0].snapshot)
        self.review(checks[0], inspection='confirmed_present')
        data = self.analytics()
        self.assertEqual(data['applicable_outcomes']['COMPLIANT'], 1)
        self.assertEqual(data['supported_results']['unresolved'], 0)
        self.session.refresh(checks[0]); self.assertEqual(checks[0].snapshot, original)

    def test_latest_review_and_partial_review(self):
        _, checks = self.evaluation(('UNCERTAIN','NON_COMPLIANT','UNCERTAIN'))
        self.review(checks[0], inspection='confirmed_present')
        self.review(checks[0], 'rejected', seconds=1)
        self.review(checks[1], 'approved')
        data = self.analytics()
        self.assertEqual(data['supported_outcomes'], dict(COMPLIANT=0, NON_COMPLIANT=1, UNCERTAIN=2))
        self.assertEqual(data['evaluations']['with_review_history'], 1)
        self.assertEqual(data['supported_results']['with_review_history'], 2)
        self.assertEqual(data['supported_results']['unresolved'], 2)

    def test_legacy_twelve_rules_not_fabricated(self):
        self.evaluation(tuple('UNCERTAIN' for _ in range(12)), old=True)
        data = self.analytics()
        self.assertEqual(data['observations']['legacy_only'], 1)
        self.assertEqual(data['supported_results']['unsupported'], 12)
        self.assertEqual(data['supported_results']['total'], 0)
        self.assertEqual(data['observations']['not_checked'], 0)

    def test_unknown_applicability_excluded_from_rate(self):
        _, checks = self.evaluation(applicability='unknown')
        self.review(checks[0], inspection='confirmed_present')
        data = self.analytics()
        self.assertEqual(data['supported_outcomes']['UNCERTAIN'], 1)
        self.assertEqual(data['supported_results']['unknown_applicability'], 1)
        self.assertIsNone(data['compliance_rate'])

    def test_missing_snapshot_unavailable_not_unchecked(self):
        _, checks = self.evaluation()
        checks[0].snapshot = {}; self.session.commit()
        data = self.analytics()
        self.assertEqual(data['observations']['unavailable'], 1)
        self.assertEqual(data['observations']['not_checked'], 0)
        self.assertEqual(data['supported_results']['unavailable'], 1)

    def test_non_applicable_excluded(self):
        self.evaluation(applicability='not_applicable')
        data = self.analytics()
        self.assertEqual(data['supported_results']['not_applicable'], 1)
        self.assertEqual(sum(data['supported_outcomes'].values()), 0)
        self.assertIsNone(data['compliance_rate'])

    def test_over_100_and_single_statement_no_pagination(self):
        for index in range(125):
            self.session.add(Observation(observation_id=f'extra-{index}', source='fixture',
                work_area='South', observed_at=datetime(2026,11,22,tzinfo=timezone.utc),raw_metadata={}))
        self.session.commit()
        statements = []
        def record(*args): statements.append(args[2])
        event.listen(self.engine, 'before_cursor_execute', record)
        try: data = compliance_analytics(self.session)
        finally: event.remove(self.engine, 'before_cursor_execute', record)
        self.assertEqual(data['observations']['total'], 126)
        self.assertEqual(len(statements), 1)
        self.assertEqual(self.analytics(limit=1)['observations']['total'], 126)

    def test_filters_observation_timestamp_not_evaluation_date(self):
        self.evaluation(days=10)
        self.assertEqual(self.analytics(work_area='North Tower', start='2026-11-20T10:00:00Z', end='2026-11-21T00:00:00Z')['evaluations']['latest'], 1)
        self.assertEqual(self.analytics(end='2026-11-20T10:00:00Z')['observations']['total'], 0)
        self.assertEqual(self.analytics(work_area='South')['observations']['total'], 0)
        self.assertEqual(self.client.get('/compliance/analytics?start=2026-11-20').status_code, 422)
        self.assertEqual(self.client.get('/compliance/analytics?start=2026-11-21T00:00:00Z&end=2026-11-20T00:00:00Z').status_code, 422)

    def test_permissions_and_no_database(self):
        self.current_user = self.admin; self.assertEqual(self.client.get('/compliance/analytics').status_code,200)
        self.current_user = self.officer; self.current_user.role = 'user'
        self.assertEqual(self.client.get('/compliance/analytics').status_code,403)
        self.current_user.role = 'safety_officer'
        app.dependency_overrides[get_db] = lambda: None
        self.assertEqual(self.client.get('/compliance/analytics').status_code,503)
        from app.auth import get_current_user
        app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.client.get('/compliance/analytics').status_code,401)

    def test_lookup_failure_is_error_not_not_checked(self):
        with patch('app.main.compliance_analytics', side_effect=OperationalError('fixture',{},Exception())):
            response = self.client.get('/compliance/analytics')
        self.assertEqual(response.status_code,500)
        self.assertNotIn('not_checked',response.text)

    def test_malformed_tagged_note_and_plain_legacy_note(self):
        _, checks = self.evaluation(('NON_COMPLIANT',))
        self.review(checks[0], 'rejected', note=INSPECTION_NOTE_PREFIX+'{invalid')
        self.assertEqual(self.analytics()['supported_outcomes']['UNCERTAIN'],1)
        self.review(checks[0], 'approved', seconds=1, note='Verified violation')
        self.assertEqual(self.analytics()['supported_outcomes']['NON_COMPLIANT'],1)

    def test_existing_overview_contract_unchanged(self):
        self.evaluation()
        before = self.client.get('/compliance/overview').json()
        self.analytics()
        self.assertEqual(self.client.get('/compliance/overview').json(), before)

    def test_evaluation_without_results_is_unavailable(self):
        self.evaluation(())
        data = self.analytics()
        self.assertEqual(data['observations']['unavailable'],1)
        self.assertEqual(data['observations']['not_checked'],0)

    def test_old_evaluation_reviews_do_not_inflate_current_coverage(self):
        _, old = self.evaluation(('UNCERTAIN',), days=-1)
        self.review(old[0], inspection='confirmed_present')
        self.evaluation(('UNCERTAIN',), days=1)
        data = self.analytics()
        self.assertEqual(data['evaluations']['with_review_history'], 0)
        self.assertEqual(data['supported_outcomes']['UNCERTAIN'], 1)

    def test_missing_affirmative_evidence_cannot_pass(self):
        _, checks = self.evaluation()
        self.review(checks[0], inspection='confirmed_present')
        review = self.session.query(ComplianceReview).one()
        review.evidence_reference = None
        self.session.commit()
        data = self.analytics()
        self.assertEqual(data['supported_outcomes']['COMPLIANT'], 0)
        self.assertEqual(data['supported_results']['unresolved'], 1)

    def test_rule_results_are_not_observation_counts(self):
        other = Observation(observation_id='second', source='fixture', work_area='South',
                            observed_at=datetime(2026,11,22,tzinfo=timezone.utc), raw_metadata={})
        self.session.add(other); self.session.commit()
        self.evaluation(('COMPLIANT','COMPLIANT','COMPLIANT'))
        self.evaluation(('NON_COMPLIANT',), observation=other, days=1)
        data = self.analytics()
        self.assertEqual(data['observations']['total'], 2)
        self.assertEqual(data['evaluations']['latest'], 2)
        self.assertEqual(data['supported_results']['total'], 4)
        self.assertEqual(data['compliance_rate'], 75)

    def test_latest_timestamp_tie_uses_id_not_query_order(self):
        first, _ = self.evaluation(('COMPLIANT',), days=0)
        second, _ = self.evaluation(('NON_COMPLIANT',), days=1)
        second.evaluated_at = first.evaluated_at
        self.session.commit()
        expected = 'COMPLIANT' if first.evaluation_id > second.evaluation_id else 'NON_COMPLIANT'
        self.assertEqual(self.analytics()['supported_outcomes'][expected], 1)

if __name__ == '__main__': unittest.main()
