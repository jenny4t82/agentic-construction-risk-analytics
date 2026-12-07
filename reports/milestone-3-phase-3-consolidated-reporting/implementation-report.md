# Phase 3 — Consolidated reporting

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

Date: 2026-12-06. **Verdict: COMPLETE, with the live-data limitations below.**

Extended the existing Reporting interface, source assembler and PDF renderer. Authorized users can select a saved observation or existing Safety Case, inspect the selected identity, preview relevant saved sources and download a fingerprint-checked PDF. No new agent, case model, report table, migration or demo records.

## 1. Repository preservation and changed files

Branch: `milestone-3/compliance-agent`. HEAD: `ae21cf62396a8f5ba7a1a2454913cccc13f6cb81`. Staged diff empty. Initial complete porcelain status: **1,010 entries**, including all pre-existing Phase 1/2 work. Before this report: **1,012 entries**, with only the two new test files added and no baseline status entries removed. Final expected count including this report: **1,013**. Full HEAD diffs include earlier work; the following list identifies Phase 3's incremental scope, not authorship of the entire files.

| File | Change |
|---|---|
| [reporting_agent.py](../../backend/app/reporting_agent.py) | Add existing-case selection contract; recommendations, explicit Compliance status/applicability/review fields and associated Insurance collection |
| [reporting_service.py](../../backend/app/reporting_service.py) | Validate existing case group, scope recommendations and Insurance discovery, preserve full-catalogue semantics and include all related authorized Insurance sections in source fingerprint |
| [consolidated_report_pdf.py](../../backend/app/consolidated_report_pdf.py) | Omit absent Insurance section, render additional linked incidents, preserve N/A and all Compliance statuses |
| [ConsolidatedReportingPage.tsx](../../frontend/src/components/ConsolidatedReportingPage.tsx) | Add saved case discovery/validation, selected source summary and observation/case-first reporting; retain existing incident workflow |
| [ConsolidatedReportPreview.tsx](../../frontend/src/components/ConsolidatedReportPreview.tsx) | Display case identity, recommendations, new Compliance semantics and each associated Insurance incident; omit absent Insurance panels |
| [reporting.ts](../../frontend/src/types/reporting.ts) | Additive case/source projection types |
| [consolidatedReporting.ts](../../frontend/src/utils/consolidatedReporting.ts) | Validate case selections and consumed additional Insurance/recommendation/status fields |
| [client.ts](../../frontend/src/api/client.ts) | Validate observation identity/version for case responses as well as observations |
| [test_reporting_phase3.py](../../backend/tests/test_reporting_phase3.py) — new | Case selection, scoped multiple incidents/privacy, historical links, absence/unavailability, recommendations, catalogue statuses and stale recovery |
| [run_reporting_phase3_isolated.py](../../backend/tests/run_reporting_phase3_isolated.py) — new | Explicit guarded memory-only test selection |
| [test_reporting_agent_r002.py](../../backend/tests/test_reporting_agent_r002.py) | Update obsolete PDF expectation: absent Insurance section must now be omitted |
| [test_retrieval_errors.py](../../backend/tests/test_retrieval_errors.py) | Replace former no-Insurance-query assertion with observation/owner-scoped discovery checks |
| [consolidatedReporting.test.mjs](../../frontend/tests/consolidatedReporting.test.mjs) | Case selection, Insurance omission/multiple incidents and explicit catalogue status/N/A display |
| This report | Required implementation evidence |

No database models/migrations, credentials, configuration, account roles, dependencies or unrelated dashboards changed. Existing Quiet Jade layout/components retained. No Git reset/restore/clean/stash/switch/stage/commit/push.

## 2. Selection workflow

Reporting → Consolidated Reporting now offers **Safety Observation**, **Safety Case (observation alert group)** and the existing Insurance Incident mode.

- Observation discovery reuses the paginated saved-observation API, including exact observation-ID lookup beyond the visible page.
- Case discovery reuses `fetchSafetyCases` / `GET /safety-cases`. Existing Safety Cases are read-time groups of persisted alerts keyed `observation:{observation_id}`; no new case entity is fabricated. Case selection carries `kind: case` and its actual observation ID. The existing case detail endpoint validates the selection in the UI; the report service independently requires at least one associated alert. An observation with no case returns 404 for case selection, not a fabricated case report.
- Selected source summary shows actual observation identity, work area and observed time; case reports additionally show the existing case reference and status. Users can choose a saved Compliance evaluation or explicitly request latest. Existing exact Insurance assessment selection remains supported independently.
- Source/selection/version changes key the existing report session, cancel stale requests and clear the old preview/download state. Loading, empty, lookup failure, unavailable version and stale-fingerprint states are retained.

No assessment/evaluation is generated to enable reporting. Source bodies accept saved identifiers, not client-supplied risk, compliance or financial conclusions.

## 3. Report composition

### Site Risk and Safety

Existing saved risk assessments/versions, validated overall score/band, likelihood/severity/exposure, pending/incomplete states and explanations are retained. Missing or pending risk remains unscored, never Low.

Safety findings and alerts remain observation-scoped, with their saved identifiers/evidence and existing case relationship. Relevant saved recommendations are retrieved only for the selected observation's finding IDs, preserving recommendation ID, finding/assessment link, text, status and priority. Assessment links are checked against their actual finding. Unrelated recommendations and site-wide records are not attached. Recommendation records contribute to provenance and source hashing.

### Compliance

Legacy evaluations remain clearly `legacy_unsupported`, not translated into new twelve-policy decisions. Current `safesite-catalogue-check-v1` projections preserve:

- Applicable / Non-applicable / Unverified separately from outcome.
- Compliant / Non-compliant / Needs verification / Not checked.
- N/A separately in preview and PDF; it is not compliant or unresolved merely because the compatibility outcome is uncertain.
- Original automated outcomes separately from current human-reviewed outcomes; manual-only policies are not described as automatically assessed.
- Reviewer identity, timestamp, notes, evidence and explicit manual assessment status, with raw historical notes retained separately.

No Compliance or legal certification is asserted. Selecting a current evaluation does not rewrite prior evaluations or Insurance-captured Compliance history.

### Conditional Insurance and privacy

For observation/case reports, source discovery is restricted by the selected observation ID and the existing owner/Admin rule. A relevant source is an accessible draft linked to that observation **or a saved assessment retaining that observation link**, even if the draft was subsequently relinked. Per incident, choose its latest saved assessment matching the selected observation; do not substitute an assessment belonging to a different observation.

- Safety Officers discover only their owned incidents; Admins retain existing broader access. No new permission or disclosure of another officer's incident existence.
- No accessible association → `insurance.availability = not_included` and empty `associated_insurance`; the actual Insurance preview/PDF section is omitted. This means no accessible source, not a global coverage/claim conclusion.
- One or more associations → include every authorized related incident separately. `associated_insurance` contains the collection; the existing `insurance` projection remains the first section for backward compatibility. No cross-currency, cross-basis or cross-incident aggregation.
- Draft without an assessment → explicitly unavailable assessment context, with only the supplied draft facts where available. No inferred assessment, severity, subtotal or complete exposure.
- Inconsistent/unavailable linked saved source → explicit unavailable section with source ID and safe limitation, not a fabricated zero or a silently complete report. SQL/database retrieval failures still fail the request through the existing sanitized error boundary (e.g. schema/connectivity 503), rather than manufacturing a partial success.
- Assessment financial values remain exact decimal strings with original currency and supplied recorded/hypothetical basis. Null remains missing. Subtotal is not a complete expense sum, coverage, payout, liability or probable loss. Frozen assessment facts and later Insurance reviews remain distinct.

## 4. Preview, PDF and fingerprints

Reused existing endpoints:

```text
POST /reports/consolidated/preview
POST /reports/consolidated/download
```

The existing repeatable-read/read-only PostgreSQL source session remains authoritative. Source hashing includes selected Safety/Compliance/evidence plus relevant recommendations, association membership, selected Insurance snapshots and review content. Per-generation IDs/times and Insurance review-read timestamps are excluded from change detection. All associated sections are considered, not just the backward-compatible first section.

Download reauthorizes and re-reads sources, compares the preview's exact selection/fingerprint and returns **409 `source_changed`** on mismatch before rendering. The existing UI then requires Regenerate Preview. Matching fingerprints permit a PDF reflecting the same accepted saved source content. Generation metadata can differ between preview and PDF; this is an on-demand report, not a byte-identical archived artifact.

No report entity, source update, inference, evaluation save or Insurance assessment generation. Image/PDF processing remains in memory; no evidence assets are written. The PDF includes source identifiers and limitations; absent Insurance sections are skipped, while unavailable related sources remain visible.

## 5. Automated verification

Inspected test fixtures/runners before execution. The new runner reuses the existing private-config, outbound-network and non-memory SQLAlchemy guards before app imports. Tests create synthetic records **only in explicit SQLite memory**, never in the protected local database. Existing image-writing case `test_retained_evidence_change_and_safe_local_resolver` remains excluded; full PostgreSQL/reset/integration suites were not run.

From repository root:

```powershell
& '.\.venv-yolo\Scripts\python.exe' -I -B backend/tests/run_reporting_phase3_isolated.py
```

**54 passed, 0 failures/errors, final run 57.533 seconds.** Includes six new Phase 3 tests, existing reporting/PDF/auth/fingerprint tests, Phase 2 catalogue compatibility and retrieval-error regressions. Earlier development runs failed only the obsolete assertion requiring the empty Insurance section; corrected to test omission, followed by successful runs. Tests cover:

- Actual observation/case selection and missing-case/record 404.
- Multiple related incidents, owner/Admin scope and exclusion of unrelated/private records.
- Historical saved assessment association after a draft relink.
- Exact long decimal/currency retention; missing complete sum remains null.
- No association versus unavailable linked source; absent section omitted from PDF.
- Pending risk not Low; relevant recommendation inclusion.
- Twelve-policy checks, N/A, unchecked/unverified states and separately recorded human outcomes; unchanged original snapshot.
- Real generated PDF bytes/text/source identity, no fixture-count changes on repeat preview/download.
- Source mutation in memory causes 409; new preview followed by successful PDF.

The pre-existing 82-test retrieval runner was also exercised early and identified the same obsolete PDF assertion; that earlier run is **not** claimed as a clean final pass. The final focused 54-test runner includes the corrected reporting and retrieval-error cases. Overlapping test suites are not counted as unique cumulative coverage.

From `frontend`:

```powershell
node --experimental-strip-types --experimental-specifier-resolution=node --test tests/consolidatedReporting.test.mjs
npm.cmd run lint
npm.cmd run build
```

- **39 frontend tests passed, 0 failed/skipped**, final test run approximately **4.18 seconds**. Covers existing client/preview/download/error/session cleanup behavior and new case serialization, conditional Insurance/multiple currencies and catalogue status/N/A display.
- Lint exit **0**, same four warnings in unchanged `App.tsx` (two), `auth/AuthContext.tsx`, `components/ObservationHistory.tsx`; no unrelated cleanup.
- Production build exit **0**, TypeScript and Vite passed, **1,992 modules**, final Vite duration **4.19 seconds**. Existing large-chunk warning retained.
- Editor diagnostics reported no errors in changed reporting contracts, assembler, renderer, pages or validation utility.

## 6. Authenticated browser verification

Used the shared normal browser session at `127.0.0.1:5173`, via existing application `apiFetch`. No cookies/passwords/tokens were requested, extracted or fabricated. Existing backend ownership/working directory was verified before a sequential approved-launcher restart for current code; the frontend dev server was started only when absent. No parallel implementation instance or migration/bootstrap/seed operation.

UI checked at:

`#reports?mode=consolidated&kind=case&observation_id=img-obs-71adf62b`

Actual saved case list showed **18 existing cases**; selected source summary, case reference and Generate Preview action worked. Clicking Generate produced the readable preview; Download PDF became enabled. Scoped DOM verification found **zero Insurance panels within the report** when no association existed (navigation still has its unrelated Insurance menu item).

Actual signed-in requests:

| Request/source | HTTP and sanitized result |
|---|---|
| GET `/auth/me` | **200**, existing authenticated session accepted |
| Case `img-obs-71adf62b`: preview | **200**, case `observation:img-obs-71adf62b`; 3 findings, 3 assessments; score 60; legacy Compliance section with 12 original checks; zero associated Insurance |
| Same case: download using returned fingerprint | **200**, `%PDF-`, **197,060 bytes** |
| Same case: mismatched fingerprint → regeneration → download | **409 → 200 → 200** |
| Observation `img-obs-cbc59fd9`: preview | **200**, no case, findings/assessments 0, risk score null, Compliance unavailable, zero associated Insurance |
| Same observation: download using returned fingerprint | **200**, `%PDF-`, **218,616 bytes** |
| Same observation: mismatched fingerprint → regeneration → download | **409 → 200 → 200** |

Live PDF responses were inspected in browser memory, not added as evidence assets or repository files. The UI action and normal client requests used saved identifiers and actual returned fingerprints. No source mutation was used to provoke live conflicts; deliberate mismatched fingerprints test rejection/recovery without database writes.

### Live-data limitations

The existing database has no Insurance incidents and no saved new-version catalogue evaluation. Populated Insurance associations, multiple-source privacy/currency handling and new-version Compliance statuses were therefore verified with isolated fixtures, not claimed as live populated-data passes. No records were created to fill those gaps. No live self-verification/manual review/assignment/evaluation save operation. No all-table live content checksum or fresh database audit was performed; read-only source-session code, API usage and isolated invariance tests support the integrity claim.

## 7. Final outcome and stopping boundary

**Phase 3 complete within scope.** Observation/case-first selection, identity, combined relevant Site Risk/Safety/Compliance, conditional accessible Insurance, preview and fingerprint-protected PDF work without modifying source records. Historical formats remain qualified. Missing sources are not converted into zero, Low risk or compliance.

Only existing source files, scoped regression tests and this report changed. No local records, demo data, schema, migrations, accounts, credentials or evidence assets were modified. No Phase 4 or Phase 5, no new reporting agent and no unrelated visual redesign. Stop for review.
