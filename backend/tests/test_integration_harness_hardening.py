"""R005A-F1: synthetic signed metadata, fake services and temporary paths ONLY."""
import ast
from copy import deepcopy
from dataclasses import replace
import hashlib
import hmac
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from backend.tests.integration_harness import safety as s
from backend.tests.integration_harness.authorization import (
    OfflineAuthority, Operation, SignedEnvelope, canonical, resource_identity)
from backend.tests.integration_harness.adapters import (
    ConnectionPlan, MockDatabaseInspector, OfflinePostgresVerifier, OfflineProxy,
    artifact_path, backend_plan, connection_plan, important_catalog_contract,
    lifecycle_plan, migration_plan)
from backend.tests.integration_harness.drivers import MockApi, OfflineScenarioDriver, STEPS
from backend.tests.integration_harness.fixtures import manifest_record, metadata, inventory, identity_rows
from backend.tests.integration_harness.scenarios import SCENARIOS
from backend.tests.integration_harness.planning import PrecreationAuthority, PrecreationPlan


class HardeningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="r005af1-mock-")
        self.addCleanup(self.temp.cleanup)
        self.parent = Path(self.temp.name).resolve()
        self.m = s.Manifest.parse(manifest_record(self.parent), approved_parent=self.parent)
        self.now = [1000]
        # Explicitly synthetic trust keys, NEVER application/test-container keys.
        self.inspector_key, self.approver_key = b"I"*32, b"A"*32
        self.authority = OfflineAuthority(self.m, nonce="6"*32, inspector_key=self.inspector_key,
            approver_key=self.approver_key, allowed_operations=frozenset(Operation), clock=lambda: self.now[0])
        self.counter = 0
        self.rows, self.bootstrap = identity_rows(self.m)
        self.runtime = {"metadata": metadata(self.m), "inventory": {k: sorted(v) for k,v in inventory().__dict__.items()},
                        "bootstrap": self.bootstrap}
        self.target = self.authority.verify_runtime(self.sign("runtime", self.runtime))
        self.scenarios = tuple(s.identifier for s in SCENARIOS)

    def sign(self, envelope_kind, payload, **changes):
        self.counter += 1
        body = {"kind": envelope_kind, "run_id": self.m.run_id, "nonce": self.authority.nonce,
            "manifest_digest": self.m.digest, "policy_digest": self.authority.policy_digest,
            "issued_at": self.now[0], "expires_at": self.now[0]+120,
            "evidence_id": f"{self.counter:032x}", "payload": deepcopy(payload)}
        body.update(changes)
        raw = canonical(body)
        key = self.inspector_key if envelope_kind in {"runtime", "precreation_inventory"} else self.approver_key
        return SignedEnvelope(raw, hmac.new(key, raw.encode(), hashlib.sha256).hexdigest())

    def approve(self, op, *, scenarios=None, revision=None, kind=None, **changes):
        scenarios = self.scenarios if scenarios is None and op in {Operation.WRITE,Operation.BROWSER} else (scenarios or ())
        if revision is None and op is Operation.MIGRATE:
            revision = self.m.expected_revision
        payload = self.authority.approval_payload(op, target=self.target, scenarios=scenarios, revision=revision)
        payload.update(changes)
        return self.sign(kind or ("cleanup_approval" if op is Operation.CLEANUP else "operation_approval"), payload)

    def permit(self, op, **kwargs):
        return self.authority.permit(op, self.target, self.approve(op, **kwargs))

    def url(self):
        return f"postgresql+psycopg://{self.m.role}:SYNTHETIC-ONLY@127.0.0.1:{self.m.database_port}/{self.m.database}"

    def connection(self):
        return connection_plan(self.authority, self.permit(Operation.DATABASE), explicit_url=self.url(), inherited={})

    def ports(self):
        return {self.m.database_port: True, self.m.backend_port: True, self.m.frontend_port: True}

    def snapshot(self, phase="empty"):
        rows = deepcopy(self.rows)
        catalog = {"constraints":{},"indexes":{},"triggers":{},"functions":{}}
        if phase == "migrated":
            rows.update(tables=sorted(s.EXPECTED_TABLES), revisions=[s.REVISION])
            catalog = important_catalog_contract()
        return {"identity":rows, "catalog":catalog, "transaction":{"isolation":"repeatable read",
            "read_only":True,"independent_connection":True,"source_write_count":0}}

    def inspect(self, data, phase="empty", permit=None):
        verifier = OfflinePostgresVerifier(self.authority,self.connection(),permit=self.permit(Operation.DATABASE))
        return verifier.inspect(permit or self.permit(Operation.DATABASE),MockDatabaseInspector(data),phase=phase)

    def proxy(self):
        return OfflineProxy(self.authority,self.permit(Operation.FRONTEND),
            backend_origin=f"http://127.0.0.1:{self.m.backend_port}",frontend_origin=f"http://127.0.0.1:{self.m.frontend_port}",available_ports=self.ports())

    def headers(self):
        return {"Host":f"127.0.0.1:{self.m.frontend_port}","Authorization":"Bearer SYNTHETIC-ONLY"}

    def test_signed_runtime_requires_independent_keys(self):
        self.assertFalse(self.authority.provenance(self.target)["live_verified"])
        with self.assertRaises(s.SafetyError):
            OfflineAuthority(self.m,nonce="6"*32,inspector_key=b"A"*32,approver_key=b"A"*32,
                allowed_operations=frozenset(Operation))

    def test_manifest_and_unsigned_metadata_alone_not_proof(self):
        with self.assertRaises(s.SafetyError): self.authority.verify_runtime(self.runtime)
        with self.assertRaises(s.SafetyError): self.authority.verify_runtime(SignedEnvelope(canonical(self.runtime),"0"*64))
        with self.assertRaises(s.SafetyError): self.authority.verify_runtime(SignedEnvelope(canonical(self.runtime),"\u2603"*64))

    def test_signed_payload_edited_without_resigning_rejected(self):
        signed=self.sign("runtime",self.runtime)
        with self.assertRaises(s.SafetyError): self.authority.verify_runtime(replace(signed,body=signed.body.replace("16.16","16.17")))
        for field in ("container_id","image_id","bindings","mounts","volume","network"):
            with self.subTest(field=field),self.assertRaises(s.SafetyError):
                wrong=deepcopy(self.runtime);wrong["metadata"][field]="incorrect-even-if-signed"
                self.authority.verify_runtime(self.sign("runtime",wrong))

    def test_expired_and_future_signed_evidence_rejected(self):
        for changes in ({"expires_at":999},{"issued_at":1001},{"expires_at":1400},{"issued_at":True}):
            with self.subTest(changes=changes),self.assertRaises(s.SafetyError): self.authority.verify_runtime(self.sign("runtime",self.runtime,**changes))

    def test_missing_nonce_and_incomplete_signed_body_rejected(self):
        with self.assertRaises(s.SafetyError):
            OfflineAuthority(self.m,nonce="",inspector_key=b"I"*32,approver_key=b"A"*32,allowed_operations=frozenset(Operation))
        with self.assertRaises(s.SafetyError): self.authority.verify_runtime(self.sign("runtime",self.runtime,nonce=""))

    def test_forged_target_and_permit_rejected(self):
        with self.assertRaises(s.SafetyError): self.authority.check_target(replace(self.target))
        permit=self.permit(Operation.DATABASE)
        with self.assertRaises(s.SafetyError): self.authority.require(replace(permit),Operation.DATABASE)

    def test_same_key_approval_requires_independent_approver(self):
        signed=self.approve(Operation.DATABASE)
        forged=replace(signed,signature=hmac.new(self.inspector_key,signed.body.encode(),hashlib.sha256).hexdigest())
        with self.assertRaises(s.SafetyError): self.authority.permit(Operation.DATABASE,self.target,forged)

    def test_approval_consumed_once_permit_reusable_until_revoked(self):
        approval=self.approve(Operation.DATABASE)
        permit=self.authority.permit(Operation.DATABASE,self.target,approval)
        self.authority.require(permit,Operation.DATABASE)
        self.authority.require(permit,Operation.DATABASE)
        with self.assertRaises(s.SafetyError): self.authority.permit(Operation.DATABASE,self.target,approval)
        self.authority.revoke(permit)
        with self.assertRaises(s.SafetyError): self.authority.require(permit,Operation.DATABASE)

    def test_permit_expiry_rechecked(self):
        permit=self.permit(Operation.BACKEND)
        self.now[0]=1120
        with self.assertRaises(s.SafetyError): self.authority.require(permit,Operation.BACKEND)

    def test_approval_bound_to_exact_runtime_evidence(self):
        approval=self.approve(Operation.DATABASE)
        different_target=self.authority.verify_runtime(self.sign("runtime",self.runtime))
        with self.assertRaises(s.SafetyError): self.authority.permit(Operation.DATABASE,different_target,approval)

    def test_run_allowlist_cannot_be_expanded_by_approval(self):
        limited=OfflineAuthority(self.m,nonce=self.authority.nonce,inspector_key=self.inspector_key,
            approver_key=self.approver_key,allowed_operations=frozenset({Operation.METADATA}),clock=lambda:self.now[0])
        target=limited.verify_runtime(self.sign("runtime",self.runtime,policy_digest=limited.policy_digest))
        with self.assertRaises(s.SafetyError): limited.permit(Operation.DATABASE,target,self.approve(Operation.DATABASE))

    def test_transaction_false_is_not_a_zero_write_count(self):
        data=self.snapshot();data["transaction"]["source_write_count"]=False
        with self.assertRaises(s.SafetyError): self.inspect(data)

    def test_approval_cannot_escalate_to_another_operation(self):
        permit=self.permit(Operation.DATABASE)
        for operation in Operation:
            if operation is not Operation.DATABASE:
                with self.subTest(operation=operation),self.assertRaises(s.SafetyError): self.authority.require(permit,operation)

    def test_shutdown_and_cleanup_require_separate_exact_approval(self):
        with self.assertRaises(s.SafetyError): lifecycle_plan(self.authority,self.permit(Operation.SHUTDOWN),operation=Operation.CLEANUP)
        with self.assertRaises(s.SafetyError): self.authority.permit(Operation.CLEANUP,self.target,self.approve(Operation.CLEANUP,kind="operation_approval"))
        self.assertFalse(lifecycle_plan(self.authority,self.permit(Operation.CLEANUP),operation=Operation.CLEANUP)["executable"])

    def test_cleanup_wildcard_resources_rejected(self):
        resources=resource_identity(self.m);resources["container_id"]="*"
        with self.assertRaises(s.SafetyError): self.authority.permit(Operation.CLEANUP,self.target,self.approve(Operation.CLEANUP,resources=resources))

    def test_unapproved_migration_and_downgrade_rejected(self):
        with self.assertRaises(s.SafetyError): self.authority.permit(Operation.MIGRATE,self.target,self.approve(Operation.MIGRATE,revision="head"))
        with self.assertRaises(s.SafetyError): self.authority.permit(Operation.MIGRATE,self.target,self.approve(Operation.MIGRATE,revision="0004_compliance_management"))
        with self.assertRaises(s.SafetyError): self.authority.require(None,Operation.MIGRATE)

    def test_scenario_selection_is_explicit(self):
        for ids in ([],["*"],["R005-01","R005-01"],["R999-01"]):
            with self.subTest(ids=ids),self.assertRaises(s.SafetyError): self.authority.permit(Operation.WRITE,self.target,self.approve(Operation.WRITE,scenarios=ids))

    def test_creation_needs_separate_precreation_inventory_and_approval(self):
        record={k:v for k,v in manifest_record(self.parent).items() if k not in {"container_id","network_id","image_id","allowed_operations","mode"}}
        record.update(schema_version="r005-precreation-v1",nonce=self.authority.nonce,replicas=1,host_directory_mounts=[])
        plan=PrecreationPlan.parse(record,approved_parent=self.parent)
        authority=PrecreationAuthority(plan,inspector_key=self.inspector_key,approver_key=self.approver_key,clock=lambda:self.now[0])
        def sign(kind,payload):
            return self.sign(kind,payload,manifest_digest=plan.digest,policy_digest=authority.policy_digest)
        evidence=sign("precreation_inventory",self.runtime["inventory"])
        approval=sign("creation_approval",plan.public_plan())
        result=authority.creation_configuration(evidence,approval)
        self.assertFalse(result["executable"])
        self.assertNotIn("container_id",result["plan"])
        self.assertFalse(hasattr(plan,"container_id"))
        with self.assertRaises(s.SafetyError): authority.creation_configuration(evidence,approval)
        with self.assertRaises(s.SafetyError): self.authority.creation_configuration(evidence,approval)
        reused=deepcopy(self.runtime["inventory"]);reused["volumes"].append(self.m.volume_name)
        with self.assertRaises(s.SafetyError): authority.creation_configuration(sign("precreation_inventory",reused),sign("creation_approval",plan.public_plan()))
        with self.assertRaises(s.SafetyError): PrecreationPlan.parse({**record,"container_id":"invented"},approved_parent=self.parent)
        self.assertEqual(authority.allowed_operations,frozenset({Operation.CREATE}))
        with self.assertRaises(s.SafetyError): PrecreationAuthority(replace(plan),inspector_key=self.inspector_key,approver_key=self.approver_key,clock=lambda:self.now[0])
        for field,value in (("nonce",""),("host","external.invalid"),("backend_port",8000),
            ("database","safesite_local"),("image_reference","postgres:16-alpine"),
            ("network_subnet","8.8.8.0/24"),("replicas",2),("host_directory_mounts",["C:/data"]),
            ("evidence_root",str(s.SHARED_EVIDENCE)),("run_root",str(s.SHARED_EVIDENCE))):
            with self.subTest(precreation_field=field),self.assertRaises(s.SafetyError):
                PrecreationPlan.parse({**record,field:value},approved_parent=self.parent)
        with patch.object(Path,"is_symlink",return_value=True),self.assertRaises(s.SafetyError):
            PrecreationPlan.parse(record,approved_parent=self.parent)

    def test_fresh_connection_requires_database_permit(self):
        with self.assertRaises(s.SafetyError): connection_plan(self.authority,self.permit(Operation.BACKEND),explicit_url=self.url(),inherited={})
        self.assertNotIn("SYNTHETIC-ONLY",repr(self.connection()))

    def test_inherited_credentials_rejected_before_configuration(self):
        for key in ("PGPASSWORD","PGSERVICEFILE","DATABASE_URL","TEST_DATABASE_URL","SAFESITE_JWT_SECRET"):
            with self.subTest(key=key),self.assertRaises(s.SafetyError):
                connection_plan(self.authority,self.permit(Operation.DATABASE),explicit_url=self.url(),inherited={key:"synthetic"})

    def test_missing_explicit_url_no_environment_fallback(self):
        with self.assertRaises(s.SafetyError): connection_plan(self.authority,self.permit(Operation.DATABASE),explicit_url=None,inherited={})

    def test_environment_has_mock_mode_no_downloads_and_no_secret_repr(self):
        a,b=self.connection(),self.connection()
        values=a.environment.for_child()
        self.assertEqual(values["HAZARD_DETECTOR_MODE"],"mock")
        for key in ("HF_HUB_OFFLINE","PIP_NO_INDEX","TRANSFORMERS_OFFLINE"): self.assertEqual(values[key],"1")
        self.assertNotEqual(values["SAFESITE_JWT_SECRET"],b.environment.for_child()["SAFESITE_JWT_SECRET"])
        self.assertNotIn(values["SAFESITE_JWT_SECRET"],repr(a))

    def test_empty_and_migrated_mock_database_verified(self):
        self.assertEqual(self.inspect(self.snapshot()).phase,"empty")
        result=self.inspect(self.snapshot("migrated"),"migrated").summary()
        self.assertTrue(result["catalog_verified"]);self.assertFalse(result["live_verified"])

    def test_no_live_or_arbitrary_inspector_callback_allowed(self):
        verifier=OfflinePostgresVerifier(self.authority,self.connection(),permit=self.permit(Operation.DATABASE))
        class Untrusted:
            def snapshot(self,connection): raise AssertionError("must never call")
        with self.assertRaises(s.SafetyError): verifier.inspect(self.permit(Operation.DATABASE),Untrusted(),phase="empty")

    def test_unapproved_inspection_fails_before_fake_probe(self):
        verifier=OfflinePostgresVerifier(self.authority,self.connection(),permit=self.permit(Operation.DATABASE))
        fake=MockDatabaseInspector(self.snapshot())
        with self.assertRaises(s.SafetyError): verifier.inspect(None,fake,phase="empty")
        self.assertEqual(fake.calls,0)

    def test_unknown_revision_and_nonempty_initial_schema_rejected(self):
        data=self.snapshot("migrated");data["identity"]["revisions"]=["unknown"]
        with self.assertRaises(s.SafetyError): self.inspect(data,"migrated")
        with self.assertRaises(s.SafetyError): self.inspect(self.snapshot("migrated"),"empty")

    def test_migration_plan_requires_issued_empty_receipt(self):
        receipt=self.inspect(self.snapshot())
        permit=self.permit(Operation.MIGRATE)
        self.assertFalse(migration_plan(self.authority,permit,empty_inspection=receipt)["executable"])
        with self.assertRaises(s.SafetyError): migration_plan(self.authority,permit,empty_inspection=receipt.summary())
        with self.assertRaises(s.SafetyError): migration_plan(self.authority,permit,empty_inspection=replace(receipt))

    def test_issued_connection_plan_cannot_be_forged(self):
        connection=self.connection()
        with self.assertRaises(s.SafetyError): OfflinePostgresVerifier(self.authority,replace(connection),permit=self.permit(Operation.DATABASE))

    def test_backend_plan_is_scoped_non_executable(self):
        plan=backend_plan(self.authority,self.permit(Operation.BACKEND),connection=self.connection(),available_ports=self.ports())
        self.assertFalse(plan["executable"]);self.assertNotEqual(plan["backend"]["port"],8000)
        self.assertEqual(plan["required_preimport_binding"]["evidence_root"],self.m.evidence_root)

    def test_port_conflict_rejected_without_binding(self):
        ports=self.ports();ports[self.m.frontend_port]=False
        with self.assertRaises(s.SafetyError): backend_plan(self.authority,self.permit(Operation.BACKEND),connection=self.connection(),available_ports=ports)

    def test_proxy_only_exact_backend_and_frontend(self):
        for backend,frontend in (("http://127.0.0.1:8000",f"http://127.0.0.1:{self.m.frontend_port}"),
            (f"http://127.0.0.1:{self.m.backend_port}","http://localhost:18007"),
            ("https://external.invalid","http://127.0.0.1:18007")):
            with self.subTest(backend=backend,frontend=frontend),self.assertRaises(s.SafetyError):
                OfflineProxy(self.authority,self.permit(Operation.FRONTEND),backend_origin=backend,frontend_origin=frontend,available_ports=self.ports())

    def test_proxy_external_and_unknown_host_denied(self):
        proxy=self.proxy()
        for relative in ("http://127.0.0.1:8000/auth/me","//evil.invalid/auth/me","/auth/me?token=secret"):
            with self.subTest(relative=relative),self.assertRaises(s.SafetyError): proxy.route("GET",relative,self.headers())
        with self.assertRaises(s.SafetyError): proxy.route("GET","/auth/me",{"Host":"evil.invalid"})

    def test_proxy_write_needs_separate_permit_and_headers_are_redacted(self):
        proxy=self.proxy()
        with self.assertRaises(s.SafetyError): proxy.route("POST","/insurance/incidents",self.headers())
        headers={**self.headers(),"Connection":"keep-alive","Proxy-Authorization":"not-forwarded"}
        request=proxy.route("POST","/insurance/incidents",headers,write_permit=self.permit(Operation.WRITE))
        self.assertNotIn("SYNTHETIC",repr(request))
        self.assertEqual(dict(request.headers),{"authorization":"Bearer SYNTHETIC-ONLY"})
        self.assertFalse(proxy.diagnostics()["authorization_logged"])

    def test_private_evidence_and_artifact_paths(self):
        s.claim_fresh_storage(self.m,self.target.receipt)
        permit=self.permit(Operation.BROWSER)
        self.assertTrue(artifact_path(self.authority,permit,"captures/a.png").is_relative_to(Path(self.m.artifact_root)))
        for relative in ("../outside","C:/outside","//server/share","a/%2e%2e","a\\b"):
            with self.subTest(relative=relative),self.assertRaises(s.SafetyError): artifact_path(self.authority,permit,relative)

    def test_artifact_symlink_and_root_tamper_rejected(self):
        s.claim_fresh_storage(self.m,self.target.receipt)
        with patch.object(Path,"is_symlink",return_value=True),self.assertRaises(s.SafetyError):
            artifact_path(self.authority,self.permit(Operation.BROWSER),"a.png")

    def test_driver_requires_matching_scenario_and_write_scope(self):
        api=MockApi([{"mock":True}])
        driver=OfflineScenarioDriver(self.authority,browser_permit=self.permit(Operation.BROWSER,scenarios=("R005-06",)),api=api)
        with self.assertRaises(s.SafetyError): driver.step("R005-07","me")
        with self.assertRaises(s.SafetyError): driver.step("R005-06","compliance_review",identifiers={"result":"synthetic"})
        self.assertEqual(driver.step("R005-06","compliance_review",identifiers={"result":"synthetic"},
            write_permit=self.permit(Operation.WRITE),payload={"decision":"more_evidence"}),{"mock":True})
        self.assertEqual(driver.coverage()["live_scenarios_executed"],0)

    def test_driver_lost_response_retry_preserves_supplied_key(self):
        api=MockApi([ConnectionError("synthetic lost response after scripted commit"),{"id":"same-mock-record"}])
        driver=OfflineScenarioDriver(self.authority,browser_permit=self.permit(Operation.BROWSER),api=api)
        write=self.permit(Operation.WRITE)
        with patch.object(api,"exchange",wraps=api.exchange) as exchange:
            with self.assertRaises(ConnectionError): driver.step("R005-13","incident_create",write_permit=write,idempotency_key="same-pending-action",payload={"incident":"synthetic"})
            result=driver.step("R005-13","incident_create",write_permit=write,idempotency_key="same-pending-action",payload={"incident":"synthetic"})
            self.assertEqual(result["id"],"same-mock-record")
            self.assertEqual([c.kwargs["idempotency_key"] for c in exchange.call_args_list],["same-pending-action"]*2)
        # This verifies driver propagation, NOT actual server idempotency.

    def test_driver_no_transport_fallback_or_path_injection(self):
        driver=OfflineScenarioDriver(self.authority,browser_permit=self.permit(Operation.BROWSER),api=MockApi([]))
        with self.assertRaises(s.SafetyError): driver.step("R005-01","me")
        with self.assertRaises(s.SafetyError): driver.step("R005-02","observation",identifiers={"observation":"../other"})

    def test_driver_paths_match_actual_route_contracts_without_importing_app(self):
        root=Path(__file__).resolve().parents[2]
        paths=set()
        for filename,prefix in (("backend/app/main.py",""),("backend/app/reporting_api.py","/reports/consolidated")):
            tree=ast.parse((root/filename).read_text(encoding="utf-8-sig"))
            for node in ast.walk(tree):
                if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    for d in node.decorator_list:
                        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr in {"get","post","put","patch","delete"} and d.args and isinstance(d.args[0],ast.Constant) and isinstance(d.args[0].value,str):
                            paths.add((d.func.attr.upper(),re.sub(r"{[^}]+}","{}",prefix+d.args[0].value)))
        for name,step in STEPS.items():
            with self.subTest(action=name): self.assertIn((step.method,re.sub(r"{[^}]+}","{}",step.path)),paths)


def invalid_runtime(field, value):
    def test(self):
        with self.assertRaises(s.SafetyError): self.authority.verify_runtime(self.sign("runtime",self.runtime,**{field:value}))
    return test

for field,value in (("nonce","7"*32),("run_id","8"*32),("manifest_digest","9"*64),("policy_digest","0"*64),("kind","operation_approval")):
    setattr(HardeningTests,"test_wrong_signed_scope_"+field,invalid_runtime(field,value))

for field,value in (("superuser",True),("createdb",True),("createrole",True),("replication",True),
    ("bypassrls",True),("unsafe_inheritance",True),("owns_database",False),("owns_public_schema",False),
    ("login",False),("can_create",False),("database","safesite_local"),("user","wrong_role"),("server_address","127.0.0.99")):
    def invalid_identity(self,field=field,value=value):
        data=self.snapshot();data["identity"][field]=value
        with self.assertRaises(s.SafetyError): self.inspect(data)
    setattr(HardeningTests,"test_bad_database_identity_"+field,invalid_identity)

for group in ("constraints","indexes","triggers","functions"):
    def invalid_catalog(self,group=group):
        data=self.snapshot("migrated");key=next(iter(data["catalog"][group]));data["catalog"][group][key]={"name":"looks-right-but-wrong-definition"}
        with self.assertRaises(s.SafetyError): self.inspect(data,"migrated")
    setattr(HardeningTests,"test_wrong_catalog_"+group,invalid_catalog)

for field,value in (("isolation","read committed"),("read_only",False),("independent_connection",False),("source_write_count",1)):
    def invalid_transaction(self,field=field,value=value):
        data=self.snapshot("migrated");data["transaction"][field]=value
        with self.assertRaises(s.SafetyError): self.inspect(data,"migrated")
    setattr(HardeningTests,"test_wrong_transaction_"+field,invalid_transaction)

for group,field in (("containers","container_id"),("volumes","volume_name"),("networks","network_id"),("databases","database"),("roles","role")):
    def reused(self,group=group,field=field):
        runtime=deepcopy(self.runtime);runtime["inventory"][group].append(getattr(self.m,field))
        with self.assertRaises(s.SafetyError): self.authority.verify_runtime(self.sign("runtime",runtime))
    setattr(HardeningTests,"test_signed_inventory_reused_"+group,reused)

for name in sorted(s.PROTECTED_DATABASES):
    def protected(self,name=name):
        record=manifest_record(self.parent);record["database"]=name
        with self.assertRaises(s.SafetyError): s.Manifest.parse(record,approved_parent=self.parent)
    setattr(HardeningTests,"test_manifest_path_rejects_"+name,protected)
