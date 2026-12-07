"""Disposable-only HTTP authentication/API and rendered frontend verification.

Keeps generated test credentials in memory. No migration, cleanup, app env file,
authentication override, or production startup script is used. Stops with Ctrl+C.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import socket
import sys
import threading
import time
from datetime import datetime, timezone
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ["DATABASE_URL"] = ""
os.environ["TEST_DATABASE_URL"] = ""
os.environ["PGPASSFILE"] = os.devnull


def main():
    from backend.tests.run_compliance_postgres_verification import (
        docker, bootstrap, CONTAINER, CONTAINER_ID, DATABASE, RUNNER, REVISION,
    )
    if docker("inspect", "--format", "{{.Id}}", CONTAINER) != CONTAINER_ID:
        raise RuntimeError("Container mismatch")
    if docker("inspect", "--format", "{{.Config.Image}}", CONTAINER_ID) != "postgres:16-alpine":
        raise RuntimeError("Image mismatch")
    labels = json.loads(docker("inspect", "--format", "{{json .Config.Labels}}", CONTAINER_ID))
    ports = json.loads(docker("inspect", "--format", "{{json .NetworkSettings.Ports}}", CONTAINER_ID))
    mounts = json.loads(docker("inspect", "--format", "{{json .Mounts}}", CONTAINER_ID))
    assert labels.get("purpose") == "safesite-compliance-disposable"
    assert ports == {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "55439"}]}
    assert len(mounts) == 1 and mounts[0]["Type"] == "volume" and mounts[0]["Destination"] == "/var/lib/postgresql/data"
    preflight = json.loads(bootstrap("""BEGIN READ ONLY;
        SELECT json_build_object('database',current_database(),'revision',(SELECT version_num FROM alembic_version),
          'owner',(SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=current_database()),
          'flags',(SELECT json_build_array(rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls)
            FROM pg_roles WHERE rolname='safesite_compliance_test_runner'));
        COMMIT;"""))
    assert preflight == {"database": DATABASE, "revision": REVISION, "owner": RUNNER, "flags": [False] * 5}
    print("Container, existing database revision, owner and privileges PASS", flush=True)
    # Check the test HTTP port is unused before making any database write.
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 5189))
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import URL
    from sqlalchemy.orm import Session
    from backend.tests.postgres_test_safety import validate_test_database_url, _connection_identity
    password = secrets.token_urlsafe(48)
    bootstrap("SET log_statement='none'; SET log_min_duration_statement=-1; SET log_min_error_statement='panic'; "
              "SET log_duration=off; " + f"ALTER ROLE {RUNNER} PASSWORD '{password}';")
    url = URL.create("postgresql+psycopg", username=RUNNER, password=password,
                     host="127.0.0.1", port=55439, database=DATABASE).render_as_string(hide_password=False)
    validate_test_database_url(url, application_urls=())
    os.environ["TEST_DATABASE_URL"] = url
    os.environ["DATABASE_URL"] = url
    os.environ["SAFESITE_JWT_SECRET"] = secrets.token_urlsafe(48)
    engine = create_engine(url, hide_parameters=True)
    _connection_identity(engine, RUNNER)
    expected_start = bootstrap("SELECT pg_postmaster_start_time()::text;")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT pg_postmaster_start_time()::text")).scalar_one() == expected_start
        assert connection.execute(text("SELECT inet_client_addr() IS NOT NULL")).scalar_one()
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == REVISION
    print("Restricted TCP target and revision PASS; no migrations run", flush=True)
    from backend.app.auth import hash_password
    from backend.app.db_models import UserAccount, Observation
    from backend.app.main import app
    from fastapi.staticfiles import StaticFiles
    import httpx
    import uvicorn

    suffix = uuid4().hex[:8]
    account_password = secrets.token_urlsafe(24)
    accounts = {}
    area = f"UI verification {suffix}"
    observations = {name: f"ui-{name}-{suffix}" for name in ("positive", "violation", "uncertain", "retry")}
    with Session(engine) as session:
        for role in ("admin", "safety_officer", "user"):
            account = UserAccount(user_id=str(uuid4()), email=f"{role}-{suffix}@example.invalid",
                                  password_hash=hash_password(account_password), role=role, is_active=True)
            session.add(account)
            accounts[role] = {"id": account.user_id, "email": account.email}
        for observation_id in observations.values():
            session.add(Observation(observation_id=observation_id, observed_at=datetime.now(timezone.utc),
                source="synthetic authenticated browser verification", work_area=area, raw_metadata={"synthetic": True}))
        session.commit()
    # Never register credential-serving endpoints, even on loopback. Browser
    # sessions must be authenticated through the normal login workflow.
    app.mount("/", StaticFiles(directory=str(ROOT / "frontend/dist"), html=True), name="verification_frontend")
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=5189, access_log=False, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.1)
    assert server.started
    client = httpx.Client(base_url="http://127.0.0.1:5189", timeout=30)
    passed = 0

    def check(condition, label):
        nonlocal passed
        if not condition:
            raise RuntimeError("Authenticated API assertion failed: " + label)
        passed += 1
        print(f"PASS {passed}: {label}", flush=True)

    headers = {}
    for role in accounts:
        response = client.post("/auth/login", json={"email": accounts[role]["email"], "password": account_password})
        check(response.status_code == 200, f"real password login: {role}")
        headers[role] = {"Authorization": "Bearer " + response.json()["access_token"]}
        check(client.get("/auth/me", headers=headers[role]).json()["role"] == role, f"persisted role /auth/me: {role}")
    check(client.get("/compliance/evaluations").status_code == 401, "anonymous evaluation access denied")
    check(client.get("/compliance/evaluations", headers=headers["user"]).status_code == 403, "regular-user evaluation access denied")
    assignment_ids = []
    for rule in ("C001", "C003", "C004"):
        request = {"work_area": area, "rule_id": rule, "applicability": "applicable", "source_reference": f"synthetic-policy:{rule}"}
        check(client.post("/compliance/work-area-policies", headers=headers["user"], json=request).status_code == 403, f"regular-user configure denied {rule}")
        response = client.post("/compliance/work-area-policies", headers=headers["admin"], json=request)
        check(response.status_code == 201, f"admin configure {rule}")
        assignment_id = response.json()["assignment_id"]
        assignment_ids.append(assignment_id)
        check(client.post(f"/compliance/work-area-policies/{assignment_id}/verify", headers=headers["safety_officer"]).status_code == 403, f"officer cannot admin-verify {rule}")
        check(client.post(f"/compliance/work-area-policies/{assignment_id}/verify", headers=headers["admin"]).status_code == 200, f"admin verifies {rule}")
    queue = client.get("/observation-query", params={"work_area": area, "limit": 100}, headers=headers["safety_officer"])
    check(queue.status_code == 200 and {row["observation_id"] for row in queue.json()["items"]} == set(observations.values()), "queue retrieves real synthetic PostgreSQL observations")
    check(client.get("/compliance/evaluations", params={"observation_id": observations["positive"]}, headers=headers["safety_officer"]).json()["total"] == 0, "unchecked observation has no fabricated evaluation")
    endpoint = f"/compliance/observations/{observations['retry']}/evaluations"
    denied = client.post(endpoint, headers=headers["user"], json={"idempotency_key": "synthetic-denied-key"})
    check(denied.status_code == 403, "regular-user save denied")
    first = client.post(endpoint, headers=headers["safety_officer"], json={"idempotency_key": "synthetic-lost-response-key-one"})
    check(first.status_code == 201, "officer save accepted (response discarded by retry simulation)")
    same = client.post(endpoint, headers=headers["safety_officer"], json={"idempotency_key": "synthetic-lost-response-key-one"})
    check(same.status_code == 201 and same.json()["evaluation_id"] == first.json()["evaluation_id"], "same-key retry deduplicates successful lost response")
    different = client.post(endpoint, headers=headers["safety_officer"], json={"idempotency_key": "synthetic-lost-response-key-two"})
    check(different.status_code == 201 and different.json()["evaluation_id"] != first.json()["evaluation_id"], "distinct new action key creates a separate evaluation snapshot")
    evaluation = different.json()
    row = evaluation["results"][0]
    review_endpoint = f"/compliance/evaluation-results/{row['evaluation_result_id']}/reviews"
    review_body = {"idempotency_key": "synthetic-auth-review-one", "decision": "more_evidence", "note": "Synthetic unresolved evidence."}
    check(client.post(review_endpoint, headers=headers["user"], json=review_body).status_code == 403, "regular-user review denied")
    review = client.post(review_endpoint, headers=headers["safety_officer"], json=review_body)
    check(review.status_code == 201 and review.json()["reviewer_user_id"] == accounts["safety_officer"]["id"], "officer review saves actual authenticated identity")
    repeated = client.post(review_endpoint, headers=headers["safety_officer"], json=review_body)
    check(repeated.json()["review_id"] == review.json()["review_id"], "same-key review retry idempotent")
    new_review = client.post(review_endpoint, headers=headers["safety_officer"], json={**review_body, "idempotency_key": "synthetic-auth-review-two"})
    check(new_review.status_code == 201 and new_review.json()["review_id"] != review.json()["review_id"], "distinct new action key appends separate review history")
    latest = client.get("/compliance/evaluations", params={"observation_id": observations["retry"], "limit": 1}, headers=headers["safety_officer"])
    check(latest.json()["items"][0]["evaluation_id"] == evaluation["evaluation_id"], "latest evaluation returned over new HTTP database session")
    detail = client.get(f"/compliance/evaluations/{evaluation['evaluation_id']}", headers=headers["safety_officer"]).json()
    check(detail["results"][0]["snapshot"]["outcome"] == "UNCERTAIN" and detail["results"][0]["effective_outcome"] == "UNCERTAIN" and len(detail["results"][0]["review_history"]) == 2, "original snapshot and appended effective review history distinct")
    print(f"AUTHENTICATED API ASSERTIONS: {passed} passed, 0 failed", flush=True)
    print("BROWSER READY http://127.0.0.1:5189; synthetic IDs " + json.dumps(observations), flush=True)
    print("No credential handoff endpoint. Server left running; no cleanup.", flush=True)
    while thread.is_alive():
        time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as error:
        print(f"STOP: {type(error).__name__}; connection/credential details suppressed", flush=True)
        raise SystemExit(2)
