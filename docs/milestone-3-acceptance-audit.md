# Milestone 3 — Final acceptance and demo readiness audit

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

**Date:** 2026-12-05. **Scope:** read-only audit of the existing working tree; this document is the only permitted new file. No fixes or feature work.

## 1. Executive summary

**Recommendation: READY WITH CAVEATS for mentor review of the approved, limited Compliance and Insurance Intelligence product. An unrehearsed live demonstration is not verified ready.**

Current source provides a connected saved-observation → supported PPE evaluation → human review → Insurance incident/assessment → printable/consolidated report workflow. This audit reran **207 explicitly selected database-free frontend tests: 207 passed, 0 failed, exit 0**. That establishes current client contracts, rendering/model boundaries, evidence lifecycle and selected interaction-handler regressions, not a live PostgreSQL/browser end-to-end result.

There is one material source-level qualification: saved automatic PPE evaluations gate conclusions on verified applicability, but **do not preserve the exact work-area assignment revision/source used**, and collapse verified-not-applicable rules into uncertain/unknown rather than retaining that distinction. Thus supported checks and check-to-image/review tracing exist, but a complete historical policy-configuration audit chain is **PARTIAL**. This differs from broader assertions in earlier documentation.

Other readiness caveats are verification gaps rather than confirmed application failures: actual demo schema/accounts/data/images, deployed immutability enforcement, real report download and browser behavior after INS-2C/2D remain unverified here. The older local demo guide specifies schema revision 0003 and must not be assumed sufficient for Milestone 3. No database was contacted to establish its current revision. One Safety Officer can operate all three domains, but work-area applicability verification remains **Admin-only** and must already be prepared for a single-officer demonstration.

The Insurance output is an **internal incident/assessment and supplied-expense summary**, not a policy, coverage, claim, payout, liability or probable-loss decision. Full claims documentation is **DEFERRED / OUT OF SCOPE**, not silently delivered. Consolidated reports support the educational reporting target, but not jurisdiction-specific regulatory certification or filing.

### Evidence vocabulary

- **S — Current source:** inspected implementation and routes in this working tree.
- **T — Current automated evidence:** the 207 safe frontend tests rerun in this audit. Some execute utilities/real client serialization; some use React static rendering or a deterministic hook harness, not a real DOM.
- **H — Historical evidence:** earlier reports, test logs and browser result files. Important claims were cross-checked against current source; historical success alone does not establish current live behavior.
- **L — Live/browser evidence:** no live backend/browser check performed in this audit. Latest INS-2C/2D result files contain `Page.enable timeout`, zero checks and zero captures.

**COMPLETE** below is bounded to the supported local implementation/contract with the indicated evidence. It does not imply production certification or successful demo deployment. **PARTIAL** means a specific part is missing; **UNVERIFIED** means implemented-looking behavior lacks sufficient runtime/environment evidence. **BLOCKED** is reserved for a demonstrated preventing issue, not inferred from missing verification. No new application-wide BLOCKED defect was reproduced during this audit. **DEFERRED / OUT OF SCOPE** records approved exclusions.

## 2. Milestone 3 acceptance scorecard

### A. Compliance validation

| Criterion | Classification | Evidence and boundary |
| --- | --- | --- |
| C001 helmet | COMPLETE | S: explicit `no_helmet` / `missing_safety_helmet` mapping in [policy catalogue](../backend/app/compliance.py); T: three-rule dashboard/queue checks; H: [Compliance backend tests](../backend/tests/test_compliance.py). |
| C003 high-visibility vest | COMPLETE | S: explicit `no_vest` / `missing_safety_vest`; same catalogue and current three-rule UI tests. Not a generic PPE-kit check. |
| C004 mask | COMPLETE | S: explicit `no_mask` / `missing_protective_mask`; same catalogue and current three-rule UI tests. No claim of a complete respiratory-protection assessment. |
| COMPLIANT / NON_COMPLIANT / UNCERTAIN | COMPLETE | S: [automatic evaluator](../backend/app/compliance.py), [review decoder](../backend/app/compliance_reviews.py); T: [Compliance presentation tests](../frontend/tests/complianceDashboard.test.mjs). Missing detections alone cannot establish a pass. |
| Applicability verification and historical attribution | PARTIAL | S: verified assignments gate conclusions; Admin-only verify route exists. Exact assignment revision/source is not carried into the saved automatic result; verified-not-applicable becomes unknown/uncertain. See section 3. |
| Original AI versus human-reviewed effective outcome | COMPLETE | S: separate snapshots/reviews, canonical effective-outcome function; T: original/effective/legacy rendering and partial-review tests. “Approved” decision confirms a violation, not legal/site approval. |
| Evidence association and review history | COMPLETE | S: observation/finding/alert/image references and separate reviewer/note/time/evidence records; T: queue, review/idempotency and shared-evidence tests. Not a complete policy-revision genealogy or image archive. |
| Analytics and saved evaluation register | COMPLETE | S: analytics, server-paginated queue/register/detail; T: scope, latest-evaluation, unavailable and register-contract tests. Counts are rule-result/observation populations, not worker compliance. |
| Not Checked is not compliant | COMPLETE | S: no evaluation increments coverage `not_checked`, not outcomes; T: explicit no-evaluation, lookup-failure and coverage tests. |
| Unsaved previews versus saved evaluations | COMPLETE | S: GET checklist is read-only; separate explicit save sets `preview_only=False`; T: queue, save/recovery and saved/legacy display tests. |
| No unsupported complete legal/site compliance claim | COMPLETE | S: limited automatic rules, manual/non-operational catalogue disclosure, provisional/uncertain explanations; T: supported versus manual policy separation. Legal certification itself is out of scope. |
| End-to-end Compliance demonstration on actual demo environment | UNVERIFIED | Workflow exists; current account, schema, verified assignments and live browser/save behavior were not exercised. Historical synthetic results do not close this gap. |

### B. Insurance assessments

| Criterion | Classification | Evidence and boundary |
| --- | --- | --- |
| Incident creation and discovery | COMPLETE | S: explicit create/update, revision history and authorized list in [API](../backend/app/main.py), [workspace](../frontend/src/components/InsuranceIncidentWorkspace.tsx); T: client/save/conflict tests. Actual persistence during the intended demonstration is unverified. |
| Owner/Admin privacy | UNVERIFIED | S: manager role plus creator/Admin checks on draft, assessment, review and consolidated incident report. H: cross-officer/Admin tests exist. Actual deployed role/access matrix was not rerun; frontend tests cannot prove server authorization. |
| Assessment generation and explicit inputs | COMPLETE | S: saved draft revision, attributed injury statements, optional observation and captured Safety/Compliance context; T: explicit save/preview separation and requests; H: domain/persistence tests. No injury inferred from PPE findings. |
| Immutable saved snapshots in actual database | UNVERIFIED | S: versioned JSON/input/source snapshots and migration 0006 UPDATE/DELETE/TRUNCATE rejection triggers. H: fixture/integrity tests. Applied triggers, privileges and concurrency on the actual target were not checked. |
| Append-only human review workflow | COMPLETE | S: separate insert-only review route, only `reviewed` / `more_information_required`; T: review idempotency and old-selection completion guard. Deployed database enforcement remains unverified separately. |
| Latest/current versus historical selection | COMPLETE | S: newest-first summary pages; complete direct detail and independent selected ID; T: all INS-2C selection/race/refresh tests. Loading older summaries never substitutes a summary for full detail. |
| Severity calculation | COMPLETE | S: deterministic attributed statements with unknown/conflicting/reported-unverified states; H: unchanged tested producer and domain-test hashes, below; T: current severity/evidence rendering tests. This is not medical verification. |
| Expense subtotal/complete sum | COMPLETE | S: four explicit components, partial versus complete rules; H: exact tested producer identity; T: current input/report/display tests. Not insured exposure. |
| Exact decimal arithmetic | COMPLETE | S: operand-derived local Decimal precision, fixed-point string serialization and exact aggregation; H: exact current hash match to recorded tested producer/tests; T: precision-string preservation. Numeric JSON floats supplied by an external caller may already have lost precision before parsing. |
| Currency and recorded/hypothetical basis separation | COMPLETE | S: analytics groups both dimensions; T: separate groups, long strings, null/zero and contributor counts; H: backend aggregation tests. No FX conversion. |
| Missing values versus zero | COMPLETE | S: null remains missing; a complete total requires all four supplied values; T: validation, preview, dashboard/report regressions. |
| INS-2D capture/current/auth/unavailable/no-link distinctions | COMPLETE | S: independent shared viewer/session, decode and abort guards; T: 25 current evidence tests. Actual current browser rendering, focus and images remain unverified. |
| Printable incident report | COMPLETE | S: selected assessment deep link and existing Print / Save as PDF action, no-print interactive evidence; T: report models/deep links/control wiring. No new standalone Insurance PDF API is claimed. |
| Actual browser print/download and live Insurance walkthrough | UNVERIFIED | Historical screenshots exist, but latest browser setup failed before UI checks; no actual current PDF or live incident was produced in this audit. |

### C–E. Reporting, submission and demonstration

| Criterion | Classification | Evidence and boundary |
| --- | --- | --- |
| Consolidated Compliance plus Insurance content | COMPLETE | S: **incident-mode** report joins captured Safety/Risk/Compliance and selected Insurance assessment. Observation mode intentionally excludes Insurance. T: both model/preview paths. |
| Preview/download workflow | COMPLETE | S: read-only POST preview/download and real PDF renderer; T: authenticated selection, fingerprint, PDF signature/content-type and filename handling. Actual current server-generated/browser-downloaded file remains unverified. |
| Read-only report generation | COMPLETE | S: source assembly, no report entity/save, PostgreSQL read-only REPEATABLE READ connection; T: identifier-only calls and nonmutation fixtures. Live transaction settings and zero-write enforcement are UNVERIFIED. |
| Fingerprint and selected-version protection | COMPLETE | S: exact/latest selection, supported schema/renderer IDs and stable source fingerprint; T: selection mismatch, malformed fingerprint, stale requests and response validation. No client-controlled conclusions or “expected version” field is invented. |
| HTTP 409 and regeneration | COMPLETE | S: download reassembles and compares fingerprint, then 409 `source_changed`; UI clears stale preview and offers Regenerate Preview. T: controlled 409 handling. Inconsistent saved references are a different 409, not necessarily cured by regeneration. |
| Evidence provenance/audit trail | PARTIAL | S: source IDs/versions, captured versus current context, original/effective reviews and current image metadata. Exact original policy assignment attribution has the Compliance limitation above; no signed regulatory audit or permanent evidence archive. |
| Regulatory reporting target | PARTIAL | Unified internal/educational report is supported. No authority-specific form, mandated filing workflow, legal approval or certification is implemented. Do not present a generic PDF as regulator acceptance. |
| Compliance status/violations submission view | COMPLETE | Existing Compliance dashboard, supported-rule results, queue and saved register. See section 6. |
| Insurance severity/expense report submission | COMPLETE | Existing selected assessment report and consolidated incident mode. Not claim documentation beyond a limited summary. |
| Check-to-evidence submission trail | PARTIAL | Finding/image/review references available; exact historical policy revision trace incomplete; retained bytes not guaranteed. |
| Sample Insurance case with assumptions | PARTIAL | Real form/API and synthetic worked test cases exist, but an actual demo-ready saved case and exported mentor artifact were not inspected. Candidate example below is not a populated record. |
| Review flagged incident and associated checklist violation live | UNVERIFIED | Source routes/links exist; actual flagged observation, verified applicability and matched saved evaluation not confirmed. |
| Produce assessment summary live | UNVERIFIED | Existing saved-report route/consolidated workflow available; selected authorized saved case and successful real export not confirmed. |
| Explain input → processing → output | COMPLETE | Deterministic source chain and UI provenance support the explanation in section 7; no new capability needed. |
| Error case and recovery demonstration | COMPLETE | Non-destructive form validation/retry path supported and covered by T; recommended rehearsable sequence in section 8, not executed in a browser here. |
| Identify qualified human verification | COMPLETE | UI/source explicitly preserve unverified injury statements, policy-source verification, missing financials and human-review requirements. Reviewer attribution does not validate a medical fact or legal conclusion. |
| Full claims-documentation lifecycle | DEFERRED / OUT OF SCOPE | Approved product decision; no claim/policy/coverage/payment/assignment entities or workflows. |

## 3. Compliance findings

### What is genuinely implemented

[Compliance domain](../backend/app/compliance.py) declares C001 helmet, C003 high-visibility vest and C004 mask as the supported automatic PPE rules. Explicit matched negative findings require sufficient evidence/confidence and verified applicability for NON_COMPLIANT. No matched finding is not a pass. COMPLIANT requires attributable positive evidence or a supported human positive inspection; otherwise UNCERTAIN remains appropriate. The separate demo-screening surface is provisional and must not be presented as a verified saved site evaluation.

In [main API](../backend/app/main.py), the relevant contracts are:

- `GET /compliance/policies` and `GET /compliance/observations/{observation_id}/checklist`: catalogue/read-only preview.
- `POST /compliance/work-area-policies`, `GET /compliance/work-area-policies/{assignment_id}/history`: configuration revisions/history.
- `POST /compliance/work-area-policies/{assignment_id}/verify`: **Admin only**, appending a verified revision; stale revision can return 409.
- `POST /compliance/observations/{observation_id}/evaluations`: explicit saved automatic evaluation, actor/idempotency key.
- `GET /compliance/observations`, `/compliance/analytics`, `/compliance/evaluations`, `/compliance/evaluations/{evaluation_id}`: operational queue, analytics, paginated saved register and detail.
- `POST /compliance/evaluation-results/{evaluation_result_id}/reviews` and GET on the same `/reviews` path: separate decision/positive-inspection history.

[Review decoding](../backend/app/compliance_reviews.py) preserves original snapshots. A decision named `approved` means confirming the violation: it yields NON_COMPLIANT, not a pass. `rejected` does not prove compliant. `confirmed_present` requires supporting evidence and saved verified applicability; it can produce a separate effective COMPLIANT outcome without rewriting original AI output. “Has review history” is not “all resolved.”

[Analytics](../backend/app/compliance_analytics.py) uses the latest evaluation per observation. The verified-applicable rate excludes uncertain/unknown/not-applicable rows and shows numerator/denominator. Coverage distinguishes Not Checked, legacy-only and unavailable. [Dashboard](../frontend/src/components/ComplianceDashboardPage.tsx), [checklist/queue](../frontend/src/components/PolicyChecklistPage.tsx) and [management/register drawer](../frontend/src/components/ComplianceManagementPanels.tsx) expose these distinctions; analytics/queue/register scopes are intentionally independent.

### Material qualification: saved applicability provenance

Current [evaluation save route](../backend/app/main.py#L2343) computes a verified policy context but calls the automatic evaluator with **only applicable rule IDs**, then persists its returned rows/event. The [automatic evaluator](../backend/app/compliance.py#L611) records rule/version, conclusion, reason, applicability category and finding/evidence references, but not the exact work-area assignment ID/revision/source or full policy-definition snapshot.

Consequently:

1. Historical work-area policy configuration exists, but the exact configuration revision that influenced an automatic saved check cannot be established from that check alone. Do not claim complete historical policy lineage in a mentor report.
2. Any rule outside the applicable-ID list receives `applicability="unknown"` / UNCERTAIN, including a verified-not-applicable rule. The general checklist evaluator supports Not Applicable, and analytics can consume it, but the automatic save producer does not preserve it. [Analytics test for exclusion](../backend/tests/test_compliance_analytics.py) creates that category in a fixture; it is not proof the current automatic save emits it.
3. This is conservative about compliance—no false pass is inferred—but loses an important applicability distinction. Older [Compliance persistence documentation](./milestone-3-compliance-management.md) should not be treated as proof that every saved automatic record contains assignment IDs and full policy definitions.

Relevant existing backend tests were inspected, not rerun: [three-state/absent-finding/applicability tests](../backend/tests/test_compliance.py), [positive inspection without rewriting and evidence/applicability guards](../backend/tests/test_compliance_persistence.py), and [latest-only/rate/exclusion tests](../backend/tests/test_compliance_analytics.py). Current frontend tests verify presentation and request behavior, not a new backend integration result.

**End-to-end judgment:** demonstrable with prepared verified assignments, a suitable saved observation, saved evaluation and separate human review. Actual live rehearsal remains UNVERIFIED; the one-Safety-Officer operational model does not grant Admin verification rights.

## 4. Insurance findings

[Insurance domain](../backend/app/insurance_agent.py) accepts explicit severity statements and four finite nonnegative Decimal expense inputs: medical, property damage, business interruption and other. Supplied costs require currency, recorded/hypothetical basis and source. Conflicting/missing severity remains unknown; unverified statements stay reported-unverified. Public [request models](../backend/app/main.py) do not allow a caller to assert injury verification. A PPE violation, Safety risk band or Compliance failure does not establish an injury.

Exact subtotal addition uses operand-derived local precision, not ambient 28-digit rounding. All four components must be supplied for a complete sum, including explicit zero where intended. With no values, exposure is unknown; with some values, only the known subtotal is shown. [Serialization/source assembly](../backend/app/insurance_service.py) preserves decimal strings and captured Compliance evidence. [Analytics](../backend/app/insurance_analytics.py) reconciles saved components, uses latest assessment version per incident and groups by **both currency and financial basis**. It does not add unlike currencies/bases or repair inconsistent historical snapshots.

Independent corroboration of historical arithmetic verification: current SHA-256 for the producer is `0cbc05a342c948e9f3b0b3d7887ead03f5d35134a44ecd9dd491203cef77a5af`; current domain-test hash is `e0e6168aa0189ddefed27d8a61c2eb907449e60dda8b3b95dd55d89c5998e4e3`; current analytics-test hash is `049571c3fcb31d25a00c7c318442000a0f4ed93280155668624194162c87e3f3`. These match the explicit tested-file inventory in [INS-1](../reports/insurance-ins1-workspace-20261205/implementation-report.md), corroborating [INS-0 precision regressions](../reports/insurance-ins0-integrity-20261205/implementation-report.md). Current source and tests were also inspected; no new backend execution is implied.

Core [API](../backend/app/main.py) contracts:

| Workflow | Actual contract |
| --- | --- |
| Create/update/read | `POST /insurance/incidents`; `PUT /insurance/incidents/{id}/draft`; `GET /insurance/incidents/{id}`. Explicit revision/idempotency guards; server manager role and creator/Admin checks. |
| Draft history | `GET /insurance/incidents/{id}/draft-revisions?limit=20`, then `before=next_before`. |
| Transient preview | `POST /insurance/observations/{observation_id}/preview`; no saved assessment created. |
| Save/history | `POST /insurance/incidents/{id}/assessments` captures the saved draft revision; GET same path with pagination returns lightweight summaries. |
| Selected immutable detail | `GET /insurance/assessments/{assessment_id}` returns full snapshot and complete review history; not limited by first-page membership. |
| Review | `POST /insurance/assessments/{assessment_id}/reviews`; separate append-only records and stable retry keys. No claim approval/denial decision accepted. |
| Analytics/discovery | `GET /insurance/analytics`; `GET /insurance/incidents` with supported search/observation filter/limit/offset. |

[Migration 0006](../alembic/versions/0006_insurance_integrity.py) defines source-link/revision constraints and history mutation/truncate rejection; [0005](../alembic/versions/0005_insurance_persistence.py) defines storage. Current database application/enforcement is UNVERIFIED. [Persistence tests](../backend/tests/test_insurance_persistence.py), [history pagination tests](../backend/tests/test_insurance_history_pagination.py) and [analytics tests](../backend/tests/test_insurance_analytics.py) were read. PostgreSQL-specific tests were not run.

[Workspace](../frontend/src/components/InsuranceIncidentWorkspace.tsx) keeps summary collection, selected ID and full detail separate. Current tests cover newest-first loading, ID deduplication, disabled in-flight controls, retry boundaries, stable selection, late-response rejection, save refresh and historical report links. Reviews remain intentionally unpaginated; consolidated-report version discovery still uses the compatible unbounded legacy list. These are scalability limits, not evidence that a short classroom example fails.

### INS-2D evidence and printable output

[Evidence session](../frontend/src/utils/evidenceSession.ts), [shared viewer](../frontend/src/components/ObservationEvidenceViewer.tsx), [image client](../frontend/src/api/client.ts) and [selected report](../frontend/src/components/IncidentReportPrintView.tsx) were rechecked:

- Capture true / false / absent mean captured available / not captured available / unknown; false is not permanent absence.
- Current “Available now” requires successful retrieval and image load with positive natural dimensions. Original/annotated variants are independent.
- 401 means authentication required/session expired; 403 access denied. 404/5xx/network/blob/decode failures are neutrally unavailable, not proof of deletion/retention expiry.
- A genuinely unlinked saved record is distinct from a linked observation with failing images.
- Abort-before-object-URL allocation, inactive-delivery revocation, keyed sessions and cleanup protect replacement/unmount; report imagery now reuses the shared guarded viewer.
- Shared observation/image access remains authenticated and cross-agent. Owner/Admin Insurance privacy does not make its underlying Safety image private.
- Capture metadata is printable; current interactive evidence stays no-print. Neither saved metadata nor the printable report guarantees archived original bytes.

Current [25 evidence tests](../frontend/tests/evidenceAvailability.test.mjs) passed, along with Safety/Compliance consumers and Insurance selection/review regressions. Actual latest browser decoding, modal focus, responsive layout and print output were not verified.

## 5. Regulatory/consolidated reporting findings

The actual screen is **Reporting → Consolidated Reporting**, route `#reports?mode=consolidated`, mounted by [ReportsPage](../frontend/src/components/ReportsPage.tsx). [Source selection and actions](../frontend/src/components/ConsolidatedReportingPage.tsx) distinguish observation from incident and exact from latest saved versions.

[Reporting API](../backend/app/reporting_api.py) exposes **POST** `/reports/consolidated/preview` and `/reports/consolidated/download`. POST does not mean persistence: both assemble read-only output from authorized saved identifiers. [Source assembly](../backend/app/reporting_service.py) reads saved records, does not call a new assessment/evaluation generator, and creates no archived report entity.

- **Observation mode:** current saved Safety/Risk and selected/latest saved Compliance; Insurance is explicitly not included. It does not automatically discover related private Insurance incidents.
- **Incident mode:** exact/latest saved Insurance assessment, its captured Safety/Risk/Compliance context, separate read-time Insurance reviews and current retained image bytes where usable. A draft-only incident is explicitly incomplete, not a newly generated assessment.
- Download reauthorizes/reloads sources; it compares `expected_source_fingerprint` with a stable fingerprint that excludes generation-only metadata. Exact selected IDs are protected; source changes yield 409 `source_changed`. Schema/renderer versions are server model fields included in fingerprinted content; the request does **not** have a separate invented expected-version parameter.
- The UI invalidates a stale preview and offers **Regenerate Preview**. Invalid saved cross-references can also yield 409 and may require choosing another valid record rather than endlessly regenerating.
- PDFs have attachment/content-type/no-store/nosniff headers. The [client](../frontend/src/api/client.ts) validates selection/response shape and PDF bytes; [download utility](../frontend/src/utils/consolidatedReporting.ts) owns/revokes URLs and sanitizes filenames.
- [PDF renderer](../backend/app/consolidated_report_pdf.py) and report models include source IDs/versions, findings/alerts, original/effective Compliance, attributed injury statements, expense completeness/basis/currency and reviews. Current image metadata/content digests do not establish a permanent evidence archive or legal signature.

Current [consolidated frontend tests](../frontend/tests/consolidatedReporting.test.mjs) passed, including exact selection/fingerprint serialization, wrong-source response rejection, non-PDF rejection, controlled HTTP 409, stale response and URL cleanup tests. Existing [backend reporting regressions](../backend/tests/test_reporting_agent_r002.py), [integration scenarios](../backend/tests/reporting_agent/test_reporting_integration.py) and [PDF tests](../backend/tests/reporting_agent/test_reporting_pdf.py) were inspected, not rerun. Historical R003-F1 (local-only historical reference, excluded from this package: `reports/reporting-r003-f1-pytest-execution-20261203/README.md`) records 66 guarded in-memory cases; R004 (local-only historical reference, excluded from this package: `reports/reporting-r004-frontend-20261203/README.md`) records synthetic-browser/PDF checks. R005A-F1 (local-only historical reference, excluded from this package: `reports/reporting-r005a-f1-hardening-20261203/README.md`) explicitly does not establish a live integration environment.

**Target judgment:** supported for an educational consolidated internal audit/incident summary. PARTIAL for a broad “regulatory reporting” submission target: no regulator-specific required form/filing, legal certification or complete policy-revision lineage. Full claims documentation is intentionally deferred, not a reporting feature waiting to be implied.

## 6. Mentor submission-package assessment

| Deliverable | Actual supporting surface | Submission qualification |
| --- | --- | --- |
| Compliance status and violations | `#compliance`: outcome/rule charts, verified-applicable rate, observation queue, saved register/detail. `/compliance/analytics` and selected evaluation GET. | Supported. Show saved evaluation ID, scope and exclusions; do not substitute demo screening or unsaved preview. Actual populated screenshot/export not created here. |
| Insurance severity/expense report | `#incident-review`: selected full assessment; **Open saved report vN**, **Print / Save as PDF**; or consolidated incident mode/PDF. | Supported as limited internal summary. Show version, revision, inputs, source/basis, null amounts and human-review status. No payout/claim inference. |
| Check-to-evidence trail | Saved Compliance result ID → finding/observation/evidence reference → original/annotated viewer → reviewer/note/time; captured Compliance ID and sources in Insurance/consolidated report. | PARTIAL: image/review linkage exists; exact originating applicability assignment revision and durable byte retention are not established. |
| Sample Insurance case with assumptions | Existing editor/API and [synthetic domain cases](../backend/tests/test_insurance_agent.py); [INS-1 browser fixture](../reports/insurance-ins1-workspace-20261205/fixtures.mjs) is not real demo data. | PARTIAL until a known authorized saved classroom case and output are checked. No case was created or database inspected here. |

**Candidate assumptions for the presentation, not an existing populated case:** reuse the tested partial-cost scenario: USD, **hypothetical**, source `fixture:scenario`, medical `100.00`, property damage explicitly `0`, business interruption and other **unknown/blank**. Expected known subtotal `100.00`, total unavailable, financial status partial, human review required. No injury statement means unknown severity; if a separately attributed hypothetical injury statement is used, label it unverified and unrelated to PPE detection. Source: [missing-cost test](../backend/tests/test_insurance_agent.py). This audit does not authorize seeding it or represent it as real loss data.

## 7. Recommended live-demo sequence

Use **one Safety Officer** throughout the operational presentation and a prepared saved case, rather than depend on a new upload/detection/save at every step. Admin setup is a prerequisite, not a new Insurance role. No step below was executed by this audit.

### Minimal preflight before claiming live readiness

An authorized operator must already know the intended runtime works with the current Milestone 3 schema (source includes revisions 0004–0006), an active Safety Officer account, Admin-verified applicability, one suitable flagged saved observation, matched saved Compliance evaluation and an officer-owned Insurance assessment. Confirm retained images and a real PDF download/print once. **Do not reset or migrate a protected database to achieve this.** If those prerequisites are not already established, label the live demo unverified and use clearly marked historical/synthetic evidence instead of claiming success.

The [older local mentor guide](./local-mentor-demo.md) is a Milestone 2 runbook: it specifies revision 0003 and preserved demo data. It is not proof of present Milestone 3 readiness. This audit neither followed its bootstrap/start commands nor determined any protected database's current revision.

### Shortest reliable presentation

1. **Review a flagged observation:** open Cases/Alerts (`#alerts`) or Safety Observations (`#incidents`) and choose the known saved observation. Show its observation/finding/alert IDs and Safety risk; do not call that an injury or Insurance claim.
2. **Show the associated checklist violation:** open `#compliance?observation_id=<saved-id>`. Display the saved evaluation, supported rule (for example C001), original outcome and separate effective reviewed outcome/history. Show known verified applicability; acknowledge the missing exact assignment-revision lineage. Keep unsaved/demo panels clearly separate.
3. **Trace evidence:** open original/annotated evidence independently. Explain capture metadata versus bytes retrievable now; a missing image is not proof of compliance, deletion or no linked record.
4. **Show the owned Insurance case:** open `#incident-review`, filter by exact observation ID, and open the already-saved incident. Show attributed inputs, selected assessment version, saved draft revision and captured Compliance evaluation ID. Explain expense subtotal/complete sum and unknown severity/financial fields.
5. **Show history without losing selection:** select one historical assessment, optionally Load older, and retain it. Open **Open saved report vN** to show exact saved facts and current separate Insurance review appendix. A “reviewed” entry is not claim approval.
6. **Produce the available summary:** use **Print / Save as PDF** for the selected incident report, or Reporting → Consolidated Reporting → **Insurance Incident** → select the same incident/version → **Generate Consolidated Preview** → **Download Consolidated PDF**. Do not choose observation mode and promise automatic Insurance inclusion.
7. **Explain the chain:** input = saved observation/detections + internally verified policy applicability + attributed injury/expense facts; processing = conservative three-state PPE rules, separate human review, deterministic severity/Decimal addition, explicit versioned snapshot and read-only report assembly; output = qualified Compliance results and internal incident/expense report. No automatic medical, legal, coverage or claim conclusion.
8. **Name human verification:** qualified personnel must verify actual scene/task requirements and PPE use, policy/legal applicability, injury facts, invoices/expense attribution and any external reporting/Insurance interpretation. Admin workflow verification and reviewer identity are not professional certification.

Optional creation/save/review can illustrate the supported write workflow only in a separately authorized suitable environment. They are not required for the safest saved-record walkthrough and were not performed here.

## 8. Error-case and recovery demonstration

**Primary, simplest non-destructive error:** in the existing Insurance form, enter a negative amount such as `-1` or omit the basis/source for an entered amount, then choose **Build Unsaved Preview**. [Preview validation](../frontend/src/utils/insurancePreview.ts) reports a non-negative decimal/basis/source error before a preview request. Correct the field, choose Hypothetical and a scenario source, and build the unsaved preview successfully. Label it **unsaved**, then discard tab edits; do not save changes to a protected database. Current [preview tests](../frontend/tests/insurancePreview.test.mjs) and [draft/action validation tests](../frontend/tests/insuranceActions.test.mjs) passed. Browser execution of this sequence remains to be rehearsed.

**Secondary reporting error, if a prepared reproducible scenario already exists:** a source changed between preview and download returns HTTP 409 `source_changed`; no alternate stale PDF should be accepted. Show the message, disabled download/stale-preview clearing, **Regenerate Preview**, and the new valid download. Do not deliberately alter real/protected records just to create a conflict. Current [controlled HTTP 409 test](../frontend/tests/consolidatedReporting.test.mjs) passed; existing [latest-version change versus exact-history test](../backend/tests/reporting_agent/test_reporting_integration.py) documents the backend scenario but was not run here. An invalid-source 409 is not necessarily recoverable by regeneration alone.

If the mentor specifically requires an actual backend-error demonstration, the primary client-validation case is insufficient for that narrower requirement; the 409 path then remains UNVERIFIED until safely rehearsed. Do not manufacture an outage, invalidate real sessions or corrupt evidence files.

## 9. Remaining gaps ranked by importance

| Priority | Finding | Minimal implication/recommendation; no implementation authorized |
| --- | --- | --- |
| 1 — live prerequisites | Actual demo schema, active account, owner-accessible saved case, Admin-verified policies, images and successful PDF are UNVERIFIED. Latest browser attempt did not reach UI. | Rehearse the existing saved-record sequence in an already authorized environment before promising a live result. No reset/migration workaround. |
| 2 — policy audit fidelity | PARTIAL exact assignment revision/source binding and verified-not-applicable distinction in saved automatic evaluations. | Disclose this limitation. Do not claim complete historical policy lineage or that automatic analytics' not-applicable bucket is currently populated by this producer. Any later fix needs separate approval. |
| 3 — submission artifacts | Actual matched mentor sample and current exported PDF/screenshot package not inspected; fixtures are synthetic. | Select an existing suitable authorized case, state assumptions and verify the output outside this audit before submission. |
| 4 — runbook/current worktree | Older demo instructions describe Milestone 2; Milestone 3 is substantially modified/untracked work, not reproduced by checking out HEAD alone. | Present this audited working tree, not an assumed clean-clone feature set. Do not use the old guide as a schema-readiness certificate. No Git publication operation is authorized. |
| 5 — runtime assurance | Applied immutability triggers, PostgreSQL RR/read-only/concurrency and live role enforcement not checked here. | Retain UNVERIFIED labels; rely neither on SQLite nor UI checks to assert deployed guarantees. |
| 6 — bounded scope/scalability | Full selected review history and legacy assessment lists remain unbounded; filters have separate scopes; historical snapshot omissions remain unavailable. | Keep demo records/scopes simple and explain counting units. No rewrite, generic framework or new chart/API required for this audit. |

No confirmed numerical regression or new current frontend test failure was found. This is not proof of absence of all defects.

## 10. Explicitly deferred / out-of-scope requirements

- Insurance policy/coverage/claims lifecycle, reserves, premiums, payments, settlement, probable-loss modeling, fraud adjudication and assignment/delegation. **Claim documentation means only the limited incident/assessment summary currently supported; a full claims-documentation workflow does not exist.**
- New Insurance Officer role: not required and not introduced. Existing Safety Officer/Admin semantics remain authoritative.
- Complete legal/site compliance, regulator acceptance/certification and jurisdiction-specific filing forms or deadlines. The project is educational decision support, not legal certification.
- Private Insurance-image permissions, new evidence uploads/entities, archival guarantees, immutable original-byte storage or new signatures/hashes. Existing shared authenticated observations remain shared; Insurance facts/reviews remain owner/Admin-private.
- Review pagination/locking, historical trends without time-bucket APIs, new dashboards, financial/FX calculations, Milestone 4 and all remediation.

These exclusions do not negate the existing limited workflows and must not be counted as secretly implemented mentor deliverables.

## 11. Verification limitations

### Current safe execution

Before execution, inspected the selected frontend modules/imports/fixtures: they use local reads, synthetic objects, mocked fetch/storage/blob APIs, React static rendering or in-memory TypeScript compilation. They contain no backend server/database startup or filesystem fixture-writing runner. Used installed Node dependencies, serial execution to avoid the earlier reported parallel-memory problem, and captured results in tool output only.

Command executed by a parent Node process using `spawnSync` with the following equivalent arguments:

```text
node --experimental-strip-types --test --test-concurrency=1 --test-reporter=tap frontend/tests/evidenceAvailability.test.mjs frontend/tests/dashboard.test.mjs frontend/tests/insuranceReport.test.mjs frontend/tests/insuranceHistory.test.mjs frontend/tests/insuranceActions.test.mjs frontend/tests/insuranceDashboard.test.mjs frontend/tests/insurancePreview.test.mjs frontend/tests/complianceDashboard.test.mjs frontend/tests/complianceActions.test.mjs frontend/tests/complianceQueue.test.mjs frontend/tests/consolidatedReporting.test.mjs
```

**207 tests, 207 pass, 0 fail/cancelled/skipped, exit 0.** This is an explicitly selected set, not the complete repository test suite. No new test or test-result file was created. Important named current checks include original/effective/legacy rendering, no evaluation versus failed lookup, saved-version/deep-link selection races, unchanged pending retry keys after lost responses, capture true/false/unknown, real-client HTTP 401/403 handling with mocked responses, decode failures, late-report cancellation, exact fingerprint submission and PDF/filename rejection. Existing backend test names and scope are cited in sections 3–5; none was run in this audit.

### Historical evidence read and current-source checks

Read the required COM-01 reference audit (local-only historical reference, excluded from this package: `docs/com-01-compliance-reference-audit-20261204.md`), COM-01 implementation (local-only historical reference, excluded from this package: `reports/com-01-implementation-20261204/implementation-report.md`), global theme report (local-only historical reference, excluded from this package: `reports/global-theme-implementation-20261205/implementation-report.md`), [INS-0](../reports/insurance-ins0-integrity-20261205/implementation-report.md), [INS-1](../reports/insurance-ins1-workspace-20261205/implementation-report.md), and [INS-2A](../reports/insurance-ins2-history-evidence-20261205/INS-2A-preflight.md), [INS-2B](../reports/insurance-ins2-history-evidence-20261205/INS-2B-backend-pagination.md), INS-2C (local-only historical reference, excluded from this package: `reports/insurance-ins2-history-evidence-20261205/INS-2C-frontend-history-integration.md`), INS-2D (local-only historical reference, excluded from this package: `reports/insurance-ins2-history-evidence-20261205/INS-2D-evidence-availability.md`), plus reporting verification reports cited above.

Important historical qualifications:

- COM-01 records 13 synthetic browser assertions; INS-1's actual result JSON has 29 passed checks/15 screenshots. Global theme records 29 sweep plus 13 Compliance drawer assertions. Those fixtures do not establish live saves, auth or current INS-2D layout.
- Actual INS-2C result (local-only historical reference, excluded from this package: `reports/insurance-ins2-history-evidence-20261205/browser-results.json`) and INS-2D result (local-only historical reference, excluded from this package: `reports/insurance-ins2-history-evidence-20261205/ins2d-browser-results.json`) both show `Page.enable timeout`, zero checks and zero screenshots. No successful latest browser verification is inferred.
- INS-2A's broader cursor/total/review-pagination proposals are historical, not current requirements. Current INS-2B uses simple numeric `before`, no total, with intentionally unchanged legacy/detail/review APIs. Current source was checked rather than accepting obsolete INS-1 “unpaginated history” statements.
- INS-0 records 16 domain and 42 API/persistence/analytics passes; source/test hash matches corroborate the precision claim, not live PostgreSQL behavior.
- INS-2D records a successful build/lint with four unchanged-file warnings and a large-bundle advisory. **No production build was rerun here**, because it writes generated artifacts beyond this document; current build/lint status remains historical, not a new audit result.

### Deliberately skipped

No backend test execution, broad discovery, environment setup, dependency install, build, migration, bootstrap, live API/health check, Docker/service inspection/startup, protected-database connection or browser runner. Inspected [Insurance SQLite fixture](../backend/tests/test_insurance_persistence.py), [Compliance fixture](../backend/tests/test_compliance_persistence.py) and [Reporting guards/fixtures](../backend/tests/reporting_agent/conftest.py); some are isolated in-memory, but backend runtime checks were not necessary for the safe audit and report-writing scope. Reporting fixtures also create temporary evidence files, which this audit did not run.

Protected targets `safesite_local`, `safesite_demo`, `safesite_restore_test`, `safesite_compliance_test` and `safesite_insurance_test` were neither contacted nor modified. No environment secrets were read. Unverified deployment behavior remains UNVERIFIED instead of attempting a risky workaround.

## 12. Repository preservation record

Repository: `.`.

- Before audit: branch `milestone-3/compliance-agent`, HEAD `ae21cf62396a8f5ba7a1a2454913cccc13f6cb81`; complete `git status --porcelain=v1 -uall` captured before writes: **974 entries**, including **38 modified tracked paths** and extensive pre-existing untracked implementation/test/report material. The requested document did not exist.
- Accessible ancestor checks and repository hidden-file search found no AGENTS.md. No skill or repository rule required modifying code/configuration.
- Pre-write SHA-256 inventory captured **1,101 Git-enumerated accessible files**. Git emitted existing Windows overlong-path warnings under old Reporting pytest temporary evidence folders. The preservation claim does not cover inaccessible/ignored files exhaustively.
- Only intentional write: this new document. No application/test/configuration/dependency/API/schema edits; no existing report, screenshot, PDF or fixture overwritten.
- Post-write read-only comparison: final branch/HEAD exactly match the baseline; **975 status entries**, adding only this document. All **1,101 pre-existing inventoried file hashes match**, none is missing, and no prior status entry was removed. Staged diff is empty. All relative file links in this document resolve, and all 13 required report sections are present. This preservation-line update modifies only the same newly requested document.
- No reset, clean, stash, switch, rebase, stage, commit or push. No protected-database operations. The safe test process emitted output only, not a saved log/artifact.

## 13. Final recommendation

**READY WITH CAVEATS for mentor review of the approved limited product.** Current implementation and 207 safe passing frontend checks support a credible classroom explanation and prepared saved-record demonstration. The exact policy-assignment provenance/not-applicable limitation must be disclosed, and regulatory/claims language must remain bounded to what exists.

**Do not advertise the current live environment as fully accepted or rehearsal-proven.** It is UNVERIFIED until the existing authorized runtime, prepared officer-owned case, verified applicability, current browser/evidence behavior and real report output are checked without touching protected databases improperly. If the mentor requires full claims processing, regulator-certified reporting or complete historical policy-revision lineage, that expanded target is not met by this approved scope.

No fixes or next phase were started. Stop for user review and explicit approval.

Publication privacy note: personal workstation and backup-root prefixes are redacted. Archive names, dates, byte counts and recorded verification outcomes are unchanged.

Evidence-package note: local-only historical references above identify supporting material retained outside this commit. They are not packaged attachments, fresh verification, or permission to redistribute third-party material.
