"""R005A offline tests. No Docker, SQL, HTTP, services or real identities."""
import copy
from dataclasses import replace
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend.tests.integration_harness import safety as s
from backend.tests.integration_harness.fixtures import manifest_record, metadata, inventory, identity_rows
from backend.tests.integration_harness.scenarios import SCENARIOS, FixtureLedger, scenario_plan


class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="r005a-offline-")
        self.addCleanup(self.temp.cleanup)  # Only this newly created synthetic test directory.
        self.parent = Path(self.temp.name).resolve()
        self.record = manifest_record(self.parent)
        self.m = s.Manifest.parse(self.record, approved_parent=self.parent)
        self.receipt = s.verify_metadata(self.m, metadata(self.m), inventory=inventory(), approved_manifest_digest=self.m.digest)

    def parse(self, record):
        return s.Manifest.parse(record, approved_parent=self.parent)

    def fake_url(self):
        return f"postgresql+psycopg://{self.m.role}:SYNTHETIC-NOT-A-REAL-PASSWORD@127.0.0.1:{self.m.database_port}/{self.m.database}"

    def test_valid_manifest_and_independent_mock_metadata(self):
        self.assertEqual(self.receipt.mode, "dry_run")
        self.assertEqual(self.receipt.manifest_digest, self.m.digest)

    def test_unknown_manifest_field(self):
        self.record["password"] = "not-permitted"
        with self.assertRaises(s.SafetyError): self.parse(self.record)

    def test_mutated_approved_plan_rejected(self):
        with self.assertRaises(s.SafetyError):
            s.verify_metadata(self.m, metadata(self.m), inventory=inventory(), approved_manifest_digest="0" * 64)

    def test_forged_receipt_rejected(self):
        with self.assertRaises(s.SafetyError):
            s.validate_explicit_url(self.m, s.DryRunReceipt(self.m.digest, "fake"), self.fake_url(), inherited={})

    def test_direct_unvalidated_manifest_rejected(self):
        forged = replace(self.m)
        with self.assertRaises(s.SafetyError):
            s.verify_metadata(forged, metadata(forged), inventory=inventory(), approved_manifest_digest=forged.digest)

    def test_empty_inventory_cannot_disable_comparisons(self):
        with self.assertRaises(s.SafetyError):
            s.verify_metadata(self.m, metadata(self.m), inventory=s.Inventory(*[frozenset()] * 5), approved_manifest_digest=self.m.digest)

    def test_reused_volume_rejected(self):
        with self.assertRaises(s.SafetyError):
            s.verify_metadata(self.m, metadata(self.m), inventory=replace(inventory(), volumes=frozenset({self.m.volume_name})), approved_manifest_digest=self.m.digest)

    def test_reused_container_rejected(self):
        with self.assertRaises(s.SafetyError):
            s.verify_metadata(self.m, metadata(self.m), inventory=replace(inventory(), containers=frozenset({self.m.container_id})), approved_manifest_digest=self.m.digest)

    def test_reused_network_rejected(self):
        with self.assertRaises(s.SafetyError):
            s.verify_metadata(self.m, metadata(self.m), inventory=replace(inventory(), networks=frozenset({self.m.network_id})), approved_manifest_digest=self.m.digest)

    def test_reused_database_and_role_rejected(self):
        for field, value in [("databases", self.m.database), ("roles", self.m.role)]:
            with self.subTest(field=field), self.assertRaises(s.SafetyError):
                s.verify_metadata(self.m, metadata(self.m), inventory=replace(inventory(), **{field:frozenset({value})}), approved_manifest_digest=self.m.digest)

    def test_tcp_identity_empty_schema_only_mock_rows(self):
        rows, bootstrap = identity_rows(self.m)
        s.verify_tcp_rows(self.m, self.receipt, rows, bootstrap, phase="empty")

    def test_tcp_identity_checks_all_role_flags(self):
        for flag in ("superuser", "createdb", "createrole", "replication", "bypassrls", "unsafe_inheritance"):
            rows, bootstrap = identity_rows(self.m); rows[flag] = True
            with self.subTest(flag=flag), self.assertRaises(s.SafetyError): s.verify_tcp_rows(self.m, self.receipt, rows, bootstrap, phase="empty")

    def test_server_identity_requires_independent_match(self):
        for key in ("system_identifier", "server_start", "server_address", "server_port", "server_version"):
            rows, bootstrap = identity_rows(self.m); rows[key] = "wrong"
            with self.subTest(key=key), self.assertRaises(s.SafetyError): s.verify_tcp_rows(self.m, self.receipt, rows, bootstrap, phase="empty")

    def test_owner_schema_login_and_missing_identity_rejected(self):
        for key in ("owns_database", "owns_public_schema", "can_create", "login"):
            rows, bootstrap = identity_rows(self.m); rows[key] = False
            with self.subTest(key=key), self.assertRaises(s.SafetyError): s.verify_tcp_rows(self.m, self.receipt, rows, bootstrap, phase="empty")
        rows, bootstrap = identity_rows(self.m); del rows["server_start"]
        with self.assertRaises(s.SafetyError): s.verify_tcp_rows(self.m, self.receipt, rows, bootstrap, phase="empty")

    def test_nonempty_schema_never_reinitialized(self):
        rows, bootstrap = identity_rows(self.m); rows["tables"] = ["observations"]
        with self.assertRaises(s.SafetyError): s.verify_tcp_rows(self.m, self.receipt, rows, bootstrap, phase="empty")

    def test_exact_migrated_revision_and_table_set(self):
        rows, bootstrap = identity_rows(self.m); rows.update(tables=sorted(s.EXPECTED_TABLES), revisions=[s.REVISION])
        s.verify_tcp_rows(self.m, self.receipt, rows, bootstrap, phase="migrated")
        rows["revisions"] = ["0004_compliance_management"]
        with self.assertRaises(s.SafetyError): s.verify_tcp_rows(self.m, self.receipt, rows, bootstrap, phase="migrated")

    def test_explicit_url_only_and_exact_target(self):
        s.validate_explicit_url(self.m, self.receipt, self.fake_url(), inherited={})
        for changed in (None, self.fake_url().replace("127.0.0.1", "localhost"), self.fake_url()+"?host=elsewhere", self.fake_url().replace("55441", "55439"), self.fake_url().replace(self.m.database, "safesite_local")):
            with self.subTest(), self.assertRaises(s.SafetyError): s.validate_explicit_url(self.m, self.receipt, changed, inherited={})

    def test_target_validator_rejects_inherited_settings(self):
        for name in ("DATABASE_URL", "TEST_DATABASE_URL", "PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD", "PGSERVICE", "PGSERVICEFILE", "PGPASSFILE", "SAFESITE_JWT_SECRET"):
            with self.subTest(name=name), self.assertRaises(s.SafetyError):
                s.validate_explicit_url(self.m, self.receipt, self.fake_url(), inherited={name:"untrusted"})

    def test_child_environment_strips_all_inherited_config(self):
        inherited = {k:"untrusted" for k in ("PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD", "PGSERVICE", "PGSERVICEFILE", "PGPASSFILE", "DATABASE_URL", "TEST_DATABASE_URL", "SAFESITE_JWT_SECRET", "PYTHONPATH", "PYTHONHOME", "HAZARD_DETECTOR_WEIGHTS", "HTTPS_PROXY")}
        inherited["SYSTEMROOT"] = "synthetic-system"
        child = s.child_environment(self.m, self.receipt, explicit_test_url=self.fake_url(), inherited=inherited)
        values = child.for_child()
        self.assertFalse(any(key.startswith("PG") for key in values))
        self.assertEqual(values["DATABASE_URL"], values["TEST_DATABASE_URL"])
        self.assertEqual(values["PYTHON_DOTENV_DISABLED"], "1")
        self.assertEqual(values["HAZARD_DETECTOR_MODE"], "mock")
        self.assertEqual(values["YOLO_AUTOINSTALL"], "False")
        self.assertNotIn("PYTHONPATH", values); self.assertNotIn("HAZARD_DETECTOR_WEIGHTS", values)
        self.assertNotIn("SYNTHETIC-NOT-A-REAL-PASSWORD", repr(child))
        self.assertGreaterEqual(len(values["SAFESITE_JWT_SECRET"]), 32)
        other = s.child_environment(self.m, self.receipt, explicit_test_url=self.fake_url(), inherited={})
        self.assertNotEqual(values["SAFESITE_JWT_SECRET"], other.for_child()["SAFESITE_JWT_SECRET"])

    def test_no_env_file_fallback(self):
        with self.assertRaises(s.SafetyError):
            s.child_environment(self.m, self.receipt, explicit_test_url=None, inherited={"DATABASE_URL":"untrusted"})

    def test_environment_file_functions_blocked_before_imports(self):
        old=lambda *args: "must not be read"
        fake=SimpleNamespace(load_dotenv=old,dotenv_values=old)
        with s.block_environment_files(fake):
            with self.assertRaises(s.SafetyError): fake.load_dotenv()
            with self.assertRaises(s.SafetyError): fake.dotenv_values()
        self.assertIs(fake.load_dotenv,old)

    def test_environment_guard_rejects_late_installation(self):
        fake=SimpleNamespace(load_dotenv=lambda:None,dotenv_values=lambda:None)
        with patch.dict("sys.modules", {"app.database":object()}), self.assertRaises(s.SafetyError):
            with s.block_environment_files(fake): pass

    def test_new_storage_and_process_only_binding(self):
        s.claim_fresh_storage(self.m, self.receipt)
        dummy = SimpleNamespace(OBSERVATION_IMAGE_ROOT=s.SHARED_EVIDENCE)
        with s.bind_evidence(self.m, self.receipt, dummy):
            self.assertEqual(dummy.OBSERVATION_IMAGE_ROOT, Path(self.m.evidence_root))
        self.assertEqual(dummy.OBSERVATION_IMAGE_ROOT, s.SHARED_EVIDENCE)
        self.assertIsNone(s.read_evidence(self.m, self.receipt, "absent.png"))
        target = s.evidence_path(self.m, self.receipt, "synthetic.png")
        target.write_bytes(b"synthetic evidence")
        self.assertEqual(s.read_evidence(self.m, self.receipt, "synthetic.png"), b"synthetic evidence")

    def test_historical_storage_reuse_rejected(self):
        s.claim_fresh_storage(self.m, self.receipt)
        with self.assertRaises(s.SafetyError): s.claim_fresh_storage(self.m, self.receipt)
        with self.assertRaises(s.SafetyError): self.parse(self.record)

    def test_bound_writer_rechecks_root_and_restores_original_functions(self):
        s.claim_fresh_storage(self.m, self.receipt)
        calls=[]
        original=lambda observation_id: calls.append(observation_id)
        dummy=SimpleNamespace(OBSERVATION_IMAGE_ROOT=s.SHARED_EVIDENCE, save_observation_images=original)
        with s.bind_evidence(self.m, self.receipt, dummy):
            dummy.save_observation_images("synthetic-observation")
            dummy.OBSERVATION_IMAGE_ROOT=s.SHARED_EVIDENCE
            with self.assertRaises(s.SafetyError): dummy.save_observation_images("other")
        self.assertEqual(calls,["synthetic-observation"])
        self.assertIs(dummy.save_observation_images,original)

    def test_storage_marker_mismatch_rejected(self):
        s.claim_fresh_storage(self.m, self.receipt)
        (Path(self.m.run_root)/"run-manifest.sha256").write_text("wrong")
        with self.assertRaises(s.SafetyError): s.evidence_path(self.m, self.receipt, "synthetic.png")

    def test_linked_paths_rejected_with_mock_reparse_metadata(self):
        s.claim_fresh_storage(self.m, self.receipt)
        with patch.object(Path, "is_symlink", return_value=True), self.assertRaises(s.SafetyError):
            s.evidence_path(self.m, self.receipt, "synthetic.png")

    def test_external_api_paths_and_token_urls_rejected(self):
        for path in ("https://example.invalid/auth", "//example.invalid/auth", "/auth/../reports", "/auth/%2e%2e/reports", "/auth\\x", "/unknown", "/auth?access_token=synthetic", "/auth#fragment"):
            with self.subTest(), self.assertRaises(s.SafetyError): s.api_destination(self.m, path)
        self.assertEqual(s.api_destination(self.m, "/reports/consolidated/preview"), "http://127.0.0.1:18006/reports/consolidated/preview")
        self.assertIn("start=", s.api_destination(self.m, "/observation-query?start=2026-12-03T00%3A00%3A00Z"))

    def test_unavailable_or_unknown_port_refuses_blueprint(self):
        available = {55441:True, 18006:True, 18007:True}
        plan = s.launch_blueprint(self.m, self.receipt, available)
        self.assertFalse(plan["executable"]); self.assertIsNone(plan["frontend"]["fallback"])
        self.assertFalse(plan["backend"]["access_log"]); self.assertFalse(plan["frontend"]["log_headers"])
        for statuses in ({}, {**available, 18006:False}, {**available, 8000:True}):
            with self.subTest(), self.assertRaises(s.SafetyError): s.launch_blueprint(self.m, self.receipt, statuses)

    def test_all_live_and_destructive_execution_denied(self):
        for action in ("plan", "launch_backend", "migrate_0006", "drop_database", "truncate", "docker_rm", "cleanup", "shutdown"):
            with self.subTest(action=action), self.assertRaises(s.SafetyError): s.authorize_execution(self.m, action)

    def test_scenario_matrix_is_definitions_not_execution(self):
        self.assertEqual(len(SCENARIOS), 18)
        plan = scenario_plan(self.m)
        self.assertFalse(plan["executed"]); self.assertEqual(plan["mode"], "dry_run")
        self.assertNotIn("PASSWORD", json.dumps(plan))

    def test_fixture_ledger_links_and_snapshot_history(self):
        ledger = FixtureLedger(self.m.run_id); prefix=ledger.prefix
        ledger.record("obs", prefix+"observation")
        ledger.record("evaluation", prefix+"eval", observation=prefix+"observation")
        ledger.record("assessment", prefix+"assessment", observation=prefix+"observation")
        ledger.same_observation("evaluation", "assessment")
        ledger.freeze("assessment", {"amount":"0.00"}); ledger.unchanged("assessment", {"amount":"0.00"})
        with self.assertRaises(s.SafetyError): ledger.freeze("assessment", {})
        with self.assertRaises(s.SafetyError): ledger.unchanged("assessment", {"amount":None})
        with self.assertRaises(s.SafetyError): ledger.record("foreign", "unprefixed")
        with self.assertRaises(s.SafetyError): ledger.record("missing", prefix+"x", observation="unknown")
        with self.assertRaises(s.SafetyError): ledger.record("wrong-parent", prefix+"y", observation=prefix+"assessment")


# Separate unittest cases, not hidden skips/substitution for integration results.
def manifest_rejection(field, value):
    def case(self):
        self.record[field] = value
        with self.assertRaises(s.SafetyError): self.parse(self.record)
    return case

for index, database in enumerate(sorted(s.PROTECTED_DATABASES)):
    setattr(HarnessTests, f"test_protected_database_{index}", manifest_rejection("database", database))
for field in s.Manifest.__dataclass_fields__:
    def missing(self, field=field):
        del self.record[field]
        with self.assertRaises(s.SafetyError): self.parse(self.record)
    setattr(HarnessTests, "test_missing_manifest_"+field, missing)
for index, (field, value) in enumerate([
    ("database", "unknown_test"), ("host", "localhost"), ("host", "example.invalid"),
    ("database_port", 5432), ("database_port", 55439), ("database_port", 55440), ("backend_port", 8000),
    ("backend_port", 18007), ("frontend_port", True), ("container_id", next(iter(s.PROTECTED_CONTAINERS))),
    ("image_reference", "postgres:16-alpine"), ("mode", "live"), ("allowed_operations", ["cleanup"]),
    ("evidence_root", str(s.SHARED_EVIDENCE)), ("expected_revision", "head")]):
    setattr(HarnessTests, f"test_invalid_manifest_{index}", manifest_rejection(field, value))
for index, (field,value) in enumerate([("network_subnet","8.8.8.0/24"),("container_address","8.8.8.8"),("container_address","unknown.invalid")]):
    setattr(HarnessTests,f"test_unknown_network_{index}",manifest_rejection(field,value))
for key in ("container_id", "image_id", "image_reference", "labels", "bindings", "mounts", "volume", "network", "privileged", "host_network", "extra_networks", "docker_socket_mounted"):
    def mismatched(self, key=key):
        observed=copy.deepcopy(metadata(self.m)); observed[key]="unverified"
        with self.assertRaises(s.SafetyError): s.verify_metadata(self.m, observed, inventory=inventory(), approved_manifest_digest=self.m.digest)
    setattr(HarnessTests, "test_metadata_mismatch_"+key, mismatched)
for index, relative in enumerate(("../original.png", "/original.png", "C:/original.png", "C:original.png", "\\\\host\\share", "a/../../original.png", "a\\original.png", "a/%2e%2e.png")):
    def traversal(self, relative=relative):
        s.claim_fresh_storage(self.m, self.receipt)
        with self.assertRaises(s.SafetyError): s.evidence_path(self.m, self.receipt, relative)
    setattr(HarnessTests, f"test_evidence_path_rejection_{index}", traversal)
