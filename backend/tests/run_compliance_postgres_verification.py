"""Explicit disposable-container verification. No application URL fallback or cleanup.

Run with the repository Python interpreter. Passwords exist only in process memory
and SQL is delivered to container psql over stdin with statement logging disabled.
The exact empty disposable container is checked before role or schema writes.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import unittest
from datetime import datetime, timezone
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
DOCKER = r"C:\Program Files\Docker\Docker\resources\bin\docker.exe"
CONTAINER = "safesite-compliance-pgtest-20261129-140834"
CONTAINER_ID = "df0acf2651fd56e555d38dbc666fe4f63a1627697acb43f800639836d1068796"
DATABASE = "safesite_compliance_test"
BOOTSTRAP = "safesite_compliance_test_role"
RUNNER = "safesite_compliance_test_runner"
REVISION = "0004_compliance_management"


def docker(*args: str, sql: str | None = None) -> str:
    result = subprocess.run([DOCKER, *args], input=sql, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError("Docker operation failed; output suppressed to protect connection details")
    return result.stdout.strip()


def bootstrap(sql: str) -> str:
    return docker("exec", "-i", CONTAINER_ID, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1",
                  "-U", BOOTSTRAP, "-d", DATABASE, sql=sql)


def preflight_container() -> str:
    identity = docker("inspect", "--format", "{{.Id}}", CONTAINER)
    if identity != CONTAINER_ID:
        raise RuntimeError("Container identity mismatch")
    if docker("inspect", "--format", "{{.Config.Image}}", CONTAINER_ID) != "postgres:16-alpine":
        raise RuntimeError("Container image mismatch")
    labels = json.loads(docker("inspect", "--format", "{{json .Config.Labels}}", CONTAINER_ID))
    ports = json.loads(docker("inspect", "--format", "{{json .NetworkSettings.Ports}}", CONTAINER_ID))
    mounts = json.loads(docker("inspect", "--format", "{{json .Mounts}}", CONTAINER_ID))
    if labels.get("purpose") != "safesite-compliance-disposable":
        raise RuntimeError("Disposable label mismatch")
    if ports != {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "55439"}]}:
        raise RuntimeError("Port binding mismatch")
    if len(mounts) != 1 or mounts[0]["Type"] != "volume" or mounts[0]["Destination"] != "/var/lib/postgresql/data":
        raise RuntimeError("Storage isolation mismatch")
    # No environment or credentials are obtained from Docker inspection.
    identity = json.loads(bootstrap("""BEGIN READ ONLY;
        SELECT json_build_object('database',current_database(),'user',current_user,
          'version',current_setting('server_version'),
          'system_identifier',(SELECT system_identifier::text FROM pg_control_system()),
          'relations',(SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
              WHERE n.nspname='public'),
          'other_schemas',(SELECT count(*) FROM pg_namespace WHERE nspname !~ '^pg_' AND nspname NOT IN ('public','information_schema')),
          'runner_exists',EXISTS(SELECT 1 FROM pg_roles WHERE rolname='safesite_compliance_test_runner'));
        COMMIT;"""))
    if identity["database"] != DATABASE or identity["user"] != BOOTSTRAP or identity["relations"] != 0 or identity["other_schemas"] != 0:
        raise RuntimeError("Database identity or empty-schema check failed")
    if identity["runner_exists"]:
        raise RuntimeError("Runner already exists; credentials are unknown; refusing to alter it")
    print(f"Verified disposable container {CONTAINER_ID}; PostgreSQL {identity['version']}; empty public schema", flush=True)
    return identity["system_identifier"]


def main() -> int:
    # Suppress application .env loading before importing any backend modules.
    os.environ["DATABASE_URL"] = ""
    os.environ["TEST_DATABASE_URL"] = ""
    os.environ["PGPASSFILE"] = os.devnull
    system_identifier = preflight_container()
    from sqlalchemy import create_engine, inspect, text
    from sqlalchemy.engine import URL
    from backend.tests.postgres_test_safety import validate_test_database_url, assert_empty_test_database

    password = secrets.token_urlsafe(48)
    # Only a generated URL-safe password is interpolated. Nothing secret is put
    # in command-line arguments, output or a file. Disable server SQL/error logs
    # before the CREATE ROLE containing the password is sent through stdin.
    bootstrap("SET log_statement='none'; SET log_min_duration_statement=-1; "
              "SET log_min_error_statement='panic'; SET log_duration=off; "
              f"CREATE ROLE {RUNNER} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
              f"NOREPLICATION NOBYPASSRLS NOINHERIT PASSWORD '{password}'; "
              f"ALTER DATABASE {DATABASE} OWNER TO {RUNNER};")
    url = URL.create("postgresql+psycopg", username=RUNNER, password=password,
                     host="127.0.0.1", port=55439, database=DATABASE)
    test_url = url.render_as_string(hide_password=False)
    # No application configuration is present in this standalone process.
    validate_test_database_url(test_url, application_urls=())
    os.environ["TEST_DATABASE_URL"] = test_url
    engine = create_engine(test_url, hide_parameters=True)
    assert_empty_test_database(engine, expected_user=RUNNER)
    with engine.connect() as connection:
        row = connection.execute(text("""SELECT current_database(),current_user,inet_client_addr()::text,
            inet_server_port(),current_schema(),
            (SELECT rolreplication OR rolbypassrls FROM pg_roles WHERE rolname=current_user)""")).one()
        if row[0] != DATABASE or row[1] != RUNNER or not row[2] or row[3] != 5432 or row[5]:
            raise RuntimeError("Restricted TCP connection identity failed")
        connection.rollback()
    # Correlate the TCP target to this container using the server start timestamp
    # and unique system identifier, read through a read-only bootstrap query.
    expected_start = bootstrap("SELECT pg_postmaster_start_time()::text;")
    with engine.connect() as connection:
        actual_start = connection.execute(text("SELECT pg_postmaster_start_time()::text")).scalar_one()
        if actual_start != expected_start:
            raise RuntimeError("TCP endpoint is not the verified container server")
    if bootstrap("SELECT system_identifier::text FROM pg_control_system();") != system_identifier:
        raise RuntimeError("Server identity changed")
    print(f"Restricted TCP preflight PASS: {RUNNER}@127.0.0.1:55439/{DATABASE}; ownership and role flags verified", flush=True)

    from alembic import command
    from alembic.config import Config
    # Alembic uses DATABASE_URL, supplied explicitly from the verified test URL.
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
    command.upgrade(Config(str(ROOT / "alembic.ini")), REVISION)
    inspector = inspect(engine)
    with engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    if revision != REVISION or any(name.startswith("insurance_") for name in inspector.get_table_names()):
        raise RuntimeError("Unexpected migration state")
    print(f"Revision verified: {revision}; no insurance tables", flush=True)

    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session
    from sqlalchemy.exc import IntegrityError
    from backend.app.auth import get_current_user
    from backend.app.database import get_db
    from backend.app.db_models import (ComplianceEvaluation, ComplianceEvaluationResult, ComplianceReview,
                                       Observation, UserAccount)
    from backend.app.main import app

    class PostgreSQLComplianceTests(unittest.TestCase):
        def setUp(self):
            self.suffix = uuid4().hex[:12]
            self.actor = UserAccount(user_id=str(uuid4()), email=f"officer-{self.suffix}@example.invalid",
                                     password_hash="synthetic-unused", role="safety_officer", is_active=True)
            self.admin = UserAccount(user_id=str(uuid4()), email=f"admin-{self.suffix}@example.invalid",
                                     password_hash="synthetic-unused", role="admin", is_active=True)
            self.observation_id = f"synthetic-compliance-{self.suffix}"
            self.area = f"Synthetic zone {self.suffix}"
            with Session(engine, expire_on_commit=False) as session:
                session.add_all([self.actor, self.admin, Observation(observation_id=self.observation_id,
                    observed_at=datetime.now(timezone.utc), source="synthetic PostgreSQL verification",
                    work_area=self.area, raw_metadata={"synthetic": True})])
                session.commit()
                session.expunge_all()
            self.previous_overrides = dict(app.dependency_overrides)
            app.dependency_overrides[get_current_user] = lambda: self.actor

            def session_dependency():
                with Session(engine) as session:
                    try:
                        yield session
                        session.commit()
                    except Exception:
                        session.rollback()
                        raise
            app.dependency_overrides[get_db] = session_dependency
            self.client = TestClient(app)
            self.signed_in = self.actor
            self.actor = self.admin
            for rule in ("C001", "C003", "C004"):
                configured = self.client.post("/compliance/work-area-policies", json={
                    "work_area": self.area, "rule_id": rule, "applicability": "applicable",
                    "source_reference": f"synthetic-policy:{rule}"})
                self.assertEqual(configured.status_code, 201, configured.text)
                verified = self.client.post(f"/compliance/work-area-policies/{configured.json()['assignment_id']}/verify")
                self.assertEqual(verified.status_code, 200, verified.text)
            self.actor = self.signed_in

        def tearDown(self):
            self.client.close()
            app.dependency_overrides.clear()
            app.dependency_overrides.update(self.previous_overrides)

        def save(self, key="synthetic-save-0001"):
            response = self.client.post(f"/compliance/observations/{self.observation_id}/evaluations",
                                        json={"idempotency_key": key})
            self.assertEqual(response.status_code, 201, response.text)
            return response.json()

        def detail(self, evaluation):
            response = self.client.get(f"/compliance/evaluations/{evaluation['evaluation_id']}")
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()

        def action(self, result, **body):
            body.setdefault("idempotency_key", f"synthetic-{uuid4().hex}")
            response = self.client.post(f"/compliance/evaluation-results/{result['evaluation_result_id']}/reviews", json=body)
            self.assertEqual(response.status_code, 201, response.text)
            return response.json()

        def test_01_schema_constraints_indexes_foreign_keys(self):
            expected = {
                "compliance_evaluations": (1, 2), "compliance_evaluation_results": (1, 1),
                "compliance_reviews": (1, 2), "work_area_policy_assignments": (3, 3),
            }
            for table, (check_count, fk_count) in expected.items():
                self.assertEqual(len(inspector.get_check_constraints(table)), check_count)
                self.assertEqual(len(inspector.get_foreign_keys(table)), fk_count)
                self.assertTrue(inspector.get_unique_constraints(table))
                self.assertTrue(inspector.get_indexes(table))
                print(f"Catalog verified {table}: checks={check_count}, foreign_keys={fk_count}, unique constraints and indexes present")
            evaluation = self.save()
            result_id = evaluation["results"][0]["evaluation_result_id"]
            # Actual PostgreSQL check and FK enforcement, rolled back independently.
            for decision, linked_id in (("invalid", result_id), ("approved", -1)):
                with Session(engine) as session:
                    session.add(ComplianceReview(evaluation_result_id=linked_id, reviewer_user_id=self.actor.user_id,
                        decision=decision, note="synthetic constraint probe", idempotency_key=uuid4().hex,
                        request_fingerprint="f" * 64))
                    with self.assertRaises(IntegrityError):
                        session.flush()
                    session.rollback()

        def test_02_three_outcomes_fresh_sessions_and_snapshot_preservation(self):
            evaluation = self.save()
            originals = {row["rule_id"]: copy.deepcopy(row["snapshot"]) for row in evaluation["results"]}
            rows = {row["rule_id"]: row for row in evaluation["results"]}
            self.action(rows["C001"], review_kind="positive_inspection", inspection_result="confirmed_present",
                        note="Required helmet positively observed.", evidence_reference="synthetic-photo:helmet")
            self.action(rows["C003"], decision="approved", note="Vest absence confirmed by inspection.", evidence_reference="synthetic-photo:vest-absent")
            self.action(rows["C004"], decision="rejected", note="Unsupported missing mask finding.")
            detail = self.detail(evaluation)
            self.assertEqual({r["rule_id"]: r["effective_outcome"] for r in detail["results"]},
                             {"C001": "COMPLIANT", "C003": "NON_COMPLIANT", "C004": "UNCERTAIN"})
            for row in detail["results"]:
                self.assertEqual(row["snapshot"], originals[row["rule_id"]])
            review = detail["results"][0]["review_history"][0]
            self.assertEqual(review["reviewer_user_id"], self.actor.user_id)
            self.assertTrue(datetime.fromisoformat(review["created_at"]).tzinfo)
            self.assertEqual(review["evidence_reference"], "synthetic-photo:helmet")
            with Session(engine) as fresh:
                saved = fresh.get(ComplianceEvaluation, UUID(evaluation["evaluation_id"]))
                self.assertEqual(saved.event_snapshot, evaluation["event_snapshot"])
                self.assertEqual(fresh.get(ComplianceEvaluationResult, rows["C001"]["evaluation_result_id"]).snapshot, originals["C001"])

        def test_03_evaluation_and_review_idempotency(self):
            first = self.save()
            self.assertEqual(self.save()["evaluation_id"], first["evaluation_id"])
            row = first["results"][0]
            body = dict(idempotency_key="synthetic-review-retry", review_kind="positive_inspection",
                        inspection_result="confirmed_present", note="Helmet present.", evidence_reference="synthetic-photo:retry")
            first_review = self.action(row, **body)
            self.assertEqual(self.action(row, **body)["review_id"], first_review["review_id"])
            self.assertEqual(len(self.detail(first)["results"][0]["review_history"]), 1)
            conflict = self.client.post(f"/compliance/evaluation-results/{row['evaluation_result_id']}/reviews",
                                       json={**body, "note": "Different review."})
            self.assertEqual(conflict.status_code, 409)

        def test_04_latest_review_isolation_and_all_positive_aggregation(self):
            from backend.app.main import _effective_compliance_outcome
            evaluation = self.save()
            for row in evaluation["results"]:
                self.action(row, review_kind="positive_inspection", inspection_result="confirmed_present",
                            note="Required PPE positively inspected.", evidence_reference=f"synthetic-photo:{row['rule_id']}")
            detail = self.detail(evaluation)
            self.assertTrue(all(r["effective_outcome"] == "COMPLIANT" for r in detail["results"]))
            self.action(evaluation["results"][0], decision="more_evidence", note="Inspection scope is now unresolved.")
            detail = self.detail(evaluation)
            self.assertEqual([r["effective_outcome"] for r in detail["results"]], ["UNCERTAIN", "COMPLIANT", "COMPLIANT"])
            for row in detail["results"]:
                self.assertEqual(_effective_compliance_outcome(row["snapshot"], row["review_history"]), row["effective_outcome"])

        def test_05_inspection_validation_authorization_and_tagged_roundtrip(self):
            evaluation = self.save()
            row = evaluation["results"][0]
            endpoint = f"/compliance/evaluation-results/{row['evaluation_result_id']}/reviews"
            body = dict(idempotency_key="synthetic-validation", review_kind="positive_inspection",
                        inspection_result="confirmed_present", note='Inspected "helmet"; unicode: ✓\nSecond line.')
            self.assertEqual(self.client.post(endpoint, json=body).status_code, 422)
            for extras in ({"inspection_result": "invented"}, {"reviewer_user_id": "forged"}, {"created_at": "2020-01-01"}):
                self.assertEqual(self.client.post(endpoint, json={**body, "evidence_reference": "synthetic-document:001", **extras}).status_code, 422)
            saved = self.action(row, **body, evidence_reference="synthetic-document:001")
            self.assertEqual(saved["note"], body["note"])
            retrieved = self.client.get(endpoint).json()["items"][0]
            self.assertEqual(retrieved, saved)
            self.assertEqual(retrieved["inspection_context"]["observation_id"], self.observation_id)
            self.actor = UserAccount(user_id=str(uuid4()), email="synthetic-unauthorized@example.invalid", password_hash="unused", role="user", is_active=True)
            self.assertEqual(self.client.post(endpoint, json={**body, "evidence_reference": "synthetic-photo:forbidden"}).status_code, 403)

        def test_06_legacy_twelve_results_and_malformed_tag_compatibility(self):
            with Session(engine) as session:
                legacy = ComplianceEvaluation(observation_id=self.observation_id, work_area=self.area,
                    policy_version="legacy-twelve-rule-fixture", evaluation_status="needs_review",
                    idempotency_key="synthetic-legacy-twelve", request_fingerprint="a" * 64,
                    created_by_user_id=self.actor.user_id, event_snapshot={"legacy": True})
                session.add(legacy)
                session.flush()
                legacy_id = str(legacy.evaluation_id)
                for index in range(12):
                    session.add(ComplianceEvaluationResult(evaluation_id=legacy.evaluation_id, rule_id=f"C{index+1:03d}",
                        policy_version=legacy.policy_version, check_id=f"legacy:{index}", result="Needs Review",
                        review_required=True, snapshot={"legacy": True, "index": index}))
                session.commit()
            detail = self.detail({"evaluation_id": legacy_id})
            self.assertEqual(len(detail["results"]), 12)
            row = detail["results"][0]
            for note in ("Legacy plain note.", "SAFE_SITE_INSPECTION_V1:{invalid-json"):
                self.action(row, decision="more_evidence", note=note)
            history = self.detail({"evaluation_id": legacy_id})["results"][0]["review_history"]
            self.assertTrue(all(r["review_kind"] == "decision" for r in history))
            self.assertEqual(history[-1]["note"], "SAFE_SITE_INSPECTION_V1:{invalid-json")
            self.assertEqual(self.detail({"evaluation_id": legacy_id})["results"][0]["snapshot"], {"legacy": True, "index": 0})

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(PostgreSQLComplianceTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(f"PostgreSQL verification: tests={result.testsRun}, failures={len(result.failures)}, errors={len(result.errors)}; revision={revision}", flush=True)
    print("Disposable schema and synthetic records retained; no cleanup or downgrade performed. No browser verification performed.", flush=True)
    engine.dispose()
    os.environ.pop("TEST_DATABASE_URL", None)
    os.environ.pop("DATABASE_URL", None)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        # Do not print exceptions: database/driver errors may embed credentials.
        print(f"STOP: {type(error).__name__}; details suppressed. No fallback or cleanup attempted.", flush=True)
        raise SystemExit(2)
