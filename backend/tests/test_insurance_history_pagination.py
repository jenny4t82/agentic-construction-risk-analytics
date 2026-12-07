"""Explicit opt-in history contracts; only the inspected in-memory SQLite fixture."""

import unittest
from uuid import uuid4

from sqlalchemy import event

from backend.tests import test_insurance_persistence as fixtures


class InsuranceHistoryPaginationTests(unittest.TestCase):
    setUp = fixtures.InsurancePersistenceApiTests.setUp
    tearDown = fixtures.InsurancePersistenceApiTests.tearDown
    _draft_body = fixtures.InsurancePersistenceApiTests._draft_body
    _create_draft = fixtures.InsurancePersistenceApiTests._create_draft
    observation_id = fixtures.InsurancePersistenceApiTests.observation_id
    incident_id = "synthetic-incident-001"

    def path(self, collection):
        return f"/insurance/incidents/{self.incident_id}/{collection}"

    def get_page(self, collection, **params):
        response = self.client.get(self.path(collection), params=params)
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(set(result), {"items", "limit", "has_more", "next_before"})
        return result

    def populate(self, count=25):
        self._create_draft()
        for number in range(2, count + 1):
            response = self.client.put(f"/insurance/incidents/{self.incident_id}/draft", json={
                "expected_revision": number - 1,
                "idempotency_key": f"pagination-revision-{number}",
                "observation_id": self.observation_id,
                "financials": {"currency": "USD"},
                "severity_evidence": [],
            })
            self.assertEqual(response.status_code, 200, response.text)
        self.saved = []
        for number in range(1, count + 1):
            response = self.client.post(self.path("assessments"), json={
                "expected_draft_revision": count,
                "idempotency_key": f"pagination-assessment-{number}",
            })
            self.assertEqual(response.status_code, 201, response.text)
            self.saved.append(response.json())

    def review(self, assessment, number):
        response = self.client.post(f"/insurance/assessments/{assessment['assessment_id']}/reviews", json={
            "decision": "reviewed", "note": f"Synthetic review {number}",
            "idempotency_key": f"pagination-review-{number}",
        })
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_legacy_shapes_order_and_complete_nested_data(self):
        self.populate(3)
        review = self.review(self.saved[0], 1)
        for collection, key in [("draft-revisions", "revision_number"), ("assessments", "assessment_version")]:
            result = self.client.get(self.path(collection)).json()
            self.assertEqual(set(result), {"items", "total"})
            self.assertEqual(result["total"], 3)
            self.assertEqual([item[key] for item in result["items"]], [1, 2, 3])
        item = result["items"][0]
        for field in ("input_snapshot", "report_snapshot", "source_references"):
            self.assertEqual(item[field], self.saved[0][field])
        self.assertEqual(item["review_history"], [review])

    def test_latest_first_strict_older_pages_and_refresh(self):
        self.populate()
        for collection, key in [("draft-revisions", "revision_number"), ("assessments", "assessment_version")]:
            first = self.get_page(collection, limit=20)
            self.assertEqual([item[key] for item in first["items"]], list(range(25, 5, -1)))
            self.assertTrue(first["has_more"])
            self.assertEqual(first["next_before"], 6)
            second = self.get_page(collection, limit=20, before=first["next_before"])
            self.assertEqual([item[key] for item in second["items"]], [5, 4, 3, 2, 1])
            self.assertFalse(second["has_more"])
            self.assertIsNone(second["next_before"])
            ids = [item[key] for item in first["items"] + second["items"]]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertEqual(first, self.get_page(collection, limit=20))

    def test_before_only_uses_default_twenty_and_empty_tail(self):
        self.populate()
        for collection in ("draft-revisions", "assessments"):
            page = self.get_page(collection, before=26)
            self.assertEqual(page["limit"], 20)
            self.assertEqual(len(page["items"]), 20)
            self.assertTrue(page["has_more"])
            tail = self.get_page(collection, before=1)
            self.assertEqual(tail, {"items": [], "limit": 20, "has_more": False, "next_before": None})

    def test_empty_and_exact_boundary(self):
        self._create_draft()
        self.assertEqual(self.get_page("assessments", limit=1), {
            "items": [], "limit": 1, "has_more": False, "next_before": None,
        })
        # Empty revision page on an existing authorized incident, without mutating history.
        self.assertEqual(self.get_page("draft-revisions", limit=1, before=1)["items"], [])
        page = self.get_page("draft-revisions", limit=1)
        self.assertEqual(len(page["items"]), 1)
        self.assertFalse(page["has_more"])
        self.assertIsNone(page["next_before"])
        self.assertEqual(self.get_page("draft-revisions", limit=100)["limit"], 100)

    def test_invalid_limits_and_before_are_rejected(self):
        self._create_draft()
        for collection in ("draft-revisions", "assessments"):
            for value in ("0", "-1", "101", "1.5", "no", ""):
                with self.subTest(collection=collection, limit=value):
                    self.assertEqual(self.client.get(self.path(collection), params={"limit": value}).status_code, 422)
            for value in ("0", "-1", "1.5", "no", "", "2147483648"):
                with self.subTest(collection=collection, before=value):
                    self.assertEqual(self.client.get(self.path(collection), params={"before": value}).status_code, 422)

    def test_summary_projection_counts_and_complete_detail_reviews(self):
        self.populate(3)
        first_review = self.review(self.saved[2], 1)
        second_review = self.review(self.saved[2], 2)
        self.review(self.saved[0], 3)
        statements = []

        def capture(_connection, _cursor, statement, parameters, _context, _many):
            statements.append((statement, parameters))

        event.listen(self.engine, "before_cursor_execute", capture)
        try:
            page = self.get_page("assessments", limit=2)
        finally:
            event.remove(self.engine, "before_cursor_execute", capture)
        expected_fields = {
            "assessment_id", "incident_id", "assessment_version", "draft_revision_number",
            "observation_id", "compliance_evaluation_id", "report_schema_version",
            "severity_rule_version", "exposure_rule_version", "created_by_user_id", "created_at", "review_count",
        }
        self.assertEqual([item["review_count"] for item in page["items"]], [2, 0])
        for item in page["items"]:
            self.assertEqual(set(item), expected_fields)
            saved = self.saved[item["assessment_version"] - 1]
            for field in expected_fields - {"review_count"}:
                self.assertEqual(item[field], saved[field])
        history_sql = [pair for pair in statements if "FROM insurance_assessment_snapshots" in pair[0]]
        self.assertEqual(len(history_sql), 1)
        sql, params = history_sql[0]
        self.assertIn("LIMIT", sql.upper())
        self.assertEqual(params[-2], 3)  # SQLite renders LIMIT ? OFFSET ? (zero offset).
        for field in ("input_snapshot", "report_snapshot", "source_references"):
            self.assertNotIn(field, sql)
        review_sql = [pair for pair in statements if "FROM insurance_human_reviews" in pair[0]]
        self.assertEqual(len(review_sql), 1)  # One grouped query, not N+1 or full reviews.
        self.assertIn("GROUP BY", review_sql[0][0])
        self.assertEqual(len(review_sql[0][1]), 2)  # Returned page only, not lookahead.
        self.assertNotIn(".note", review_sql[0][0])
        response = self.client.get(f"/insurance/assessments/{self.saved[2]['assessment_id']}")
        detail = response.json()
        self.assertEqual(response.status_code, 200)
        for field in ("input_snapshot", "report_snapshot", "source_references"):
            self.assertEqual(detail[field], self.saved[2][field])
        self.assertEqual(detail["review_history"], [first_review, second_review])
        reviews = self.client.get(f"/insurance/assessments/{detail['assessment_id']}/reviews").json()
        self.assertEqual(reviews, {"items": [first_review, second_review], "total": 2})
        # Historical detail remains addressable even when not present on the latest page.
        self.assertEqual(self.client.get(f"/insurance/assessments/{self.saved[0]['assessment_id']}").json()["report_snapshot"], self.saved[0]["report_snapshot"])

    def test_revision_sql_limit_and_payload_compatibility(self):
        self.populate(3)
        legacy = self.client.get(self.path("draft-revisions")).json()["items"]
        statements = []

        def capture(_connection, _cursor, statement, parameters, _context, _many):
            if "FROM insurance_incident_draft_revisions" in statement:
                statements.append((statement, parameters))

        event.listen(self.engine, "before_cursor_execute", capture)
        try:
            page = self.get_page("draft-revisions", limit=1, before=3)
        finally:
            event.remove(self.engine, "before_cursor_execute", capture)
        self.assertEqual(page["items"], [legacy[1]])
        self.assertEqual(len(statements), 1)
        self.assertIn("LIMIT", statements[0][0].upper())
        self.assertIn("revision_number <", statements[0][0])
        self.assertEqual(statements[0][1][-2], 2)

    def test_new_appends_do_not_shift_older_page(self):
        self.populate(3)
        for collection, key in [("draft-revisions", "revision_number"), ("assessments", "assessment_version")]:
            first = self.get_page(collection, limit=2)
            if collection == "draft-revisions":
                response = self.client.put(f"/insurance/incidents/{self.incident_id}/draft", json={
                    "expected_revision": 3, "idempotency_key": "append-revision-4",
                    "financials": {"currency": "USD"}, "severity_evidence": [],
                })
            else:
                response = self.client.post(self.path(collection), json={
                    "expected_draft_revision": 4, "idempotency_key": "append-assessment-4",
                })
            self.assertIn(response.status_code, (200, 201), response.text)
            older = self.get_page(collection, limit=2, before=first["next_before"])
            self.assertEqual([item[key] for item in older["items"]], [1])
            self.assertEqual(self.get_page(collection, limit=2)["items"][0][key], 4)

    def test_parent_scoping_roles_admin_and_direct_id(self):
        self.populate(2)
        other = fixtures.UserAccount(user_id="pagination-other", email="pagination-other@test.invalid",
                                     password_hash="unused", role="safety_officer", is_active=True)
        self.session.add(other)
        self.session.commit()
        self.actor = other
        for collection in ("draft-revisions", "assessments"):
            for params in ({}, {"limit": 1}, {"before": 2}):
                self.assertEqual(self.client.get(self.path(collection), params=params).status_code, 403)
        assessment_path = f"/insurance/assessments/{self.saved[0]['assessment_id']}"
        self.assertEqual(self.client.get(assessment_path).status_code, 403)
        self.assertEqual(self.client.get(assessment_path + "/reviews").status_code, 403)
        self.actor = self.regular
        for collection in ("draft-revisions", "assessments"):
            self.assertEqual(self.client.get(self.path(collection), params={"limit": 1}).status_code, 403)
        self.actor = other
        other.role = "admin"
        for collection in ("draft-revisions", "assessments"):
            self.assertEqual(len(self.get_page(collection, limit=1)["items"]), 1)
        self.actor = self.officer
        # A different authorized parent has separate histories, regardless of before.
        response = self.client.post("/insurance/incidents", json=self._draft_body(
            incident_id="pagination-separate", idempotency_key="pagination-separate-create"))
        self.assertEqual(response.status_code, 201, response.text)
        self.incident_id = "pagination-separate"
        self.assertEqual(self.get_page("assessments", before=999)["items"], [])
        self.assertEqual([item["revision_number"] for item in self.get_page("draft-revisions", before=999)["items"]], [1])
        self.incident_id = "missing"
        for collection in ("draft-revisions", "assessments"):
            self.assertEqual(self.client.get(self.path(collection), params={"limit": 1}).status_code, 404)
        self.assertEqual(self.client.get(f"/insurance/assessments/{uuid4()}").status_code, 404)

    def test_authentication_still_required(self):
        self._create_draft()
        fixtures.app.dependency_overrides.pop(fixtures.get_current_user)
        for collection in ("draft-revisions", "assessments"):
            self.assertEqual(self.client.get(self.path(collection), params={"limit": 20}).status_code, 401)
