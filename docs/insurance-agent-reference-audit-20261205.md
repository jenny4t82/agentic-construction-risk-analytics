# SafeSite Insurance Agent — reference audit

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

Date: 2026-12-05. Read-only source investigation; only this report was created. **Implemented** below means demonstrable source support, not a claim that the current deployed database has the migrations or that a live workflow was executed.

## 1. Executive summary

Insurance is an operational, deterministic **incident-facts and expense-assessment foundation**, not merely a mock dashboard. It already has editable owned incident drafts, revision history, explicit transient previews, immutable versioned assessments, append-only attributed human reviews, owner-scoped analytics, and a saved-report print/PDF view. Preserve this work; a rewrite is unnecessary.

The largest functional gaps relative to a full insurance product are policy/coverage records, claims and claim lifecycle, assignment distinct from creator ownership, document management, and richer discovery and analytics presentation. These are genuinely missing contracts, not hidden features to expose with new buttons.

Priority findings:

1. **Financial precision risk:** `calculate_exposure` uses ordinary `sum(..., Decimal('0'))` with the ambient Decimal context. It does not expand precision or constrain accepted digits. Very large/high-precision accepted inputs can round during subtotal generation. Analytics uses a separate exact-add implementation and can consequently classify such a generated snapshot as unavailable when reconciling components. String serialization alone does not prevent calculation rounding. See [insurance_agent.py](../backend/app/insurance_agent.py), `FinancialInputs` and `calculate_exposure`; [insurance_analytics.py](../backend/app/insurance_analytics.py), `_add_exact` and `_financial_block`.
2. **Authorization boundary decision:** persisted incidents/assessments/reviews are owner/admin scoped, but observation discovery, observation preview and image access use a broader shared-observation model. Any authenticated user with an observation ID can request retained observation imagery through the existing image route. This is not an established incident-ownership bypass for the private assessment itself, but is a material scope mismatch if Insurance evidence must also be owner-isolated. See [main.py](../backend/app/main.py), `get_observation_image`, `_ensure_insurance_draft_access`, `_insurance_assessment_by_id`.
3. **Deployment assurance not established:** source includes PostgreSQL immutability/provenance triggers in migration 0006; this audit did not connect to a database or verify that they are applied.
4. **UI status semantics:** discovery has revision/update metadata, not a true open/closed/claim status. Do not invent completion or approval states. Existing `CountBars` colors all ordinary severity rows jade, including serious/fatal; this is weak visual differentiation, not an incorrect severity calculation.

No critical exploit was dynamically demonstrated. The financial precision issue is a source-grounded risk requiring focused reproduction before financial expansion; source-level ownership checks are present and should be retained.

## 2. Repository baseline and architecture

Repository: `.`.

- Branch recorded before content inspection: `milestone-3/compliance-agent`.
- HEAD: `ae21cf62396a8f5ba7a1a2454913cccc13f6cb81`.
- `git status --short` was captured in the audit tool transcript before source inspection. The worktree was already extensively dirty, with modified backend/frontend and untracked Insurance/Compliance/reporting implementation, migrations, tests, references and reports. That baseline is not this audit's change set.
- Existing modified paths include backend analytics, assessment context/queries, models, persistence, scoring/risk/decision engine, main API and tests; frontend App/client/auth pages/brand/shell/uploader/evidence/history/rows/Overview/Recurrence/Reports/drawers/Work Areas/global CSS/main/types/navigation/Vite config; handover and progress documents. Untracked groups include migrations 0004–0006, Insurance/Compliance/reporting modules and tests, frontend agent workspaces/utilities/styles/tests, reference material, and historical reports. The exact per-file baseline remains in the transcript rather than being mistaken for files changed by this audit.

### Frontend inventory and actual routing

| File/module | Responsibility |
| --- | --- |
| [App.tsx](../frontend/src/App.tsx), `AuthenticatedWorkspace`; [navigation.ts](../frontend/src/types/navigation.ts); [AppShell.tsx](../frontend/src/components/AppShell.tsx) | Separate `#incident-review` destination under Review and Exposure; not embedded into Safety or Compliance. Existing roles/route behavior retained. |
| [IncidentReviewPage.tsx](../frontend/src/components/IncidentReviewPage.tsx) | Re-exports `InsuranceDashboardPage`; there is not a separate second incident page implementation. |
| [InsuranceDashboardPage.tsx](../frontend/src/components/InsuranceDashboardPage.tsx) | Role gate, analytics request gate/filters, KPI and bar sections, mobile money groups, operations workspace. Assessment deep links render the saved report path. |
| [InsuranceIncidentWorkspace.tsx](../frontend/src/components/InsuranceIncidentWorkspace.tsx) | `IncidentDiscovery`, `IncidentWorkspace`, `IncidentEditor`, `CurrentCompliance`, `ReportSnapshot`, `InsuranceReviewEditor`, pending action controls. Uses hash subscription and local React state; no separate Insurance drawer/modal currently. |
| [IncidentReportPrintView.tsx](../frontend/src/components/IncidentReportPrintView.tsx) | `SavedInsuranceReport`, `IncidentReportPrintView`, `ReportEvidence`: selected saved assessment, printable HTML, current image retrieval separately. |
| [client.ts](../frontend/src/api/client.ts) | `insuranceRequest`, preview/create/update/list/detail/version/review/analytics functions using authenticated fetch. |
| [insuranceActions.ts](../frontend/src/utils/insuranceActions.ts), [complianceActions.ts](../frontend/src/utils/complianceActions.ts) | Pending request keys and payload recovery; per-user/incident/revision tab drafts; memory fallback. |
| [insurancePreview.ts](../frontend/src/utils/insurancePreview.ts), [insuranceDashboard.ts](../frontend/src/utils/insuranceDashboard.ts), [insuranceReport.ts](../frontend/src/utils/insuranceReport.ts) | Form validation/labels, analytics schema/scope/error validation, frozen report mapping. |
| [types/index.ts](../frontend/src/types/index.ts), [ObservationEvidenceViewer.tsx](../frontend/src/components/ObservationEvidenceViewer.tsx), [evidenceSession.ts](../frontend/src/utils/evidenceSession.ts) | Typed contracts and shared authenticated original/annotated image sessions. |

### Backend structure and relationship overview

[main.py](../backend/app/main.py) owns request validation, auth dependencies, transactions and persistence orchestration. [insurance_service.py](../backend/app/insurance_service.py) assembles observations, findings, alert/case context, selected saved Compliance and evidence availability. [insurance_agent.py](../backend/app/insurance_agent.py) is a persistence-free deterministic domain evaluator. [insurance_analytics.py](../backend/app/insurance_analytics.py) reads frozen latest assessments with SQL-scoped ownership. [database.py](../backend/app/database.py), `get_db`, commits successful dependency execution and rolls back exceptions.

```mermaid
flowchart LR
  U[UserAccount creator] --> D[InsuranceIncidentDraft]
  O[Observation] --> D
  D --> R[Draft revisions]
  D --> A[Assessment snapshots / versions]
  R --> A
  O --> A
  C[ComplianceEvaluation + matching observation] --> A
  A --> H[Append-only InsuranceHumanReview]
  O --> F[Findings / Safety assessments / alerts]
  F -. frozen source references .-> A
```

Models in [db_models.py](../backend/app/db_models.py):

- `InsuranceIncidentDraft`: stable string incident ID distinct from observation ID, nullable observation FK, reported incident time, JSONB injury statements and financial inputs, positive current revision, creator/updater user FKs/timestamps. Creator is the implemented owner; no assignee column.
- `InsuranceIncidentDraftRevision`: append-only JSONB submitted draft, mutation kind, actor, timestamp; unique `(incident_id, revision_number)` and `(actor_user_id, idempotency_key)`.
- `InsuranceAssessmentSnapshot`: UUID, positive per-incident assessment version, draft revision, optional observation and Compliance evaluation links, input/report/source JSONB, schema and rule versions, creator/key/fingerprint. Unique per-incident version and creator/key. Composite links preserve matching Compliance observation and exact draft revision.
- `InsuranceHumanReview`: assessment FK, reviewer, `reviewed` or `more_information_required`, note/reference, timestamp/key/fingerprint; no claim approval decision.
- No Insurance policy, coverage, claim, reserve, premium, payment, settlement or assignment entity found in this implementation. Compliance policy configuration is **not** an insurance coverage policy.

[0005_insurance_persistence.py](../alembic/versions/0005_insurance_persistence.py) introduces persistence; [0006_insurance_integrity.py](../alembic/versions/0006_insurance_integrity.py) adds composite provenance constraints, insert validation against the exact draft revision, and PostgreSQL triggers rejecting UPDATE/DELETE/TRUNCATE on assessment, revision and review history tables. FKs use RESTRICT to protect linked history. Migration source is evidence of intended enforcement, not deployed-schema verification.

## 3. Current end-to-end workflows

### Dashboard and populations

`InsuranceAnalyticsPanels` displays four API-backed KPI cards: accessible incident records, incidents with assessments, incidents without assessments, and incidents with incomplete/unavailable latest information. No hardcoded production demonstration values were found. Additional sections show version coverage, severity, severity-evidence status, latest-assessment review status, frozen review-required flags, financial completeness and exact currency/basis aggregates.

The API counts at most one latest saved assessment per incident, ordered by version then timestamp/ID. Historical versions are explicitly separate. Latest review state is selected on the latest assessment only; a review on an older version does not review a newer version. Unknown, unsupported, unavailable and unassessed are separate. The incomplete-information KPI is not a claim or review-priority metric.

Supported analytics filters: exact **current linked observation** work-area string and incident **record creation time**, inclusive start/exclusive end. UI converts local timestamps to UTC, validates ranges, clears stale data and gates delayed responses. This is not injury time, observation time or assessment time. Mutable draft observation linkage/current observation area can change which scope contains an incident while its historical assessment remains frozen. Analytics filters intentionally do not filter the discovery register. No trend buckets exist.

### Register and incident detail

`IncidentDiscovery` submits incident-ID substring search and pages 10 records at a time. Backend also supports exact observation-ID filtering and bounds limit/offset; UI does not expose that discovery filter. Ordering is fixed newest `updated_at`, then incident ID; no arbitrary sort. Officer sees “Your saved incidents”; admin sees all. Rows show reference, revision, linked observation and update time, but not owner; owner/updater attribution is displayed after opening detail. No open/closed incident or claim state is modeled.

Opening `#incident-review?incident_id=...` fetches draft, assessments and revision history; the editor is keyed per incident/revision to isolate state. New incidents may be linked or unlinked. Observation options are paged with Load More. The detail presents attributed injury statements (up to 20), explicit expenses/source/basis/currency, reported incident time, saved draft revisions, assessment history and review controls. Current implementation is a long stacked workspace, not a polished incident detail drawer.

### Preview, save and history

1. Select/create/open incident and inspect its saved facts and linked evidence.
2. Policy/coverage review step is **missing**; the available current Compliance panel is not coverage validation.
3. Build Unsaved Preview requires a linked observation. Changing form inputs invalidates the preview. Unlinked facts can be saved and assessed, but there is no unlinked transient preview endpoint exposed by the editor.
4. Save Draft Changes submits `expected_revision`; create/update records append a draft revision. Unsaved form edits live in sessionStorage, scoped by user/incident/revision.
5. Save Insurance Assessment explicitly captures the **saved** draft revision, not current unsaved form edits. It uses the latest saved Compliance context at creation, not a recomputed compliance result.
6. Retrieve version history, open an exact assessment or deep-linked saved report. Report snapshot retains source/rule IDs, original/effective Compliance outcomes and captured review history. New reviews or changed drafts do not rewrite it.
7. Append Insurance review (`reviewed`/`more_information_required`) with note/reference; this is not approval, payout authorization or evidence verification.
8. Print/Save as PDF uses browser `window.print()`, not an Insurance server PDF endpoint. The review appendix is separately retrieved current Insurance review history, while report content is frozen. Current image bytes are explicitly **not** frozen with the snapshot.

### Evidence and traceability

Assembly links observation ID → findings/Safety assessment history/alerts → derived Safety case and saved Compliance evaluation → Insurance assessment source references. `validate_compliance_evaluation_link` and database composite constraints prevent associating an evaluation with a different observation. An observation/PPE violation/alert is not automatically an injury, claim or payout. Unlinked incidents retain explicit unknown context.

Evidence references are attributed strings/JSON references, not managed documents or uploads. `ObservationEvidenceViewer` retrieves authenticated blobs for the selected observation and supports enlargement using the existing shared modal. Generic viewer copy groups absent/inaccessible/no-longer-retained images; `ReportEvidence` distinguishes 401/403 inaccessible from unavailable/retention failure, but missing and unavailable are not a complete structured taxonomy. Saved availability booleans describe capture-time availability; report images are current authenticated retrieval, not immutable image archives.

## 4. Actual API inventory

All paths below exist in [main.py](../backend/app/main.py). **M** = `require_safety_manager` (persisted active Safety Officer or Admin, authenticated); **O** = creator-owned unless Admin via `_ensure_insurance_draft_access`. No `insurance_officer` role exists. Persistence outputs are explicit dictionary builders, not all dedicated Pydantic response models; analytics has `InsuranceAnalyticsResponse`.

| Endpoint | Method | Purpose / request → response | Auth / authorization | Persistence / status |
| --- | --- | --- | --- | --- |
| `/insurance/observations/{observation_id}/preview` | POST | `InsurancePreviewRequest`: incident reference/time, injury statements, financials → assembled preview/source context | M; shared observation access, not incident O | Read-only transient; implemented |
| `/insurance/incidents` | POST | `InsuranceDraftCreateRequest`: fields + stable incident ID/key → revision payload | M; creator becomes owner | Draft + revision atomically; 201; implemented |
| `/insurance/incidents/{incident_id}/draft` | PUT | `InsuranceDraftUpdateRequest`: fields + expected revision/key → revision payload | M + O for current draft; own-key replay lookup precedes current-draft lookup | Update draft + append revision; 409 stale/key collision; implemented |
| `/insurance/analytics` | GET | `work_area,start,end` → typed scope/coverage/severity/review/financial groups | M; SQL creator scope or Admin all | Read-only frozen snapshots; implemented |
| `/insurance/incidents` | GET | `q,observation_id,limit,offset` → `{items,total,limit,offset}` | M; SQL O | Read-only; fixed newest update ordering; implemented |
| `/insurance/incidents/{incident_id}` | GET | ID → draft payload, creator/updater/revision/facts | M + O | Read-only; implemented |
| `/insurance/incidents/{incident_id}/draft-revisions` | GET | ID → `{items,total}`, ascending revision | M + O | Full unpaginated retained history; implemented |
| `/insurance/incidents/{incident_id}/assessments` | POST | `InsuranceAssessmentSaveRequest`: expected draft revision/key → assessment payload | M + O | New immutable version, 201; implemented |
| `/insurance/incidents/{incident_id}/assessments` | GET | ID → `{items,total}`, versions plus review histories | M + O | Full unpaginated history; implemented |
| `/insurance/assessments/{assessment_id}` | GET | UUID → assessment/input/report/provenance/review payload | M + O resolved through parent draft | Read-only; implemented |
| `/insurance/assessments/{assessment_id}/reviews` | POST | `InsuranceHumanReviewRequest`: decision/note/reference/key → review payload | M + O through assessment | Append only, 201; implemented |
| `/insurance/assessments/{assessment_id}/reviews` | GET | UUID → `{items,total}` ordered by review ID | M + O | Full unpaginated history; implemented |
| `/observations/{observation_id}/image/{variant}` | GET | Original/annotated → retained `FileResponse` | `get_current_user`, **not incident O** | Read-only file; shared evidence boundary |

Frontend [client.ts](../frontend/src/api/client.ts) uses those exact paths/methods. Request schemas forbid extra fields, enforce timezone-aware incident timestamps, constrain IDs/keys, and reject caller verification assertions on injury statements. Financial request amounts are Decimal; domain validation rejects negative/nonfinite amounts and requires basis/source when any amount is supplied. Currency validation is three ASCII uppercase letters, **not** ISO currency membership validation. Defaults to USD, which must be a deliberate product default, not inferred local currency.

Error distinctions: 401 unauthenticated, 403 role/ownership denied, 404 absent record/source, 409 stale revision/idempotency/version collision, 422 validation/source mismatch, 503 unavailable database, 500 unexpected query/assembly failure. List pagination bounds are API validated. History endpoints do not currently paginate. Frontend maps 409 to retry/discard/reload guidance, 401 to sign-in, and 403 to denied-access copy.

## 5. Authorization and ownership findings

- Roles are `user`, `safety_officer`, `admin`: [auth.py](../backend/app/auth.py), `require_safety_manager`; [main.py](../backend/app/main.py), auth request schemas. Role is checked from persisted user identity, not trusted from client route state.
- Officer ownership is `created_by_user_id`, not assignment. Admin may discover/read/edit/review all incidents. There is no reassignment/delegation or Insurance-only permission.
- Analytics/discovery apply owner SQL conditions. Draft detail/revisions and all assessment/review access traverse the parent draft and enforce owner/admin. Directly supplying another officer's incident or assessment ID is rejected by source checks.
- Draft-update replay returns only a revision found under the **current actor's** idempotency key and matching fingerprint; this precedes current ownership lookup. With the current non-reassignable creator ownership this does not establish another officer access, but any future reassignment requires rechecking authorization on replay paths.
- Preview accepts explicit facts for any accessible observation and does not look up a persisted incident by supplied reference. It does not grant access to that reference's private saved assessment.
- Observation/image access is shared authenticated access, not inherited incident ownership. Decide whether construction observations are intentionally shared across officers before adding evidence isolation; do not silently change global observation access during a UI redesign.
- Deployment state, real credentials, database row-level security and privilege grants were **not established**; no live authorization probe was made.

## 6. Financial integrity findings

| Topic | Finding and recommendation |
| --- | --- |
| Representation | Request Decimal → JSONB decimal strings via `decimal_to_string` → frontend strings. UI inputs remain strings; display does not convert money to Number. Preserve this. Numeric JSON callers could already have lost precision before the server receives a number; prefer/document string contracts. |
| Calculation | `calculate_exposure` uses default-context Decimal summation without accepted precision bounds or explicit quantization. Treat large-digit subtotal rounding as a high-priority integrity gap. `_add_exact` in analytics already demonstrates dynamic precision, but does not fix previously rounded saved reports. |
| Rounding policy | No currency minor-unit quantization/rounding policy found. Do not invent two-decimal rounding for all currencies. Decide accepted digits, exponent/range, rounding mode and currency rules before extending financial features. |
| Currency | Three-uppercase-letter validation and default USD. INR/USD are grouped separately; no FX conversion, cross-currency total or inferred exchange rate. ISO validity beyond shape is missing. |
| Basis | Only `recorded` (attributed, not independently verified) and `hypothetical` exist. No estimated/reserve/limit/coverage/claim/payout fields. Groups split currency **and** basis, including null basis for missing-only inputs. |
| Components | Medical, property damage, business interruption, other. `known_subtotal` sums supplied components; `total_exposure` exists only when all four were explicitly supplied, including explicit zero. Blank is not zero. |
| Review | Missing/partial costs and hypothetical costs require review; recorded completeness alone is not verification or liability. Injury evidence from public request schemas is always unverified. |
| Analytics | `_financial_block` validates snapshot schema/rule version, component identity, exact amount strings, missing component reconciliation, basis/source and subtotal/total consistency. Unsupported/inconsistent snapshots become unavailable, not repaired or zero. Null means no contributors; explicit zero remains zero; contributor counts are shown. |
| Meaning | “Exposure” currently means supplied incident expense subtotal/complete sum, **not insured exposure, coverage availability, liability, payout, policy limit or probable loss**. Retain exact population/basis language in any chart redesign. |

## 7. Persistence, history and concurrency

`get_db` provides transaction commit/rollback. Draft create appends its initial revision in the same transaction. Update locks draft row `FOR UPDATE`, checks expected revision, appends revision, and rechecks identical retry after waiting on the lock. Assessment save locks the draft, validates expected revision/history, serializes per-incident version allocation and captures sources through a separate PostgreSQL read-only REPEATABLE READ transaction. Source links are revalidated before insert. Unique constraints and IntegrityError recovery return the original matching request or 409, never silently overwrite another payload.

Assessment/revision/review snapshots are append-only at route level; migration 0006 supplies PostgreSQL database mutation guards. New reviews do not edit the report, and later Compliance reviews are not substituted into a frozen assessment. Draft itself remains intentionally editable.

`PendingInsuranceActions` canonicalizes payloads and reuses `PendingComplianceActions` key lifecycle; request payload/key survive lost responses within the tab and stay pending until follow-up retrieval succeeds. Different actor/entity/action/revision scopes separate drafts/reviews. Memory fallback exists when storage is unavailable. SessionStorage retains injury/expense notes and pending inputs (unlike hash-only Compliance pending keys); retention, sign-out clearing and sensitivity policy deserve a product/security decision before real personal/medical data use.

Conflict UI provides explicit retry, discard and reload; no automatic merge. It distinguishes unsaved form/preview, saved draft revision, selected saved assessment and historical version. Source review data is read-consistent at capture in PostgreSQL; migration enforcement and true concurrent behavior were not executed here. Unbounded history retrieval and potentially large reports are a scalability gap.

## 8. Test coverage and verification limits

No tests, builds, browser runners, migrations or package installs were executed in this audit. Static investigation was sufficient and avoids generating extra files. The prior global-theme report's 247 frontend passes and synthetic screenshots are historical evidence, **not rerun results or live Insurance verification**.

| Existing tests | Coverage found by inspection / execution disposition |
| --- | --- |
| [test_insurance_agent.py](../backend/tests/test_insurance_agent.py) | Pure deterministic severity conflicts/unknowns, Decimal expenses, partial/missing/zero/source/basis and timestamps. No beyond-28-digit **domain sum** regression found; analytics has a separate large-number test. Not run in this static audit. |
| [test_insurance_persistence.py](../backend/tests/test_insurance_persistence.py), [test_insurance_integration.py](../backend/tests/test_insurance_integration.py), [test_insurance_discovery.py](../backend/tests/test_insurance_discovery.py), [test_insurance_compliance_context.py](../backend/tests/test_insurance_compliance_context.py), [test_insurance_analytics.py](../backend/tests/test_insurance_analytics.py) | SQLite/in-memory API fixtures and inherited fixture tests cover owner/admin access, bad links, idempotency, revisions, frozen Compliance, absent negative detections, analytics time/area ownership scope, latest-version/review semantics, exact multi-currency/basis/null/zero aggregation. These source tests are not proof of PostgreSQL trigger behavior. Not run; no configured dependency recheck attempted. |
| [test_00_insurance_postgres_integration.py](../backend/tests/test_00_insurance_postgres_integration.py), [test_insurance_postgres_integrity.py](../backend/tests/test_insurance_postgres_integrity.py), [run_insurance_postgres_verification.py](../backend/tests/run_insurance_postgres_verification.py) | Guarded TEST_DATABASE_URL suite upgrades real migrations, writes synthetic data and checks cross-session access, constraints, mutation rejection and concurrency. Explicitly skipped: its Insurance test database is protected by this task, irrespective of older harness permission. No connection made. |
| [test_insurance_migration.py](../backend/tests/test_insurance_migration.py) | Static migration/model constraints and lineage checks; not run. |
| [insuranceActions.test.mjs](../frontend/tests/insuranceActions.test.mjs), [insurancePreview.test.mjs](../frontend/tests/insurancePreview.test.mjs), [insuranceDashboard.test.mjs](../frontend/tests/insuranceDashboard.test.mjs), [insuranceReport.test.mjs](../frontend/tests/insuranceReport.test.mjs) | Mocked fetch/in-memory storage/SSR/utilities: lost response/retry dedup, key isolation, form decimal/time validation, exact backend amounts, scope/error/authorization display, frozen report mapping. Not run; no new logs/files generated. |

Important remaining verification: extreme-precision **generation**, direct evidence-access policy expectations across users, pending tab-data cleanup, complete keyboard/screen-reader workflow, long histories, and live PostgreSQL enforcement in an expressly approved disposable target. Do not run old verification scripts unchanged: they may build, create artifacts, migrate or write test databases. Missing pytest was recorded in earlier work; current availability was not independently rechecked and is not claimed as today's execution failure.

## 9. Visual references and design assessment

Reviewed global-theme implementation report (local-only historical reference, excluded from this package: `reports/global-theme-implementation-20261205/implementation-report.md`) and its existing Insurance mobile capture. Original-resolution reference images inspected include prj6 Screenshot (409) (local-only historical reference, excluded from this package: `reference-materials/classmates-projects/inscomp/inscomp/prj6/Screenshot (409).png`) and prj8 Screenshot (430) (local-only historical reference, excluded from this package: `reference-materials/classmates-projects/inscomp/inscomp/prj8/Screenshot (430).png`). The first visibly shows a searchable incident register, severity/status columns and report/PDF actions (partly obscured by meeting chrome). The second shows a dossier modal with financial bounds, missing information, suggested actions and download. These demonstrate **visible UI only**; the buttons, legal/actuarial claims, persistence and calculations cannot be established from screenshots and must not be imported as authority.

Current Insurance inherits the exact central Quiet Jade palette from [index.css](../frontend/src/index.css) and forest shell. KPI hierarchy, paired bar sections, separate money groups and responsive mobile financial cards are supported by source. The current interface is substantially more text/form-heavy than COM-01; bars have labels/aria text but no shared interactive chart legends/tooltips/table toggles. The register is a list of buttons, details/history are long stacked panels, not a right drawer. 390/768/1440px snapshots in the existing global report are synthetic; detailed full-form and report responsiveness was not freshly executed here.

Design recommendations using existing data: rich overview composition with assessment coverage donut, review state and financial completeness visuals, transparent counts/populations, polished register, explicit unavailable states and evidence detail. Do not create severity trends without time buckets, filter charts with unsupported API parameters, or chart currencies/bases as one total. Fix `CountBars` visual semantics so severe injuries are not all styled identically green; labels remain authoritative and injury severity must stay distinct from Safety risk.

### Proposed line-art placements — no assets created

Use one reusable hand-drawn outline family: consistent stroke, forest/jade/sage palette, modest size, friendly construction motifs, decorative `aria-hidden` when adjacent text conveys meaning.

| Placement | Suggested illustration / restraint |
| --- | --- |
| No owned incidents / no search matches | Hard hat resting on a clipboard; keep actionable explanation and New incident control visible. |
| No saved assessments | Small shield plus blank document; explain that draft exists but assessment has not been saved. |
| Missing retained image | Construction photo frame with a small helmet outline; never imply successful evidence verification. |
| Unlinked incident facts | Minimal building and dotted reference line; text must explicitly say no observation linked. |
| Expense inputs / missing information help | Receipt or document stack; do not decorate each money cell or obscure exact amounts. |
| Saved report intro or empty document section | Small folded document/clipboard; keep print data legible and limit decoration in dossiers. |
| Existing Safety upload area (future global illustration pass) | Simple site/helmet outline; retain actual upload affordances, labels and keyboard interaction. |

No illustration assets are currently established by this audit. Do not replace functional icons, semantic status marks, tooltips or chart legends with decorative art.

## 10. Capability and gap matrix

| Capability | Classification | Evidence / actual gap |
| --- | --- | --- |
| Separate Insurance dashboard/navigation | Implemented | App route + dashboard; do not merge into Safety/Compliance. |
| API-backed owner-scoped KPIs and money groups | Implemented | `insurance_analytics`, `InsuranceAnalyticsPanels`; keep population/basis distinctions. |
| Incident create/edit/discover/paginate | Implemented | Main draft routes + `IncidentDiscovery`; richer register and owner column partial UI gap. |
| Assignee, delegation, Insurance-specific officer role | Missing | Creator ownership only, current three roles; requires product/auth model design. |
| Open/resolved/claim completion states | Missing | Draft revisions and assessment review states only; cannot infer completion. |
| Policy/coverage/limits and insurer contracts | Missing | No Insurance policy entities/routes; Compliance context is not insurance cover. |
| Claims, adjudication, payouts | Missing | Domain report `claim_decision=None`; intentionally unsupported. |
| Linked authenticated image evidence | Implemented | Shared viewer/image route; incident-specific evidence authorization only partially implemented if required by future policy. |
| Managed document upload/verification | Missing | Reference strings and retained observation images only. |
| Linked unsaved preview | Implemented | POST observation preview; unlinked transient preview partial. |
| Immutable versions and append-only reviews | Implemented | Routes/models/migrations; applied live database protections Not established. |
| Exact normal-value strings / currency/basis separation | Implemented | Decimal serialization, string UI, exact analytics; arbitrary-precision domain summation partially implemented. |
| Stale revision/idempotent retry controls | Implemented | Row lock, fingerprints, unique constraints, pending actions; live concurrency Not established in this audit. |
| Frozen source lineage | Implemented | Composite anchors, captured references and versions; actual image bytes not frozen. |
| Rich interactive charts and drawer workspace | Partially implemented | Existing static bars/long forms; supported data can power richer UI without invented contracts. |
| Dossier output | Implemented | Browser print/save-as-PDF; dedicated Insurance PDF download API missing. |
| Historical trend metrics | Missing | API returns current latest-version aggregates, not historical time series. |
| Contextual line-art illustration system | Missing | Proposal only; assets and placements need a future approved visual increment. |

## 11. Recommended phases

| Phase | Scope and frontend work | Backend / models / API / auth | Tests and acceptance criteria | Dependencies / risks |
| --- | --- | --- | --- | --- |
| INS-0: integrity and boundary decisions | Preserve current UI; document exact expense basis, owner scope and evidence semantics. | Fix/limit domain monetary precision after focused reproduction; decide decimal string input/range/rounding contract. Decide shared evidence versus incident-private authorization; no speculative role changes. | Add extreme-digit generation/serialization/reconciliation tests; confirm owner/admin direct-ID checks and protected DB exclusion. Accepted values must round only under an explicit contract; no snapshot rewriting. | First priority; backend behavior change needs separate approval. |
| INS-1: existing-contract workspace/UI | Quiet Jade rich charts, clearer KPI units, register, evidence/history drawer, state/owner attribution where returned, supported search/pagination, preview/save distinctions; contextual line art. | No new domain models required. Use existing exact filters; any new status/filter must remain absent until API support exists. Preserve role/ownership checks. | Focused interactions, keyboard/modal/focus, responsive long values/history, retries, original-versus-current evidence labels; 1440/768/390px, full frontend test/lint/build. | Depends on INS-0 semantics; do not create claim/approval states or co-mingle currencies. |
| INS-2: history and evidence scalability | Paginated histories, explicit latest/current scope, document metadata UX only after contract. | Add paginated revision/assessment/review APIs if scale warrants; decide retention/content hashes/frozen files and incident-specific ACL; migrations only if approved. | Multi-page history, unchanged snapshots, cross-user evidence, concurrent writes/lost responses, retention failures in disposable approved DB. | Must not change history identity/order or weaken existing provenance. |
| INS-3: policy/coverage foundation | Policy catalog/detail and incident association; show unknown/expired/unverified distinctly. | New policy/coverage/insurer/version/incident association contracts, dates, currency/limit semantics and ownership/assignment model only after decisions. | Effective-date/version/limit/source validation; ownership/admin matrix; no inferred coverage from PPE. | New data governance and domain requirements; do not reuse safety-policy meanings. |
| INS-4: claims or richer reporting, separately approved | Claims register/evidence or server dossier downloads only when product scope is explicit. | Claims/state-transition/payment/reserve models and authorization/audit/idempotency as required; optional dedicated immutable dossier API. | Lifecycle transitions, access, money/currency/basis and export provenance tests; explicit acceptance of non-certification boundaries. | Not a visual increment; no underwriting/settlement automation assumed. |

No phase requires rewriting the existing deterministic agent, retry layer or persistence foundation merely for visual polish. Each backend/data expansion must have an approved contract and safe database verification plan before implementation.

## 12. Explicitly deferred / unsupported

Claim approval/denial, insurer adjudication, fraud detection, premiums, payout authorization, reserve accounting, actuarial estimates, FX conversion, insurance policy coverage certification, inferred injury from detections, automatic regulatory fines, forced project/zone ownership, unsupported status filters/trends, general document upload and reassignment are not to be invented during the next UI increment. Reference screenshot labels do not establish authority or SafeSite support.

## 13. Open product decisions

1. Is “Insurance officer” a new role, a permission on Safety Officer, or terminology only? Is ownership immutable creator ownership or explicit assignment with transfer/delegation?
2. Are observations/images intentionally shared with all authenticated users, or must some Insurance evidence be incident-private? What is the cross-agent access policy?
3. Are sensitive injury statements allowed in this prototype? What retention/sign-out/sessionStorage policy is required?
4. Which currencies, default currency, digit limits, rounding/minor-unit rules and financial bases are supported? Is the current expense sum still the intended meaning of exposure?
5. Is policy/coverage management in scope next, or should the next increment only improve existing assessment workflows? Where will real policy documents and verification come from?
6. Is browser print-to-PDF sufficient, or is a server-generated immutable dossier required? Must image bytes be archived with reports?
7. Is a claim lifecycle actually desired, and what states/authority/evidence are required? “Reviewed” must not be silently reinterpreted as claim approval.
8. Approve an illustration family and restrained placements as part of the future UI phase; no assets were created here.

## 14. Preservation and final verification statement

This audit used read-only file/SQL-source inspection, Git identity/status commands and original-image viewing. No application source, API contract, configuration, environment file, migration, dependency or visual asset was modified. No database connection, migration, test execution, seed/reset or Docker/service operation occurred. No protected database (`safesite_local`, `safesite_demo`, `safesite_restore_test`, `safesite_compliance_test`, `safesite_insurance_test`) was written to. Existing dirty and untracked user work was preserved. **Only this report was created.** Implementation is not started; await review and approval.

Publication privacy note: personal workstation and backup-root prefixes are redacted. Archive names, dates, byte counts and recorded verification outcomes are unchanged.

Evidence-package note: local-only historical references above identify supporting material retained outside this commit. They are not packaged attachments, fresh verification, or permission to redistribute third-party material.
