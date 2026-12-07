"""Entirely synthetic metadata for offline tests, never Docker inspection output."""
from pathlib import Path
from .safety import Inventory, PROTECTED_CONTAINERS, PROTECTED_DATABASES


def manifest_record(parent: Path):
    run = "1" * 32
    root = parent / run
    return dict(schema_version="r005-manifest-v1", mode="dry_run", run_id=run,
        container_name="safesite-r005b-" + run, container_id="2" * 64,
        image_reference="postgres:16-alpine@sha256:" + "3" * 64, image_id="sha256:" + "4" * 64,
        postgres_version="16.16", database="safesite_r005b_" + run, role="r005b_owner_" + run,
        host="127.0.0.1", database_port=55441, backend_port=18006, frontend_port=18007,
        volume_name="safesite-r005b-data-" + run, network_name="safesite-r005b-net-" + run, network_id="5" * 64,
        network_subnet="172.30.99.0/24", container_address="172.30.99.2",
        run_root=str(root), evidence_root=str(root / "evidence"), artifact_root=str(root / "artifacts"),
        expected_revision="0006_insurance_integrity", allowed_operations=["plan", "verify_metadata"])


def inventory():
    return Inventory(PROTECTED_CONTAINERS, frozenset({"protected-volume"}), frozenset({"protected-network"}),
        PROTECTED_DATABASES, frozenset({"protected-role"}))


def metadata(m):
    labels = {"purpose": "safesite-r005b-disposable", "run": m.run_id}
    return {"container_id": m.container_id, "container_name": m.container_name, "image_id": m.image_id,
        "image_reference": m.image_reference, "labels": labels,
        "bindings": [{"container_port": 5432, "protocol": "tcp", "host": m.host, "port": m.database_port}],
        "mounts": [{"type": "volume", "name": m.volume_name, "destination": "/var/lib/postgresql/data", "read_write": True}],
        "volume": {"name": m.volume_name, "driver": "local", "options": {}, "labels": labels},
        "network": {"name": m.network_name, "id": m.network_id, "internal": True, "subnet": m.network_subnet,
                    "container_address": m.container_address, "labels": labels},
        "privileged": False, "host_network": False, "extra_networks": [], "docker_socket_mounted": False}


def identity_rows(m):
    server = {"server_address": "172.30.99.2", "server_port": 5432, "server_version": m.postgres_version,
        "system_identifier": "synthetic-system-id", "server_start": "2026-12-03T10:00:00Z"}
    rows = {**server, "database": m.database, "user": m.role, "schema": "public", "login": True,
        "superuser": False, "createdb": False, "createrole": False, "replication": False, "bypassrls": False,
        "unsafe_inheritance": False, "owns_database": True, "owns_public_schema": True, "can_create": True,
        "tables": [], "revisions": []}
    return rows, server
