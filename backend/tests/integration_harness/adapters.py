"""Mock-only adapters and non-executable plans for separately approved R005B.

No SQL engine, HTTP client, Docker client, browser or subprocess is created here.
Production adapters must implement the protocols under a separate approval.
"""
from __future__ import annotations

from copy import deepcopy
import ast
from dataclasses import dataclass, field
import hashlib
import json
import re
from pathlib import Path
from typing import Protocol
from weakref import WeakSet

from .authorization import OfflineAuthority, Operation, Permit, canonical
from .safety import (ChildEnvironment, SafetyError, api_destination, child_environment,
    evidence_path, launch_blueprint, no_links, require, validate_explicit_url, verify_tcp_rows)

_connections = WeakSet()
_inspections = WeakSet()


class DatabaseInspector(Protocol):
    """Future trusted implementation: independent TCP identity/catalog SELECTs.

    Caller must pass the matching DATABASE permit before opening a connection.
    Do not implement by importing historical connection helpers or loading .env.
    """
    def snapshot(self, connection: ConnectionPlan, *, permit: Permit) -> dict: ...


@dataclass(frozen=True, repr=False, eq=False)
class ConnectionPlan:
    environment: ChildEnvironment = field(repr=False)
    authority: OfflineAuthority = field(repr=False)
    mode: str = "offline_mock"
    executable: bool = False

    def __repr__(self):
        return "ConnectionPlan(<redacted; non-executable>)"


def connection_plan(authority: OfflineAuthority, permit: Permit, *, explicit_url, inherited):
    authority.require(permit, Operation.DATABASE)
    # Unlike the legacy sanitizer, new entry point REFUSES contaminated inputs.
    validate_explicit_url(authority.manifest, permit.target.receipt, explicit_url, inherited=inherited)
    environment = child_environment(authority.manifest, permit.target.receipt,
        explicit_test_url=explicit_url, inherited=inherited)
    environment._values.update(PIP_NO_INDEX="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                               ULTRALYTICS_OFFLINE="1")
    plan = ConnectionPlan(environment, authority)
    _connections.add(plan)
    return plan


def artifact_path(authority, permit, relative):
    authority.require(permit, permit.operation)
    candidate = evidence_path(authority.manifest, permit.target.receipt, relative)
    # Same relative-path checks as evidence, but distinct approved artifacts root.
    root = Path(authority.manifest.artifact_root)
    no_links(root)
    target = root / candidate.relative_to(Path(authority.manifest.evidence_root))
    no_links(target)
    require(target.resolve().is_relative_to(root.resolve()), "Artifact escaped approved root")
    return target


def backend_plan(authority, permit, *, connection: ConnectionPlan, available_ports):
    authority.require(permit, Operation.BACKEND)
    require(type(connection) is ConnectionPlan and connection in _connections and connection.authority is authority and connection.mode == "offline_mock"
        and connection.executable is False, "Scoped offline connection plan required")
    # Ensure a plan from a different run cannot be substituted.
    values = connection.environment.for_child()
    validate_explicit_url(authority.manifest, permit.target.receipt, values.get("DATABASE_URL"), inherited={})
    require(values.get("TEST_DATABASE_URL") == values.get("DATABASE_URL")
        and values.get("R005_RUN_ID") == authority.manifest.run_id
        and values.get("HAZARD_DETECTOR_MODE") == "mock" and values.get("PYTHON_DOTENV_DISABLED") == "1",
        "Child environment mismatch")
    plan = launch_blueprint(authority.manifest, permit.target.receipt, available_ports)
    return {**plan, "required_preimport_binding": {"evidence_root": authority.manifest.evidence_root,
        "artifact_root": authority.manifest.artifact_root, "block_dotenv": True},
        "credential_transport": "process-memory only; live secure channel not implemented",
        "environment_values_logged": False}


@dataclass(frozen=True, repr=False)
class ProxyRequest:
    method: str
    url: str
    headers: tuple[tuple[str, str], ...] = field(repr=False)
    executable: bool = False

    def __repr__(self):
        return "ProxyRequest(<redacted headers; no transport>)"


class OfflineProxy:
    def __init__(self, authority, permit, *, backend_origin, frontend_origin, available_ports):
        authority.require(permit, Operation.FRONTEND)
        m = authority.manifest
        require(backend_origin == f"http://127.0.0.1:{m.backend_port}"
            and frontend_origin == f"http://127.0.0.1:{m.frontend_port}", "Unknown backend/frontend origin")
        launch_blueprint(m, permit.target.receipt, available_ports)
        self.authority, self.permit, self.origin = authority, permit, frontend_origin

    def route(self, method, relative, headers, *, write_permit=None):
        self.authority.require(self.permit, Operation.FRONTEND)
        require(method in {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"}, "Unknown HTTP method")
        require(type(headers) is dict and all(type(k) is str and type(v) is str
            and not any(ord(c) < 32 for c in k+v) for k, v in headers.items()), "Unsafe request headers")
        normalized = {k.casefold(): v for k, v in headers.items()}
        require(len(normalized) == len(headers), "Ambiguous duplicate headers")
        require(normalized.get("host") == self.origin.removeprefix("http://")
            and normalized.get("origin", self.origin) == self.origin, "Unexpected frontend host/origin")
        if method not in {"GET", "HEAD"}:
            self.authority.require(write_permit, Operation.WRITE)
        url = api_destination(self.authority.manifest, relative)
        allowed = {"authorization", "content-type", "accept", "idempotency-key"}
        forwarded = tuple((k, v) for k, v in normalized.items() if k in allowed)
        return ProxyRequest(method, url, forwarded)

    def diagnostics(self):
        return {"mode": "offline_mock", "request_headers_logged": False,
            "authorization_logged": False, "redirects_followed": False,
            "external_destinations_permitted": False, "executable": False}


def important_catalog_contract():
    """Minimum explicitly inspected 0004/0005/0006 integrity contract.

    Future real inspector must return normalized catalog rows; names alone are
    insufficient. This is intentionally not a complete schema diff utility.
    """
    migration = Path(__file__).resolve().parents[3] / "alembic/versions/0006_insurance_integrity.py"
    functions = {}
    # Source parsing only; never import/execute a migration. Future inspector
    # hashes pg_proc.prosrc.strip() exactly; a mismatch fails pending review.
    for node in ast.walk(ast.parse(migration.read_text(encoding="utf-8-sig"))):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            match = re.search(r"CREATE FUNCTION (insurance_\w+)\(\).*?\$\$(.*?)\$\$", node.value, re.S)
            if match:
                functions[match[1]] = {"language": "plpgsql", "body_sha256": hashlib.sha256(match[2].strip().encode()).hexdigest()}
    require(set(functions) == {"insurance_reject_history_mutation", "insurance_check_revision_input"}, "Migration function source contract changed")
    return {
        "functions": functions,
        "constraints": {
            "uq_compliance_eval_observation": {"table": "compliance_evaluations", "kind": "unique", "columns": ["evaluation_id", "observation_id"], "validated": True},
            "uq_compliance_eval_actor_idempotency": {"table": "compliance_evaluations", "kind": "unique", "columns": ["created_by_user_id", "idempotency_key"], "validated": True},
            "uq_insurance_draft_revision": {"table": "insurance_incident_draft_revisions", "kind": "unique", "columns": ["incident_id", "revision_number"], "validated": True},
            "uq_insurance_assessment_version": {"table": "insurance_assessment_snapshots", "kind": "unique", "columns": ["incident_id", "assessment_version"], "validated": True},
            "uq_insurance_assessment_actor_idempotency": {"table": "insurance_assessment_snapshots", "kind": "unique", "columns": ["created_by_user_id", "idempotency_key"], "validated": True},
            "fk_insurance_compliance_observation": {"table": "insurance_assessment_snapshots", "kind": "foreign_key", "columns": ["compliance_evaluation_id", "observation_id"], "references": ["compliance_evaluations", "evaluation_id", "observation_id"], "on_delete": "RESTRICT", "validated": True},
            "fk_insurance_assessment_draft_revision": {"table": "insurance_assessment_snapshots", "kind": "foreign_key", "columns": ["incident_id", "draft_revision_number"], "references": ["insurance_incident_draft_revisions", "incident_id", "revision_number"], "on_delete": "RESTRICT", "validated": True},
            "ck_insurance_assessment_draft_revision": {"table": "insurance_assessment_snapshots", "kind": "check", "expression": "draft_revision_number >= 1", "validated": True},
            "ck_insurance_compliance_observation": {"table": "insurance_assessment_snapshots", "kind": "check", "expression": "compliance_evaluation_id IS NULL OR observation_id IS NOT NULL", "validated": True},
        },
        "indexes": {"ix_compliance_evaluations_observation_id": {"table": "compliance_evaluations", "columns": ["observation_id"], "valid": True},
            "ix_insurance_incident_drafts_observation_id": {"table": "insurance_incident_drafts", "columns": ["observation_id"], "valid": True},
            "ix_insurance_assessment_snapshots_incident_id": {"table": "insurance_assessment_snapshots", "columns": ["incident_id"], "valid": True}},
        "triggers": {**{table+"."+name: {"enabled": "origin", "timing": "BEFORE", "events": events,
            "function": "insurance_reject_history_mutation"}
            for table in ("insurance_assessment_snapshots", "insurance_incident_draft_revisions", "insurance_human_reviews")
            for name, events in (("insurance_history_immutable", ["UPDATE", "DELETE"]), ("insurance_history_no_truncate", ["TRUNCATE"]))},
            "insurance_assessment_snapshots.insurance_revision_input": {"enabled": "origin", "timing": "BEFORE", "events": ["INSERT"], "function": "insurance_check_revision_input"}},
    }


class MockDatabaseInspector:
    """Data-only fake; never opens a connection. Final adapter refuses subclasses."""
    def __init__(self, snapshot):
        self.data = deepcopy(snapshot)
        self.calls = 0

    def snapshot(self, connection, *, permit):
        require(type(connection) is ConnectionPlan and connection in _connections, "Scoped connection plan required")
        connection.authority.require(permit, Operation.DATABASE)
        self.calls += 1
        return deepcopy(self.data)


@dataclass(frozen=True, eq=False)
class InspectionReceipt:
    authority: OfflineAuthority = field(repr=False)
    target: object = field(repr=False)
    phase: str

    def summary(self):
        return {"mode": "offline_mock", "phase": self.phase, "live_verified": False,
            "catalog_verified": self.phase == "migrated", "provenance": self.authority.provenance(self.target)}


class OfflinePostgresVerifier:
    def __init__(self, authority, connection, *, permit):
        authority.require(permit, Operation.DATABASE)
        require(type(connection) is ConnectionPlan and connection in _connections and connection.authority is authority
            and connection.executable is False, "Offline connection plan required")
        values = connection.environment.for_child()
        validate_explicit_url(authority.manifest, permit.target.receipt, values.get("DATABASE_URL"), inherited={})
        self.authority, self.connection = authority, connection

    def inspect(self, permit, inspector: DatabaseInspector, *, phase):
        self.authority.require(permit, Operation.DATABASE)
        require(type(inspector) is MockDatabaseInspector, "R005A-F1 permits data-only mock inspectors, never live transports")
        data = inspector.snapshot(self.connection, permit=permit)
        require(type(data) is dict and set(data) == {"identity", "catalog", "transaction"}, "Incomplete database snapshot")
        m = self.authority.manifest
        verify_tcp_rows(m, permit.target.receipt, data["identity"], json.loads(permit.target.bootstrap_json), phase=phase)
        if phase == "empty":
            require(data["catalog"] == {"constraints": {}, "indexes": {}, "triggers": {}, "functions": {}}, "Empty schema catalog required")
        else:
            expected = important_catalog_contract()
            require(type(data["catalog"]) is dict and set(data["catalog"]) == set(expected), "Incomplete catalog evidence")
            for group, rows in expected.items():
                require(type(data["catalog"][group]) is dict and all(canonical(data["catalog"][group].get(k)) == canonical(v)
                    for k, v in rows.items()), "Schema constraint/index/trigger contract mismatch")
        require(canonical(data["transaction"]) == canonical({"isolation": "repeatable read", "read_only": True,
            "independent_connection": True, "source_write_count": 0}), "Read-only independent reporting transaction required")
        receipt = InspectionReceipt(self.authority, permit.target, phase)
        _inspections.add(receipt)
        return receipt


def migration_plan(authority, permit, *, empty_inspection):
    authority.require(permit, Operation.MIGRATE)
    require(type(empty_inspection) is InspectionReceipt and empty_inspection in _inspections
        and empty_inspection.authority is authority and empty_inspection.target is permit.target
        and empty_inspection.phase == "empty", "Matching issued empty-schema verification required")
    return {"mode": "offline_mock", "direction": "upgrade", "revision": permit.revision,
        "executable": False, "recheck_identity_before_execution": True}


def lifecycle_plan(authority, permit, *, operation):
    require(operation in {Operation.ROLE, Operation.SHUTDOWN, Operation.CLEANUP}, "Unsupported lifecycle operation")
    authority.require(permit, operation)
    return {"mode": "offline_mock", "operation": operation.value,
        "resources": authority.provenance(permit.target)["resources"], "executable": False,
        "wildcards": False, "preserve_records": operation is not Operation.CLEANUP,
        "requires_fresh_identity_at_execution": True}
