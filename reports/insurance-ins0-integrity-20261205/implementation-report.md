# INS-0 — Financial integrity and evidence-access decision

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

Date: 2026-12-05. Completed INS-0 only; no INS-1 redesign or new Insurance capability started.

## A. Preservation baseline

- Repository: `.`.
- Branch: `milestone-3/compliance-agent`.
- HEAD: `ae21cf62396a8f5ba7a1a2454913cccc13f6cb81`.
- Initial `git status --short` was recorded before edits in the tool transcript. The worktree already contained extensive modified backend/frontend files and untracked migrations, Insurance/Compliance/reporting implementations, tests, reference materials and reports, including the prior Insurance audit. Those changes are not INS-0 changes.
- Applicable instructions were inspected; no AGENTS.md was found at root/backend/app/backend/tests. The Python fact-grounded coding skill was read. Pylance-specific tools were unavailable; actual runtime tests and editor diagnostics supplied verification instead.

Only these existing files were intentionally edited:

| File | INS-0 change |
| --- | --- |
| [insurance_agent.py](../../backend/app/insurance_agent.py) | Operand-derived local Decimal context for subtotal addition. |
| [test_insurance_agent.py](../../backend/tests/test_insurance_agent.py) | Calculation regressions for large coefficients, mixed scales, exponent gaps, carry, partial inputs and ambient precision; infinity rejection coverage. |
| [test_insurance_analytics.py](../../backend/tests/test_insurance_analytics.py) | API-to-saved-snapshot/retrieval/analytics exact-string regression. |

This report is the only new deliverable. The three edited files were already untracked at baseline; pre-existing contents were retained except for the scoped patches. No staging, commit, push or branch operation occurred. No frontend, environment/configuration, API schema, model, migration or authorization code was edited.

## B. Precision investigation and confirmed reproduction

Reinspected [the audit](../../docs/insurance-agent-reference-audit-20261205.md), [FinancialInputs and calculate_exposure](../../backend/app/insurance_agent.py), [InsuranceFinancialInputRequest and route assembly](../../backend/app/main.py), [decimal_to_string](../../backend/app/insurance_service.py), and [analytics _add_exact/_financial_block](../../backend/app/insurance_analytics.py).

The current contract accepts finite nonnegative Decimal expense values, with no new digit cap; supplied amounts require a recorded/hypothetical basis and source. Public request fields parse to Decimal, draft financial values are serialized as strings, and report serialization uses fixed-point `format(value, 'f')`. Four components are medical, property damage, business interruption and other. Missing inputs remain null. A complete total exists only when all four components were supplied. Analytics reconciles component sums using its existing dynamic-precision addition and separates currency and basis.

### Regression written and run before the production fix

Two new domain test methods were added first, then executed against the original `sum(..., Decimal('0'))`. They produced **three failing subcases**, confirming the bug:

| Inputs | Expected subtotal | Actual original result |
| --- | --- | --- |
| `123456789012345678901234567890.123456789`, `0.000000001`, `2.10`, `0` at precision 28 | `123456789012345678901234567892.223456790` | `1.234567890123456789012345679E+29` |
| `1E+80`, `1E-40`, `0`, `0` at precision 28 | `10^80 + 10^-40`, retaining both terms | `1.000000000000000000000000000E+80` (small term lost) |
| Large first amount plus `0.000000001`, other explicit zero, business-interruption missing, ambient precision 6 | `123456789012345678901234567890.123456790`, total null | `1.23457E+29` |

A carry-boundary case (`9999999999999999999999999999 + 1 + 0 + 0`) also exercises the calculation and exact fixed-point output.

### Minimal correction

Only `calculate_exposure` production behavior changed. For supplied operands:

1. Find the finest stored Decimal exponent and highest adjusted exponent.
2. Derive precision as the coefficient span `highest - finest + 1`, plus `len(str(number_of_operands))` carry digits, with minimum one digit.
3. Sum the existing nonnegative operands in `localcontext()`. Extend local exponent bounds to include the operands/carry when needed; caller context precision/flags remain untouched.

The span retains all digits when aligning exponents; the operand-count carry allowance is sufficient for the sum. No arbitrary fixed precision, float conversion, quantization, currency conversion, new validation limit or rounding policy was added. Analytics already uses separate exact-add logic; it was left unchanged to keep this correction at the producer and avoid a new shared abstraction/circular dependency. Existing incomplete/zero/basis/review semantics, serialization, schema/rule version IDs and provenance structure are unchanged. Historical snapshots were not rewritten.

## C. Regression verification and test safety

The configured interpreter was obtained through the environment tools: existing `.venv-yolo/Scripts/python.exe`, Python 3.13.16. No package was installed. Commands used `-B` to avoid bytecode files and standard-library unittest, not a broad pytest collection.

Before execution, inspected fixture setup and imported fixtures in:

- [test_insurance_agent.py](../../backend/tests/test_insurance_agent.py): pure in-memory domain calculations.
- [test_insurance_persistence.py](../../backend/tests/test_insurance_persistence.py): clears DATABASE_URL/TEST_DATABASE_URL in the test process, `create_engine('sqlite://', StaticPool)`, metadata in memory, dependency overrides to the fixture Session.
- [test_insurance_analytics.py](../../backend/tests/test_insurance_analytics.py): reuses that in-memory fixture.
- [test_insurance_integration.py](../../backend/tests/test_insurance_integration.py): clears database URLs and creates disposable in-memory SQLite with overridden database/auth dependencies.

No PostgreSQL, migration or external-database test was run. SQLite metadata creation and synthetic writes were limited to those disposable memory fixtures, not any database service or protected database.

Commands from repository root (PowerShell):

```powershell
& '.venv-yolo/Scripts/python.exe' -B -m unittest backend.tests.test_insurance_agent.InsuranceExposureTests.test_exposure_preserves_large_coefficients_and_mixed_scales backend.tests.test_insurance_agent.InsuranceExposureTests.test_partial_precision_is_independent_of_ambient_context
& '.venv-yolo/Scripts/python.exe' -B -m unittest backend.tests.test_insurance_agent -v
& '.venv-yolo/Scripts/python.exe' -B -m unittest backend.tests.test_insurance_analytics backend.tests.test_insurance_persistence backend.tests.test_insurance_integration -v
```

| Result | What it proves |
| --- | --- |
| Pre-fix: 2 test methods, 3 failing subcases | The actual domain calculation loses digits, not merely a hypothetical helper flaw. |
| Post-fix: **16 domain tests passed** | New large-digit/mixed-scale/exponent/carry/low-context/partial cases plus existing zero/missing/recorded/hypothetical/source validation and report behavior. Negative, NaN, positive/negative infinity and non-Decimal amounts rejected. |
| Post-fix: **42 API/persistence/analytics tests passed** | New exact-generation end-to-end regression plus existing missing/zero, currency/basis grouping, immutable snapshot behavior, retry/version and owner checks. |
| Editor diagnostics | No errors found in the three modified Python files. |

New test `test_generated_precision_survives_saved_snapshot_and_analytics` supplies extreme precision and scientific-notation strings through actual create/save API requests, asserts exact subtotal/total strings, checks `_financial_block` accepts the generated report, verifies stored JSON and GET retrieval, and reconciles separate USD/recorded and INR/hypothetical analytics rows. Existing analytics tests also cover same-currency different-basis separation. **58 tests passed across the four explicitly selected modules.**

Skipped: PostgreSQL integration/integrity/migration runners, protected targets, frontend/full application builds, screenshots and unrelated suites. They are not required for this arithmetic-only patch and could violate scope or create unnecessary artifacts. Live PostgreSQL behavior was not established by SQLite tests.

## D. Evidence authorization decision — investigation only

### Actual access paths

| Path | Current authorization and cross-agent use |
| --- | --- |
| `GET /observations/{observation_id}/image/{variant}` | `get_current_user`: persisted active authenticated user. Variant selects original/annotated; retained file lookup. No Insurance incident/creator check. |
| `GET /observation-query`, `/observations`, `/observations/{observation_id}` | Shared authenticated observation discovery/detail; not Insurance ownership scoped. |
| `POST /insurance/observations/{observation_id}/preview` | `require_safety_manager`, shared observation lookup. Caller incident reference does not grant access to a persisted incident; preview is not a saved private report. |
| Insurance draft, assessment, review and report retrieval | Safety Officer/Admin role plus parent incident creator ownership unless Admin. Server enforces this, not only the UI. |
| Saved assessment payload/report | Owner-authorized input/report snapshots, source references, observation/finding/alert/case IDs and captured Compliance evidence/history. Image availability describes capture-time state; actual image bytes are fetched separately and are not frozen. |

Sources: [main.py](../../backend/app/main.py), `get_observation_image`, observation routes, preview route, `_ensure_insurance_draft_access`, `_insurance_assessment_by_id`; [auth.py](../../backend/app/auth.py), `get_current_user`/`require_safety_manager`; [insurance_service.py](../../backend/app/insurance_service.py), source assembly.

Frontend [client.ts](../../frontend/src/api/client.ts), `fetchObservationImage`, sends authenticated requests and creates object URLs. [ObservationEvidenceViewer.tsx](../../frontend/src/components/ObservationEvidenceViewer.tsx) uses [evidenceSession.ts](../../frontend/src/utils/evidenceSession.ts), with stale-delivery rejection/revocation and no fallback to another record. Consumers include Overview, ObservationRow/history, SafetyCaseDetailDrawer, ZoneObservationDrawer, ComplianceManagementPanels, PolicyChecklistPage, DemoPPEScreening, ReportsPage/ConsolidatedReportPreview and InsuranceIncidentWorkspace. ObservationThumbnail calls the same image client. [IncidentReportPrintView.tsx](../../frontend/src/components/IncidentReportPrintView.tsx), `ReportEvidence`, also retrieves current imagery through that client after loading the owner-authorized saved report.

**Consequently, a user who cannot open another officer's private Insurance assessment may still retrieve the linked shared observation/image independently if they know/discover its observation ID.** This is consistent with the current cross-agent shared-observation architecture, but product approval of that privacy model is not established. There is no organization/tenant/work-area ACL to infer. Creator ownership currently protects Insurance facts/assessments/reviews, not all underlying Safety records.

### Options

| Dimension | A — Shared authenticated observations | B — Incident-owner-scoped Insurance evidence | C — Explicit role/work-area permissions |
| --- | --- | --- | --- |
| Security | Explicitly treat Safety observation/image as shared with current authenticated users; private Insurance facts remain owner/Admin. Known IDs and discovery permit broad image access; no per-incident image privacy guarantee. | Owner/Admin check through incident, then validate linked observation before image retrieval. An Insurance wrapper alone does **not** restrict the underlying image if the existing shared route still serves it. | Resource permission decision shared by every discovery/detail/image/preview/report path; can enforce least privilege consistently, but is a substantially larger change. |
| Cross-agent effects | Matches current Safety/Compliance/Overview/report workflows; no breakage. | Preserve shared observation image path for genuinely shared Safety records; protected Insurance-specific evidence must be a distinct protected resource or the common policy must also change. Decide multi-incident/shared-observation access, historical linkage and transfer semantics. | All agents must use the same authorization policy. Work-area edits/unassigned observations, legacy data and captured report references need explicit access semantics. |
| Backend | No permission change needed; document resource classification/current role requirements. | Incident-aware image route/service and link checks; if actual privacy is required, eliminate shared-route bypass or segregate private evidence resources. Also inspect preview/discovery/report leakage. | Central policy dependency/service, scoped SQL queries and image/report checks; explicit grants and stable resource scope. Free-text work_area alone is not an authorization entity. |
| Frontend | Existing shared viewer and authenticated client unchanged; explain shared evidence separately from private assessment. | Viewer accepts incident/private-resource context where applicable; handle 403 without substituting another image. Cross-agent links must communicate access accurately. | Scope-aware navigation/filter/evidence states; UI never substitutes for backend enforcement. |
| Tests | Authenticated/unauthenticated/inactive account, current role matrix, shared observation access versus owner-private reports, identity/variant matching. | Owner/nonowner/Admin matrix; unlinked/mismatched observation, same observation across incidents, direct-route bypass, stale link/reassignment and historical snapshot access. | Multi-user grants, revoked access, exact work-area/unknown-area transitions, every alternate route/export/preview, direct ID enumeration and cross-agent navigation. |
| Model/migration | None. | No model change needed merely for a checked wrapper around current links, but privacy segregation, private files, immutable historical links or grants likely require explicit metadata/model changes. | New permission/grant/resource-scope model and backfill/migration policy, potentially normalized work areas and role capabilities. No new role can be assumed. |

### Recommendation and decisions requiring approval

Recommend **A as the explicit current baseline for shared construction observations**, retaining owner/Admin-only Insurance incident facts, assessments and reviews. It is a product recommendation, not newly implemented permission behavior. Confirm whether ordinary authenticated users are intended to see those shared images; the current image endpoint allows them even though Insurance actions require manager roles.

If private injury/medical/Insurance documents are expected, do not place them on the shared observation route and claim B provides isolation. Approve distinct protected evidence classification/ACL and bypass testing first; choose C if work-area/team-wide restrictions are the actual product requirement. No authorization changes were made here.

Required product decisions: shared versus private observation imagery; ordinary-user image access; evidence reuse across incidents/agents; creator versus assignment ownership; historical image access after link changes; classification and retention of sensitive supporting documents; whether any future normalized work-area grants are needed. Currency rounding/minor-unit rules remain open and are not required to accept this exact-add correction.

## E. Remaining risks

- Confirmed original precision loss is fixed for the exercised accepted inputs, without repairing historical snapshots. Previously rounded snapshots remain untouched and may be unavailable under analytics reconciliation.
- Arbitrarily large exponents/coefficients can require substantial precision/memory under the existing permissive input contract. No new limits were invented. An input resource-limit policy is a separate product/security decision; machine Decimal/context bounds still exist.
- External callers sending JSON floating-point numbers may lose precision before the server receives them. Existing string-capable API validation/serialization was preserved, not redesigned.
- PostgreSQL applied migrations, production privileges and deployed access behavior were not checked. In-memory SQLite verification is not proof of applied PostgreSQL immutability triggers.
- Shared observation access is confirmed in source; whether it meets intended privacy requirements requires the product decision above. No new Insurance Officer, assignment, upload or work-area permission system was added.

## F. Final scope and preservation

No protected database was written to or contacted by the selected fixtures. No migrations, Docker/container/volume/service operations, package installation, configuration/environment-file changes, frontend changes, public API/schema changes or authorization changes occurred. Synthetic persistence tests wrote only disposable **in-memory SQLite**. Historical saved assessments were not rewritten. Unrelated pre-existing user changes were preserved. No Git staging, commits or pushes occurred. Stop at INS-0; await review before INS-1.

Publication privacy note: personal workstation and backup-root prefixes are redacted. Archive names, dates, byte counts and recorded verification outcomes are unchanged.
