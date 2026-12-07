"""Synthetic read failures, never real credentials or protected databases."""
import logging
import unittest
from unittest.mock import patch
from sqlalchemy import event
from sqlalchemy.exc import OperationalError, ProgrammingError
from fastapi import HTTPException
from backend.tests import test_reporting_agent_r002 as report_fixtures
from app.retrieval_errors import insurance_read_boundary, retrieval_error
from app import reporting_api


class SyntheticDriverError(Exception):
    sqlstate = "42P01"


def missing_schema():
    return ProgrammingError("PRIVATE-SQL-SENTINEL", {"private": "PRIVATE-PARAM-SENTINEL"},
                            SyntheticDriverError("PRIVATE-DRIVER-SENTINEL"))


class RetrievalBoundaryTests(unittest.TestCase):
    def test_categories_and_safe_log_context(self):
        for state, status, code in [("42P01", 503, "schema_unavailable"),
                                    ("42703", 503, "schema_unavailable"),
                                    ("08006", 503, "persistence_unavailable"),
                                    ("42601", 500, "retrieval_failed")]:
            error = missing_schema()
            error.orig.sqlstate = state
            logger = logging.getLogger("synthetic-retrieval")
            with self.assertLogs(logger, level="ERROR") as logs:
                result = retrieval_error(error, operation="synthetic_read", logger=logger)
            self.assertEqual((result.status_code, result.detail["code"]), (status, code))
            self.assertIn(state, str(logs.output))
            self.assertNotIn("PRIVATE", str(logs.output) + str(result.detail))

    def test_connectivity_and_serialization_never_become_empty_success(self):
        @insurance_read_boundary
        def read():
            return {"bad": float("nan")}
        with self.assertRaises(HTTPException) as caught:
            read()
        self.assertEqual(caught.exception.status_code, 500)
        self.assertEqual(caught.exception.detail["code"], "response_unavailable")
        error = OperationalError("PRIVATE", {}, Exception("PRIVATE"))
        self.assertEqual(retrieval_error(error, operation="read", logger=logging.getLogger(__name__)).status_code, 503)

    def test_http_authorization_and_not_found_preserved(self):
        for status in (401, 403, 404, 409):
            @insurance_read_boundary
            def read():
                raise HTTPException(status, detail="synthetic")
            with self.assertRaises(HTTPException) as caught:
                read()
            self.assertEqual(caught.exception.status_code, status)


class RetrievalApiTests(unittest.TestCase):
    setUp = report_fixtures.ConsolidatedReportingTests.setUp
    tearDown = report_fixtures.ConsolidatedReportingTests.tearDown
    observation_id = report_fixtures.ConsolidatedReportingTests.observation_id
    preview = report_fixtures.ConsolidatedReportingTests.preview
    download = report_fixtures.ConsolidatedReportingTests.download
    _counts = report_fixtures.ConsolidatedReportingTests._counts

    def test_empty_is_distinct_from_missing_schema_across_insurance_reads(self):
        response = self.client.get('/insurance/incidents')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['items'], [])
        paths = ['/insurance/analytics', '/insurance/incidents', '/insurance/incidents/absent',
                 '/insurance/incidents/absent/draft-revisions', '/insurance/incidents/absent/assessments',
                 '/insurance/assessments/00000000-0000-0000-0000-000000000001',
                 '/insurance/assessments/00000000-0000-0000-0000-000000000001/reviews']
        for path in paths:
            with self.subTest(path=path), patch.object(self.session, 'execute', side_effect=missing_schema()):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json()['detail']['code'], 'schema_unavailable')
                self.assertNotIn('PRIVATE', response.text)

    def test_observation_report_and_download_only_query_scoped_insurance(self):
        before = self._counts()
        def reject_insurance(_conn, _cursor, statement, _params, _context, _many):
            if 'FROM insurance_incident_drafts' in statement:
                self.assertIn('insurance_incident_drafts.observation_id =', statement)
                self.assertIn('insurance_incident_drafts.created_by_user_id =', statement)
        event.listen(self.engine, 'before_cursor_execute', reject_insurance)
        try:
            response = self.preview()
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['insurance']['availability'], 'not_included')
            pdf = self.download(response.json())
            self.assertEqual(pdf.status_code, 200)
            self.assertTrue(pdf.content.startswith(b'%PDF-'))
        finally:
            event.remove(self.engine, 'before_cursor_execute', reject_insurance)
        self.assertEqual(self._counts(), before)

    def test_incident_report_missing_schema_is_not_missing_record(self):
        selection = {'kind': 'incident', 'incident_id': 'absent'}
        self.assertEqual(self.preview(selection).status_code, 404)
        with patch.object(reporting_api, 'load_authorized_report', side_effect=missing_schema()):
            response = self.preview(selection)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['detail']['code'], 'schema_unavailable')
        self.assertNotIn('PRIVATE', response.text)
