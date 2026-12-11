"""Admin users API: admin-only, read-only, never returns password hashes or tokens. No PostgreSQL needed."""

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
from app.db_models import Base, UserAccount
from app.main import app

PASSWORD = "correct horse battery staple"
ROW_KEYS = {"user_id", "email", "role", "is_active", "created_at"}


class AdminUsersApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.secret = patch.dict(os.environ, {"SAFESITE_JWT_SECRET": "test-secret-" * 4})
        self.secret.start()
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine, tables=[UserAccount.__table__])
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)

        def test_db():
            with self.session_factory.begin() as session:
                yield session

        app.dependency_overrides[get_db] = test_db
        self.client = TestClient(app)
        self._account("worker@example.com", "user")
        self._account("second.worker@example.com", "user")
        self._account("officer@example.com", "safety_officer")
        self._account("admin@example.com", "admin")
        self._account("former@example.com", "user", active=False)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.secret.stop()

    def _account(self, email: str, role: str, active: bool = True) -> str:
        with self.session_factory.begin() as session:
            account = UserAccount(email=email, role=role, password_hash=hash_password(PASSWORD), is_active=active)
            session.add(account)
            session.flush()
            return account.user_id

    def _headers(self, email: str) -> dict:
        response = self.client.post("/auth/login", json={"email": email, "password": PASSWORD})
        self.assertEqual(response.status_code, 200, response.text)
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def _snapshot(self) -> list[tuple]:
        with self.session_factory() as session:
            return [
                (u.user_id, u.email, u.password_hash, u.role, u.is_active, u.created_at)
                for u in session.scalars(select(UserAccount).order_by(UserAccount.user_id))
            ]

    def test_admin_gets_counts_for_every_role_and_all_accounts(self) -> None:
        response = self.client.get("/admin/users", headers=self._headers("admin@example.com"))
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["total"], 5)
        self.assertEqual(body["active"], 4)
        self.assertEqual(body["inactive"], 1)
        self.assertEqual(body["by_role"], {"user": 3, "safety_officer": 1, "admin": 1})
        self.assertEqual(len(body["users"]), 5)

    def test_role_with_no_accounts_is_reported_as_zero(self) -> None:
        with self.session_factory.begin() as session:
            for account in session.scalars(select(UserAccount).where(UserAccount.role == "safety_officer")):
                session.delete(account)
        body = self.client.get("/admin/users", headers=self._headers("admin@example.com")).json()
        self.assertEqual(body["by_role"]["safety_officer"], 0)

    def test_deactivated_accounts_are_listed_and_counted_as_inactive(self) -> None:
        body = self.client.get("/admin/users", headers=self._headers("admin@example.com")).json()
        former = next(row for row in body["users"] if row["email"] == "former@example.com")
        self.assertFalse(former["is_active"])
        self.assertTrue(all(row["is_active"] for row in body["users"] if row["email"] != "former@example.com"))

    def test_rows_never_contain_password_hashes_or_tokens(self) -> None:
        headers = self._headers("admin@example.com")
        response = self.client.get("/admin/users", headers=headers)
        body = response.json()
        self.assertEqual(set(body), {"total", "active", "inactive", "by_role", "users"})
        for row in body["users"]:
            self.assertEqual(set(row), ROW_KEYS)
            self.assertIsNotNone(row["created_at"])
        text = response.text
        self.assertNotIn("password", text.lower())
        self.assertNotIn("scrypt$", text)
        self.assertNotIn("token", text.lower())
        self.assertNotIn(headers["Authorization"].split(" ", 1)[1], text)
        for stored in self._snapshot():
            self.assertNotIn(stored[2], text)

    def test_search_filters_rows_by_email_but_totals_cover_everyone(self) -> None:
        headers = self._headers("admin@example.com")
        body = self.client.get("/admin/users", params={"q": "  WORKER  "}, headers=headers).json()
        self.assertEqual(sorted(row["email"] for row in body["users"]), ["second.worker@example.com", "worker@example.com"])
        self.assertEqual(body["total"], 5)
        none = self.client.get("/admin/users", params={"q": "nobody"}, headers=headers).json()
        self.assertEqual(none["users"], [])
        wildcard = self.client.get("/admin/users", params={"q": "%"}, headers=headers).json()
        self.assertEqual(wildcard["users"], [])

    def test_safety_officer_and_user_are_forbidden(self) -> None:
        for email in ("officer@example.com", "worker@example.com"):
            response = self.client.get("/admin/users", headers=self._headers(email))
            self.assertEqual(response.status_code, 403, email)
            self.assertNotIn("@example.com", response.text.replace(email, ""))

    def test_anonymous_request_is_unauthorized(self) -> None:
        self.assertEqual(self.client.get("/admin/users").status_code, 401)

    def test_listing_does_not_change_any_account(self) -> None:
        before = self._snapshot()
        self.client.get("/admin/users", headers=self._headers("admin@example.com"))
        self.client.get("/admin/users", params={"q": "worker"}, headers=self._headers("admin@example.com"))
        self.assertEqual(self._snapshot(), before)

    def test_no_write_methods_exist(self) -> None:
        headers = self._headers("admin@example.com")
        for method in ("post", "put", "patch", "delete"):
            response = getattr(self.client, method)("/admin/users", headers=headers)
            self.assertEqual(response.status_code, 405, method)


if __name__ == "__main__":
    unittest.main()
