# SafeSite Dashboard Visualization Audit

## Executive summary

Audit performed read-only on branch `milestone-3/compliance-agent`, HEAD `501f1f4ee55cdb5e5aee8de674c2e6b65726339e`. The working tree was already dirty: user modifications in `backend/app/main.py`, compliance frontend/API/tests and several untracked compliance workflow files. These were preserved and not interpreted as baseline changes attributable to this audit. No database was queried or changed and no tests/scripts/migrations were run. Current evidence is repository code inspection; live record counts cannot be asserted.

Safety/Site Risk, Compliance, Insurance, Reporting, and Admin were assessed. Safety and Site Risk have data-backed visualizations; Compliance and Insurance also have analytics integrations and persisted-record workflows, but empty states can reflect genuinely absent authorized saved rows. Reporting supports source-specific consolidated previews and PDF download, not the requested period-wide consolidated report. No application Admin Dashboard/activity analytics was found; admin is a role with privileged access.

## Existing dashboard inventory

| Dashboard | Route/component | Existing content and filters | Data/API | Assessment |
|---|---|---|---|---|
| Safety Dashboard | `#overview`, `OverviewPage` | KPI cards; observation risk donut; finding-risk stacked bar; PPE category and work-area horizontal bars; alert lifecycle stacked bar; recent five alerts. Date range and work-area cross-filter; refresh. | `/analytics/zones`, `/observation-query`, `/alerts` | Connected to persisted observation/hazard/assessment/alert data; explicit loading/error/empty states and reconciliation checks. Functional if API/database available. |
| Site Risk Dashboard | `#zones`, `ZoneAnalyticsPage`; recurrence `#recurrence` | Severity-aware work-area cards/table, observation risk distribution, finding risk distribution, finding drill-down and assessment history; recurrence groups. Date window controls. | `/analytics/zones`, `/analytics/finding-observations`, `/analytics/work-area-recurrence` | Persisted PPE findings and latest assessment/alert lineage. Work-area is free text, not validated geography. |
| Compliance Dashboard | `#compliance`, `ComplianceDashboardPage` | Compliance KPIs/rates and outcome distributions; policy-wise supported-rule outcome bars; evaluation coverage and review/availability charts; management/queue panels, policies, work-area assignment/verification, evaluations and reviews. | `/compliance/analytics`, `/compliance/overview`, `/compliance/evaluations`, `/compliance/observations`, `/compliance/policies`, work-area policy endpoints, evaluation/review endpoints | Persisted evaluations/results/reviews plus policy catalogue. Most dashboard analytics scoped to saved supported evaluations and role-gated; preview is not saved evidence. |
| Insurance Dashboard | `#insurance`, `InsuranceDashboardPage` | Incident, assessed/unassessed and incomplete-information KPIs; assessment coverage donut; latest-assessment review chart; severity/evidence bars; financial/review summaries; incident workspace/history. No date/work-area filters currently wired in page (`filters` initialized empty). | `/insurance/analytics`, `/insurance/incidents`, incident assessments/reviews endpoints | Persisted owned incidents for officers / permitted incidents for admin; analytics is functional with explicit empty/error states. |
| Reporting Dashboard | `#reports`, `ReportsPage` + `ConsolidatedReportingPage` | Safety report filters/preview and print/PDF; consolidated source-specific selection for observation/case/insurance incident, version selection, preview and PDF download. | `/reports/safety`, `/reports/safety.pdf`, `/reports/consolidated/preview`, `/reports/consolidated/download`, plus source discovery APIs | Functional saved-record reporting and PDF. Consolidated reporting is per source, not a period-wide report or individual-agent/consolidated portfolio selector. |
| Admin Dashboard | No dedicated route/component found | No user-activity, module-usage, app-activity trend, feedback rating/category/complaint/usage visuals identified. Admin role can access administrative controls. | No dashboard analytics endpoint found | Missing as a dashboard; do not synthesize user/feedback records as genuine activity. |

## Detailed visualization inventory

| Dashboard | Component | Visualization type | Data source | Current status | Required work |
|---|---|---|---|---|---|
| Safety | Overview KPIs | KPI cards | `/analytics/zones`, `/observation-query` | Persisted data; functional with loading/error/unavailable handling | Seed only clearly labeled demo cohort if useful. |
| Safety | Observation-level risk | Donut | latest valid persisted observation assessments via `/analytics/zones` | Functional, distinct-observation unit | Preserve distinction from finding rows. |
| Safety | Finding-level stored risk | Stacked bar | persisted supported findings via `/analytics/zones` | Functional | Same. |
| Safety | Supported PPE categories | Horizontal bar | persisted detected hazards | Functional | Same. |
| Safety | Work-area finding frequency | Horizontal bar/cross-filter | persisted findings grouped by free-text work area | Functional | Demo records need consistent area labels. |
| Safety | Individual alert lifecycle | Stacked bar | persisted alerts/status | Functional | Alert history can include legacy siblings. |
| Safety | Recent alerts | Activity list | `/alerts`, latest five | Functional | None beyond demo cohort. |
| Site Risk | Work-area severity summary/comparison | Cards + table | `/analytics/zones` | Functional; explanatory caveats included | Avoid labeling as geographic map or probability. |
| Site Risk | Observation-level risk and provisional state | KPI/distribution cards | `/analytics/zones` | Functional | Maintain scoring scope. |
| Site Risk | Finding risk distribution | Summary cards | `/analytics/zones` | Functional | Keep count unit explicit. |
| Site Risk | Finding/assessment details | Drill-down table/drawer | `/analytics/finding-observations` | Functional with history | None. |
| Site Risk | Recurrence | Group/table metrics | `/analytics/work-area-recurrence` | Functional, informational | Demo timestamps should span selected window. |
| Compliance | Overall outcome/rate and counts | KPI cards | `/compliance/analytics` | Connected; empty saved population yields zero/empty analytics rather than frontend mock | Need representative saved evaluations/results and clarify population denominator. |
| Compliance | Policy-wise C001/C003/C004 outcomes | Small-multiple stacked bars | latest supported saved evaluations | Functional when supported results exist; other catalogue policies are not represented by this automatic chart | Add/define policy-level view without implying unsupported policies were assessed. |
| Compliance | Evaluation coverage | Stacked bar | observations vs saved evaluation coverage | Functional | Sparse evaluations leave large uncovered population. |
| Compliance | Review/availability | Horizontal bars | supported latest result review/availability states | Functional | Ensure reviews and availability are not conflated. |
| Compliance | Evaluation/assessment history | Queue/table/management panels | `/compliance/evaluations`, `/compliance/observations`, review/history APIs | Functional saved-record workflows; not all are charts | Demo rows should include appropriate result and review lineage. |
| Compliance | Work-area policy assignments/verification | Table/status panels | `/compliance/work-area-policies*` | Functional only where assignments exist | Distinguish assignment verification coverage from observation assessment coverage. |
| Insurance | Incident totals/assessment coverage | KPI + donut | `/insurance/analytics` | Functional when authorized incident rows exist | Add labeled demo incidents only after record audit. |
| Insurance | Latest assessment review status | Donut/bars | latest saved assessment/reviews | Functional; zero assessments means no populated chart | Create coherent assessment/review states. |
| Insurance | Severity and evidence | Count bars | latest saved insurance snapshots | Functional; saved information only | Do not infer severity for unassessed incidents. |
| Insurance | Missing/incomplete info, saved review flags | KPI/detail summary | analytics snapshots | Functional but is coverage, not claim decision | Ensure explicit unknown/unavailable cases. |
| Insurance | Exposure by currency | Financial summary components | saved report snapshots, currency-aware | Data-bound; currencies must remain separate | Verify data model/renderer keeps currency buckets distinct; no cross-currency sum. |
| Insurance | Recent incident history | Incident workspace/list | `/insurance/incidents` and assessment history | Functional record workflow; no dedicated analytics history visualization | Consider period filter and recent-history panel if requested. |
| Reporting | Safety report findings/alerts | Tables + summary | persisted safety report APIs | Functional; print/PDF endpoint exists | Verify scope/date controls as desired. |
| Reporting | Consolidated source report | Structured preview/tables | selected observation/case/incident and saved compliance/insurance context | Functional per record; no aggregate trend charts | Implement period and agent/consolidated modes. |
| Reporting | PDF export | Download | `/reports/consolidated/download` and `/reports/safety.pdf` | Existing backend PDF generation and browser download | Extend report scope/content, branding and synthetic-data labels. |
| Admin | User activity/module usage/app trends | Missing | No endpoint/component found | Not implemented | Define legitimate telemetry and privacy-safe scope before build. |
| Admin | Feedback ratings/categories/complaints/usage stats | Missing | No feedback model/API/dashboard identified | Not implemented | Do not fabricate genuine feedback; synthetic-only labeled cohort if demo is required. |

## Existing API and data-source mapping

- Safety/site-risk aggregation: `GET /analytics/zones` and related finding-observation/recurrence endpoints in `backend/app/main.py`; analytics query persisted observations, supported findings, latest valid assessment and alert lifecycle data.
- Compliance: `GET /compliance/analytics` calls `compliance_analytics(db, work_area, start, end)`; overview/evaluation/observation/assignment/review endpoints in `main.py` expose saved state. Persistence entities include `ComplianceEvaluation`, `ComplianceEvaluationResult`, `ComplianceReview`, and `WorkAreaPolicyAssignment`. `compliance_demo.py` contains synthetic PPE screening logic, but code presence is not evidence that it has populated production/demo database rows.
- Insurance: `GET /insurance/analytics` calls `insurance_analytics` and incident/list/assessment/review endpoints use saved incident drafts, revisions, assessment snapshots, and human reviews. Rows are permission-scoped (officer-owned vs admin-visible); unavailable persistence/errors are distinct from empty analytics.
- Reporting: router in `backend/app/reporting_api.py`; preview assembles authorized sources through `reporting_service`, download renders `consolidated_report_pdf.py`. Separate safety PDF/report endpoints are in `main.py` and `report_pdf.py`.
- Frontend clients: `frontend/src/api/client.ts`; dashboard components listed above. There is no admin usage/feedback analytics API evident in inspected route inventory.

## Functional vs incomplete assessment

Existing chart components are not merely static mockups: Safety/Site Risk, Compliance analytics, and Insurance analytics call backend APIs, and components include loading/error/empty states. The base Safety/Site Risk data is database-derived. Compliance and Insurance dashboards can be sparse because analytics depend on persisted domain records and authorization/scope filters; no fallback frontend demo chart data is established by reviewed dashboard code. “Zero” in a successful analytics response means no rows in that query scope, not proof that the overall system contains no records. Live record availability, persistence correctness, or runtime API behavior remains unverified because this audit did not connect to a database or run the application.

## Compliance dashboard gaps

The dashboard has real analytics and workflow UI, but metrics are based on saved supported evaluation results and may be empty when observations have not been evaluated/saved. Automatic policy charts cover supported PPE rules rather than the entire policy catalogue; manual policy checks and work-area policy verification are separate workflows and should not be silently represented as evaluated observations. The page’s current uncommitted changes (especially compliance dashboard/API/component files) may alter exact behavior; this audit intentionally left them untouched and did not attribute them to baseline. Determine record counts and demo provenance using read-only database inspection in the next approved operational audit. Confirm endpoint responses, selected date/work-area scope, role, result applicability, latest evaluation selection, and frontend response validation before creating records.

## Insurance dashboard gaps

The page already renders analytics backed by `/insurance/analytics`, incident workspace, saved assessments, reviews and currency-aware financial summaries. An empty portfolio or lack of saved assessments naturally produces sparse charts; officer ownership scoping may further reduce visible records. UI initializes filters as empty and does not expose the imported date/work-area filters, limiting cohort slicing. Determine actual record counts/provenance and verify API/frontend mapping with authorized read-only DB/API evidence; no live DB was inspected. Populate incident→assessment→review lineage consistently, represent unknown/missing inputs explicitly, and never combine unlike currencies or translate exposure into claims/payout/liability.

## Reporting Dashboard PDF export assessment

PDF downloading already exists. The consolidated page lets a safety officer/admin choose one observation, safety case, or insurance incident, select saved versions, generate a preview, then download an authorized PDF. Backend checks the source fingerprint before download and renders via `consolidated_report_pdf.py`; safety reporting also has a PDF endpoint and print view. Existing consolidated scope is per-source, not arbitrary period/agent-wide aggregate. Period selection, individual agent vs consolidated portfolio modes, aggregate safety/compliance/insurance summaries, and explicit DEMO DATA labeling are not established in this page. Preferred approach: extend existing React report UI + FastAPI reporting service/agent and existing server-side PDF renderer rather than introduce a second PDF stack. Build one validated report model assembled from shared aggregate query services, render charts/summaries/tables in server-side PDF (or clearly documented report snapshot), preserve authorization/read-only source semantics, and include generation timestamp, period, scope, source provenance, and conspicuous synthetic-data marking.

## Admin Dashboard assessment

No dedicated Admin Dashboard or usage/feedback models, routes, or visualizations were located. Admin is a role in app shell/access control and can access privileged workflows. User activity, module usage, application trends, ratings, categories, complaints, and usage stats require product/telemetry data contracts and retention/privacy decisions. Never create fake accounts or feedback as genuine; synthetic operational events must be separately labeled and excluded from real usage aggregates by default.

## Demo-data population requirements

1. First obtain authorized, read-only counts and provenance for existing observations, assessments, alerts, compliance evaluations/results/reviews/assignments, and insurance incidents/revisions/snapshots/reviews. Reuse eligible existing records; do not duplicate them.
2. If gaps remain, use a deterministic, opt-in demo fixture/command in a future approved implementation. Stable namespace/keys and upsert-or-skip behavior make reruns idempotent; define a demo cohort identifier/metadata marker and teardown boundary without deleting non-demo records.
3. Use synthetic-only identities/ownership semantics without fake user accounts; select an existing designated demo owner or system cohort subject to authorization design. Mark every record and report output as DEMO DATA.
4. Preserve relational lineage: observations→detected hazards→assessments→alerts; observation→compliance evaluation→rule results→reviews; incident→revision→assessment snapshot→review; link incident to observation only where intended. Keep timestamps coherent across dashboard windows.
5. Create varied but internally consistent work areas, dates, outcomes, severity/evidence states, alert/review states, missing information, and exposures. Exposure remains grouped by currency. Include some pending/unassessed/incomplete states so dashboards do not imply universal coverage.
6. Shared records and canonical services must drive every dashboard and report, avoiding separate hardcoded frontend totals. Add explicit scope/denominator and synthetic provenance to API/report contracts. Exclude demo records from real operational aggregates by default, or visibly label mixed cohorts and allow explicit demo filtering.
7. Reconcile expected counts across API and UI after future approved implementation; ensure no writes happen during this audit.

## Recommended implementation sequence

1. Read-only data inventory and provenance audit against the intended demo database; inspect existing demo mechanisms and authorized DB configuration without dumping secrets. Confirm owner/scoping and missing populations.
2. Resolve Compliance scope semantics (saved supported evaluations vs manual catalogue/work-area verification), coverage denominator, and which policies can be charted.
3. Resolve Insurance query scope, date/work-area filters, currency bucket contract, and desired history panel; verify latest snapshot/review logic.
4. Specify shared demo cohort schema, deterministic keys, relationships, labels, idempotency and exclusion behavior; seed only after separate approval.
5. Populate/reuse records through an approved repeatable mechanism, then verify API response aggregates and frontend reconciliation without conflating synthetic and real data.
6. Extend Reporting with period and agent/consolidated selection, aggregate report model, provenance labels, preview and existing PDF renderer; include executive summary, safety/risk, compliance, insurance, tables and available charts.
7. Plan Admin analytics separately, first defining legitimate telemetry/feedback sources and synthetic-data separation.

## Risks, dependencies and unresolved questions

- Working tree contains significant pre-existing Compliance changes; baseline comparison is constrained and these changes were preserved.
- No database/API runtime inspection was performed, so actual rows, provenance, persistence success, filters excluding rows, and live integration errors remain unresolved.
- Need intended demonstration environment and approved data access before record-level claims or population.
- Need decision on demo data visibility: excluded by default, explicit demo toggle, or visibly mixed; recommended explicit cohort filter/label.
- Need designated synthetic ownership model without creating fake user accounts.
- Need date range semantics/time zone, agent identity selector, consolidated report scope, and whether synthetic data should appear in exported reports.
- Admin activity/feedback availability, privacy, retention and source-of-truth are unknown.
- PDF approach depends on existing renderer and chart capabilities; this audit recommends extending them but does not validate rendered output.

## Files inspected

Repository instructions search found no `AGENTS.md` under the project file listing. Inspected route/component/API and model/service files include `backend/app/main.py`, `backend/app/reporting_api.py`, `backend/app/compliance_analytics.py`, `backend/app/insurance_analytics.py`, `backend/app/db_models.py`, `backend/app/reporting_service.py`, `backend/app/consolidated_report_pdf.py`, `frontend/src/App.tsx`, `frontend/src/components/OverviewPage.tsx`, `ZoneAnalyticsPage.tsx`, `ComplianceDashboardPage.tsx`, `InsuranceDashboardPage.tsx`, `ReportsPage.tsx`, `ConsolidatedReportingPage.tsx`, and `frontend/src/api/client.ts`, plus related analytics/report utilities and tests as cross-reference evidence.

## Implementation update (2026-12-09)

Authorized follow-up implementation has begun on the existing application, with the Admin Dashboard excluded. The existing baseline changes listed above remain preserved.

- Compliance and Insurance pages now expose date-window and work-area filters wired to their existing analytics APIs.
- Reporting now includes a period-preview/download mode alongside per-source reports. The new endpoints reuse saved-data analytics services and the existing FPDF dependency, require Safety Officer/Admin access, validate the reporting interval, and mark synthetic records as DEMO DATA. No report records are persisted.
- Existing recorded demo-data receipts describe a synthetic, persisted cohort. This implementation did not connect to or write any database; a fresh target database was not identified for mutation.
- Frontend TypeScript/Vite production build passed after resolving a JSX syntax issue. Focused frontend tests passed (91 tests). Python syntax compilation and `git diff --check` passed. Focused backend reporting tests passed (6 tests); Compliance analytics, Insurance analytics, and Safety Reporting regression tests passed (71 tests total).
- Vite opened in the browser at the sign-in screen. Dashboard views could not be inspected because authenticated demo credentials/backend session were not available; no authentication bypass was introduced. Period-report preview/download rendering therefore remains unverified in browser/PDF output.

## Current implementation verification addendum (2026-12-09)

This addendum supersedes the earlier “did not connect to a database” and “PDF output unverified” statements above for the checks listed here. It does not claim authenticated HTTP/browser verification.

### Persisted cohort and live analytics-service evidence

- Read-only inspection was performed only against the configured local database after confirming its identity as `safesite_local`; the PostgreSQL transaction reported `transaction_read_only=on`. No DB records were changed. The configured profile was not the separately designated `safesite_demo` target, so the demo bootstrap was not run.
- The current local database contains a tagged synthetic cohort among ordinary persisted rows: 1 of 44 observations (`GF-M3`), 2 of 74 hazards, 2 of 74 risk assessments, 1 of 26 alerts, and 8 of 78 work-area policy assignments. Compliance has 1 of 2 evaluations, 12 of 24 results, and 1 of 1 reviews tagged synthetic. Insurance has 1 of 2 incidents, revisions, saved assessments, and reviews tagged synthetic. Counts are current at inspection time and do not prove availability in another machine or the mentor's intended demo profile.
- Direct read-only calls to the three analytics services for the local Safety Officer and the explicit UTC interval 2026-12-01 through 2026-12-10 (end-exclusive) returned populated results: Safety: 2 observations, 5 findings, 2 alerts, 2 work areas; Compliance: 3 observations, 1 evaluation, 3 supported results, 50% verified-applicable rate; Insurance: 2 incidents, 2 assessed, 2 currency/basis groups. These are service-level checks, not authenticated API/browser responses. The interval includes the local persisted population; it is not asserted that every included record is synthetic.
- Dashboard filter changes now include Compliance date/work-area, Insurance date/work-area/latest-assessment review status, and Reporting period/scope. Insurance review states are evaluated from each incident's latest assessment; `unassessed` is separate from review-state `unreviewed`. The API’s review-status filter is server-side and retains owner/role scoping.

### PDF output and verification

- After PDF refinement, generated a current consolidated PDF using the same reporting assembly and renderer inside a guarded read-only transaction against `safesite_local`; it was 85,264 bytes and seven pages. Text extraction verified the DEMO DATA notice, Safety & Site Risk, Compliance, Insurance, risk/outcome/severity vector bar charts, INR/hypothetical, USD/hypothetical, and provenance/limitations sections. Currency and basis groups are not combined. Compliance content spans three pages and Insurance two; continuation pages repeat column headers, with section context supplied by the preceding page.
- The PDF uses existing FPDF infrastructure, vector bars for nonzero categories, structured wrapping grids, repeated table headers, and page numbers. This check covered PDF structure, extracted content, and page count, not a visual inspection of the rendered PDF at desktop/print scale. The real PDF was removed from the system temporary directory after inspection and is not a repository deliverable.
- Period report tests verify the consolidated report invokes all three analytics services, scope selection, validation, PDF content/currency separation, Safety Officer preview/download authorization, Admin preview authorization, and denial for Regular User. The app’s report endpoints continue to use `require_safety_manager` and a read-only repeatable-read session on PostgreSQL.

### Test and browser evidence

- Frontend: `node --test tests/*.test.mjs` — 323 passed, 0 failed. Includes Compliance/Insurance filter behavior, period report configuration/preview/download contracts, report client behavior, page role visibility, and unit-level UI rendering. These are not browser end-to-end tests.
- Backend: `python -m unittest backend.tests.test_compliance_analytics backend.tests.test_insurance_analytics backend.tests.test_reporting_period backend.tests.test_reporting_agent_r002` — 85 passed before adding three route-permission checks. The updated `backend.tests.test_reporting_period` suite passes 7/7, including Safety Officer preview/download, Admin authorization, and Regular User denial. Tests use isolated fixture stores, not the local demonstration DB.
- Frontend production build passed (`tsc -b && vite build`; 1,999 modules). Vite reports a 667 kB minified JS chunk advisory; build succeeds.
- An initial `pytest` invocation could not run because `pytest` is not installed in the selected Python environment. Equivalent focused backend suites were run with `unittest`.
- The shared browser page is no longer available to browser inspection tools (the supplied page ID returned “No browser page found”), and no documented local login secret is configured: `officer@safesite.local` is documented, but `SAFESITE_LOCAL_OFFICER_PASSWORD` is absent from the environment and `.env`; the configured DB is local rather than the `safesite_demo` profile. No password was guessed, authentication bypassed, or account bootstrap/password reset run. Consequently actual authenticated dashboard appearance, filter interaction, PDF preview/download in-browser, responsive layout, and visual PDF-page inspection remain unverified. To close this blocker, configure the documented local demo password/setup for the explicitly designated safe demo environment and share/open an authenticated browser session.

This update records implementation evidence and remaining verification blockers; it does not change the historic audit findings about absent Admin Dashboard analytics.

