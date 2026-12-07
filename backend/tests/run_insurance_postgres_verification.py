"""Provision one new Insurance-only container; keep it intact after verification.

Passwords exist only in process memory and SQL stdin. Bootstrap has no TCP
password. Its local socket is trusted, while published TCP requires SCRAM from
the first server start. No application environment file is loaded.
"""

import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
import unittest
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
DOCKER = r"C:\Program Files\Docker\Docker\resources\bin\docker.exe"
DATABASE = "safesite_insurance_test"
BOOTSTRAP = "safesite_insurance_bootstrap"
RUNNER = "safesite_insurance_test_runner"
PORT = "55440"


def docker(*args, sql=None):
    result = subprocess.run([DOCKER, *args], input=sql, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError("Docker verification operation failed; diagnostic output suppressed")
    return result.stdout.strip()


def main():
    os.environ.update(DATABASE_URL="", TEST_DATABASE_URL="", PYTHON_DOTENV_DISABLED="1", PGPASSFILE=os.devnull)
    name = "safesite-insurance-pgtest-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
    startup = "printf 'local all all trust\\nhost all all all scram-sha-256\\n' > /tmp/insurance-pg_hba.conf; exec docker-entrypoint.sh postgres -c hba_file=/tmp/insurance-pg_hba.conf"
    resume = sys.argv[1:]
    if resume:
        if len(resume) != 2 or resume[0] != "--resume-empty-container" or len(resume[1]) != 64:
            raise RuntimeError("Only an explicit full disposable container ID can resume empty setup")
        container_id = resume[1]
        name = docker("inspect", "--format", "{{.Name}}", container_id).lstrip("/")
        if not name.startswith("safesite-insurance-pgtest-"):
            raise RuntimeError("Cannot resume a non-Insurance container")
    else:
        container_id = docker(
            "run", "--detach", "--name", name, "--label", "purpose=safesite-insurance-disposable",
            "--publish", f"127.0.0.1:{PORT}:5432", "--env", f"POSTGRES_DB={DATABASE}",
            "--env", f"POSTGRES_USER={BOOTSTRAP}", "--env", "POSTGRES_HOST_AUTH_METHOD=trust",
            "--entrypoint", "sh", "postgres:16-alpine", "-c", startup,
        )
    # Inspect selected fields only: no Docker environment/credential dumps.
    if docker("inspect", "--format", "{{.Id}}", name) != container_id or len(container_id) != 64:
        raise RuntimeError("New container identity mismatch")
    if docker("inspect", "--format", "{{.Config.Image}}", container_id) != "postgres:16-alpine":
        raise RuntimeError("Image mismatch")
    labels = json.loads(docker("inspect", "--format", "{{json .Config.Labels}}", container_id))
    ports = json.loads(docker("inspect", "--format", "{{json .HostConfig.PortBindings}}", container_id))
    mounts = json.loads(docker("inspect", "--format", "{{json .Mounts}}", container_id))
    if labels.get("purpose") != "safesite-insurance-disposable" or ports != {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": PORT}]}:
        raise RuntimeError("Disposable label or host binding mismatch")
    if len(mounts) != 1 or mounts[0]["Type"] != "volume" or mounts[0]["Destination"] != "/var/lib/postgresql/data":
        raise RuntimeError("Expected a separate anonymous volume without host-directory mounts")

    def bootstrap(sql):
        return docker("exec", "-i", container_id, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1", "-U", BOOTSTRAP, "-d", DATABASE, sql=sql)

    for attempt in range(60):
        try:
            info = json.loads(bootstrap("""BEGIN READ ONLY;
              SELECT json_build_object('database',current_database(),'role',current_user,
                'version',current_setting('server_version'),
                'system_identifier',(SELECT system_identifier::text FROM pg_control_system()),
                'relations',(SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'),
                'other_schemas',(SELECT count(*) FROM pg_namespace WHERE nspname !~ '^pg_' AND nspname NOT IN ('public','information_schema')),
                'role_exists',EXISTS(SELECT 1 FROM pg_roles WHERE rolname='safesite_insurance_test_runner'),
                'unsafe_runner',EXISTS(SELECT 1 FROM pg_roles WHERE rolname='safesite_insurance_test_runner' AND (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)),
                'owner',(SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=current_database()),
                'unsafe_host_rules',(SELECT count(*) FROM pg_hba_file_rules WHERE type LIKE 'host%' AND auth_method <> 'scram-sha-256'));
              COMMIT;"""))
            break
        except RuntimeError:
            if attempt == 59:
                raise
            time.sleep(0.5)
    if info["database"] != DATABASE or info["role"] != BOOTSTRAP or info["relations"] or info["other_schemas"] or info["unsafe_runner"] or info["unsafe_host_rules"]:
        raise RuntimeError("Empty disposable database/role/authentication identity check failed")
    if info["role_exists"] and (not resume or info["owner"] != RUNNER):
        raise RuntimeError("Existing runner may only be rekeyed in its verified empty owned Insurance container")
    for attempt in range(60):
        try:
            docker("exec", container_id, "pg_isready", "-h", "127.0.0.1", "-U", BOOTSTRAP, "-d", DATABASE)
            break
        except RuntimeError:
            if attempt == 59:
                raise
            time.sleep(0.5)
    print(json.dumps({"container": name, "container_id": container_id, "database": DATABASE,
                      "host": "127.0.0.1", "port": PORT, "postgresql": info["version"],
                      "system_identifier": info["system_identifier"], "storage": "anonymous Docker volume", "initial_relations": 0}), flush=True)
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import URL
    from backend.tests.postgres_test_safety import validate_test_database_url, assert_empty_test_database, INSURANCE_TEST_DATABASE

    password = secrets.token_urlsafe(48)
    role_action = "ALTER ROLE" if info["role_exists"] else "CREATE ROLE"
    bootstrap("SET log_statement='none'; SET log_min_duration_statement=-1; SET log_min_error_statement='panic'; SET log_duration=off; "
              f"{role_action} {RUNNER} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD '{password}'; "
              f"ALTER DATABASE {DATABASE} OWNER TO {RUNNER};")
    url = URL.create("postgresql+psycopg", username=RUNNER, password=password, host="127.0.0.1", port=int(PORT), database=DATABASE)
    explicit = url.render_as_string(hide_password=False)
    validate_test_database_url(explicit, expected_database=INSURANCE_TEST_DATABASE)
    engine = create_engine(url, hide_parameters=True)
    assert_empty_test_database(engine, expected_user=RUNNER, expected_database=INSURANCE_TEST_DATABASE)
    print("URL, restricted-role and empty-schema guards passed", flush=True)
    with engine.connect() as connection:
        tcp = connection.execute(text("SELECT current_database(), current_user, host(inet_server_addr()), inet_server_port(), pg_postmaster_start_time()::text")).one()
    server = json.loads(bootstrap("SELECT json_build_object('started',pg_postmaster_start_time()::text,'system_identifier',(SELECT system_identifier::text FROM pg_control_system()));"))
    networks = json.loads(docker("inspect", "--format", "{{json .NetworkSettings.Networks}}", container_id))
    print(json.dumps({"tcp_database": tcp[0], "tcp_role": tcp[1], "tcp_server_address": tcp[2], "tcp_server_port": tcp[3],
                      "tcp_server_started": tcp[4], "container_server_started": server["started"]}), flush=True)
    if tcp[0] != DATABASE or tcp[1] != RUNNER or tcp[2] not in {network["IPAddress"] for network in networks.values()} or tcp[3] != 5432 or tcp[4] != server["started"] or server["system_identifier"] != info["system_identifier"]:
        raise RuntimeError("TCP connection does not resolve to the newly verified container")
    print("Restricted owner, role flags, SCRAM TCP identity and empty schema verified; migrations may start", flush=True)
    engine.dispose()
    os.environ["TEST_DATABASE_URL"] = explicit
    # Import only now: this suite captures the explicit URL at module import.
    suite = unittest.defaultTestLoader.loadTestsFromName("backend.tests.test_insurance_postgres_integrity")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    os.environ["TEST_DATABASE_URL"] = ""
    print(f"Disposable container retained: {name}; no application or Compliance container was accessed", flush=True)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        # Never expose database URLs, exception parameters or SQL credentials.
        reason = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        print(f"Verification stopped safely: {reason}; no automatic cleanup or fallback", file=sys.stderr)
        raise SystemExit(1)
