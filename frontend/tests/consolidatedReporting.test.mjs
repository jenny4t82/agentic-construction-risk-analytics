import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync, existsSync } from 'node:fs';
import { registerHooks } from 'node:module';
import ts from 'typescript';
registerHooks({
  resolve(specifier, context, next) {
    try { return next(specifier, context); } catch (error) {
      if (specifier.startsWith('.') && context.parentURL) for (const suffix of ['.ts','.tsx','/index.ts']) {
        const url = new URL(specifier+suffix,context.parentURL); if (existsSync(url)) return {url:url.href,shortCircuit:true};
      }
      throw error;
    }
  },
  load(url,context,next) {
    if (/\.(ts|tsx)$/.test(url) && url.includes('/frontend/src/')) return { format:'module', shortCircuit:true,
      source:ts.transpileModule(readFileSync(new URL(url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2023,jsx:ts.JsxEmit.ReactJSX}}).outputText };
    return next(url,context);
  },
});
const { createElement } = await import('react');
const { renderToStaticMarkup } = await import('react-dom/server');
const util = await import('../src/utils/consolidatedReporting.ts');
const api = await import('../src/api/client.ts');
const { ConsolidatedReportPreview } = await import('../src/components/ConsolidatedReportPreview.tsx');
const { ConsolidatedReportingPage, defaultPeriodRange } = await import('../src/components/ConsolidatedReportingPage.tsx');
const { ReportsPage } = await import('../src/components/ReportsPage.tsx');
const data = JSON.parse(readFileSync(new URL('./fixtures/consolidated-report.json',import.meta.url),'utf8'));
const fixture = kind => structuredClone(data[kind ?? 'observation']);
const render = report => renderToStaticMarkup(createElement(ConsolidatedReportPreview,{report}));
const user = role => ({user_id:'synthetic-'+role,email:'fixture@example.invalid',role});
const json = body => new Response(JSON.stringify(body),{headers:{'content-type':'application/json'}});
const originals = { fetch:globalThis.fetch, window:globalThis.window, document:globalThis.document, create:URL.createObjectURL, revoke:URL.revokeObjectURL };
test.afterEach(() => { globalThis.fetch=originals.fetch;globalThis.window=originals.window;globalThis.document=originals.document;URL.createObjectURL=originals.create;URL.revokeObjectURL=originals.revoke; });
function auth() { const events=[];globalThis.window={localStorage:{getItem:()=> 'SYNTHETIC-FIXTURE-NOT-A-JWT',removeItem:()=>events.push('removed')},dispatchEvent:e=>events.push(e.type)};return events; }

test('actual R002 model fixtures validate, without inference or mutation', () => {
  for (const kind of ['observation','incident']) { const r=fixture(kind),before=JSON.stringify(r);assert.equal(util.isConsolidatedReport(r),true);render(r);assert.equal(JSON.stringify(r),before); }
});
for (const [label,change] of [
  ['schema',r=>{r.schema_version='unsupported';}], ['fingerprint',r=>{r.source_fingerprint='not-a-hash';}],
  ['missing section',r=>{delete r.insurance;}], ['missing nested fields',r=>{delete r.compliance.checks[0].reviews;}],
  ['non-string money',r=>{r.insurance.financials.components[0].amount=0;}], ['invalid outcome',r=>{r.compliance.checks[0].effective_outcome='approved';}],
]) test('rejects malformed preview: '+label,()=>{const r=fixture('incident');change(r);assert.equal(util.isConsolidatedReport(r),false);});

test('selectors serialize only saved identifiers and explicit latest null',()=>{
  assert.deepEqual(util.reportSelection({kind:'case',observation_id:'saved-case-observation'}),{kind:'case',observation_id:'saved-case-observation',compliance_evaluation_id:null});
  assert.deepEqual(util.reportSelection({kind:'observation',observation_id:'saved-id',risk_score:100}),{kind:'observation',observation_id:'saved-id',compliance_evaluation_id:null});
  assert.deepEqual(util.reportSelection({kind:'incident',incident_id:'saved-incident'}),{kind:'incident',incident_id:'saved-incident',insurance_assessment_id:null});
  assert.throws(()=>util.reportSelection({kind:'observation',observation_id:' '}));
});
test('Insurance section is omitted with no association; all associated incidents render separately',()=>{
 const report=fixture('observation');report.insurance.availability='not_included';
 assert.doesNotMatch(render(report),/aria-label="Insurance Agent"/);
 const first=fixture('incident').insurance;first.incident_id='linked-one';
 const second=structuredClone(first);second.incident_id='linked-two';second.financials.currency='USD';
 report.insurance=first;report.associated_insurance=[first,second];
 const html=render(report);assert.equal((html.match(/aria-label="Insurance Agent"/g)??[]).length,2);
 assert.match(html,/linked-one/);assert.match(html,/linked-two/);assert.match(html,/INR/);assert.match(html,/USD/);
});
test('twelve-policy status and N/A remain distinct in report preview',()=>{
 const report=fixture('observation');const check=report.compliance.checks[0];
 for(const status of ['Compliant','Non-compliant','Needs verification','Not checked']){
  check.compliance_status=status;check.interpretation_supported=true;check.applicability_state='Applicable';
  assert.ok(render(report).includes(status));
 }
 check.applicability_state='Non-applicable';assert.match(render(report),/>N\/A</);
});
test('authenticated observation preview posts identifiers only',async()=>{auth();const r=fixture();let sent;globalThis.fetch=async(url,init)=>{sent={url,init};return json(r);};assert.deepEqual(await api.previewConsolidatedReport(r.selection),r);assert.equal(sent.url,'/reports/consolidated/preview');assert.deepEqual(JSON.parse(sent.init.body),r.selection);assert.equal(sent.init.headers.get('authorization'),'Bearer SYNTHETIC-FIXTURE-NOT-A-JWT');assert.ok(!sent.url.includes('token'));});
test('incident exact assessment selection remains exact in the request',async()=>{auth();const r=fixture('incident');globalThis.fetch=async(_,init)=>{assert.deepEqual(JSON.parse(init.body),r.selection);return json(r);};await api.previewConsolidatedReport(r.selection);});
test('mismatched source or version response rejected rather than shown',async()=>{auth();const r=fixture('incident');const selection=structuredClone(r.selection);r.identity.incident_id='other';globalThis.fetch=async()=>json(r);await assert.rejects(api.previewConsolidatedReport(selection),e=>e.code==='unsupported_report');});
test('malformed preview JSON is not placeholder report data',async()=>{auth();globalThis.fetch=async()=>json({});await assert.rejects(api.previewConsolidatedReport(fixture().selection),e=>e.code==='unsupported_report');});
test('download uses exact preview selection and fingerprint with authenticated PDF Blob',async()=>{auth();const r=fixture('incident');let sent;globalThis.fetch=async(url,init)=>{sent={url,init};return new Response('%PDF-synthetic',{headers:{'content-type':'application/pdf','content-disposition':'attachment; filename="SafeSite_Consolidated_incident_fixture.pdf"'}});};const result=await api.downloadConsolidatedReport(r.selection,r.source_fingerprint);assert.deepEqual(JSON.parse(sent.init.body),{selection:r.selection,expected_source_fingerprint:r.source_fingerprint});assert.equal(sent.init.headers.get('authorization'),'Bearer SYNTHETIC-FIXTURE-NOT-A-JWT');assert.equal(result.blob.type,'application/pdf');assert.equal(result.filename,'SafeSite_Consolidated_incident_fixture.pdf');});
test('successful JSON and non-PDF bytes cannot become a PDF download',async()=>{auth();for(const [type,body] of [['application/json','{}'],['application/pdf','not pdf']]){globalThis.fetch=async()=>new Response(body,{headers:{'content-type':type}});await assert.rejects(api.downloadConsolidatedReport(fixture().selection,'a'.repeat(64)),e=>e.code==='unsupported_report');}});
test('malformed fingerprint fails before any HTTP request',async()=>{auth();globalThis.fetch=()=>{throw Error('must not request');};await assert.rejects(api.downloadConsolidatedReport(fixture().selection,'bad'),e=>e.status===422);});
for (const status of [401,403,404,409,422,500,503]) test('controlled HTTP '+status+' error and safe presentation',async()=>{const events=auth();globalThis.fetch=async()=>new Response(JSON.stringify({detail:{code:status===409?'source_changed':'other',message:'secret /private/path'}}),{status,headers:{'content-type':'application/json'}});let reason;try{await api.downloadConsolidatedReport(fixture().selection,'a'.repeat(64));}catch(e){reason=e;}assert.equal(reason.status,status);assert.ok(!util.reportingError(reason).includes('secret'));if(status===409){assert.equal(reason.code,'source_changed');assert.match(util.reportingError(reason),/Regenerate Preview/);}if(status===401)assert.ok(events.includes('safesite:session-expired'));});
test('network failures have controlled presentation without exception details',()=>{assert.match(util.reportingError(Error('secret path')),/connection/);assert.ok(!util.reportingError(Error('secret path')).includes('secret'));});
test('Content-Disposition filenames reject paths and unsafe names',()=>{for(const v of [null,'attachment; filename="../../secret.pdf"','attachment; filename="evil.html"','attachment; filename="a\r\n.pdf"'])assert.equal(util.consolidatedFilename(v),'SafeSite_Consolidated_Report.pdf');});
test('request lock blocks rapid clicks and invalidates old selection responses',()=>{const gate=util.reportingRequests();const old=gate.start();assert.ok(old);assert.equal(gate.start(),null);gate.cancel();assert.equal(old.signal.aborted,true);const latest=gate.start();assert.equal(old.current(),false);assert.equal(latest.current(),true);old.finish();assert.equal(gate.start(),null);latest.finish();assert.ok(gate.start());gate.cancel();});
test('out-of-order resolved promises cannot deliver stale preview or PDF',async()=>{const gate=util.reportingRequests();const old=gate.start();let resolve;const pending=new Promise(r=>{resolve=r;});let delivered=false;const result=pending.then(()=>{if(old.current())delivered=true;});gate.cancel();gate.start();resolve();await result;assert.equal(delivered,false);});
test('download object URLs revoked and anchors removed on session cleanup',()=>{const created=[],revoked=[],anchors=[];URL.createObjectURL=()=>{const id='blob:synthetic-'+created.length;created.push(id);return id;};URL.revokeObjectURL=id=>revoked.push(id);globalThis.document={createElement:()=>{const a={click(){this.clicked=true;},remove(){this.removed=true;}};anchors.push(a);return a;},body:{appendChild(){}}};const session=util.reportBlobDownloads();session.save(new Blob(['%PDF-fixture']),'SafeSite_Consolidated_Report.pdf');session.dispose();assert.deepEqual(created,revoked);assert.equal(anchors[0].clicked,true);assert.equal(anchors[0].removed,true);session.dispose();assert.equal(revoked.length,1);});
test('preview renders original, effective, unknown and legacy outcomes separately',()=>{const html=render(fixture());for(const value of ['Original automated outcome (saved)','Effective human-reviewed outcome','COMPLIANT','NON_COMPLIANT','UNCERTAIN','Unavailable / legacy - not translated','verified_applicable','unknown'])assert.ok(html.includes(value));});
test('unreviewed checks are not presented as having human review',()=>{const html=render(fixture());assert.ok(html.includes('Effective outcome (no human review recorded)'));});
test('missing risk and Compliance never shown as compliant or low',()=>{const r=fixture();r.site_risk.overall_score=null;r.site_risk.overall_band=null;r.compliance.checks=[];r.compliance.availability='unavailable';const html=render(r);assert.ok(html.includes('No validated score supplied'));assert.ok(html.includes('This is not a compliant result'));});
test('incident preview distinguishes captured context from later read-time reviews',()=>{const html=render(fixture('incident'));for(const text of ['Captured at the selected Insurance assessment','Captured Compliance review history','Read-time Insurance review history','do not rewrite the frozen assessment','more information required'])assert.ok(html.includes(text));});
test('financial preview preserves exact decimals, null, currency and basis',()=>{const html=render(fixture('incident'));for(const text of ['>0.00</dd>','12345678901234567890.1200','Unavailable / not supplied','INR','hypothetical','partial'])assert.ok(html.includes(text));});
test('source identities and distinct timestamps have accessible descriptive labels',()=>{const html=render(fixture('incident'));for(const text of ['Observation timestamp','Reported incident timestamp','Report generation timestamp','Generation ID (not an archived report ID)','Evidence and provenance','Report limitations'])assert.ok(html.includes(text));});
test('Safety Reports default remains accessible to ordinary users and managers',()=>{for(const role of ['user','safety_officer','admin']){const html=renderToStaticMarkup(createElement(ReportsPage,{user:user(role)}));assert.ok(html.includes('Safety Intelligence Reports'));assert.ok(html.includes('Safety Reports'));assert.equal(html.includes('>Consolidated Reporting</a>'),role!=='user');}});
test('unauthorized consolidated component never mounts source discovery',()=>{const html=renderToStaticMarkup(createElement(ConsolidatedReportingPage,{user:user('user')}));assert.match(html,/requires Safety Officer/);assert.ok(!html.includes('Saved source discovery'));});
test('period report offers scoped date configuration, preview and guarded PDF download',()=>{const src=readFileSync(new URL('../src/components/ConsolidatedReportingPage.tsx',import.meta.url),'utf8');for(const text of ['Period report','From','To (exclusive)','Safety Agent report','Compliance Agent report','Insurance Agent report','Consolidated period report','Generate report preview','Download PDF','report &&','disabled={busy || !report}','apiFetch(url(\'preview\'))','apiFetch(url(\'download\'))'])assert.ok(src.includes(text),`missing period report behavior: ${text}`);for(const text of ['DEMO DATA is explicitly identified','{report.demo_data_notice}'])assert.ok(!src.includes(text),`DEMO DATA notice should be hidden: ${text}`);});
test('source changes key report session; source and version lookup guards preserved',()=>{const src=readFileSync(new URL('../src/components/ConsolidatedReportingPage.tsx',import.meta.url),'utf8');for(const text of ['key={`${user.user_id}:${user.role}:${kind}`}','key={`${kind}:${selected}`}','key={JSON.stringify(selection)}','fetchObservationDetail(id)','if (active)','requests.cancel(); blobs.dispose();','setReport(null)','Regenerate Preview'])assert.ok(src.includes(text));});
test('Insurance saved report route and historical format remain independent',()=>{const src=readFileSync(new URL('../src/components/InsuranceDashboardPage.tsx',import.meta.url),'utf8');assert.ok(src.includes(".has('assessment_id')"));assert.ok(src.includes('<InsuranceIncidentWorkspace user={user} />'));});

test('period report defaults: From is the 1st of the month, To (exclusive) is tomorrow so today is included', () => {
  const cases = [
    ['2026-12-11T09:30:00Z', '2026-12-01', '2026-12-12'],
    ['2026-01-31T23:59:59Z', '2026-01-01', '2026-02-01'],
    ['2026-12-31T00:00:00Z', '2026-12-01', '2027-01-01'],
    ['2028-02-28T12:00:00Z', '2028-02-01', '2028-02-29'],
    ['2026-03-01T00:00:00Z', '2026-03-01', '2026-03-02'],
  ];
  for (const [now, start, end] of cases) {
    assert.deepEqual(defaultPeriodRange(new Date(now)), { start, end }, now);
    assert.ok(start < end, 'From is always before To');
  }
  const src = readFileSync(new URL('../src/components/ConsolidatedReportingPage.tsx', import.meta.url), 'utf8');
  assert.ok(src.includes('useState(() => defaultPeriodRange(new Date()))'));
  assert.ok(src.includes('start: `${start}T00:00:00Z`, end: `${end}T00:00:00Z`'), 'query basis unchanged');
});
