# Phase 2 — Compliance workflow improvement

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

Date: 2026-12-06. **Verdict: COMPLETE, with live mutation verification deliberately excluded.**

The existing workflow now supports C001–C012, separate applicability and four compliance statuses, append-only manual verification, and equivalent Safety Officer/Admin Compliance permissions including self-verification. Existing legacy records are retained without conversion. No migration, demo-data insertion or local record mutation was performed for this phase's verification. No Phase 3 work begun.

## 1. Scope and repository baseline

Branch: `milestone-3/compliance-agent`. HEAD: `ae21cf62396a8f5ba7a1a2454913cccc13f6cb81`. Staged diff empty. The checkout already contained extensive modified/untracked work, including Phase 1. The initial Phase 2 porcelain listing had **1,005 entries**. The finishing pass began with **1,009 entries**, reflecting the four new implementation/test files below; these changes were preserved rather than restarted.

Reviewed the current Git status/diff and scoped source. The full diff against HEAD includes earlier work and is **not** the Phase 2 patch. No reset/restore/clean/stash/switch/stage/commit/push, dependency installation, configuration/credential changes or unrelated dashboard redesign.

## 2. Files changed

Paths are incremental to the pre-existing working tree, not a claim of authorship over each file's full HEAD diff.

| File | Phase 2 responsibility |
|---|---|
| [compliance_catalogue.py](../../backend/app/compliance_catalogue.py) — new | Versioned complete-catalogue evaluator, applicability/status resolution and original-status metrics |
| [main.py](../../backend/app/main.py) | Complete saved/preview evaluations; parity on assignment verification; append-only unverify route; validated manual assessment requests and derived saved-result fields |
| [compliance_reviews.py](../../backend/app/compliance_reviews.py) | Decode tagged manual review status/context alongside existing inspection history |
| [compliance_analytics.py](../../backend/app/compliance_analytics.py) | Add complete-catalogue status counts; recognize new format for existing three-rule PPE analytics without converting legacy versions |
| [insurance_service.py](../../backend/app/insurance_service.py) | Compatibility when consuming new saved Compliance context; manual policies are not described as automatically assessed; frozen snapshots remain unchanged |
| [test_compliance_catalogue.py](../../backend/tests/test_compliance_catalogue.py) — new | Isolated role parity, self-verification, twelve-policy evaluation, status/applicability, review integrity and downstream compatibility tests |
| [run_compliance_phase2_isolated.py](../../backend/tests/run_compliance_phase2_isolated.py) — new | Guarded, explicit in-memory suite selection |
| [test_compliance.py](../../backend/tests/test_compliance.py) | Update the former Admin-only and three-saved-rule expectations |
| [test_compliance_persistence.py](../../backend/tests/test_compliance_persistence.py) | Expect the new twelve-policy saved version, retaining idempotency/history assertions |
| [CatalogueEvaluation.tsx](../../frontend/src/components/CatalogueEvaluation.tsx) — new | Clearly unsaved twelve-policy preview; saved full-catalogue view, separate N/A/status counts and manual review forms/history |
| [PolicyChecklistPage.tsx](../../frontend/src/components/PolicyChecklistPage.tsx) | Integrate complete preview/saved view, retain separate legacy display, refresh after manual review, clear stale preview on selection changes |
| [ComplianceManagementPanels.tsx](../../frontend/src/components/ComplianceManagementPanels.tsx) | Visible twelve-policy catalogue, equivalent role controls, verify/unverify assignments, complete saved evaluation drawer |
| [ComplianceDashboardPage.tsx](../../frontend/src/components/ComplianceDashboardPage.tsx) | Add labelled latest complete-catalogue status totals; existing PPE-only charts retain their scope |
| [client.ts](../../frontend/src/api/client.ts) | Add typed manual-assessment request variant using existing authenticated review route |
| [index.ts](../../frontend/src/types/index.ts) | Additive catalogue preview/status/applicability and review types |
| [complianceDashboard.test.mjs](../../frontend/tests/complianceDashboard.test.mjs) | Full catalogue, role-parity rendering, safe manual requests and explicitly unsaved preview regressions; update superseded UI expectations |
| This report — new | Required implementation and verification record |

Existing Quiet Jade classes/layout are reused. No database model, schema, existing migration, account, role identifier or auth helper implementation changed.

## 3. Authorization

All Compliance mutation routes use the existing `require_safety_manager` boundary, accepting exactly `safety_officer` and `admin`. The existing catalogue/checklist read permissions were not broadened or narrowed.

- Configure/update: `POST /compliance/work-area-policies`.
- Verify: `POST /compliance/work-area-policies/{assignment_id}/verify` now uses `require_safety_manager`, not `require_admin`.
- Mark unverified: `POST /compliance/work-area-policies/{assignment_id}/unverify` uses the same boundary.
- Save evaluation: `POST /compliance/observations/{observation_id}/evaluations`.
- Manual/inspection/decision review: `POST /compliance/evaluation-results/{evaluation_result_id}/reviews`.

Neither assignment verification path requires a different person from its configurator. Self-verification is explicitly permitted, with the actual server-authenticated verifier and timestamp retained. Both roles receive the same frontend controls. Ordinary users remain blocked from configuration, verification, saving and human-review mutations. Unrelated Admin-only account/role management and Insurance privacy are unchanged.

Final source review confirmed no remaining Admin-only dependency on these Compliance mutation routes. Existing tests plus new parity tests exercise both roles, self-verification and denied ordinary/unauthenticated access. No new account or live role alteration was used for testing.

## 4. Catalogue, applicability and statuses

New saved/preview evaluator version: **`safesite-catalogue-check-v1`**. The existing catalogue is reused: C001 helmet, C002 PPE kit, C003 high-visibility vest, C004 mask, C005 goggles, C006 gloves, C007 footwear, C008 harness, C009 scaffolding/platform inspection, C010 restricted zones, C011 emergency access, C012 procedures/training.

Every saved observation can enter the workflow, including observations without findings, images or a named work area. Missing context produces uncertainty, not fabricated results. Evaluation emits exactly one row for each catalogue policy.

| Applicability | Representation and effect |
|---|---|
| Applicable | Latest current-version work-area assignment is verified and proposes `applicable` |
| Non-applicable | Latest verified assignment proposes `not_applicable`; UI shows **N/A**, excluded from compliant/status totals |
| Unverified | No assignment or latest assignment remains unverified; no definitive compliance conclusion |

The existing table stores a proposed applicable/non-applicable decision separately from its verification state. It does **not** need a new `unverified` applicability database enum. Returning an assignment to unverified appends a revision with the proposed decision retained but no effective applicability. Earlier verified revisions and evaluation snapshots are not edited. A stale assignment ID returns conflict rather than rewriting a newer configuration.

| Compliance display | Code | Meaning |
|---|---|---|
| Compliant | `COMPLIANT` | Supported evidence or a properly evidenced authorized manual verification, with verified applicability |
| Non-compliant | `NON_COMPLIANT` | Reliable supported violation evidence or evidenced manual finding, with verified applicability |
| Needs verification | `UNCERTAIN` | Unverified applicability, insufficient/conflicting/low-confidence evidence or explicit unresolved review |
| Not checked | `NOT_CHECKED` | Applicable manual policy not yet assessed, or explicit manual return to unchecked |

N/A is an applicability state, **not a fifth compliant outcome**. Its compatibility status code is `NOT_CHECKED`, but it is separately displayed/countable as N/A and excluded from unchecked/compliant applicable totals. Not checked and Needs verification never contribute to the compliance numerator. Complete-catalogue summary counters are additive; historical three-rule PPE charts remain explicitly PPE-only rather than silently redefining their denominator.

Only C001/C003/C004 call the existing automatic evaluator. Missing detections, low/missing confidence or unavailable supporting evidence never establish compliance. The nine other policies are manual-only. C002 cannot be manually confirmed compliant until its required component list has been configured.

## 5. Manual verification and persistence

The existing result/review tables are reused; **no migration or backfill needed**.

`ComplianceReviewRequest` adds `review_kind: manual_assessment` plus one of the four status codes. A note is mandatory. Definitive outcomes require verified saved applicability and a nonblank evidence reference. Non-applicable checks cannot be manually marked compliant; the user must explicitly change configuration and save a new evaluation if applicability changes. The server derives reviewer identity and creation time, not the browser.

Manual metadata is tagged inside the existing note format, following the prior positive-inspection design. The physical `decision` remains `more_evidence` for compatibility with the existing check constraint; decoded `review_kind` and `compliance_status` carry the actual manual semantics. The Compliance UI displays the decoded outcome, reviewer, timestamp, note and reference. Ordinary decision notes cannot inject reserved metadata to bypass those validations.

- Original `result`, automated outcome, explanation, applicability snapshot and evidence references remain unchanged.
- New reviews append; latest decoded review determines the effective status without deleting prior reviews.
- Existing positive-inspection and ordinary-decision formats still decode. Existing positive-inspection retry fingerprint structure is retained.
- Identical save/review retries return the original operation; conflicting payload/key reuse remains a conflict.
- Existing legacy and three-rule evaluations keep their versions/cardinality/history. They are **not** upgraded on read. Reusing a historical operation key does not convert its saved record.
- New-version interpretation is propagated to downstream saved Compliance context without changing frozen Insurance snapshots. Manual-only checks have no invented original AI outcome.

## 6. Tests and exact results

Test configuration and reused fixtures were inspected first. The Phase 2 runner installs the existing retrieval harness's private-dotenv, outbound-network and non-memory SQLAlchemy connection guards **before importing the application**. Only explicit SQLite-memory fixtures write test records. No protected local/test database, migration runner, seed or destructive PostgreSQL suite was used.

Commands from repository root:

```powershell
& '.\.venv-yolo\Scripts\python.exe' -I -B backend/tests/run_compliance_phase2_isolated.py
& '.\.venv-yolo\Scripts\python.exe' -I -B backend/tests/run_retrieval_isolated.py
```

- **Phase 2 suite: 138 passed, 0 failures/errors**, final completed run **27.353 seconds**. Covers new catalogue tests, existing Compliance evaluator/API/persistence/analytics/queue, Insurance Compliance context and consolidated reporting. One existing image-writing reporting case is deliberately excluded rather than writing evidence assets.
- **Phase 1 retrieval compatibility suite: 82 passed, 0 failures/errors, 65.760 seconds.** This was already in progress when the user requested the finishing pass; its completion was collected, not restarted. Guard counters: 79 SQLite-memory connections, zero non-memory/outbound connection attempts, 477 permitted internal Windows event-loop socketpairs.
- Suites overlap; these are **not 220 unique tests**. Passing isolated tests do not certify live mutation/constraint behavior against PostgreSQL.
- Earlier development runs exposed obsolete three-rule/Admin-only expectations and fixture setup issues; these were corrected and the final suites passed. Historical implementation claims were not substituted for current execution results.

Relevant new test methods include:

- `test_role_parity_self_verification_and_four_manual_statuses`.
- `test_unverified_na_and_not_checked_never_count_compliant`.
- `test_unverify_is_append_only_idempotent_and_preserves_saved_context`.
- `test_saved_observations_without_findings_or_work_area_are_eligible` (includes twelve-policy read-only preview).
- `test_unsupported_rules_never_automatic_and_legacy_unchanged`.
- `test_reliable_automatic_evidence_and_low_confidence_are_distinct` (image availability mocked only inside the fixture; no image assets created).
- `test_all_manual_policies_can_be_verified_and_counted_without_detector`.
- `test_manual_decisions_preserve_reporting_and_reject_metadata_spoofing`.
- `test_unauthorized_roles_cannot_configure_verify_or_review`.

Commands from `frontend`:

```powershell
node --experimental-strip-types --experimental-specifier-resolution=node --test tests/complianceActions.test.mjs tests/complianceDashboard.test.mjs tests/complianceQueue.test.mjs tests/complianceScreening.test.mjs
npm.cmd run lint
npm.cmd run build
```

- **74 frontend tests passed, 0 failed/skipped**, final run **5.883 seconds**. The earlier 73-pass checkpoint gained one test proving the complete preview is explicitly unsaved and cannot submit a human verdict. Other new assertions cover all twelve rows, nine manual-only policies, N/A, four statuses, role-parity UI and validation-error propagation.
- Lint exit **0**, four warnings in unchanged `App.tsx` (two), `auth/AuthContext.tsx`, `components/ObservationHistory.tsx`; no lint errors. No unrelated warning fixes.
- Production build exit **0**: TypeScript and Vite completed, **1,992 modules**, final Vite duration **3.39 seconds**. Existing >500 kB bundle warning remains; no dependency changes. `npm.cmd` was used after PowerShell execution policy rejected the `npm.ps1` shim; execution policy was not changed.
- Editor diagnostics on changed core backend/frontend files reported no errors.
- Live OpenAPI HTTP **200** confirmed the manual-assessment request variant, catalogue preview field and unverify route. OpenAPI presence alone was not treated as behavioral verification.

## 7. Read-only authenticated browser verification

Used shared page `7ecf19ea-0b1c-4632-a938-36426edb8466`, existing normal browser login and the app's `apiFetch`. No credentials, cookie/localStorage tokens or signing material were extracted, displayed or fabricated. The user restored/confirmed the session; final authentication returned `safety_officer`.

Earlier runtime availability checks were inconclusive: one approved-launcher attempt encountered an occupied port and exited without establishing a second listener. Subsequent process inspection identified the existing approved backend/repository working directory, and OpenAPI confirmed it served the new code. The frontend development server was restored through the documented `npm.cmd run dev -- --host 127.0.0.1` command when absent. No migration/bootstrap/seed command was used. Final read-only browser requests succeeded; transient startup/session issues are not represented as current API failures.

| Actual authenticated GET | HTTP | Sanitized result |
|---|---:|---|
| `/auth/me` | 200 | Existing Safety Officer accepted |
| `/compliance/policies` | 200 | Exactly C001–C012, all twelve present |
| `/compliance/observations/img-obs-cbc59fd9/checklist` | 200 | Complete current-version preview, `preview_only = true`, 12 rows, Unverified applicability / Needs verification; only C001/C003/C004 automatic |
| `/compliance/evaluations?limit=20` | 200 | Existing saved evaluation count **1**, historical version retained |
| `/compliance/work-area-policies` | 200 | Existing assignment count **2** |
| `/compliance/evaluations/a84c74f2-ef87-4ea4-9591-82aafc604819` | 200 | Legacy `milestone3-policy-demo-v3`, 12 original saved rows, 0 reviews, **no new status-code fields retrofitted** |
| `/compliance/observations/img-obs-71adf62b/checklist` | 200 | Separate new `safesite-catalogue-check-v1` preview; all twelve applicability decisions Unverified, not compliant |

Rendered UI checked at `#compliance?observation_id=img-obs-71adf62b`:

- Complete twelve-policy catalogue visible.
- Unsaved complete-preview table has **12 policy rows** and is visibly separate from the saved record.
- Original stored legacy results/review-history section visible.
- Equivalent Safety Officer/Admin configuration-verification copy visible.
- No saved-new-version manual form falsely mounted on the legacy record (new saved-catalogue sections count **0** for that legacy selection).

### Explicit live limitations

- No live assignment configuration/verification/unverification, evaluation save or human-review POST was performed. Those mutation paths were verified using isolated tests only, as instructed. No permanent review was created merely to test the browser.
- The current observations' live previews showed Unverified/Needs verification. Applicable, N/A, Not checked and definitive reviewed outcomes were covered with synthetic memory fixtures and static frontend tests, **not fabricated as live states**.
- Only the available Safety Officer session was used live. Admin parity/self-verification and ordinary-role denials were verified in isolated tests/source, not by changing local accounts or switching to an invented identity.
- No protected-database content checksum or full PostgreSQL mutation/trigger suite was run in Phase 2. GET response counts/history and code paths are evidence of read-only checks, not a claim of an independent all-table audit.

## 8. Preservation and final recommendation

No application records were inserted, overwritten, deleted, seeded or manually reviewed against the local database. All browser actions were GET/navigation only. No new migration was prepared or applied because the existing versioned JSON snapshots, assignment revisions and review records support the workflow. Existing database revision 0006 from the separately authorized Phase 1 migration was not changed by this task. No evidence assets were created or overwritten.

Repository preservation: finishing-pass baseline **1,009** porcelain entries; only the requested Phase 2 report was added during that pass, producing **1,010** entries. Earlier Phase 2 code and all other pre-existing changes remain. Branch/HEAD unchanged, staged diff empty. Only four implementation/test files plus this report are new relative to the 1,005-entry Phase 2 start; edits to already-dirty/untracked files are listed above. Status preservation is not represented as a byte-for-byte manifest of unrelated work.

**Phase 2 complete.** No implementation blocker remains within the approved scope. Live mutation verification is intentionally excluded, not claimed passed. Review this report and the existing changes before authorizing any subsequent phase; no Phase 3, Phase 4, demo-data insertion or visual redesign was started.
