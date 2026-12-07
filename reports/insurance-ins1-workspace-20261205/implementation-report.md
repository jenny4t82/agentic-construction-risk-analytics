# SafeSite INS-1 — Insurance dashboard and workspace

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

Date: 2026-12-05. Scope: frontend Insurance redesign using existing APIs. INS-2 and new Insurance domain features were not started.

## A. Summary

Insurance now has a Quiet Jade analytics hierarchy with large/compact KPI compositions, shared interactive charts, a searchable paginated register and a responsive right-side incident workspace. Original local SVG line art adds a consistent, restrained construction identity to empty/informational states. Existing forms, explicit saves, immutable assessment selection, append-only review controls, conflict recovery and browser printing remain in place.

Read the [Insurance audit](../../docs/insurance-agent-reference-audit-20261205.md), [INS-0 report](../insurance-ins0-integrity-20261205/implementation-report.md), global theme report (local-only historical reference, excluded from this package: `reports/global-theme-implementation-20261205/implementation-report.md`), COM-01 report (local-only historical reference, excluded from this package: `reports/com-01-implementation-20261204/implementation-report.md`), UI-01 (local-only historical reference, excluded from this package: `reports/ui-01-evidence-ledger-20261204/README.md`) and UI-02 (local-only historical reference, excluded from this package: `reports/ui-02-shell-overview-20261204/README.md`). Existing original classmates' screenshots informed composition only; their claims/statuses were not adopted as business rules.

## B. Functionality and API boundaries retained

- Insurance remains the dedicated `#incident-review` route, separate from Safety/Compliance. Existing Safety Officer/Admin role checks and server ownership remain authoritative.
- Analytics still uses `GET /insurance/analytics`, exact current-observation work-area and incident-record-creation time filters, latest saved assessment per incident, and separate older version/review populations. Chart selection highlights categories only; no unsupported query filtering or trend is introduced.
- Discovery uses `GET /insurance/incidents` with `q`, the newly exposed existing `observation_id` filter, `limit=10`, `offset`, and fixed newest-updated ordering. No owner or assessment-availability column was invented from missing list data; creator/updater attribution appears in saved detail.
- Create/update use existing explicit commands, revision checks, stable retry keys and pending payload storage. Observation options still support Load More. The new register response guard reports invalid data as unavailable rather than treating it as an empty result.
- Unsaved form edits/preview, saved incident revision, last saved assessment and selected historical assessment have distinct labels. Save Insurance Assessment still captures the saved draft revision, not unsaved edits.
- Exact version retrieval, saved report deep links, current authenticated imagery, captured Compliance/provenance, append-only Insurance decisions `reviewed` and `more_information_required`, and Print / Save as PDF are retained. No claim approval, coverage confirmation or evidence-verification meaning was added.
- Original pending-request retry/discard/reload functions and HTTP 409 guidance remain; no automatic merges or silent resubmission were introduced.

## C. Exact production/test file changes

| File | Change |
| --- | --- |
| [InsuranceDashboardPage.tsx](../../frontend/src/components/InsuranceDashboardPage.tsx) | KPI compositions, coverage/review donuts, semantic bar distributions, illustration placements, explicit analytics retry. Existing exact monetary table/mobile groups retained. |
| [InsuranceIncidentWorkspace.tsx](../../frontend/src/components/InsuranceIncidentWorkspace.tsx) | Register table and observation filter, source/loading/error guards, route-driven shared drawer, section navigation, progressive revision history, last/historical labels, contextual illustrations, current-Compliance loading state. Mutation/recovery functions preserved. |
| [IncidentReportPrintView.tsx](../../frontend/src/components/IncidentReportPrintView.tsx) | Decorative document introduction outside printable report content; existing print action unchanged. |
| [ledger/Charts.tsx](../../frontend/src/components/ledger/Charts.tsx) | Optional `semanticColors` flag prevents the existing jade frequency-chart override from recoloring Insurance severity bars. Default behavior is unchanged for existing callers. |
| [main.tsx](../../frontend/src/main.tsx) | Imports scoped Insurance stylesheet. |
| [insuranceDashboard.test.mjs](../../frontend/tests/insuranceDashboard.test.mjs) | Three focused regressions for original decorative SVG family, chart counting/table alternatives and semantic injury colors. Existing assertions retained. |
| [ConstructionIllustration.tsx](../../frontend/src/components/ConstructionIllustration.tsx) — new | Original seven-motif SVG family and labeled `ConstructionEmpty` composition. |
| [InsuranceAnalyticsChart.tsx](../../frontend/src/components/InsuranceAnalyticsChart.tsx) — new | Controlled shared ChartFrame/Donut/HBar composition, selected category and Clear selection, population/scope and numeric alternatives. |
| [InsuranceKpi.tsx](../../frontend/src/components/InsuranceKpi.tsx) — new | Reusable large/compact unit-explained KPI cards with existing icon library. |
| [insurance.css](../../frontend/src/styles/insurance.css) — new | Scoped dashboard grids, register scroll region, drawer sizing, forms, illustrations and responsive states using centralized tokens. |

Verification deliverables added in this report folder: browser-verification.mjs (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/browser-verification.mjs`), [fixtures.mjs](./fixtures.mjs), browser-results.json (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/browser-results.json`), this report and the 15 screenshots listed below. No files were removed. No backend, API client/type contract, package manifest, lockfile or configuration file was changed.

## D. Design system

Quiet Jade uses the existing `--ss-*` root and inherited `--ledger-*` tokens: forest navigation, pale sage workspace, white cards, jade interaction and neutral source-unavailable states. The shared chart kit supplies legends, keyboard/focus tooltips, selected states and table alternatives. The shared LedgerDrawer supplies modal labeling, Escape, focus containment/restoration and outside inert handling. It expands to available width on narrow screens; long IDs and exact money wrap or scroll locally.

The semantic-color opt-in was necessary because the existing HBar frequency class deliberately forces jade bars. Insurance distributions now retain each datum's semantic fill. Serious injury is orange, fatal crimson, moderate/uncertain evidence amber, unavailable/unknown/unreviewed neutral. These injury labels are never renamed Safety risk bands. Actual computed browser colors were verified, not just source attributes.

## E. Original illustration family

The local React SVG family is code-native, contains no remote URLs/dependencies, and uses consistent rounded outline strokes, restrained irregular shapes, sage fills and small soft-teal accents. Decorative SVGs use `aria-hidden=true` and `focusable=false`; adjacent headings/status text carry the meaning. Functional icons, controls, evidence images and status labels remain separate.

| Motif | Insurance placement |
| --- | --- |
| `incidents`: hard hat on clipboard | Empty incident register and empty analytics scope. |
| `assessment`: shield beside document | No saved assessment population/history. |
| `evidence`: photo frame/helmet | Linked evidence guidance, including the missing-image state; shared viewer retains its own unavailable/error behavior. |
| `unlinked`: building/dotted connection | No linked observation guidance in incident editor. |
| `finance`: receipt/document/coin | Expense-input explanation, not a payout or liability visualization. |
| `report`: folded document | Dashboard introduction and saved-report print introduction. |
| `review`: shield/review sheet | Empty human-review history and review-context explanation. |

Proposed future rollout **not implemented**: Overview empty data → clipboard; Safety upload → helmet/site; Observations/evidence → photo frame; Compliance empty checks → shield; Reporting empty output → document; Work Areas → building; Cases/Alerts → review sheet; Recurrence empty matches → linked buildings. Approval of those future page changes is separate; no other agent was redesigned here.

## F. Dashboard

- Primary row mixes two contextual large KPIs and two compact KPIs, all explicitly incident-record populations. No counts fall back to zero on request failure.
- Coverage donut compares incidents with/without saved assessments. Review donut counts latest-assessment review states; old-version history remains a separate metric.
- Paired injury-severity/evidence-status bar panels and financial-completeness bars show exact API counts. Independent version/frozen review metrics retain labels and counting units.
- Five shared charts have legends, tooltips, keyboard selection, Clear selection, scope information and numeric table alternatives. No historical charts or financial-value geometry requires converting money to Number.
- Currency/basis financial groups preserve raw strings, exact zeros, null `N/A`, partial known subtotals, complete-contributor counts and explicit non-liability language. INR/USD and recorded/hypothetical are never combined.

## G. Incident workspace

The register is the default entry surface. New incident opens the existing editor in a drawer; existing incident links open saved detail there. Closing removes detail query parameters and returns to the register. Hash navigation, refresh and browser history remain supported; report routes retain their existing separate page/print boundary.

Drawer sections include saved identity/creator/updater, facts/injury/expense form, current original/annotated evidence, current saved Compliance context, expandable draft revisions, saved assessment versions, captured inputs/provenance and append-only reviews. Facts/evidence and assessment-history section links provide in-drawer navigation without mutating the application route. Evidence requests still use the unchanged authenticated viewer/session implementation. Saved capture availability is explicitly distinguished from current, non-archived image bytes.

The form remains editable with explicit save/preview controls; the current selected saved version remains visible independently. Errors remain in the drawer; lost-response pending actions retain their prior payload/key and recovery guidance. Unsupported incident open/closed, claim or priority states were not added.

## H. Integrity and preservation

INS-0 backend calculation and its two test files were hashed before frontend edits and after verification; all match:

| File | Unchanged SHA-256 |
| --- | --- |
| [insurance_agent.py](../../backend/app/insurance_agent.py) | `0CBC05A342C948E9F3B0B3D7887EAD03F5D35134A44ECD9DD491203CEF77A5AF` |
| [test_insurance_agent.py](../../backend/tests/test_insurance_agent.py) | `E0E6168AA0189DDEFED27D8A61C2EB907449E60DDA8B3B95DD55D89C5998E4E3` |
| [test_insurance_analytics.py](../../backend/tests/test_insurance_analytics.py) | `049571C3FCB31D25A00C7C318442000A0F4ED93280155668624194162C87E3F3` |

No financial calculation, currency validation, basis grouping, snapshot format or provenance contract changed. No historical report was rewritten. Evidence Option A remains unchanged: shared authenticated observations/images; owner/Admin-private Insurance records. No new role, assignment model or incident-private image restriction was added.

Repository baseline: branch `milestone-3/compliance-agent`, HEAD `ae21cf62396a8f5ba7a1a2454913cccc13f6cb81`; initial `git status --short` recorded extensive pre-existing modified/untracked work in the tool transcript. Those files were not treated as this phase's changes. Full-tree hash enumeration encountered pre-existing Windows overlength report paths; it is not claimed as a successful full-tree hash proof. The targeted INS-0 hash proof above succeeded. Only the exact scoped frontend/test/report files listed in this report were edited/added.

## I. Tests and verification

Inspected existing package scripts and test setup; used installed dependencies only. Commands from frontend:

```powershell
node --test tests/insurance*.test.mjs
node --test tests/*.test.mjs
npm.cmd run lint
npm.cmd run build
```

Browser command from repository root:

```powershell
node reports/insurance-ins1-workspace-20261205/browser-verification.mjs
```

| Check | Final result |
| --- | --- |
| Existing focused Insurance suites before added tests | 51 passed. |
| Focused dashboard suite with new tests | 23 passed. |
| Full frontend suite | **250 passed, 0 failed**; includes existing retry/idempotency, 409, evidence stale delivery/cleanup, exact money, scope and report tests. |
| Lint | Passed; four existing warnings only: AuthContext, App (two), ObservationHistory. |
| Production build | Passed; existing >500 kB chunk advisory remains. |
| Editor diagnostics | No errors in inspected new/modified Insurance components and styles. |
| Synthetic Chrome | **29 assertions passed**, 15 screenshots. Verifies real rendered severity colors; API-backed counts; five charts; 1440/768/390 dashboard overflow; register search, exact observation filter and pagination; focus, Escape/restoration and browser-back drawer reopening; original/annotated requests; historical selection; preview/saved separation; pending 409 guidance; tablet/mobile detail sizing; exact report amount strings; print control; illustrated empty result; missing evidence; failed analytics not rendered as zero; no runtime exceptions. |

Browser screenshots are the actual built frontend with intercepted **synthetic fixtures**, not authenticated live-backend verification. The isolated asset server has no backend proxy; external requests are blocked. Preview/409 mutation requests are intercepted in memory, never sent to a service/database. A displayed synthetic incident or financial amount is not production data. Browser printing is preserved, but a real generated PDF and live write persistence were not executed.

Skipped: all backend/database tests, migrations, protected-database checks and live writes (frontend-only phase). No dependencies installed. Initial harness iterations exposed selector/quoting/count assumptions and were corrected; the final results file records the successful run. Visual inspection also exposed the frequency-color override; the opt-in fix was retested and verified in computed browser styles.

## J. Screenshots

All files are in this folder and visibly labeled `INS-1 / SYNTHETIC FIXTURE / NO BACKEND`.

| View | Exact relative path |
| --- | --- |
| Desktop dashboard/KPIs | dashboard-1440.png (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/dashboard-1440.png`) |
| Tablet dashboard | dashboard-768.png (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/dashboard-768.png`) |
| Mobile dashboard | dashboard-390.png (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/dashboard-390.png`) |
| Analytics composition | analytics-1440.png (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/analytics-1440.png`) |
| Incident register | register-1440.png (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/register-1440.png`) |
| Desktop detail drawer | detail-drawer-1440.png (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/detail-drawer-1440.png`) |
| Evidence | evidence-1440.png (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/evidence-1440.png`) |
| Assessment history/review | assessment-history-review-1440.png (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/assessment-history-review-1440.png`) |
| Unsaved preview | unsaved-preview-1440.png (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/unsaved-preview-1440.png`) |
| Tablet detail | detail-drawer-768.png (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/detail-drawer-768.png`) |
| Mobile detail/conflict recovery | detail-drawer-390.png (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/detail-drawer-390.png`) |
| Saved report | saved-report-1440.png (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/saved-report-1440.png`) |
| Empty register with line art | empty-incidents-line-art.png (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/empty-incidents-line-art.png`) |
| Missing evidence | missing-evidence.png (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/missing-evidence.png`) |
| Unavailable analytics | unavailable-analytics.png (local-only historical reference, excluded from this package: `reports/insurance-ins1-workspace-20261205/unavailable-analytics.png`) |

## K. Limitations and next approval boundary

No policy/coverage management, claims, approval, payouts, settlements, premiums, reserves, underwriting, fraud detection, FX conversion, uploads, document management, assignment/delegation, new roles, arbitrary status filters/sorting, historical trends or server PDF endpoints exist as a result of this phase. These remain separate approved product/backend work. Existing history endpoints remain unpaginated. Register and analytics intentionally have independent supported scopes. No live-backend success is claimed by the browser fixture run.

No new product decision is needed to review this UI increment. Any INS-2, global illustration rollout, private-evidence model or expanded financial/domain capability requires separate approval.

## L. Final preservation statement

Backend, database, API contracts, models/schemas, authentication/authorization, migrations, dependencies and configuration were not changed. No database was contacted or written to, including any protected database. No Docker/service operation, dependency installation, reset/clean/stash/branch switch/stage/commit/push occurred. Existing unrelated user work was preserved. Stop at INS-1 and await review.

Evidence-package note: local-only historical references above identify supporting material retained outside this commit. They are not packaged attachments, fresh verification, or permission to redistribute third-party material.
