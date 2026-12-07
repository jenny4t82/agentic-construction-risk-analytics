"""Fresh synthetic ORM/API fixtures; no imported unittest setups or live data."""
from backend.tests.reporting_agent._safety import install_guards

install_guards()

from datetime import datetime, timezone
from io import BytesIO
import json
from pathlib import Path
import secrets
from uuid import uuid4

import pytest
from PIL import Image
from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, create_engine, event
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.auth import hash_password
from app.database import get_db
from app.db_models import (Base, UserAccount, Observation, DetectedHazardRecord, RiskAssessment,
    ComplianceEvaluation, ComplianceEvaluationResult, ComplianceReview)
from app.main import app
from app.compliance import AUTOMATIC_PPE_RULE_VERSION
from app.compliance_reviews import INSPECTION_NOTE_PREFIX
from app.reporting_agent import ObservationSelection
from app.reporting_service import load_authorized_report
from app import image_storage


@compiles(JSONB, "sqlite")
def json_type(_type, _compiler, **_kwargs):
    return "JSON"


@compiles(ARRAY, "sqlite")
def array_type(_type, _compiler, **_kwargs):
    return "TEXT"


@compiles(BigInteger, "sqlite")
def integer_type(_type, _compiler, **_kwargs):
    return "INTEGER"


@pytest.fixture
def fixed_generation_time():
    return datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def isolated_evidence_root(tmp_path, monkeypatch):
    monkeypatch.setattr(image_storage, "OBSERVATION_IMAGE_ROOT", tmp_path / "evidence")


def pytest_configure(config):
    for category in ("unit", "integration", "negative", "synthetic_e2e", "pdf"):
        config.addinivalue_line("markers", f"{category}: R003 {category} verification")


@pytest.fixture
def isolated_test_session():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)  # Only the guarded :memory: engine.
    with Session(engine, expire_on_commit=False) as session:
        yield session
        session.rollback()
    engine.dispose()


@pytest.fixture(scope="session")
def synthetic_credentials():
    password = secrets.token_urlsafe(24)
    return password, hash_password(password)


@pytest.fixture
def account_factory(isolated_test_session, synthetic_credentials):
    def create(name, role):
        account = UserAccount(user_id="r003-" + name, email=name + "@r003.invalid",
            password_hash=synthetic_credentials[1], role=role, is_active=True)
        isolated_test_session.add(account)
        isolated_test_session.commit()
        return account
    return create


@pytest.fixture
def sample_admin(account_factory):
    return account_factory("admin", "admin")


@pytest.fixture
def sample_officer_a(account_factory):
    return account_factory("officer-a", "safety_officer")


@pytest.fixture
def sample_officer_b(account_factory):
    return account_factory("officer-b", "safety_officer")


@pytest.fixture
def sample_ordinary_user(account_factory):
    return account_factory("ordinary-user", "user")


@pytest.fixture
def client_for(isolated_test_session, synthetic_credentials, tmp_path, monkeypatch):
    # Never use the repository's shared evidence directory, even when a test
    # accidentally includes image metadata. Authentication remains REAL.
    monkeypatch.setattr(image_storage, "OBSERVATION_IMAGE_ROOT", tmp_path / "evidence")
    previous = dict(app.dependency_overrides)
    app.dependency_overrides.clear()

    def fixture_db():
        try:
            yield isolated_test_session
            isolated_test_session.commit()
        except Exception:
            isolated_test_session.rollback()
            raise

    app.dependency_overrides[get_db] = fixture_db
    clients = []

    def create(actor=None):
        client = TestClient(app)
        clients.append(client)
        if actor is not None:
            result = client.post("/auth/login", json={"email": actor.email, "password": synthetic_credentials[0]})
            assert result.status_code == 200, "Synthetic login failed"
            client.headers["Authorization"] = "Bearer " + result.json()["access_token"]
        return client

    yield create
    for client in clients:
        client.close()
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)


@pytest.fixture
def authenticated_test_client(client_for, sample_officer_a):
    return client_for(sample_officer_a)


@pytest.fixture
def sample_observation(isolated_test_session, fixed_generation_time):
    row = Observation(observation_id="r003-observation-a", observed_at=fixed_generation_time,
        source="R003 synthetic fixture", work_area="R003 Synthetic Zone A", raw_metadata={})
    isolated_test_session.add(row)
    isolated_test_session.commit()
    return row


@pytest.fixture
def sample_safety_findings(isolated_test_session, sample_observation, fixed_generation_time):
    row = DetectedHazardRecord(observation=sample_observation, source_label="no_helmet",
        hazard_type="missing_safety_helmet", detection_confidence=0.81,
        detector_name="synthetic-fixture", detector_version="r003-v1", detected_at=fixed_generation_time,
        evidence={"detections": [{"class_name": "NO-Hardhat", "confidence": 0.81,
            "x_min": 1.0, "y_min": 2.0, "x_max": 31.0, "y_max": 42.0, "class_id": 6}]})
    isolated_test_session.add(row)
    isolated_test_session.commit()
    return [row]


@pytest.fixture
def sample_risk_assessment(isolated_test_session, sample_safety_findings, fixed_generation_time):
    row = RiskAssessment(detected_hazard=sample_safety_findings[0], assessment_version=1,
        status="completed", severity=5, likelihood=4, exposure=3, risk_score=60, risk_band="High",
        scoring_rule_version="milestone1-v1", assessed_at=fixed_generation_time,
        explanation="Saved synthetic high-risk assessment")
    isolated_test_session.add(row)
    isolated_test_session.commit()
    return row


@pytest.fixture
def evaluation_factory(isolated_test_session, sample_observation, sample_officer_a, fixed_generation_time):
    def create(*, legacy=False, observation=None):
        observation = observation or sample_observation
        version = "legacy-r003-v1" if legacy else AUTOMATIC_PPE_RULE_VERSION
        evaluation = ComplianceEvaluation(evaluation_id=uuid4(), observation_id=observation.observation_id,
            work_area=observation.work_area, policy_version=version, evaluation_status="needs_review",
            idempotency_key=str(uuid4()), request_fingerprint="synthetic-r003", created_by_user_id=sample_officer_a.user_id,
            evaluated_at=fixed_generation_time, event_snapshot={"source": "R003 fixture"})
        isolated_test_session.add(evaluation)
        isolated_test_session.flush()
        for rule in ([f"C{i:03}" for i in range(1, 13)] if legacy else ["C001", "C003", "C004"]):
            isolated_test_session.add(ComplianceEvaluationResult(evaluation_id=evaluation.evaluation_id,
                rule_id=rule, policy_version=version, check_id=rule, result="Needs Review", review_required=True,
                snapshot={"outcome": "UNCERTAIN", "applicability": "verified_applicable",
                    "reason": "Original saved AI uncertainty", "evidence_references": []}))
        isolated_test_session.commit()
        return evaluation
    return create


@pytest.fixture
def sample_compliance_evaluation(evaluation_factory):
    return evaluation_factory()


@pytest.fixture
def review_factory(isolated_test_session, sample_officer_a, fixed_generation_time):
    def create(result, *, decision="more_evidence", inspection=None, note="Synthetic reviewer note"):
        if inspection:
            note = INSPECTION_NOTE_PREFIX + json.dumps({"kind":"positive_inspection", "inspection_result":inspection,
                "observation_id":result["observation_id"], "work_area":"R003 Synthetic Zone A",
                "rule_id":result["rule_id"], "policy_version":result["policy_version"], "note":note})
        row = ComplianceReview(evaluation_result_id=result["result_id"], reviewer_user_id=sample_officer_a.user_id,
            decision=decision, note=note, evidence_reference="r003-inspection-document",
            idempotency_key=str(uuid4()), request_fingerprint="r003-review", created_at=fixed_generation_time)
        isolated_test_session.add(row)
        isolated_test_session.commit()
        return row
    return create


@pytest.fixture
def result_for(isolated_test_session):
    from sqlalchemy import select

    def find(evaluation, rule="C001"):
        row = isolated_test_session.execute(select(ComplianceEvaluationResult).where(
            ComplianceEvaluationResult.evaluation_id == evaluation.evaluation_id,
            ComplianceEvaluationResult.rule_id == rule)).scalar_one()
        return {"result_id":row.evaluation_result_id, "observation_id":evaluation.observation_id,
            "rule_id":row.rule_id, "policy_version":row.policy_version}
    return find


@pytest.fixture
def sample_reviewed_compliance(sample_compliance_evaluation, review_factory, result_for):
    review_factory(result_for(sample_compliance_evaluation), inspection="confirmed_present")
    return sample_compliance_evaluation


@pytest.fixture
def incident_factory(authenticated_test_client, sample_observation):
    def create(incident_id="r003-incident-a", **overrides):
        payload = {"incident_id":incident_id, "observation_id":sample_observation.observation_id,
            "incident_occurred_at":"2026-12-03T10:30:00Z",
            "severity_evidence":[{"source_reference":"synthetic intake", "reported_severity":"moderate"}],
            "financials":{"currency":"INR", "basis":"hypothetical", "source_reference":"synthetic expense statement",
                "medical_cost":"0.00", "other_cost":"123.45"}, "idempotency_key":str(uuid4()), **overrides}
        response = authenticated_test_client.post("/insurance/incidents", json=payload)
        assert response.status_code == 201, response.text
        return response.json()
    return create


@pytest.fixture
def sample_insurance_incident(incident_factory):
    return incident_factory()


@pytest.fixture
def assessment_factory(authenticated_test_client):
    def create(incident, key=None):
        # Incident creation returns an immutable revision payload, not the
        # editable draft payload returned by the incident retrieval endpoint.
        response = authenticated_test_client.post(f"/insurance/incidents/{incident['incident_id']}/assessments",
            json={"expected_draft_revision":incident["revision_number"], "idempotency_key":key or str(uuid4())})
        assert response.status_code == 201, response.text
        return response.json()
    return create


@pytest.fixture
def sample_insurance_assessment(sample_insurance_incident, sample_risk_assessment, sample_reviewed_compliance, assessment_factory):
    return assessment_factory(sample_insurance_incident)


@pytest.fixture
def sample_consolidated_report(isolated_test_session, sample_officer_a, sample_observation,
                              sample_risk_assessment, sample_reviewed_compliance):
    return load_authorized_report(isolated_test_session, sample_officer_a,
        ObservationSelection(kind="observation", observation_id=sample_observation.observation_id)).report


@pytest.fixture
def sample_missing_information(sample_observation):
    # Saved observation with no finding, assessment or Compliance evaluation.
    return sample_observation


@pytest.fixture
def sample_invalid_identifiers():
    return {"missing_observation":"r003-not-found", "missing_incident":"r003-incident-not-found",
            "malformed_uuid":"not-a-uuid", "missing_uuid":str(uuid4())}


@pytest.fixture
def synthetic_evidence_image(tmp_path, monkeypatch):
    root = tmp_path / "evidence"
    monkeypatch.setattr(image_storage, "OBSERVATION_IMAGE_ROOT", root)
    buffer = BytesIO()
    Image.new("RGB", (64, 48), "teal").save(buffer, format="PNG")
    return buffer.getvalue()
