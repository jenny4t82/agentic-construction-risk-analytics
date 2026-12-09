"""User feedback API: append-only, user id from the token, admin-only summary. No PostgreSQL needed."""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).parents[1]))
os.environ["DATABASE_URL"] = ""

from app.auth import hash_password
from app.database import get_db
from app.db_models import Base, UserAccount, UserFeedback
from app.main import app

PASSWORD = "correct horse battery staple"


class FeedbackApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.secret = patch.dict(os.environ, {"SAFESITE_JWT_SECRET": "test-secret-" * 4})
        self.secret.start()
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine, tables=[UserAccount.__table__, UserFeedback.__table__])
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)

        def test_db():
            with self.session_factory.begin() as session:
                yield session

        app.dependency_overrides[get_db] = test_db
        self.client = TestClient(app)
        self.user_id = self._account("worker@example.com", "user")
        self.admin_id = self._account("admin@example.com", "admin")
        self.officer_id = self._account("officer@example.com", "safety_officer")

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.secret.stop()

    def _account(self, email: str, role: str) -> str:
        with self.session_factory.begin() as session:
            account = UserAccount(email=email, role=role, password_hash=hash_password(PASSWORD), is_active=True)
            session.add(account)
            session.flush()
            return account.user_id

    def _headers(self, email: str) -> dict:
        response = self.client.post("/auth/login", json={"email": email, "password": PASSWORD})
        self.assertEqual(response.status_code, 200, response.text)
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def _post(self, email: str, **body):
        return self.client.post("/feedback", json=body, headers=self._headers(email))

    def test_any_logged_in_user_can_submit_and_user_id_comes_from_token(self) -> None:
        response = self._post("worker@example.com", category="satisfied", target="compliance", comment="  Clear charts.  ")
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(body["user_id"], self.user_id)
        self.assertEqual(body["comment"], "Clear charts.")
        self.assertIsNotNone(body["created_at"])

    def test_blank_comment_is_stored_as_null(self) -> None:
        response = self._post("worker@example.com", category="area_to_improve", target="insurance", comment="   ")
        self.assertEqual(response.status_code, 201, response.text)
        self.assertIsNone(response.json()["comment"])

    def test_body_cannot_set_user_id_or_unknown_fields(self) -> None:
        response = self._post("worker@example.com", category="satisfied", target="reporting", user_id=self.admin_id)
        self.assertEqual(response.status_code, 422)

    def test_invalid_category_target_and_long_comment_are_rejected(self) -> None:
        self.assertEqual(self._post("worker@example.com", category="great", target="compliance").status_code, 422)
        self.assertEqual(self._post("worker@example.com", category="satisfied", target="nowhere").status_code, 422)
        self.assertEqual(self._post("worker@example.com", category="satisfied", target="compliance", comment="x" * 501).status_code, 422)
        self.assertEqual(self._post("worker@example.com", category="satisfied", target="compliance", comment="x" * 500).status_code, 201)

    def test_every_page_name_is_accepted(self) -> None:
        pages = ("overview", "safety_agent", "observations", "cases_and_alerts", "work_areas", "recurrence",
                 "compliance", "insurance", "reporting", "profile", "settings", "admin")
        for page in pages:
            self.assertEqual(self._post("worker@example.com", category="satisfied", target=page).status_code, 201, page)
        body = self.client.get("/admin/feedback", headers=self._headers("admin@example.com")).json()
        self.assertEqual(set(body["by_target"]), set(pages))
        self.assertTrue(all(body["by_target"][page] == 1 for page in pages))

    def test_anonymous_requests_are_rejected(self) -> None:
        self.assertEqual(self.client.post("/feedback", json={"category": "satisfied", "target": "compliance"}).status_code, 401)
        self.assertEqual(self.client.get("/admin/feedback").status_code, 401)

    def test_summary_is_admin_only(self) -> None:
        self.assertEqual(self.client.get("/admin/feedback", headers=self._headers("worker@example.com")).status_code, 403)
        self.assertEqual(self.client.get("/admin/feedback", headers=self._headers("officer@example.com")).status_code, 403)
        self.assertEqual(self.client.get("/admin/feedback", headers=self._headers("admin@example.com")).status_code, 200)

    def test_empty_summary_has_zero_total_and_no_days(self) -> None:
        body = self.client.get("/admin/feedback", headers=self._headers("admin@example.com")).json()
        self.assertEqual(body["total"], 0)
        self.assertEqual(body["by_day"], [])
        self.assertEqual(body["recent"], [])

    def test_summary_counts_and_newest_first(self) -> None:
        self._post("worker@example.com", category="satisfied", target="compliance", comment="first")
        self._post("officer@example.com", category="not_satisfied", target="insurance", comment="second")
        self._post("worker@example.com", category="satisfied", target="safety_agent")
        body = self.client.get("/admin/feedback", headers=self._headers("admin@example.com")).json()
        self.assertEqual(body["total"], 3)
        self.assertEqual(body["by_category"], {"satisfied": 2, "area_to_improve": 0, "not_satisfied": 1, "problem_not_addressed": 0})
        self.assertEqual(body["by_target"]["compliance"], 1)
        self.assertEqual(body["by_target"]["safety_agent"], 1)
        self.assertEqual(sum(item["count"] for item in body["by_day"]), 3)
        ids = [item["feedback_id"] for item in body["recent"]]
        self.assertEqual(ids, sorted(ids, reverse=True))
        self.assertEqual(set(body["recent"][0]), {"feedback_id", "user_id", "category", "target", "comment", "created_at"})

    def test_no_update_or_delete_routes(self) -> None:
        # Included routers are wrapped in this FastAPI version; the OpenAPI schema lists the real routes.
        paths = app.openapi()["paths"]
        self.assertEqual(set(paths["/feedback"]), {"post"})
        self.assertEqual(set(paths["/admin/feedback"]), {"get"})
        self.assertFalse([path for path in paths if path.startswith(("/feedback/", "/admin/feedback/"))])
        with self.session_factory.begin() as session:
            self.assertEqual(session.scalar(select(UserFeedback).limit(1)), None)


if __name__ == "__main__":
    unittest.main()
