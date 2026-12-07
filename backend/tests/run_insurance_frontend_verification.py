"""Stage 3: verified populated Insurance DB + real auth + headless Chrome.

No migrations, resets, credential endpoints, auth overrides or application .env.
All passwords/tokens remain in process/browser memory. Existing rows are hashed
before fixtures and checked unchanged afterward. Only new synthetic rows are used.
"""
import base64
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.update(DATABASE_URL="", TEST_DATABASE_URL="", PYTHON_DOTENV_DISABLED="1", PGPASSFILE=os.devnull)
CONTAINER = "safesite-insurance-pgtest-20261129-113638-b513f2"
CONTAINER_ID = "d9321dee064c0008de87fac6714a4f67a275aa1eddea696866cd7fd434b60679"
DATABASE = "safesite_insurance_test"
RUNNER = "safesite_insurance_test_runner"
BOOTSTRAP = "safesite_insurance_bootstrap"
REVISION = "0006_insurance_integrity"
PORT = 5191


def main():
    from backend.tests.run_insurance_postgres_verification import docker
    if docker("inspect", "--format", "{{.Id}}", CONTAINER) != CONTAINER_ID:
        raise RuntimeError("Container identity mismatch")
    if docker("inspect", "--format", "{{.Config.Image}}", CONTAINER_ID) != "postgres:16-alpine":
        raise RuntimeError("Container image mismatch")
    labels = json.loads(docker("inspect", "--format", "{{json .Config.Labels}}", CONTAINER_ID))
    ports = json.loads(docker("inspect", "--format", "{{json .NetworkSettings.Ports}}", CONTAINER_ID))
    mounts = json.loads(docker("inspect", "--format", "{{json .Mounts}}", CONTAINER_ID))
    if labels.get("purpose") != "safesite-insurance-disposable" or ports != {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "55440"}]}:
        raise RuntimeError("Container label or port mismatch")
    if len(mounts) != 1 or mounts[0]["Type"] != "volume" or mounts[0]["Destination"] != "/var/lib/postgresql/data":
        raise RuntimeError("Storage isolation mismatch")

    def bootstrap(sql):
        return docker("exec", "-i", CONTAINER_ID, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1", "-U", BOOTSTRAP, "-d", DATABASE, sql=sql)

    preflight = json.loads(bootstrap("""BEGIN READ ONLY;
      SELECT json_build_object('database',current_database(),'revision',(SELECT version_num FROM alembic_version),
        'owner',(SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=current_database()),
        'flags',(SELECT json_build_array(rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls) FROM pg_roles WHERE rolname='safesite_insurance_test_runner'),
        'unsafe_inheritance',EXISTS(SELECT 1 FROM pg_roles WHERE (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls) AND pg_has_role('safesite_insurance_test_runner',oid,'MEMBER')),
        'unsafe_host_rules',EXISTS(SELECT 1 FROM pg_hba_file_rules WHERE type LIKE 'host%' AND auth_method<>'scram-sha-256'),
        'system_identifier',(SELECT system_identifier::text FROM pg_control_system()),'started',pg_postmaster_start_time()::text);
      COMMIT;"""))
    if preflight["database"] != DATABASE or preflight["revision"] != REVISION or preflight["owner"] != RUNNER or preflight["flags"] != [False] * 5 or preflight["unsafe_inheritance"] or preflight["unsafe_host_rules"]:
        raise RuntimeError("Existing Insurance database preflight failed")
    # Do not alter even test-only credentials unless the HTTP port is free.
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", PORT))
    print("PASS: full Insurance container, storage, revision, ownership and privileges verified", flush=True)
    from sqlalchemy import create_engine, inspect, text
    from sqlalchemy.engine import URL
    from sqlalchemy.orm import Session
    from backend.tests.postgres_test_safety import validate_test_database_url, _connection_identity, INSURANCE_TEST_DATABASE
    password = secrets.token_urlsafe(48)
    bootstrap("SET log_statement='none'; SET log_min_duration_statement=-1; SET log_min_error_statement='panic'; SET log_duration=off; " + f"ALTER ROLE {RUNNER} PASSWORD '{password}';")
    url = URL.create("postgresql+psycopg", username=RUNNER, password=password, host="127.0.0.1", port=55440, database=DATABASE)
    explicit = url.render_as_string(hide_password=False)
    validate_test_database_url(explicit, expected_database=INSURANCE_TEST_DATABASE)
    engine = create_engine(url, hide_parameters=True)
    _connection_identity(engine, RUNNER, INSURANCE_TEST_DATABASE)
    networks = json.loads(docker("inspect", "--format", "{{json .NetworkSettings.Networks}}", CONTAINER_ID))
    with engine.connect() as connection:
        actual = connection.execute(text("SELECT current_database(),current_user,host(inet_server_addr()),inet_server_port(),pg_postmaster_start_time()::text")).one()
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    if actual[0] != DATABASE or actual[1] != RUNNER or actual[2] not in {item["IPAddress"] for item in networks.values()} or actual[3] != 5432 or actual[4] != preflight["started"] or revision != REVISION:
        raise RuntimeError("Restricted TCP identity mismatch")
    print("PASS: restricted Insurance TCP connection; no migrations or initialization", flush=True)

    def existing_rows():
        result = {}
        inspector = inspect(engine)
        with engine.connect() as connection:
            for table in inspector.get_table_names(schema="public"):
                keys = inspector.get_pk_constraint(table)["constrained_columns"]
                columns = ','.join(f't."{key}"' for key in keys)
                rows = connection.execute(text(f'SELECT jsonb_build_array({columns})::text, md5(to_jsonb(t)::text) FROM "{table}" t')).all()
                result[table] = dict(rows)
        return result

    baseline = existing_rows()
    os.environ.update(DATABASE_URL=explicit, TEST_DATABASE_URL=explicit, SAFESITE_JWT_SECRET=secrets.token_urlsafe(48))
    from backend.app.auth import hash_password
    from backend.app.compliance import AUTOMATIC_PPE_RULE_VERSION
    from backend.app.compliance_reviews import INSPECTION_NOTE_PREFIX
    from backend.app.db_models import UserAccount, Observation, ComplianceEvaluation, ComplianceEvaluationResult, ComplianceReview
    from backend.app.main import app
    import httpx
    import uvicorn
    from fastapi.staticfiles import StaticFiles

    suffix = uuid4().hex[:10]
    account_password = secrets.token_urlsafe(32)
    accounts = {}
    observation_id = f"stage3-observation-{suffix}"
    evaluation_id = uuid4()
    image_metadata = None
    if '--reporting' in sys.argv:
        from backend.tests.insurance_reporting_browser import synthetic_image
        image_metadata = synthetic_image(observation_id)
    with Session(engine) as session:
        for key, role in [("admin", "admin"), ("officer", "safety_officer"), ("other_officer", "safety_officer"), ("user", "user")]:
            user = UserAccount(user_id=str(uuid4()), email=f"stage3-{key}-{suffix}@test.invalid", password_hash=hash_password(account_password), role=role, is_active=True)
            session.add(user)
            accounts[key] = {"id": user.user_id, "email": user.email}
        session.add(Observation(observation_id=observation_id, observed_at=datetime.now(timezone.utc), source="synthetic Stage 3 verification", work_area=f"Synthetic Stage 3 {suffix}", raw_metadata={"synthetic": True, "image": image_metadata}))
        session.flush()
        if '--reporting' in sys.argv:
            from backend.tests.insurance_reporting_browser import synthetic_finding
            finding_id = synthetic_finding(session, observation_id)
        session.add(ComplianceEvaluation(evaluation_id=evaluation_id, observation_id=observation_id, work_area=f"Synthetic Stage 3 {suffix}", policy_version=AUTOMATIC_PPE_RULE_VERSION,
            evaluation_status="needs_review", idempotency_key=uuid4().hex, request_fingerprint="synthetic", created_by_user_id=accounts["officer"]["id"], event_snapshot={"synthetic": True}))
        session.flush()
        for rule, decision in [("C001", "more_evidence"), ("C003", "approved"), ("C004", "rejected")]:
            row = ComplianceEvaluationResult(evaluation_id=evaluation_id, rule_id=rule, policy_version=AUTOMATIC_PPE_RULE_VERSION, check_id=rule,
                result="Needs Review", review_required=True, snapshot={"outcome": "UNCERTAIN", "applicability": "verified_applicable", "detected_hazard_ids": [finding_id] if '--reporting' in sys.argv and rule == 'C003' else [], "evidence_references": [{"reference": "synthetic-policy-and-inspection"}]})
            session.add(row)
            session.flush()
            note = "Synthetic documented human decision"
            if rule == "C001":
                note = INSPECTION_NOTE_PREFIX + json.dumps({"kind": "positive_inspection", "inspection_result": "confirmed_present", "note": "Synthetic affirmative inspection",
                    "observation_id": observation_id, "work_area": f"Synthetic Stage 3 {suffix}", "rule_id": rule, "policy_version": AUTOMATIC_PPE_RULE_VERSION})
            session.add(ComplianceReview(evaluation_result_id=row.evaluation_result_id, reviewer_user_id=accounts["officer"]["id"], decision=decision, note=note,
                evidence_reference="synthetic-inspection-document", idempotency_key=uuid4().hex, request_fingerprint="synthetic"))
        session.commit()
    app.mount("/", StaticFiles(directory=str(ROOT / "frontend/dist"), html=True), name="insurance_stage3_frontend")
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, access_log=False, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.1)
    if not server.started:
        raise RuntimeError("Isolated API server did not start")
    client = httpx.Client(base_url=f"http://127.0.0.1:{PORT}", timeout=30)
    api_passed = 0
    browser_passed = 0

    def check(condition, label, browser=False):
        nonlocal api_passed, browser_passed
        if not condition:
            raise RuntimeError("Verification assertion failed: " + label)
        if browser:
            browser_passed += 1
        else:
            api_passed += 1
        print("PASS " + ("BROWSER: " if browser else "API: ") + label, flush=True)

    headers = {}
    for role in accounts:
        response = client.post('/auth/login', json={"email": accounts[role]["email"], "password": account_password})
        check(response.status_code == 200, "real authenticated login " + role)
        headers[role] = {"Authorization": "Bearer " + response.json()["access_token"]}
    check(client.get('/insurance/incidents').status_code == 401, "anonymous discovery denied")
    check(client.get('/insurance/incidents', headers=headers['user']).status_code == 403, "ordinary-user discovery denied")
    check(client.get('/insurance/incidents', headers=headers['officer']).json()['total'] == 0, "new officer does not see prior fixtures")

    # Drive an actual incognito Chrome process in this Python process. Credentials
    # enter only normal /auth/login; no tool output or credential handoff endpoint.
    from websockets.sync.client import connect
    profile = Path(tempfile.mkdtemp(prefix="safesite-insurance-stage3-"))
    chrome = subprocess.Popen([r"C:\Program Files\Google\Chrome\Application\chrome.exe", "--headless=new", "--incognito", "--remote-debugging-port=0",
        "--remote-debugging-address=127.0.0.1", "--no-first-run", "--no-default-browser-check", f"--user-data-dir={profile}", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        for _ in range(100):
            if (profile / "DevToolsActivePort").exists():
                break
            time.sleep(0.1)
        debug_port = (profile / "DevToolsActivePort").read_text().splitlines()[0]
        tabs = httpx.get(f"http://127.0.0.1:{debug_port}/json/list").json()
        target = next(tab for tab in tabs if tab['type'] == 'page')
        with connect(target['webSocketDebuggerUrl'], max_size=10_000_000) as ws:
            sequence = 0

            def cdp(method, params=None):
                nonlocal sequence
                sequence += 1
                request_id = sequence
                ws.send(json.dumps({"id": request_id, "method": method, "params": params or {}}))
                while True:
                    response = json.loads(ws.recv())
                    if response.get('id') == request_id:
                        if 'error' in response:
                            raise RuntimeError("Browser protocol command failed: " + method)
                        return response.get('result', {})

            def js(expression):
                result = cdp('Runtime.evaluate', {"expression": expression, "returnByValue": True, "awaitPromise": True})
                if 'exceptionDetails' in result:
                    raise RuntimeError("Browser evaluation failed")
                return result.get('result', {}).get('value')

            def wait(expression, label):
                for _ in range(150):
                    try:
                        if js(expression):
                            return
                    except RuntimeError:
                        pass
                    time.sleep(0.1)
                diagnostic = profile / 'browser-wait-failure.png'
                diagnostic.write_bytes(base64.b64decode(cdp('Page.captureScreenshot', {'format':'png', 'captureBeyondViewport':True})['data']))
                print('BROWSER DIAGNOSTIC: ' + str(diagnostic), flush=True)
                raise RuntimeError("Browser wait failed: " + label)

            def text_present(value):
                return f"document.body.innerText.includes({json.dumps(value)})"

            def click(label):
                wait(f"Array.from(document.querySelectorAll('button')).some(b=>b.textContent.trim()==={json.dumps(label)}&&!b.disabled)", label)
                js(f"Array.from(document.querySelectorAll('button')).find(b=>b.textContent.trim()==={json.dumps(label)}).click()")

            def field(label):
                return f"Array.from(document.querySelectorAll('label')).find(l=>l.textContent.trim().startsWith({json.dumps(label)}))?.querySelector('input,textarea,select')"

            def fill(label, value):
                wait(f"Boolean({field(label)})", label)
                wait(f"(()=>{{const e={field(label)};return e.tagName!=='SELECT'||Array.from(e.options).some(o=>o.value==={json.dumps(value)});}})()", label + ' option')
                js(f"(()=>{{const e={field(label)}; const p=e.tagName==='SELECT'?HTMLSelectElement.prototype:e.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;Object.getOwnPropertyDescriptor(p,'value').set.call(e,{json.dumps(value)});e.dispatchEvent(new Event('input',{{bubbles:true}}));e.dispatchEvent(new Event('change',{{bubbles:true}}));}})()")

            def value(label):
                return js(f"({field(label)})?.value")

            def login_browser(role):
                cdp('Page.navigate', {"url": f"http://127.0.0.1:{PORT}/#incident-review"})
                wait(f"location.origin==='http://127.0.0.1:{PORT}' && document.readyState==='complete'", 'document')
                result = js("(async()=>{const r=await fetch('/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(" + json.dumps({"email": accounts[role]["email"], "password": account_password}) + ")});if(!r.ok)return false;const t=await r.json();localStorage.setItem('safesite.access_token',t.access_token);return true;})()")
                check(result is True, "browser normal login " + role, browser=True)
                # Force a new document after login; the old unauthenticated
                # React context may already have redirected its hash to login.
                cdp('Page.navigate', {"url": f"http://127.0.0.1:{PORT}/?stage3={uuid4().hex}#incident-review"})

            def lost_response(method, path):
                js("(()=>{const original=window.fetch.bind(window);let armed=true;window.fetch=async(input,init={})=>{const response=await original(input,init);if(armed&&(init.method||'GET')===" + json.dumps(method) + "&&new URL(input,location.href).pathname===" + json.dumps(path) + "&&response.ok){armed=false;throw new TypeError('Synthetic lost response after commit');}return response;};})()")

            def saved_draft(incident):
                return client.get('/insurance/incidents/' + incident, headers=headers['officer']).json()

            def assessment_history(incident):
                return client.get('/insurance/incidents/' + incident + '/assessments', headers=headers['officer']).json()['items']

            a, b = f"STAGE3-{suffix}-A", f"STAGE3-{suffix}-B"
            login_browser('officer')
            wait(text_present('Create incident'), 'incident editor')
            fill('Incident reference', a)
            fill('Linked saved observation', observation_id)
            fill('Currency', 'INR')
            fill('Expense input basis', 'recorded')
            fill('Medical expenses', '125.10')
            fill('Other expenses', '0')
            fill('Expense information source', 'Synthetic attributed invoice')
            click('Add injury statement')
            fill('Reported injury severity', 'minor')
            fill('Injury information source', 'Synthetic incident intake')
            lost_response('POST', '/insurance/incidents')
            click('Create Incident')
            wait(text_present('Retry pending create'), 'lost create')
            wait(text_present('Synthetic lost response after commit'), 'create committed then response lost')
            cdp('Page.reload')
            click('Retry pending create')
            wait(text_present('Saved incident ' + a), 'create acknowledgement')
            check(client.get('/insurance/incidents', params={'q': a}, headers=headers['officer']).json()['total'] == 1, 'create lost-response retry deduplicated', browser=True)
            check(saved_draft(a)['incident_occurred_at'] is None, 'incident date is not inferred', browser=True)

            fill('Medical expenses', '150.25')
            lost_response('PUT', '/insurance/incidents/' + a + '/draft')
            click('Save Draft Changes')
            wait(text_present('Retry pending update from revision 1'), 'lost update')
            wait(text_present('Synthetic lost response after commit'), 'update committed then response lost')
            cdp('Page.reload')
            click('Retry pending update from revision 1')
            wait(text_present('Saved incident ' + a + ' · revision 2'), 'updated draft')
            versions = client.get('/insurance/incidents/' + a + '/draft-revisions', headers=headers['officer']).json()['items']
            check(len(versions) == 2 and saved_draft(a)['financials']['medical_cost'] == '150.25', 'update retry preserves exact amount and two revisions', browser=True)

            lost_response('POST', '/insurance/incidents/' + a + '/assessments')
            click('Save Insurance Assessment')
            wait(text_present('Retry pending assessment save'), 'lost assessment')
            wait(text_present('Synthetic lost response after commit'), 'assessment committed then response lost')
            cdp('Page.reload')
            click('Retry pending assessment save')
            wait(text_present('Saved assessment v1'), 'assessment acknowledgement')
            first = assessment_history(a)[0]
            check(len(assessment_history(a)) == 1, 'assessment retry deduplicated after refresh', browser=True)
            check(first['compliance_evaluation_id'] == str(evaluation_id), 'exact saved Compliance evaluation linked', browser=True)
            check([row['effective_outcome'] for row in first['report_snapshot']['compliance']['latest_evaluation']['results']] == ['COMPLIANT','NON_COMPLIANT','UNCERTAIN'], 'all canonical effective outcomes captured', browser=True)
            check(js(text_present('COMPLIANT') + ' && ' + text_present('NON_COMPLIANT') + ' && ' + text_present('UNCERTAIN')), 'rendered original and effective outcomes visible', browser=True)
            check(first['report_snapshot']['insurance_report']['exposure']['total_exposure'] is None, 'incomplete exposure is not a complete payout', browser=True)

            fill('Review decision', 'reviewed')
            fill('Review note', 'Synthetic review for first assessment')
            fill('Review evidence reference', 'synthetic-review-document')
            lost_response('POST', '/insurance/assessments/' + first['assessment_id'] + '/reviews')
            click('Save Insurance Review')
            wait(text_present('Retry pending review'), 'lost review')
            wait(text_present('Synthetic lost response after commit'), 'review committed then response lost')
            cdp('Page.reload')
            click('Retry pending review')
            wait(f"({field('Review note')})?.value===''", 'review acknowledgement')
            detail = client.get('/insurance/assessments/' + first['assessment_id'], headers=headers['officer']).json()
            check(len(detail['review_history']) == 1 and detail['review_history'][0]['reviewer_user_id'] == accounts['officer']['id'], 'review retry deduplicates with authenticated attribution', browser=True)
            check(detail['report_snapshot'] == first['report_snapshot'], 'review does not mutate frozen report', browser=True)
            click('Save Insurance Assessment')
            wait(text_present('Saved assessment v2'), 'new assessment')
            check(value('Review note') == '', 'new assessment has no leaked review draft', browser=True)
            click('Open assessment v1')
            wait(text_present('Saved assessment v1'), 'historical assessment')
            fill('Review note', 'Synthetic additional information request')
            click('Save Insurance Review')
            wait(f"({field('Review note')})?.value===''", 'append review')
            check(len(client.get('/insurance/assessments/' + first['assessment_id'], headers=headers['officer']).json()['review_history']) == 2, 'Insurance history remains append-only', browser=True)

            click('New incident')
            wait(text_present('Create incident'), 'second incident')
            check(value('Medical expenses') == '' and value('Expense information source') == '', 'new incident has no financial/source contamination', browser=True)
            fill('Incident reference', b)
            fill('Linked saved observation', observation_id)
            click('Create Incident')
            wait(text_present('Saved incident ' + b), 'second saved incident')
            js(f"location.hash='incident-review?incident_id={a}'")
            wait(text_present('Saved incident ' + a), 'reopen first')
            fill('Other expenses', '77.77')
            js(f"location.hash='incident-review?incident_id={b}'")
            wait(text_present('Saved incident ' + b), 'switch to second')
            check(value('Other expenses') == '', 'draft edits never leak to another incident', browser=True)
            js(f"location.hash='incident-review?incident_id={a}'")
            wait(text_present('Saved incident ' + a), 'return to first')
            check(value('Other expenses') == '77.77', 'same revision recovers its own tab draft', browser=True)
            cdp('Page.reload')
            wait(text_present('Saved incident ' + a), 'refresh persisted incident')
            check(value('Other expenses') == '77.77', 'unsaved same-incident draft survives refresh', browser=True)
            click('Discard form edits')

            current = saved_draft(a)
            update = {key: current[key] for key in ('observation_id','incident_occurred_at','severity_evidence','financials')}
            update['financials'] = {**update['financials'], 'medical_cost': '999.00'}
            update.update(expected_revision=2, idempotency_key='external-' + suffix)
            check(client.put('/insurance/incidents/' + a + '/draft', headers=headers['officer'], json=update).status_code == 200, 'independent authenticated session updates draft')
            fill('Medical expenses', '200.00')
            click('Save Draft Changes')
            wait(text_present('No newer saved data was overwritten'), 'stale conflict')
            check(saved_draft(a)['financials']['medical_cost'] == '999.00', 'stale browser update cannot overwrite newer data', browser=True)
            click('Discard pending action')
            wait(text_present('Saved incident ' + a + ' · revision 3'), 'conflict reload')
            check(value('Medical expenses') == '999.00', 'explicit conflict recovery loads latest revision', browser=True)

            check(client.get('/insurance/incidents', params={'q': a}, headers=headers['other_officer']).json()['total'] == 0, 'non-owner discovery is isolated')
            check(client.get('/insurance/incidents/' + a, headers=headers['other_officer']).status_code == 403, 'non-owner detail denied')
            review_body = {'decision':'reviewed','note':'Synthetic denied review','idempotency_key':'denied-' + suffix}
            check(client.post('/insurance/assessments/' + first['assessment_id'] + '/reviews', headers=headers['user'], json=review_body).status_code == 403, 'ordinary-user review denied')
            check(client.post('/insurance/assessments/' + first['assessment_id'] + '/reviews', headers=headers['other_officer'], json=review_body).status_code == 403, 'non-owner review denied')
            check(client.get('/insurance/incidents', params={'q': a}, headers=headers['admin']).json()['total'] == 1, 'Admin discovery authorized')
            login_browser('user')
            wait(text_present('Insurance incidents require'), 'ordinary user UI authorization')
            check(True, 'ordinary-user rendered Insurance actions denied', browser=True)
            login_browser('officer')
            js(f"location.hash='incident-review?incident_id={a}'")
            wait(text_present('Saved incident ' + a), 'final saved incident')
            if '--reporting' in sys.argv:
                from backend.tests.insurance_reporting_browser import verify_reporting
                verify_reporting(locals())
            image = cdp('Page.captureScreenshot', {'format':'png', 'captureBeyondViewport':True})['data']
            screenshot = profile / 'insurance-stage3.png'
            screenshot.write_bytes(base64.b64decode(image))
            print('BROWSER SCREENSHOT: ' + str(screenshot), flush=True)

        after = existing_rows()
        check(all(after.get(table, {}).get(key) == digest for table, rows in baseline.items() for key, digest in rows.items()), 'all pre-existing rows unchanged and retained')
        with engine.connect() as connection:
            check(connection.execute(text('SELECT version_num FROM alembic_version')).scalar_one() == REVISION, 'migration revision unchanged')
        print(f'FINAL: {api_passed} authenticated API/preservation assertions; {browser_passed} Chrome assertions; 0 failures', flush=True)
    finally:
        chrome.terminate()
        server.should_exit = True
        thread.join(timeout=10)
        client.close()
        engine.dispose()
        print('Isolated verification server stopped; new synthetic records and Insurance container retained', flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        reason = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        print('STOP: ' + reason + '; credentials and connection details suppressed', file=sys.stderr)
        raise SystemExit(1)
