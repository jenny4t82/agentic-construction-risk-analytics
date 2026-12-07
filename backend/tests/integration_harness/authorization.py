"""Offline capability model. No Docker, SQL, socket or process executors.

Inspector and approver HMAC keys are independently pinned by the future trusted
controller, NOT read from a manifest or attestation. Tests use synthetic keys.
This protects against substituted/edited evidence, not arbitrary code execution
inside that trusted controller. All issued capabilities remain offline-only.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import hashlib
import hmac
import json
import math
import re
import time
from weakref import WeakSet

from .safety import Inventory, Manifest, SafetyError, require, require_receipt, verify_metadata


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


class Operation(str, Enum):
    METADATA = "verify_metadata"
    CREATE = "create_resources"
    ROLE = "create_restricted_role"
    DATABASE = "verify_database"
    MIGRATE = "migrate_0006"
    WRITE = "write_synthetic"
    BACKEND = "launch_backend"
    FRONTEND = "launch_frontend"
    BROWSER = "authenticated_browser"
    SHUTDOWN = "shutdown"
    CLEANUP = "cleanup_exact_resources"


@dataclass(frozen=True, repr=False)
class SignedEnvelope:
    body: str = field(repr=False)
    signature: str = field(repr=False)

    def __repr__(self):
        return "SignedEnvelope(<redacted; not authority until verified>)"


@dataclass(frozen=True, eq=False, repr=False)
class VerifiedTarget:
    receipt: object = field(repr=False)
    bootstrap_json: str = field(repr=False)
    evidence_digest: str
    expires_at: float

    def __repr__(self):
        return "VerifiedTarget(<offline verified evidence>)"


@dataclass(frozen=True, eq=False, repr=False)
class Permit:
    operation: Operation
    manifest_digest: str
    policy_digest: str
    target: VerifiedTarget = field(repr=False)
    approval_id: str
    revision: str | None
    scenarios: tuple[str, ...]
    expires_at: float

    def __repr__(self):
        return "Permit(<offline exact-operation capability>)"


def resource_identity(m):
    return {"container_id": m.container_id, "volume_name": m.volume_name, "network_id": m.network_id,
        "image_id": m.image_id, "database": m.database, "role": m.role, "host": m.host,
        "database_port": m.database_port, "backend_port": m.backend_port, "frontend_port": m.frontend_port}


class OfflineAuthority:
    """Verify externally signed synthetic evidence; never execute an operation.

    Constructor keys must come from the trusted controller's secure provisioning
    channel. Supplying a key from an untrusted manifest defeats the trust model.
    A fresh authority/nonce is required for each future run. No live mode exists.
    """
    def __init__(self, manifest: Manifest, *, nonce: str, inspector_key: bytes,
                 approver_key: bytes, allowed_operations: frozenset[Operation], clock=time.time):
        require(type(nonce) is str and bool(re.fullmatch(r"[0-9a-f]{32}", nonce)), "Explicit run nonce required")
        require(type(inspector_key) is bytes and type(approver_key) is bytes
            and len(inspector_key) >= 32 and len(approver_key) >= 32 and inspector_key != approver_key,
            "Separate pinned inspector/approver trust keys required")
        require(type(allowed_operations) is frozenset and bool(allowed_operations)
            and all(type(op) is Operation for op in allowed_operations), "Exact operation allowlist required")
        require(callable(clock), "Trusted clock required")
        self.manifest, self.nonce, self.clock = manifest, nonce, clock
        self._inspector_key, self._approver_key = inspector_key, approver_key
        self.allowed_operations = allowed_operations
        self.policy_digest = digest({"manifest": manifest.digest, "nonce": nonce,
            "operations": sorted(op.value for op in allowed_operations)})
        self._targets, self._permits = WeakSet(), WeakSet()
        self._revoked = set()
        self._used_approval_ids = set()

    def __repr__(self):
        return "OfflineAuthority(<pinned trust keys redacted; execution disabled>)"

    def _verify(self, envelope, *, kind, key):
        require(type(envelope) is SignedEnvelope and type(envelope.body) is str
            and type(envelope.signature) is str, "Signed independent evidence required")
        require(len(envelope.body) <= 1_000_000 and bool(re.fullmatch(r"[0-9a-f]{64}", envelope.signature)),
            "Malformed signed evidence rejected")
        expected = hmac.new(key, envelope.body.encode(), hashlib.sha256).hexdigest()
        require(hmac.compare_digest(expected, envelope.signature), "Unverified or forged signed evidence")
        try:
            body = json.loads(envelope.body)
            require(canonical(body) == envelope.body, "Noncanonical evidence rejected")
            require(type(body) is dict and set(body) == {"kind", "run_id", "nonce", "manifest_digest",
                "policy_digest", "issued_at", "expires_at", "evidence_id", "payload"}, "Incomplete signed evidence")
            require(body["kind"] == kind and body["run_id"] == self.manifest.run_id
                and body["nonce"] == self.nonce and body["manifest_digest"] == self.manifest.digest
                and body["policy_digest"] == self.policy_digest, "Signed evidence scope mismatch")
            require(type(body["evidence_id"]) is str and bool(re.fullmatch(r"[0-9a-f]{32}", body["evidence_id"])), "Evidence identifier required")
            a, b, now = body["issued_at"], body["expires_at"], self.clock()
            require(type(a) in (int, float) and type(b) in (int, float) and math.isfinite(a)
                and math.isfinite(b) and a <= now < b and 0 < b-a <= 300, "Expired/future evidence rejected")
            return body
        except (TypeError, ValueError, KeyError):
            raise SafetyError("Invalid or out-of-scope signed evidence") from None

    def verify_runtime(self, envelope: SignedEnvelope) -> VerifiedTarget:
        require(Operation.METADATA in self.allowed_operations, "Metadata verification not approved in run scope")
        body = self._verify(envelope, kind="runtime", key=self._inspector_key)
        payload = body["payload"]
        require(type(payload) is dict and set(payload) == {"metadata", "inventory", "bootstrap"}, "Independent runtime inventory required")
        raw = payload["inventory"]
        require(type(raw) is dict and set(raw) == set(Inventory.__dataclass_fields__)
            and all(type(v) is list and v and all(type(item) is str for item in v) and len(set(v)) == len(v)
                    for v in raw.values()), "Nonempty signed pre-creation inventory required")
        inventory = Inventory(**{k: frozenset(v) for k, v in raw.items()})
        receipt = verify_metadata(self.manifest, payload["metadata"], inventory=inventory,
            approved_manifest_digest=self.manifest.digest)
        boot = payload["bootstrap"]
        require(type(boot) is dict and set(boot) == {"server_address", "server_port", "server_version", "system_identifier", "server_start"}, "Independent bootstrap server identity required")
        require(boot["server_address"] == self.manifest.container_address and type(boot["server_port"]) is int
            and boot["server_port"] == 5432 and boot["server_version"] == self.manifest.postgres_version
            and all(type(boot[k]) is str and boot[k] for k in ("system_identifier", "server_start")), "Bootstrap server mismatch")
        target = VerifiedTarget(receipt, canonical(boot), digest(body), body["expires_at"])
        self._targets.add(target)
        return target

    def check_target(self, target):
        require(type(target) is VerifiedTarget and target in self._targets
            and self.clock() < target.expires_at, "Fresh independently verified target required")
        require_receipt(self.manifest, target.receipt)

    def approval_payload(self, operation: Operation, *, target: VerifiedTarget, scenarios=(), revision=None):
        """Nonsecret expected shape; generating this is NOT approval."""
        require(type(operation) is Operation, "Unknown operation")
        self.check_target(target)
        return {"operation": operation.value, "resources": resource_identity(self.manifest),
                "runtime_evidence_digest": target.evidence_digest, "revision": revision, "scenarios": list(scenarios)}

    def permit(self, operation: Operation, target: VerifiedTarget, approval: SignedEnvelope) -> Permit:
        self.check_target(target)
        require(type(operation) is Operation and operation in self.allowed_operations, "Operation not in exact run scope")
        require(operation is not Operation.CREATE, "Creation needs a separately approved pre-creation plan; no creation executor exists")
        kind = "cleanup_approval" if operation is Operation.CLEANUP else "operation_approval"
        body = self._verify(approval, kind=kind, key=self._approver_key)
        payload = body["payload"]
        require(type(payload) is dict and set(payload) == {"operation", "resources", "runtime_evidence_digest", "revision", "scenarios"}, "Exact operation approval required")
        require(payload["operation"] == operation.value and canonical(payload["resources"]) == canonical(resource_identity(self.manifest)), "Approved resource identity mismatch")
        require(payload["runtime_evidence_digest"] == target.evidence_digest, "Approval refers to different runtime evidence")
        from .scenarios import SCENARIOS
        selected = payload["scenarios"]
        require(type(selected) is list and all(type(s) is str for s in selected)
            and len(set(selected)) == len(selected) and set(selected) <= {s.identifier for s in SCENARIOS}, "Unknown or duplicate scenario selection")
        require(bool(selected) if operation in {Operation.WRITE, Operation.BROWSER} else not selected, "Scenario scope inappropriate for operation")
        revision = payload["revision"]
        require(revision == self.manifest.expected_revision if operation is Operation.MIGRATE else revision is None, "Migration revision not explicitly approved")
        require(body["evidence_id"] not in self._used_approval_ids, "Approval already consumed; reuse the issued permit for retries")
        permit = Permit(operation, self.manifest.digest, self.policy_digest, target, body["evidence_id"],
                        revision, tuple(selected), min(body["expires_at"], target.expires_at))
        self._permits.add(permit)
        self._used_approval_ids.add(body["evidence_id"])
        return permit

    def require(self, permit, operation: Operation):
        require(type(permit) is Permit and permit in self._permits and permit.approval_id not in self._revoked
            and permit.operation is operation and permit.manifest_digest == self.manifest.digest
            and permit.policy_digest == self.policy_digest and self.clock() < permit.expires_at,
            "Matching fresh exact-operation permit required")
        self.check_target(permit.target)

    def revoke(self, permit):
        require(permit in self._permits, "Unknown permit")
        self._revoked.add(permit.approval_id)

    def provenance(self, target):
        self.check_target(target)
        return {"mode": "offline_mock", "manifest_digest": self.manifest.digest,
            "policy_digest": self.policy_digest, "evidence_digest": target.evidence_digest,
            "resources": resource_identity(self.manifest), "secrets_included": False, "live_verified": False}

    def creation_configuration(self, inventory_evidence, approval):
        """Pre-creation names/image/ports only; captures no invented future IDs.

        Full observed IDs must be captured into a newly approved post-creation
        manifest before any database/role/migration/service operation.
        """
        from .planning import PrecreationPlan
        require(type(self.manifest) is PrecreationPlan and Operation.CREATE in self.allowed_operations,
            "Separate pre-creation authority required; never invent future runtime IDs")
        signed = self._verify(inventory_evidence, kind="precreation_inventory", key=self._inspector_key)
        raw = signed["payload"]
        require(type(raw) is dict and set(raw) == set(Inventory.__dataclass_fields__)
            and all(type(v) is list and bool(v) and all(type(x) is str for x in v) for v in raw.values()),
            "Independent populated pre-creation inventory required")
        m = self.manifest
        require(m.container_name not in raw["containers"] and m.volume_name not in raw["volumes"]
            and m.network_name not in raw["networks"] and m.database not in raw["databases"]
            and m.role not in raw["roles"], "Existing resource creation forbidden")
        plan = m.public_plan()
        body = self._verify(approval, kind="creation_approval", key=self._approver_key)
        require(canonical(body["payload"]) == canonical(plan), "Exact fresh creation plan approval required")
        require(body["evidence_id"] not in self._used_approval_ids, "Creation approval already consumed")
        self._used_approval_ids.add(body["evidence_id"])
        return {"mode": "offline_mock", "plan": plan, "executable": False,
            "must_capture_and_reapprove_full_runtime_ids": True, "credential_channel_implemented": False}
