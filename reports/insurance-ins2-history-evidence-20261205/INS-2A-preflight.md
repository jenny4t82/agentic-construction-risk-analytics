> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

﻿# INS-2A â€” History and evidence preflight

Date: 2026-12-05. **INS-2A only. Stop for review; INS-2Bâ€“E are not implemented.**

## 1. Executive summary and evidence classification

**Implemented and verified in source:** all three history routes return complete ascending histories without pagination. Assessment history additionally retrieves every associated review and every full report snapshot. Owner/Admin checks precede history queries. The INS-1 drawer, immutable snapshot provenance, exact Decimal handling and shared authenticated observation images are present.

**Present but not verified dynamically:** actual deployed constraints, indexes, triggers, authentication behavior, database contents, browser interactions and performance. No application import, test, database connection, migration, package installation or service startup was performed.

**Partially implemented:** incident-register pagination and asynchronous selection guards exist, but do not paginate these histories. **Missing:** bounded history contracts, independent review paging, history Load More controls and per-variant evidence failure classifications in the shared viewer.

**Proposed:** latest-first keyset pages (default 20, maximum 100), anchored traversal, independent selection/detail and review state, explicit capture-time versus current evidence labels. Review commit ordering and nested-review compatibility require approval before implementation.

## 2. Repository and preservation baseline

- Branch: `milestone-3/compliance-agent`.
- HEAD: `ae21cf62396a8f5ba7a1a2454913cccc13f6cb81`.
- Initial `git status --short`: **38 modified tracked paths**, plus extensive untracked work. Full initial status is in the task tool transcript; a second pre-write status was retained for exact final comparison. No staging, commit, push, reset, stash, cleanup, branch switch or overwrite occurred.
- Relevant already-modified paths: [main.py](../../backend/app/main.py), [db_models.py](../../backend/app/db_models.py), [client.ts](../../frontend/src/api/client.ts), [index.ts](../../frontend/src/types/index.ts), [ObservationEvidenceViewer.tsx](../../frontend/src/components/ObservationEvidenceViewer.tsx), [App.tsx](../../frontend/src/App.tsx), [navigation.ts](../../frontend/src/types/navigation.ts), [index.css](../../frontend/src/index.css), plus unrelated backend/frontend/test/document changes.
- Existing relevant diffs: main +1564/-3; models +227; client +226/-3; types +378; viewer +9/-26. Insurance service/domain/analytics, migrations 0005/0006, workspace/dashboard/print view, Insurance utilities/tests and INS-0/INS-1 reports are already **untracked**, not new INS-2A work.
- Inspected current files and relevant diffs rather than treating HEAD as the current implementation. Pre-write hashes were retained for tracked backend/frontend/migration/document files and relevant untracked files, including prior Insurance reports.
- Repository-wide hidden-file search found no `AGENTS.md`; checks of accessible ancestor locations found none. The first source read occurred while discovering the attachment's instructions, before its mandatory Git baseline requirement was known; Git baseline was recorded immediately afterward and before further investigation or any write. No earlier write occurred.
- Read [reference audit](../../docs/insurance-agent-reference-audit-20261205.md), [INS-0 report](../insurance-ins0-integrity-20261205/implementation-report.md), [INS-1 report](../insurance-ins1-workspace-20261205/implementation-report.md), [persistence documentation](../../docs/milestone-3-insurance-persistence.md), and current source. Older verification claims are historical context, not tests rerun here.

## 3. Actual history API inventory

All paths below use GET. Each function returns `dict[str, Any]`; decorators have **no explicit domain response model**. None declares history query parameters: no limit, offset, cursor, filter or sort. Undeclared query arguments do not implement pagination. Default success is HTTP 200 with `{items: [...], total: len(rows)}`; empty authorized histories return zero and an empty array.

| Exact path / function in [main.py](../../backend/app/main.py) | Actual query and serialization | Ordering / scope |
| --- | --- | --- |
| `/insurance/incidents/{incident_id}/draft-revisions` / `list_insurance_draft_revisions` (3465) | Parent lookup/access check; select `InsuranceIncidentDraftRevision` where incident ID matches; `.order_by(revision_number).scalars().all()`; `_insurance_revision_payload` | Ascending revision number; deterministic within incident through unique `(incident_id, revision_number)` |
| `/insurance/incidents/{incident_id}/assessments` / `list_insurance_assessments` (3660) | Parent lookup/access check; select `InsuranceAssessmentSnapshot` by incident; `.order_by(assessment_version).scalars().all()`; collect all IDs; second query selects all reviews with `assessment_id.in_(ids)`, ascending review ID; group and call `_insurance_assessment_payload` | Ascending assessment version, unique per incident; nested reviews ascending globally unique ID |
| `/insurance/assessments/{assessment_id}/reviews` / `list_insurance_reviews` (3758) | `_insurance_assessment_by_id`; select `InsuranceHumanReview` by assessment; `.order_by(review_id).scalars().all()`; `_insurance_review_payload` | Ascending unique review ID; deterministic ID ordering, **not necessarily commit chronology** |

Payload fields, from the actual helpers:

- Revision: `draft_revision_id`, `incident_id`, `revision_number`, `mutation_type`, `actor_user_id`, `idempotency_key`, `draft_snapshot`, `created_at`.
- Assessment: `assessment_id`, `incident_id`, `assessment_version`, `draft_revision_number`, `observation_id`, `compliance_evaluation_id`, three schema/rule version fields, `input_snapshot`, `report_snapshot`, `source_references`, `created_by_user_id`, `created_at`, `review_history`.
- Review: `review_id`, `assessment_id`, `reviewer_user_id`, `decision`, `note`, `evidence_reference`, `idempotency_key`, `created_at`.

Errors: database dependency/route unavailable -> 503; absent incident or assessment/parent -> 404; nonowner -> 403; missing/invalid/inactive authentication -> 401; ordinary `user` role -> 403. Assessment UUID path validation -> 422. Incident IDs are plain strings in these GET signatures. These history functions do not locally catch SQLAlchemy failures; do not describe their failure handling as equivalent to the write routes' explicit SQLAlchemy exception translation. No page validation exists today.

### Consumers and compatibility

[client.ts](../../frontend/src/api/client.ts) exports `fetchInsuranceDraftRevisions`, `fetchInsuranceAssessments`, `fetchInsuranceReviews`, all without page arguments. The first two are called by `IncidentWorkspace` in [InsuranceIncidentWorkspace.tsx](../../frontend/src/components/InsuranceIncidentWorkspace.tsx); the review helper has no current frontend caller. Reviews instead arrive embedded in assessment list/detail responses. `InsurancePage<T>` in [index.ts](../../frontend/src/types/index.ts) has optional limit/offset fields used by the incident register, not implemented history paging.

Backend consumers are HTTP verification/tests, not production internal calls to these list functions: [test_insurance_persistence.py](../../backend/tests/test_insurance_persistence.py), [test_00_insurance_postgres_integration.py](../../backend/tests/test_00_insurance_postgres_integration.py), [run_insurance_frontend_verification.py](../../backend/tests/run_insurance_frontend_verification.py), and named steps in [drivers.py](../../backend/tests/integration_harness/drivers.py). Review creation/detail assumptions also occur in analytics and PostgreSQL integrity tests. List consumers must be updated when ascending/full-collection semantics change; silently bounding the current endpoint is not backward-compatible merely because `items` remains an array.

## 4. Ordering, immutability and query scalability

Inspected [db_models.py](../../backend/app/db_models.py), [0005](../../alembic/versions/0005_insurance_persistence.py), [0006](../../alembic/versions/0006_insurance_integrity.py) and write routes in [main.py](../../backend/app/main.py).

- `InsuranceIncidentDraftRevision`: identity PK; positive revision; unique incident/revision. Draft update takes parent `FOR UPDATE`, validates expected revision and appends the next revision. Initial draft/revision are transactional.
- `InsuranceAssessmentSnapshot`: UUID PK, positive unique incident/version; save locks parent draft before allocating next version. Source snapshots and draft provenance remain immutable.
- `InsuranceHumanReview`: identity bigint PK, FK assessment, actor/idempotency uniqueness. Review POST appends and flushes but does **not** lock a shared parent before identity allocation. Concurrent lower-ID inserts can commit after higher-ID inserts.
- Migration 0006 declares UPDATE/DELETE/TRUNCATE rejection triggers on all three histories; deployed enforcement is unverified. No history rewrite is proposed. Foreign keys restrict deletion.
- Existing unique incident/revision and incident/version indexes support scoped keyset access. Reviews have an assessment-only index plus PK; propose a new composite `(assessment_id, review_id)` index if approved, through a new forward migration, not edits to 0005/0006. No query plan or live index inventory was obtained.
- Limiting assessment rows alone leaves nested review retrieval unbounded. Each stored snapshot can itself contain large historical Safety/Compliance JSON; count-bounded pages do not promise bounded bytes or O(1) COUNT cost.

## 5. Proposed pagination contracts (not implemented)

### Common contract

Recommend **fixed latest-first descending keysets**, not offset, for all three. No arbitrary sorting/filtering. Query: `limit` integer default **20**, min 1, max **100**; optional opaque `cursor` with a strict encoded-length bound (recommend 1024 characters). Response: `{items, total, limit, has_more, next_cursor}`; no offset. `next_cursor=null` on exhaustion. Read `limit+1` rows with SQL LIMIT; emit at most limit. Counts use SQL COUNT, not loading collections. Twenty balances small-screen history and full snapshot weight; 100 is a hard record-count ceiling, not a performance claim.

Cursor v1 binds collection kind, parent ID, initial high-water key, last returned key and initial total. Reject malformed, wrong-version, wrong-parent, invalid-type/nonpositive/out-of-range or inconsistent cursors with 422. Treat review IDs as decimal strings inside the opaque encoding to avoid JavaScript bigint rounding. Cursor data must never grant access: authenticate and authorize the actual requested parent on **every page**, including counts/empty pages. A validated cursor is traversal state, not an authorization token. Use a server-authenticated cursor if trusting embedded count/watermark metadata; do not introduce an unreviewed signing-secret/configuration scheme.

First page captures high water and count consistently (single-statement aggregate/page envelope or a deliberately read-only consistent snapshot). Subsequent predicates use `parent = requested_parent AND key <= high_water AND key < last_key`, ordered DESC. `total` is the anchored population, not remaining rows and not a live count. Refresh starts a new traversal. New records after the anchor appear only on explicit refresh; show that wording. Do not hold database transactions across HTTP requests.

| Collection | Cursor fields beyond common version/kind/parent | Exact keyset |
| --- | --- | --- |
| Draft revisions | `high_water_revision`, `before_revision`, anchored total | `revision_number DESC`; strict `< before_revision` |
| Assessments | `high_water_version`, `before_version`, anchored total | `assessment_version DESC`; strict `< before_version` |
| Reviews | `high_water_review_id`, `before_review_id`, anchored total | `review_id DESC`; strict `< before_review_id`, subject to commit-order decision below |

No timestamp tie-breaker is needed because each scoped key is unique. Do not use timestamps alone or random UUID order as an assessment chronology.

**Offset alternative:** current ascending append-only revision/version order could support offset without insertion shifts when all new committed keys are larger and no deletes occur. Descending offsets shift whenever a record is prepended, producing duplicates and possible omissions. Keysets better support latest-first UX and deep histories without scanning increasing offsets. Ascending offsets also do not fix review late-commit visibility.

### Required review consistency decision

A high-water identity ID alone is **not** a database snapshot. Example: review 101 remains uncommitted, 102 commits and is paged, then 101 commits after traversal has already passed its position. It can be missed or invalidate the initial count. Existing source does not rule this out.

Preferred proposal: serialize review inserts per assessment by locking the authorized assessment row **before insert/identity allocation**, rechecking identical idempotent retries after waiting, and hold that lock through commit. With first-page count/high-water consistency, committed membership below the anchor cannot subsequently grow through this application write path. This changes review write concurrency and needs explicit approval; no new role/assignment or snapshot mutation is involved. All supported writers must follow the invariant. If such locking is out of scope, approve a server-side materialized page-membership snapshot with retention/lifecycle design instead; plain cursors cannot honestly meet strict no-skips under arbitrary concurrent commits. Do not claim the guarantee until real PostgreSQL concurrency verification is separately authorized on an allowed disposable target.

### Assessment nested-review contract decision

Recommend assessment history become a typed **summary collection**, retaining identity/version/provenance identifiers and adding `review_count` and `latest_review` (explicit null when absent), without full snapshots or unbounded `review_history`. Direct assessment GET remains the exact immutable detail/deep-link authority; its existing embedded full reviews remain supported initially for report compatibility. Workspace reviews then use the paged reviews endpoint independently. Add explicit summary/page response models and frontend types rather than representing omitted data as a complete `InsuranceAssessment`.

This is a deliberate contract change requiring approval and coordinated consumers. An additive versioned/opt-in summary contract is an alternative if unknown external clients need a transition; retaining an unbounded legacy path is a documented scalability exception, not completed pagination. Direct detail GET/report review history remains an explicit residual scalability limit unless separately approved for pagination plus complete report/export behavior. Never silently truncate detail `review_history` or interpret a partial page's last item as the latest review.

## 6. Authorization and ownership

[auth.py](../../backend/app/auth.py): `get_current_user` validates bearer token and active stored user; `require_safety_manager` accepts only `safety_officer`/`admin`.

- Revision and assessment lists get the incident by primary key, return 404 if absent, then `_ensure_insurance_draft_access` before scoped SQL.
- `_ensure_insurance_draft_access` compares `actor.user_id` to incident `created_by_user_id`, except Admin. Updated-by/reviewer identity does not transfer ownership.
- Review list and assessment detail call `_insurance_assessment_by_id`: assessment lookup -> parent incident lookup -> the same access check. Direct UUID knowledge does not bypass ownership.
- Each future page/count/latest-summary query must retain parent equality **in addition to cursor predicates**. A cursor from an accessible incident cannot be reused to read another owner's records. Recheck account/role/ownership on every request; no authorization caching in cursors.
- Keep current 403/404 behavior, roles, shared observation image access and private Insurance facts unchanged. No Insurance Officer, delegation, transfer or new image ACL is proposed.

## 7. Actual INS-1 frontend and integration plan

[InsuranceDashboardPage.tsx](../../frontend/src/components/InsuranceDashboardPage.tsx) embeds the existing workspace and routes assessment deep links there. `InsuranceIncidentWorkspace` uses hash parameters and `LedgerDrawer`; `IncidentWorkspace` is keyed by user/incident/new-key. No second workspace is needed.

Current behavior in [InsuranceIncidentWorkspace.tsx](../../frontend/src/components/InsuranceIncidentWorkspace.tsx):

- Opening an incident uses `Promise.all` for draft, assessment history and revisions. It selects `history.items.at(-1)` because current histories ascend. One failure prevents all three results from applying.
- Revision arrays reload after draft save or explicit reload. Revision heading uses loaded array length as total.
- `selected` stores a complete assessment. `openAssessment` directly GETs by ID with a monotonic `assessmentRequest` counter plus mounted guard. Save increments that counter, selects saved detail and sorts the list ascending.
- Latest label uses `assessments.at(-1)`. Descending pages require replacing both assumptions, not just changing query arguments.
- `InsuranceReviewEditor` renders the complete embedded `review_history`, posts with `PendingInsuranceActions`, then refetches full detail. Parent callback unconditionally selects that result. If the user changes assessment while the review save is pending, this callback can restore an older selection; keyed unmount alone does not invalidate the pending callback.
- Initial fetch has an `active` cleanup; actions use busy/idempotency guards. Assessment detail opens have stale-response guards but no distinct loading/error state. Revision reloads lack generation ordering; later response from an earlier reload can replace newer history. No history-specific pending/Load More guards exist.
- Loading, empty and error messages exist globally and for review submission. History loads are not independently retryable; failures must not be turned into empty history.
- `assessment_id` links open `SavedInsuranceReport` in [IncidentReportPrintView.tsx](../../frontend/src/components/IncidentReportPrintView.tsx), fetching detail directly and validating supplied incident ID. Report effect has active cleanup. Preserve arbitrary historical links without requiring their list page to be loaded.

Proposed INS-2C:

1. Independent revision/assessment/review page state: items, anchored total, cursor, hasMore, initialLoading, loadingMore, error, generation and synchronous in-flight guard. Validate response shape; merge by stable IDs and preserve server order. Failed Load More retains existing items and cursor for retry; exhausted/repeated requests cannot duplicate records.
2. Show `loaded of total`, bounded initial page and accessible Load More inside the existing drawer/details. Disable only the relevant paging action while pending. Empty appears only after successful zero count.
3. Keep selected assessment ID/detail separate from summary pages. First opening chooses first DESC summary and fetches detail; loading older pages never changes selection. Track latest version independently of currently loaded/selected entries. A newly saved version updates latest metadata without erasing old pages or conflating totals from different anchors; refresh/re-anchor lists explicitly.
4. Reviews keyed by assessment ID and actor; reset page generation on selection change. Latest-review status comes from explicit latest metadata or currently complete detail, never array position in a partial page. Preserve pending mutation keys/payloads.
5. Guard every save/refetch callback against current actor, incident, selected assessment and request generation; review completion for an older selection must not replace the current selection. Preserve tab draft recovery and conflicts.
6. Keep direct saved-report route unchanged initially, clearly retaining the detail-review scaling exception. Include keyboard focus, responsive wrapping and Load More retry checks at 390/768/1440 widths.

## 8. Evidence provenance and availability

[insurance_service.py](../../backend/app/insurance_service.py), `_evidence_availability`, checks current stored metadata/path through `get_observation_image_path` for each variant; catches OSError/ValueError and records false. `build_insurance_observation_preview` places booleans in `evidence.original_available`, `annotated_available` and `image_evidence` source references. References also link observations, findings/assessment history, alerts, Compliance evaluations/reviews and supplied injury/financial sources; saved assessment adds Safety case provenance. Unlinked preview has null observation, false image booleans and empty image references. Structured finding `evidence_available` is not proof of image bytes or evidence verification.

[main.py](../../backend/app/main.py), `get_observation_image`: GET `/observations/{observation_id}/image/{variant}`, authenticated shared access, 503 without DB; 404 for absent observation or invalid/missing image path/variant metadata; query failure -> 500. [image_storage.py](../../backend/app/image_storage.py) resolves retained files, not immutable archives. No distinct image-private Insurance 403 is implemented. Authentication failure may yield 401. Network/filesystem/response/decode failure does not identify deletion, retention expiry or ownership.

| Proposed presentation | What actual source can establish |
| --- | --- |
| Available now | Variant fetch succeeds and image is renderable; `fetchObservationImage` creates a blob URL. Decode failure must remove availability. Success is not verification. |
| Captured as available | Saved boolean is explicitly true; display separately even if current retrieval fails. False means not captured as available, not evidence of permanent absence. Missing/legacy field means unknown. |
| Inaccessible | Current HTTP 403; 401 should explicitly say authentication required/session expired rather than incident-private denial. Never infer this from 404/network failure. |
| Unavailable | Current 404/5xx/network/blob/decode failure; precise cause unknown. Do not assert deleted/no-longer-retained from a generic failure. |
| No linked evidence | No linked observation/image source in the authorized saved record. A linked observation with false capture booleans is not an unlinked record. |

[client.ts](../../frontend/src/api/client.ts), `fetchObservationImage`, retains HTTP status through `ApiError`. However [evidenceSession.ts](../../frontend/src/utils/evidenceSession.ts), `loadEvidenceSession`, catches and discards all failures; [ObservationEvidenceViewer.tsx](../../frontend/src/components/ObservationEvidenceViewer.tsx) only exposes generic unavailable when neither variant loads. Its keyed sessions reject late deliveries, revoke object URLs on cleanup and never substitute another observation. Preserve those properties and report each variant independently.

`ReportEvidence` in [IncidentReportPrintView.tsx](../../frontend/src/components/IncidentReportPrintView.tsx) already distinguishes 401/403 collectively from other errors, but its generic â€œunavailable or no longer retainedâ€ text overstates what failure proves. It has busy and URL cleanup but no late-response mounted/generation guard; late fetch can allocate an unrevoked URL after unmount. Propose guarded per-variant status, decoded-image failure handling and precise auth wording using the shared session mechanism. Saved print sections already identify capture-time availability and explicitly state bytes are not frozen. Keep evidence controls separate from immutable report content and existing no-print behavior; no uploads/archive/hash/permission system.

## 9. Safe test inventory and database risks

**Nothing executed.** Source inspection only; this includes not running otherwise isolated SQLite tests. No database service, protected database or environment file was accessed. [database.py](../../backend/app/database.py) can load the root environment when DATABASE_URL is absent; engines are lazy, but tests must isolate configuration before importing application modules. Do not use broad discovery as a safety shortcut.

| Candidate source | Inspected behavior / later verification status |
| --- | --- |
| [test_insurance_agent.py](../../backend/tests/test_insurance_agent.py) | Pure domain objects/Decimal calculations; candidate no-DB regression suite. Not run. |
| [test_insurance_persistence.py](../../backend/tests/test_insurance_persistence.py) | Clears both DB URL variables before app imports; SQLite `sqlite://`, StaticPool, metadata create/drop and synthetic fixture writes; database/auth dependency overrides. Disposable memory only when run in an isolated process. Candidate later, forbidden to execute in this stage. |
| [test_insurance_analytics.py](../../backend/tests/test_insurance_analytics.py), [test_insurance_compliance_context.py](../../backend/tests/test_insurance_compliance_context.py), [test_insurance_discovery.py](../../backend/tests/test_insurance_discovery.py) | Reuse the persistence fixture; candidate later with the same isolation. Not proof of PostgreSQL locks/triggers. |
| [test_insurance_integration.py](../../backend/tests/test_insurance_integration.py) | Clears URLs and creates in-memory SQLite, overrides dependencies, writes synthetic fixtures and drops memory tables. Candidate later only. |
| [test_insurance_migration.py](../../backend/tests/test_insurance_migration.py) | Static module/metadata/Alembic script graph inspection; does not call upgrade in inspected tests. Not a live migration validation. |
| [test_00_insurance_postgres_integration.py](../../backend/tests/test_00_insurance_postgres_integration.py), [test_insurance_postgres_integrity.py](../../backend/tests/test_insurance_postgres_integrity.py) | Guarded TEST_DATABASE_URL, migrations 0004/0005/0006, fixture writes and constraint/concurrency operations. Protected `safesite_insurance_test`; skip regardless of historical approval or skip decorators. |
| [run_insurance_postgres_verification.py](../../backend/tests/run_insurance_postgres_verification.py) | Docker provisioning, credentials/roles, protected-named DB, migrations and tests. Not read-only. Do not run. |
| [run_insurance_frontend_verification.py](../../backend/tests/run_insurance_frontend_verification.py), [insurance_reporting_browser.py](../../backend/tests/insurance_reporting_browser.py) | Browser/live API workflow with synthetic writes; runner targets populated protected Insurance DB and starts services/uses credentials. â€œFrontendâ€ does not mean DB-free. Do not run. |
| [postgres_test_safety.py](../../backend/tests/postgres_test_safety.py) | Guards distinguish dedicated Insurance/Compliance targets and reject production targets; some checks read private environment configuration and connect. Its accepted test DB names are still explicitly protected by this task. Not invoked. |
| [frontend/tests](../../frontend/tests) Insurance actions/dashboard/preview/report tests | Node test files use local fixtures/mocked fetch and imported utilities/client. Candidate isolated tests; no React DOM/browser interaction coverage may be inferred. [insuranceActions.test.mjs](../../frontend/tests/insuranceActions.test.mjs) mocks fetch for retry/idempotency. Not run. |
| [integration_harness](../../backend/tests/integration_harness) | Contains mock and real drivers, mutating steps and lifecycle machinery. Named GET steps alone do not establish entire harness safety. No runner invoked. |

No package installs are needed for this report. Later checks must inspect selected test imports/setup again, use explicit modules rather than broad pytest collection, and obtain authorization for any disposable database writes. All five named protected databases remain excluded. PostgreSQL verification needs a separately approved target/configuration; do not repurpose an existing protected database. Existing recovery/compliance scripts that migrate, seed, recover or operate on protected services are outside scope and were not executed.

## 10. Proposed gated sequence

1. **INS-2B, after approval:** finalize response compatibility, cursor validation/count consistency, review-write ordering and nested-review strategy; implement typed pages, SQL bounds and parent checks. Add forward review index only if approved. Review source changes before any database execution.
2. **INS-2C, separately approved:** typed client page arguments, independent state/guards, stable selection/deep links and accessible Load More in existing drawer; paged reviews without claiming complete embedded history.
3. **INS-2D, separately approved:** preserve snapshots; expose supported per-variant current status, capture labels, auth versus generic failures, stale URL cleanup. Shared observation access unchanged.
4. **INS-2E, separately approved:** isolated functional tests plus browser interactions. Verify empty/exact-limit/limit+1/multi-page cases, invalid/wrong-parent cursors, changed actors/roles, foreign owners/Admin, new appends/retries, stable totals/order, rapid selection/unmount, historical links, partial evidence failures and accessibility. Assert SQL LIMIT and no unbounded nested review query on collection route. Real concurrency/trigger verification only on an explicitly allowed disposable PostgreSQL target, not a protected one.

Each stage remains gated; this report authorizes none of them.

## 11. Exact likely later-stage files

- Backend contracts/query/authorization/concurrency: [main.py](../../backend/app/main.py), functions listed above plus `record_insurance_human_review`, `get_insurance_assessment`; [db_models.py](../../backend/app/db_models.py) only for approved index metadata. Proposed new forward migration `alembic/versions/0007_insurance_history_index.py` if index approved; do not edit historical migrations.
- Frontend contracts/state: [client.ts](../../frontend/src/api/client.ts), [index.ts](../../frontend/src/types/index.ts), [InsuranceIncidentWorkspace.tsx](../../frontend/src/components/InsuranceIncidentWorkspace.tsx), [IncidentReportPrintView.tsx](../../frontend/src/components/IncidentReportPrintView.tsx); [insurance.css](../../frontend/src/styles/insurance.css) only if existing layout cannot accommodate controls.
- Evidence: [evidenceSession.ts](../../frontend/src/utils/evidenceSession.ts), [ObservationEvidenceViewer.tsx](../../frontend/src/components/ObservationEvidenceViewer.tsx). Backend evidence service/storage need no semantic change for supported states.
- Existing regression candidates: [test_insurance_persistence.py](../../backend/tests/test_insurance_persistence.py), [test_insurance_discovery.py](../../backend/tests/test_insurance_discovery.py), [test_insurance_postgres_integrity.py](../../backend/tests/test_insurance_postgres_integrity.py), [test_00_insurance_postgres_integration.py](../../backend/tests/test_00_insurance_postgres_integration.py), [insuranceActions.test.mjs](../../frontend/tests/insuranceActions.test.mjs), [insuranceReport.test.mjs](../../frontend/tests/insuranceReport.test.mjs), shared evidence-session tests (locate the existing importing suite before modification). Proposed dedicated history tests should be agreed with the final contract; no test file created now.
- Compatibility/verification consumers: [drivers.py](../../backend/tests/integration_harness/drivers.py), [run_insurance_frontend_verification.py](../../backend/tests/run_insurance_frontend_verification.py), [insurance_reporting_browser.py](../../backend/tests/insurance_reporting_browser.py). Editing a runner would not authorize executing it.
- Keep domain arithmetic in [insurance_agent.py](../../backend/app/insurance_agent.py), serialization in [insurance_service.py](../../backend/app/insurance_service.py), analytics currency/basis separation and existing immutable JSON unchanged. Existing domain/analytics tests are regression checks, not planned financial redesign.

## 12. Regression risks and mitigations

| Risk | Mitigation |
| --- | --- |
| New sort picks oldest as latest | Remove `.at(-1)` assumptions; explicit latest version metadata and selected detail |
| Correct row limit hides unbounded reviews or snapshots | Summary collection; separate review pages; document detail/report exception |
| Late review commits skipped | Approve serialization-before-ID allocation or materialized membership; real concurrency test before guarantee |
| Partial review page changes â€œcurrent reviewâ€ | Explicit latest-review summary, never partial array position |
| Cursor cross-parent access/count leakage | Reauthorize first and scope every query/count; malformed/wrong-parent tests |
| Old callbacks replace selected assessment | Actor/incident/assessment generation checks for list/detail/write callbacks |
| Duplicate Load More or stale cursor after save | Synchronous pending guard, ID dedup, retain cursor on failure, explicit refresh anchor |
| UI conflates missing/error with zero | Separate successful empty, loading and error; counts unavailable on failure |
| Evidence false claims/shared consumers regress | Per-variant failure classification; preserve shared authenticated route and session cleanup; never infer verification/archive |
| Financial or historical mutation | Preserve Decimal strings, null/zero, currency/basis and snapshot JSON; exact regression comparisons |
| Tests touch protected DB | Explicit module/import review, isolated processes, no existing live runners; separately approved disposable target |

## 13. Approval decisions and completion boundary

1. Approve latest-first anchored keysets, default 20/max 100, anchored total/explicit refresh semantics.
2. Approve summary collection contract versus a versioned transition; acknowledge unchanged detail/report embedded-review scalability limit or separately scope its replacement.
3. Approve per-assessment review-write locking/idempotency recheck (and all-writer invariant), or request a materialized-membership design. Without this, strict concurrent review no-skips is not established.
4. Approve an additive composite review index if desired; migration execution remains separately unauthorized.
5. Approve evidence wording/status handling using only actual HTTP/capture information; no new privacy decision is needed because shared authenticated imagery is already the approved baseline.
6. Later authorize verification environment/fixtures explicitly; do not reuse the five protected databases.

**No implementation blocker prevents review of this report.** Current runtime/deployed behavior remains unverified. Only this new report is permitted to change. No application source, API, model, migration, test, configuration, historical record or database was changed. No dependency was installed. Stop at INS-2A and wait for explicit INS-2B approval.

### Final preservation checks

Final branch and HEAD match the baseline. Final `git status --short` comparison adds only this report directory and removes/changes no prior status entry; explicit untracked-file enumeration identifies only `INS-2A-preflight.md` within it. Tracked relevant-file hashes and relevant pre-existing untracked backend/frontend/migration/document/INS-0/INS-1 hashes match their pre-write values. The report exists at the requested path. This is targeted content preservation evidence, not a claimed full-filesystem hash audit. No test or database command was run.
