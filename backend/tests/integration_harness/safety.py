"""Manifest-bound DRY-RUN safety boundary; deliberately contains no executors.

Metadata must eventually come from separately authorized, independent inspectors.
Mock receipts here are not authority to connect, migrate, launch or clean up.
Historical postgres_test_safety.py remains unchanged and is never bypassed.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import ipaddress
import json
from pathlib import Path, PureWindowsPath
import re
import secrets
import sys
from weakref import WeakSet
from typing import Mapping
from urllib.parse import urlsplit, unquote, parse_qsl

ROOT = Path(__file__).resolve().parents[3]
SHARED_EVIDENCE = ROOT / "data" / "observations"
PROTECTED_DATABASES = frozenset({"safesite_local", "safesite_demo", "safesite_restore_test",
    "construction_risk_db", "safesite_compliance_test", "safesite_insurance_test"})
PROTECTED_CONTAINERS = frozenset({
    "df0acf2651fd56e555d38dbc666fe4f63a1627697acb43f800639836d1068796",
    "d9321dee064c0008de87fac6714a4f67a275aa1eddea696866cd7fd434b60679"})
FORBIDDEN_PORTS = frozenset({5432, 8000, 5173, 5189, 5191, 55439, 55440})
OPERATIONS = frozenset({"plan", "verify_metadata", "verify_tcp_identity", "migrate_0006",
    "seed_synthetic", "launch_backend", "launch_frontend", "browser", "shutdown"})
REVISION = "0006_insurance_integrity"
EXPECTED_TABLES = frozenset({"alembic_version", "user_accounts", "observations", "agent_workflow_runs",
    "detected_hazards", "risk_assessments", "safety_recommendations", "alerts", "work_area_policy_assignments",
    "compliance_evaluations", "compliance_evaluation_results", "compliance_reviews", "insurance_incident_drafts",
    "insurance_incident_draft_revisions", "insurance_assessment_snapshots", "insurance_human_reviews"})
_validated_manifests = WeakSet()
_issued_receipts = WeakSet()


class SafetyError(ValueError):
    """Controlled messages never contain URLs, secrets or inspector payloads."""


def require(condition, message):
    if not condition:
        raise SafetyError(message)


def no_links(path: Path):
    require(not any(p.is_symlink() or (hasattr(p, "is_junction") and p.is_junction())
                    for p in (path, *path.parents)), "Linked/reparse storage paths are forbidden")


@dataclass(frozen=True, eq=False)
class Manifest:
    schema_version: str
    mode: str
    run_id: str
    container_name: str
    container_id: str
    image_reference: str
    image_id: str
    postgres_version: str
    database: str
    role: str
    host: str
    database_port: int
    backend_port: int
    frontend_port: int
    volume_name: str
    network_name: str
    network_id: str
    network_subnet: str
    container_address: str
    run_root: str
    evidence_root: str
    artifact_root: str
    expected_revision: str
    allowed_operations: tuple[str, ...]

    @classmethod
    def parse(cls, record: dict, *, approved_parent: Path) -> Manifest:
        require(isinstance(record, dict) and set(record) == set(cls.__dataclass_fields__), "Manifest fields are missing or unknown")
        values = dict(record)
        require(isinstance(values["allowed_operations"], list) and all(type(x) is str for x in values["allowed_operations"]), "Operations must be explicit")
        values["allowed_operations"] = tuple(values["allowed_operations"])
        require(all(type(v) is str for k, v in values.items() if k not in {"allowed_operations", "database_port", "backend_port", "frontend_port"}), "Manifest scalar types are invalid")
        m = cls(**values)
        require(m.schema_version == "r005-manifest-v1" and m.mode == "dry_run", "R005A accepts dry-run manifests only")
        require(bool(re.fullmatch(r"[0-9a-f]{32}", m.run_id)), "Run identifier must be a unique nonce")
        require(m.database.casefold() not in PROTECTED_DATABASES, "Protected database")
        require(m.database == "safesite_r005b_" + m.run_id and m.role == "r005b_owner_" + m.run_id, "Database/role is not run-bound")
        require(m.container_name == "safesite-r005b-" + m.run_id, "Container name is not run-bound")
        require(m.container_id not in PROTECTED_CONTAINERS and bool(re.fullmatch(r"[0-9a-f]{64}", m.container_id)), "Protected or invalid container identity")
        require(bool(re.fullmatch(r"postgres:16-alpine@sha256:[0-9a-f]{64}", m.image_reference)), "Immutable PostgreSQL image reference required")
        require(bool(re.fullmatch(r"sha256:[0-9a-f]{64}", m.image_id)), "Exact image ID required")
        require(bool(re.fullmatch(r"16\.[0-9]+", m.postgres_version)), "Exact PostgreSQL version required")
        require(m.host == "127.0.0.1", "Only exact loopback TCP is permitted")
        ports = (m.database_port, m.backend_port, m.frontend_port)
        require(all(type(p) is int and 1024 <= p <= 65535 and p not in FORBIDDEN_PORTS for p in ports)
                and len(set(ports)) == 3, "Ports are protected, invalid or conflicting")
        require(m.volume_name == "safesite-r005b-data-" + m.run_id, "Volume is not run-bound")
        require(m.network_name == "safesite-r005b-net-" + m.run_id and bool(re.fullmatch(r"[0-9a-f]{64}", m.network_id)), "Network is not run-bound")
        try:
            subnet = ipaddress.ip_network(m.network_subnet, strict=True)
            address = ipaddress.ip_address(m.container_address)
            require(subnet.version == 4 and address in subnet and address not in (subnet.network_address, subnet.broadcast_address)
                and any(subnet.subnet_of(ipaddress.ip_network(block)) for block in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")), "Private approved container network required")
        except ValueError:
            raise SafetyError("Private approved container network required") from None
        require(m.expected_revision == REVISION, "Explicit migration revision required")
        require(set(m.allowed_operations) <= OPERATIONS and {"plan", "verify_metadata"} <= set(m.allowed_operations)
                and len(set(m.allowed_operations)) == len(m.allowed_operations), "Unauthorized operation or cleanup request")
        parent = Path(approved_parent)
        no_links(parent)
        require(parent.is_absolute() and parent.is_dir() and not str(parent).startswith(("\\\\", "//")), "Approved local existing parent required")
        for raw in (m.run_root, m.evidence_root, m.artifact_root):
            require(".." not in raw.replace("\\", "/").split("/"), "Storage traversal forbidden")
            no_links(Path(raw))
        run = Path(m.run_root)
        require(run.is_absolute() and run == parent / m.run_id, "Unexpected run storage path")
        require(not run.exists(), "Historical/existing run storage cannot be reused")
        require(Path(m.evidence_root) == run / "evidence" and Path(m.artifact_root) == run / "artifacts", "Unexpected evidence/artifact path")
        shared = SHARED_EVIDENCE.resolve()
        require(not run.resolve().is_relative_to(shared) and not shared.is_relative_to(run.resolve()), "Shared evidence storage forbidden")
        _validated_manifests.add(m)
        return m

    @property
    def digest(self):
        return hashlib.sha256(json.dumps(self.__dict__, sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True)
class Inventory:
    """Independent PRE-CREATION inventory, mocked in R005A. Never default empty."""
    containers: frozenset[str]
    volumes: frozenset[str]
    networks: frozenset[str]
    databases: frozenset[str]
    roles: frozenset[str]


@dataclass(frozen=True, eq=False)
class DryRunReceipt:
    manifest_digest: str
    metadata_digest: str
    mode: str = "dry_run"


def verify_metadata(m: Manifest, observed: Mapping, *, inventory: Inventory,
                    approved_manifest_digest: str) -> DryRunReceipt:
    """Pure comparison only; no Docker inspection or network operation."""
    require(m in _validated_manifests, "Manifest has not been validated")
    require(approved_manifest_digest == m.digest, "Manifest differs from independently approved plan")
    require(isinstance(inventory, Inventory) and all(isinstance(v, frozenset) and v for v in inventory.__dict__.values()), "Independent populated inventory required")
    require(m.container_id not in inventory.containers and m.container_name not in inventory.containers
            and m.volume_name not in inventory.volumes and m.network_id not in inventory.networks
            and m.network_name not in inventory.networks and m.database not in inventory.databases
            and m.role not in inventory.roles, "Existing resource cannot be reused")
    expected = {"container_id": m.container_id, "container_name": m.container_name,
        "image_id": m.image_id, "image_reference": m.image_reference,
        "labels": {"purpose": "safesite-r005b-disposable", "run": m.run_id},
        "bindings": [{"container_port": 5432, "protocol": "tcp", "host": m.host, "port": m.database_port}],
        "mounts": [{"type": "volume", "name": m.volume_name, "destination": "/var/lib/postgresql/data", "read_write": True}],
        "volume": {"name": m.volume_name, "driver": "local", "options": {}, "labels": {"purpose": "safesite-r005b-disposable", "run": m.run_id}},
        "network": {"name": m.network_name, "id": m.network_id, "internal": True, "subnet": m.network_subnet,
                    "container_address": m.container_address, "labels": {"purpose": "safesite-r005b-disposable", "run": m.run_id}},
        "privileged": False, "host_network": False, "extra_networks": [], "docker_socket_mounted": False}
    require(json.dumps(dict(observed), sort_keys=True) == json.dumps(expected, sort_keys=True), "Container/image/volume/network verification failed")
    receipt = DryRunReceipt(m.digest, hashlib.sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest())
    _issued_receipts.add(receipt)
    return receipt


def require_receipt(m, receipt):
    require(m in _validated_manifests and isinstance(receipt, DryRunReceipt) and receipt in _issued_receipts
            and receipt.mode == "dry_run" and receipt.manifest_digest == m.digest,
            "Matching independently verified dry-run receipt required")


def verify_tcp_rows(m: Manifest, receipt: DryRunReceipt, rows: Mapping, bootstrap: Mapping, *, phase: str):
    """Mock rows only here; R005B must independently obtain both identity readings."""
    require_receipt(m, receipt)
    expected_keys = {"database", "user", "server_address", "server_port", "server_version", "system_identifier", "server_start",
        "login", "superuser", "createdb", "createrole", "replication", "bypassrls", "unsafe_inheritance",
        "owns_database", "owns_public_schema", "can_create", "schema", "tables", "revisions"}
    require(set(rows) == expected_keys and set(bootstrap) == {"server_address", "server_port", "server_version", "system_identifier", "server_start"}, "Incomplete connection identity")
    require(all(rows[k] == bootstrap[k] for k in bootstrap) and rows["server_port"] == 5432
        and rows["server_address"] == m.container_address and rows["server_version"] == m.postgres_version
        and bool(rows["system_identifier"]) and bool(rows["server_start"]), "TCP identity differs from independently verified server")
    require(rows["database"] == m.database and rows["user"] == m.role and rows["schema"] == "public", "Connected target mismatch")
    require(all(rows[k] is False for k in ("superuser", "createdb", "createrole", "replication", "bypassrls", "unsafe_inheritance"))
        and all(rows[k] is True for k in ("login", "owns_database", "owns_public_schema", "can_create")), "Restricted ownership/role privileges required")
    require(phase in {"empty", "migrated"}, "Unknown schema phase")
    if phase == "empty":
        require(rows["tables"] == [] and rows["revisions"] == [], "New empty schema required; no reset permitted")
    else:
        require(rows["revisions"] == [REVISION] and isinstance(rows["tables"], list)
            and len(rows["tables"]) == len(EXPECTED_TABLES) and set(rows["tables"]) == EXPECTED_TABLES, "Expected migrated schema required")


def clean_environment(inherited: Mapping[str, str]) -> dict[str, str]:
    """Build a minimal child environment, not a copy with a few exclusions."""
    allowed = {"SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "TEMP", "TMP"}
    return {k.upper(): v for k, v in inherited.items() if k.upper() in allowed}


@contextmanager
def block_environment_files(dotenv_module):
    """Install BEFORE application/database imports in the future private child."""
    require(not any(name in sys.modules for name in ("app.main", "backend.app.main", "app.database", "backend.app.database")),
            "Environment guard must precede application imports")
    originals = {name:getattr(dotenv_module, name) for name in ("load_dotenv", "dotenv_values")}
    def reject(*args, **kwargs):
        raise SafetyError("Application environment files are forbidden")
    for name in originals:
        setattr(dotenv_module, name, reject)
    try:
        yield
    finally:
        for name, function in originals.items():
            setattr(dotenv_module, name, function)


def validate_explicit_url(m: Manifest, receipt: DryRunReceipt, explicit: str | None, *, inherited: Mapping[str, str]):
    require_receipt(m, receipt)
    require(not any(v for k, v in inherited.items() if k.upper().startswith("PG") or "DATABASE" in k.upper()
                    or k.upper().startswith("SAFESITE_")), "Inherited database/auth configuration rejected")
    require(type(explicit) is str and bool(explicit), "Explicit test-only URL required; no environment fallback")
    try:
        require(not any(ord(c) < 32 for c in explicit), "Invalid connection configuration")
        url = urlsplit(explicit)
        require(url.scheme == "postgresql+psycopg" and url.hostname == m.host and url.port == m.database_port
            and unquote(url.username or "") == m.role and url.path == "/" + m.database and bool(url.password)
            and not url.query and not url.fragment and url.netloc.count("@") == 1, "Explicit connection target mismatch")
        require(all(ord(c) >= 32 for c in unquote(url.password)), "Invalid connection configuration")
    except (TypeError, ValueError):
        raise SafetyError("Explicit connection target mismatch") from None


@dataclass(repr=False)
class ChildEnvironment:
    _values: dict[str, str] = field(repr=False)

    def __repr__(self):
        return "ChildEnvironment(<redacted process-only values; DRY RUN>)"

    def for_child(self):
        return dict(self._values)


def child_environment(m: Manifest, receipt: DryRunReceipt, *, explicit_test_url: str | None,
                      inherited: Mapping[str, str]) -> ChildEnvironment:
    values = clean_environment(inherited)
    validate_explicit_url(m, receipt, explicit_test_url, inherited=values)
    values.update(DATABASE_URL=explicit_test_url, TEST_DATABASE_URL=explicit_test_url,
        PYTHON_DOTENV_DISABLED="1", PYTHONDONTWRITEBYTECODE="1", HAZARD_DETECTOR_MODE="mock",
        YOLO_AUTOINSTALL="False", SAFESITE_JWT_SECRET=secrets.token_urlsafe(48), R005_RUN_ID=m.run_id,
        R005_MODE="dry_run")
    return ChildEnvironment(values)


def claim_fresh_storage(m: Manifest, receipt: DryRunReceipt):
    require_receipt(m, receipt)
    root = Path(m.run_root)
    no_links(root)
    require(not root.exists(), "Historical/existing run storage cannot be reused")
    root.mkdir(exist_ok=False)
    (root / "evidence").mkdir()
    (root / "artifacts").mkdir()
    (root / "run-manifest.sha256").write_text(m.digest, encoding="ascii")


def evidence_path(m: Manifest, receipt: DryRunReceipt, relative: str) -> Path:
    require_receipt(m, receipt)
    root = Path(m.evidence_root)
    no_links(root)
    marker = Path(m.run_root) / "run-manifest.sha256"
    no_links(marker)
    require(marker.is_file() and marker.read_text(encoding="ascii") == m.digest, "Run storage marker mismatch")
    require(type(relative) is str and bool(relative) and not PureWindowsPath(relative).drive
            and not relative.startswith(("/", "\\")) and "\\" not in relative
            and all(p not in {"", ".", ".."} for p in relative.split("/"))
            and bool(re.fullmatch(r"[A-Za-z0-9_./-]+", relative)), "Arbitrary evidence path rejected")
    target = root / relative
    no_links(target)
    require(target.resolve().is_relative_to(root.resolve()), "Evidence escaped approved root")
    return target


def read_evidence(m: Manifest, receipt: DryRunReceipt, relative: str) -> bytes | None:
    target = evidence_path(m, receipt, relative)
    return target.read_bytes() if target.is_file() else None


@contextmanager
def bind_evidence(m: Manifest, receipt: DryRunReceipt, storage_module):
    evidence_path(m, receipt, "binding-check")
    original = storage_module.OBSERVATION_IMAGE_ROOT
    originals = {}
    for name in ("save_observation_images", "get_observation_image_path"):
        function = getattr(storage_module, name, None)
        if callable(function):
            originals[name] = function
            def checked(observation_id, *args, _function=function, **kwargs):
                require(storage_module.OBSERVATION_IMAGE_ROOT == Path(m.evidence_root), "Evidence root changed during run")
                key = hashlib.sha256(observation_id.encode("utf8")).hexdigest()
                evidence_path(m, receipt, key + "/binding-check")
                return _function(observation_id, *args, **kwargs)
            setattr(storage_module, name, checked)
    storage_module.OBSERVATION_IMAGE_ROOT = Path(m.evidence_root)
    try:
        yield
    finally:
        for name, function in originals.items():
            setattr(storage_module, name, function)
        storage_module.OBSERVATION_IMAGE_ROOT = original


def api_destination(m: Manifest, relative: str) -> str:
    require(relative.startswith("/") and not relative.startswith("//") and "\\" not in relative
        and not any(ord(c) < 32 for c in relative) and "#" not in relative, "External or ambiguous API destination")
    parts = urlsplit(relative)
    require("%" not in parts.path and ".." not in parts.path.split("/") and "." not in parts.path.split("/"), "Ambiguous API path")
    require(not any(k.casefold() in {"token", "access_token", "password", "authorization", "jwt"}
                    for k, _ in parse_qsl(parts.query)), "Credentials cannot be placed in URLs")
    prefix = parts.path.split("/")[1]
    require(prefix in {"auth", "health", "assessments", "observations", "observation-query", "alerts",
        "safety-cases", "compliance", "insurance", "analytics", "reports"}, "Unapproved API destination")
    return f"http://127.0.0.1:{m.backend_port}{relative}"


def launch_blueprint(m: Manifest, receipt: DryRunReceipt, port_availability: Mapping[int, bool]):
    require_receipt(m, receipt)
    ports = {m.database_port, m.backend_port, m.frontend_port}
    require(set(port_availability) == ports and all(v is True for v in port_availability.values()), "Exact approved ports must be free/reserved")
    return {"mode": "dry_run", "backend": {"host": m.host, "port": m.backend_port,
        "app": "backend.app.main:app", "evidence_module": "backend.app.image_storage", "access_log": False},
        "frontend": {"host": m.host, "port": m.frontend_port, "proxy_target": f"http://127.0.0.1:{m.backend_port}",
                     "fallback": None, "log_headers": False, "follow_redirects": False,
                     "reject_host_override": True, "strip_hop_headers": True, "credentials_in_urls": False},
        "python_flags": ["-I", "-B"], "requires_preimport_dotenv_block": True,
        "migration_revision": REVISION, "requires_os_network_controls": True,
        "requires_held_port_reservations": True, "executable": False}


def authorize_execution(m: Manifest, operation: str):
    require(operation in m.allowed_operations, "Operation not declared; cleanup/destructive operations denied")
    raise SafetyError("R005A is dry-run only; live execution requires separate R005B authorization and adapter")
