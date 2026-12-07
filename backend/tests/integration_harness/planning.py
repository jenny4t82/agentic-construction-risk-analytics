"""Pre-creation identity contract, intentionally WITHOUT future runtime IDs."""
from dataclasses import dataclass
import ipaddress
import json
from pathlib import Path
import re
from weakref import WeakSet

from .authorization import OfflineAuthority, Operation, canonical, digest
from .safety import FORBIDDEN_PORTS, PROTECTED_DATABASES, REVISION, SHARED_EVIDENCE, SafetyError, no_links, require

_plans = WeakSet()


@dataclass(frozen=True, eq=False, repr=False)
class PrecreationPlan:
    _json: str

    def __repr__(self):
        return "PrecreationPlan(<names/configuration only; no runtime identity proof>)"

    def __getattr__(self, name):
        record = json.loads(self._json)
        if name in record:
            return record[name]
        raise AttributeError(name)

    @property
    def digest(self):
        return digest(json.loads(self._json))

    def public_plan(self):
        return {k:v for k,v in json.loads(self._json).items() if k not in {"schema_version", "run_id", "nonce"}}

    @classmethod
    def parse(cls, record, *, approved_parent):
        fields = {"schema_version", "run_id", "nonce", "container_name", "database", "role", "volume_name",
            "network_name", "network_subnet", "container_address", "image_reference", "postgres_version",
            "host", "database_port", "backend_port", "frontend_port", "run_root", "evidence_root",
            "artifact_root", "expected_revision", "replicas", "host_directory_mounts"}
        require(type(record) is dict and set(record) == fields, "Exact pre-creation fields required; no invented runtime IDs")
        strings=fields-{"database_port","backend_port","frontend_port","replicas","host_directory_mounts"}
        require(all(type(record[k]) is str for k in strings), "Invalid pre-creation scalar types")
        require(record["schema_version"] == "r005-precreation-v1", "Unknown pre-creation schema")
        run=record["run_id"]
        require(bool(re.fullmatch(r"[0-9a-f]{32}",run)) and bool(re.fullmatch(r"[0-9a-f]{32}",record["nonce"])), "Explicit run ID/nonce required")
        for field,prefix in (("container_name","safesite-r005b-"),("database","safesite_r005b_"),
            ("role","r005b_owner_"),("volume_name","safesite-r005b-data-"),("network_name","safesite-r005b-net-")):
            require(record[field] == prefix+run, "Pre-creation names must be run-bound")
        require(record["database"] not in PROTECTED_DATABASES and record["host"] == "127.0.0.1", "Protected or unknown target")
        require(bool(re.fullmatch(r"postgres:16-alpine@sha256:[0-9a-f]{64}",record["image_reference"]))
            and bool(re.fullmatch(r"16\.[0-9]+",record["postgres_version"])), "Pinned PostgreSQL image/version required")
        ports=[record[k] for k in ("database_port","backend_port","frontend_port")]
        require(all(type(p) is int and 1024 <= p <= 65535 and p not in FORBIDDEN_PORTS for p in ports)
            and len(set(ports)) == 3, "Invalid/conflicting pre-creation ports")
        require(type(record["replicas"]) is int and record["replicas"] == 1 and record["host_directory_mounts"] == [], "Exactly one fresh environment; no host mounts")
        try:
            subnet=ipaddress.ip_network(record["network_subnet"],strict=True)
            address=ipaddress.ip_address(record["container_address"])
            require(subnet.version == 4 and address in subnet and address not in (subnet.network_address,subnet.broadcast_address)
                and any(subnet.subnet_of(ipaddress.ip_network(block)) for block in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")), "Private approved network required")
        except ValueError:
            raise SafetyError("Invalid pre-creation network") from None
        require(record["expected_revision"] == REVISION, "Only explicit 0006 revision can be planned")
        parent=Path(approved_parent);root=Path(record["run_root"])
        no_links(parent)
        require(parent.is_absolute() and parent.is_dir() and not str(parent).startswith(("\\\\","//")), "Approved local existing parent required")
        for key in ("run_root","evidence_root","artifact_root"):
            no_links(Path(record[key]))
            require(".." not in record[key].replace("\\","/").split("/"), "Storage traversal forbidden")
        require(root == parent/run and root.is_absolute() and not root.exists(), "Fresh run-specific root required")
        require(Path(record["evidence_root"]) == root/"evidence" and Path(record["artifact_root"]) == root/"artifacts", "Private child directories required")
        shared=SHARED_EVIDENCE.resolve()
        require(not root.resolve().is_relative_to(shared) and not shared.is_relative_to(root.resolve()), "Shared evidence storage rejected")
        plan=cls(canonical(record));_plans.add(plan)
        return plan


class PrecreationAuthority(OfflineAuthority):
    """Separate capability domain: cannot mint database/service/lifecycle permits."""
    def __init__(self, plan, *, inspector_key, approver_key, clock):
        require(type(plan) is PrecreationPlan and plan in _plans, "Issued validated pre-creation plan required")
        super().__init__(plan,nonce=plan.nonce,inspector_key=inspector_key,approver_key=approver_key,
            allowed_operations=frozenset({Operation.CREATE}),clock=clock)
