"""Stage 4 checks run only after the existing full disposable DB/TCP preflight.

No credentials are returned or persisted. Fixture images and PDFs are synthetic.
"""
import base64
import io
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def synthetic_image(observation_id):
    from PIL import Image, ImageDraw
    from backend.app import image_storage
    image_storage.OBSERVATION_IMAGE_ROOT = Path(tempfile.mkdtemp(prefix='safesite-stage4-evidence-'))
    image = Image.new('RGB', (640, 320), 'white')
    ImageDraw.Draw(image).text((30, 100), 'SYNTHETIC PPE EVIDENCE - NO PERSONAL DATA', fill='black')
    output = io.BytesIO()
    image.save(output, format='PNG')
    return image_storage.save_observation_images(observation_id, output.getvalue(), 'image/png', None)


def synthetic_finding(session, observation_id):
    from backend.app.db_models import DetectedHazardRecord, RiskAssessment
    finding = DetectedHazardRecord(observation_id=observation_id, hazard_type='missing_safety_vest', source_label='no-vest', detection_confidence='0.9500', detector_name='synthetic fixture', detector_version='stage4', evidence={'synthetic': True})
    session.add(finding)
    session.flush()
    session.add(RiskAssessment(detected_hazard_id=finding.detected_hazard_id, assessment_version=1, status='completed', severity=2, likelihood=2, exposure=1, risk_score=4, risk_band='Low', assessed_at=datetime.now(timezone.utc), explanation='Synthetic risk evidence only'))
    return finding.detected_hazard_id


def verify_reporting(context):
    c = context
    client, headers, check = c['client'], c['headers'], c['check']
    js, cdp, wait, click = c['js'], c['cdp'], c['wait'], c['click']
    present, login = c['text_present'], c['login_browser']
    first, a, suffix = c['first'], c['a'], c['suffix']
    path = '/insurance/assessments/' + first['assessment_id']
    baseline = client.get(path, headers=headers['officer']).json()
    report_hash = json.dumps(baseline['report_snapshot'], sort_keys=True)
    check(bool(baseline['report_snapshot']['observation']['findings']), 'saved Safety finding and risk assessment captured')
    check(client.get('/observations/' + c['observation_id'], headers=headers['officer']).status_code == 200, 'saved Safety observation retrieved')
    check(client.get('/compliance/evaluations/' + str(c['evaluation_id']), headers=headers['officer']).status_code == 200, 'saved Compliance source retrieved')
    js("location.hash='compliance'")
    wait(present(c['observation_id']), 'saved observation queue')
    js("[...document.querySelectorAll('section[aria-label=\"Observation work queue\"] button')].find(e=>e.textContent.includes(" + json.dumps(c['observation_id']) + ")).click()")
    wait(present('Effective outcome: COMPLIANT') + ' && ' + present('Effective outcome: NON COMPLIANT') + ' && ' + present('Effective outcome: UNCERTAIN'), 'saved Compliance outcomes')
    check(True, 'saved Safety observation and three Compliance outcomes opened in authenticated UI', browser=True)

    # Append a genuinely new Compliance decision; never update an old review.
    from sqlalchemy.orm import Session
    from sqlalchemy import select
    from backend.app.db_models import ComplianceEvaluationResult, ComplianceReview, UserAccount
    with Session(c['engine']) as session:
        result = session.scalars(select(ComplianceEvaluationResult).where(ComplianceEvaluationResult.evaluation_id == c['evaluation_id'], ComplianceEvaluationResult.rule_id == 'C001')).one()
        result_id = result.evaluation_result_id
        original_snapshot = json.dumps(result.snapshot, sort_keys=True)
        session.add(ComplianceReview(evaluation_result_id=result.evaluation_result_id, reviewer_user_id=c['accounts']['officer']['id'], decision='rejected', note='Stage 4 later review; old Insurance snapshot must remain stable', evidence_reference='synthetic-later-review', idempotency_key='stage4-' + suffix, request_fingerprint='synthetic-stage4'))
        session.commit()
    current = client.get('/insurance/incidents/' + a, headers=headers['officer']).json()
    response = client.post('/insurance/incidents/' + a + '/assessments', headers=headers['officer'], json={'expected_draft_revision':current['draft_revision'],'idempotency_key':'stage4-assessment-' + suffix})
    check(response.status_code == 201, 'new assessment after later draft and Compliance decision')
    latest = response.json()
    check(latest['report_snapshot']['compliance']['latest_evaluation']['results'][0]['effective_outcome'] == 'UNCERTAIN', 'new assessment captures later decision')
    check(json.dumps(client.get(path, headers=headers['officer']).json()['report_snapshot'], sort_keys=True) == report_hash, 'old snapshot stable after new Compliance review, draft and assessment')
    with Session(c['engine']) as session:
        check(json.dumps(session.get(ComplianceEvaluationResult, result_id).snapshot, sort_keys=True) == original_snapshot, 'original automated Compliance snapshot unchanged')

    # Long attributed appendix exercises wrapping and multiple printed pages.
    note = ('Synthetic inspection documentation with a deliberately long reference and readable notes. ' * 22) + ' END-OF-LONG-REVIEW'
    check(client.post(path + '/reviews', headers=headers['officer'], json={'decision':'more_information_required','note':note,'evidence_reference':'synthetic-document-' + 'x' * 180,'idempotency_key':'stage4-review-' + suffix}).status_code == 201, 'separate append-only report review saved')
    route = 'incident-review?incident_id=' + a + '&assessment_id=' + first['assessment_id']
    js('location.hash=' + json.dumps(route))
    wait("!!document.querySelector('.saved-insurance-report')", 'saved report loaded')
    check(js(present('Effective outcome at assessment creation: COMPLIANT')), 'report uses frozen effective Compliant, not later Uncertain', browser=True)
    check(js(present('150.25') + ' && !' + present('999.00')), 'old report uses exact historical expense', browser=True)
    check(js(present('Incident time (reported)') + ' && ' + present('Unavailable / not supplied')), 'missing incident date remains unavailable', browser=True)
    check(js(present('Safety assessment history') + ' && ' + present('missing_safety_vest')), 'captured Safety findings rendered', browser=True)
    cdp('Page.reload')
    wait("!!document.querySelector('.saved-insurance-report')", 'report refresh')
    check(js(present(first['assessment_id']) + ' && ' + present('150.25')), 'assessment-specific report survives refresh', browser=True)
    click('Open original evidence')
    wait("!!document.querySelector('img[alt=\"Current observation evidence\"]')?.naturalWidth", 'authenticated image')
    check(js("document.querySelector('img[alt=\"Current observation evidence\"]').src.startsWith('blob:')"), 'protected evidence uses blob without token URL', browser=True)
    click('Open annotated evidence')
    wait(present('Evidence unavailable or no longer retained.'), 'unavailable image')
    check(True, 'unavailable evidence explicitly displayed', browser=True)
    check(js("![...document.querySelectorAll('a,img')].some(e => /Bearer|access_token=|token=/.test(e.href||e.src||''))"), 'no token in report or evidence links', browser=True)

    for role, expected in [('admin',200),('other_officer',403),('user',403)]:
        check(client.get(path, headers=headers[role]).status_code == expected, 'saved report authorization ' + role)
    check(client.get(path).status_code == 401, 'anonymous saved report denied')
    login('other_officer')
    js('location.hash=' + json.dumps(route))
    wait(present('Report unavailable (403)'), 'non-owner report denial')
    check(js("!document.querySelector('.saved-insurance-report')"), 'non-owner sees no report content', browser=True)
    login('admin')
    js('location.hash=' + json.dumps(route))
    wait("!!document.querySelector('.saved-insurance-report')", 'Admin report')
    check(True, 'Admin rendered report authorized', browser=True)
    login('officer')
    js('location.hash=' + json.dumps(route))
    wait("!!document.querySelector('.saved-insurance-report')", 'officer report')

    # A different incident with no saved Compliance and explicit all-zero costs.
    no_comp = 'stage4-no-compliance-' + suffix
    body = {'incident_id':no_comp,'observation_id':None,'incident_occurred_at':None,'severity_evidence':[], 'financials':{'currency':'USD','basis':'recorded','source_reference':'synthetic zero expense declaration','medical_cost':'0.00','property_damage_cost':'0.00','business_interruption_cost':'0.00','other_cost':'0.00'},'idempotency_key':'stage4-create-' + suffix}
    check(client.post('/insurance/incidents', headers=headers['officer'], json=body).status_code == 201, 'unlinked synthetic incident with explicit zeros')
    zero = client.post('/insurance/incidents/' + no_comp + '/assessments', headers=headers['officer'], json={'expected_draft_revision':1,'idempotency_key':'stage4-zero-' + suffix}).json()
    check(zero['report_snapshot']['insurance_report']['exposure']['total_exposure'] == '0.00', 'explicit zero retained as complete exposure')
    js('location.hash=' + json.dumps('incident-review?assessment_id=' + zero['assessment_id']))
    wait("!!document.querySelector('.saved-insurance-report')", 'zero report')
    wait(present('Saved Compliance evaluation unavailable.'), 'missing compliance report')
    check(js(present('0.00') + ' && !' + present(first['assessment_id'])), 'no cross-incident report leakage and explicit zero displayed', browser=True)
    js('location.hash=' + json.dumps('incident-review?incident_id=' + no_comp + '&assessment_id=' + first['assessment_id']))
    wait(present('Report unavailable:'), 'mismatched incident rejected')
    check(js("!document.querySelector('.saved-insurance-report')"), 'mismatched report reference does not reveal content', browser=True)
    js('location.hash=' + json.dumps(route))
    wait("!!document.querySelector('.saved-insurance-report')", 'return to old report')

    # Real Chrome print engine and independently parsed/rendered PDF pages.
    pdf_bytes = base64.b64decode(cdp('Page.printToPDF', {'printBackground':True,'preferCSSPageSize':True})['data'])
    pdf = c['profile'] / 'saved-insurance-v1.pdf'
    pdf.write_bytes(pdf_bytes)
    from pypdf import PdfReader
    reader = PdfReader(str(pdf))
    content = '\n'.join(page.extract_text() for page in reader.pages)
    check(len(reader.pages) >= 2, 'Chrome generates multi-page saved assessment PDF', browser=True)
    check(first['assessment_id'] in content and '150.25' in content and '999.00' not in content and 'END-OF-LONG-REVIEW' in content, 'PDF matches old snapshot and retains complete long review', browser=True)
    check('Save Insurance Assessment' not in content and 'Current authenticated image access' not in content, 'print excludes application controls and live image panel', browser=True)
    import pypdfium2 as pdfium
    rendered = pdfium.PdfDocument(str(pdf))
    for index, page in enumerate(rendered):
        image_path = c['profile'] / f'saved-report-page-{index+1}.png'
        page.render(scale=1.2).to_pil().save(image_path)
    print(f'PDF: {pdf}; {len(reader.pages)} pages rendered for visual inspection', flush=True)
    for mode in ['light','dark']:
        cdp('Emulation.setEmulatedMedia', {'features':[{'name':'prefers-color-scheme','value':mode}]})
        check(js("getComputedStyle(document.querySelector('.saved-insurance-report')).backgroundColor === 'rgb(255, 255, 255)'"), 'report legible background in ' + mode, browser=True)
    # Expired signed JWT and revoked newly-created fixture account only.
    from unittest.mock import patch
    from backend.app.auth import issue_access_token
    with patch('backend.app.auth.time.time', return_value=1):
        expired = issue_access_token(c['accounts']['officer']['id'])
    check(client.get(path, headers={'Authorization':'Bearer ' + expired}).status_code == 401, 'expired signed JWT denied')
    js('localStorage.setItem("safesite.access_token",' + json.dumps(expired) + ')')
    cdp('Page.reload')
    wait("!document.querySelector('.saved-insurance-report') && !!document.querySelector('input[type=password]')", 'expired browser login')
    check(True, 'expired browser session hides saved report and requires login', browser=True)
    with Session(c['engine']) as session:
        session.get(UserAccount, c['accounts']['other_officer']['id']).is_active = False
        session.commit()
    check(client.get(path, headers=headers['other_officer']).status_code == 401, 'revoked fixture session denied')
    js('localStorage.setItem("safesite.access_token",' + json.dumps(headers['other_officer']['Authorization'].removeprefix('Bearer ')) + ')')
    cdp('Page.reload')
    wait("!document.querySelector('.saved-insurance-report') && !!document.querySelector('input[type=password]')", 'revoked browser login')
    check(True, 'revoked browser session cannot reopen report', browser=True)
    login('officer')
    js('location.hash=' + json.dumps(route))
    wait("!!document.querySelector('.saved-insurance-report')", 'later authenticated report session')
    check(js(present(first['assessment_id']) + ' && ' + present('150.25')), 'new authenticated session reopens exact old assessment', browser=True)
    check(json.dumps(client.get(path, headers=headers['officer']).json()['report_snapshot'], sort_keys=True) == report_hash, 'report snapshot unchanged through entire reporting workflow')
