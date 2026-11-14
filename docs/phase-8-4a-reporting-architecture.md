# Phase 8.4A — Reporting and PDF Architecture Audit

Date: 2026-11-14
Branch: `revamp/milestone-2`
Scope: source audit and implementation design only

## Audit outcome

The existing Safety Reports feature is an authenticated, read-only persisted
data summary with a JSON preview and a server-generated A4 PDF. The preview and
PDF share one report payload. The implementation reuses the existing Zone and
Recurrence analytics helpers for finding counts, work-area counts, finding-risk
distribution, and recurrence. It does not yet integrate Phase 8.1D's
authoritative overall observation-risk summary or Phase 8.2's derived
safety-case lifecycle summary. It does not include evidence images.

This audit made documentation changes only. It did not query or change either
application database, render a PDF for visual inspection, or modify report,
analytics, scoring, image, or application code. The report is functional as a
basic mentor demonstration of persisted counts and alert lifecycle, but it is
not yet an integrated, evidence-linked demonstration of the completed 8.1–8.3
investigation features. No compliance, safety outcome, or accident-reduction
claim is supported.

## Implementation inventory

| Responsibility | Source | Current behavior |
| --- | --- | --- |
| Report assembly | [`backend/app/reporting.py`](../backend/app/reporting.py) | `available_work_areas`, `summarize_report`, and `get_safety_report`; filters persisted observations in memory, builds one deterministic JSON-compatible payload, and reuses analytics helpers. |
| PDF rendering | [`backend/app/report_pdf.py`](../backend/app/report_pdf.py) | `fpdf2` A4 output; simple text sections, automatic page breaks, optional Arial/DejaVu font, fallback to Helvetica/Latin-1 replacement. No image embedding, explicit page numbering, report metadata, table layout, or repeated table headers. |
| HTTP routes | [`backend/app/main.py`](../backend/app/main.py) | `GET /reports/work-areas`, `GET /reports/safety`, and `GET /reports/safety.pdf`; authenticated via `get_current_user`; selected-area/date validation and sanitized DB-error responses. |
| Frontend | [`frontend/src/components/ReportsPage.tsx`](../frontend/src/components/ReportsPage.tsx) | Date and work-area selection, JSON preview sections, loading/error/empty handling, and PDF download. It contains no evidence-image preview. |
| API client | [`frontend/src/api/client.ts`](../frontend/src/api/client.ts) | `fetchReportWorkAreas`, `fetchSafetyReport`, `downloadSafetyReport`; serializes repeated `work_area` query values and uses authenticated `apiFetch`. PDF is downloaded from a blob using the `Content-Disposition` filename. |
| Types | [`frontend/src/types/index.ts`](../frontend/src/types/index.ts) | `SafetyReport` and `SafetyReportFilters` match the current report payload, including its legacy `actionable_alerts` name and absence of overall-risk/case fields. |
| Regression coverage | [`backend/tests/test_reporting.py`](../backend/tests/test_reporting.py) | In-memory report fixtures cover scope, half-open dates, empty data, work-area correction behavior, recurrence deduplication, basic PDF validity, shared preview/PDF filters, and authentication. |
| Evidence storage | [`backend/app/image_storage.py`](../backend/app/image_storage.py) | `get_observation_image_path` validates variant, deterministic observation storage key, safe filename, and path containment; it can support trusted server-side PDF inclusion without exposing filesystem paths. |
| Dependencies | [`requirements.txt`](../requirements.txt) | `fpdf2>=2.8,<3` supplies PDF rendering; Pillow is available for image decoding/inspection. No browser/PDF rendering service is used by the application. |

There is no separate report template engine or report database table. `get_safety_report`
eager-loads observations, detected hazards, assessment versions, alerts, and
alert-to-hazard links with SQLAlchemy `selectinload`, avoiding per-record lazy
query loops. It nevertheless loads all observations and associated history
before applying report filters in Python. This is not N+1, but it is an
unbounded query/result-memory strategy and duplicates data materialization
already available through bounded analytics/case query helpers.

`GET /reports/safety` and the PDF route use the same `_report_payload` builder
and accept optional timezone-aware `start` and `end` bounds, `scope=all|selected`,
repeatable `work_area` values, and `include_unassigned`. Bounds are observation
time with start inclusive and end exclusive, normalized by the existing
recurrence window validator. Selected names must be trimmed, named work areas;
unknown placeholders are treated as unassigned. All authenticated roles can
read and download reports. No route mutates observations, assessments, alerts,
or image evidence. Preview and download use the same builder and filters, but
are separate HTTP requests: each request gets a separate generation timestamp
and can observe different persisted state if records change between calls.
The current UI therefore does not guarantee preview/PDF snapshot identity.

## Current report capabilities and metric mapping

The current JSON/PDF report has generated timestamp and requester email/role;
reporting window and area scope; counts for observations, supported findings,
warning decisions, pending assessments, alerts, and resolved alerts; per-
observation safety-decision counts; a supported-finding risk distribution;
hazard and work-area breakdowns; repeated area/category groups; all four
individual-alert statuses and their lifecycle timestamps; finding detail rows;
and a non-certification disclaimer.

| Report field/section | Actual unit/source | Audit note |
| --- | --- | --- |
| `summary.total_observations` | Distinct persisted Observation records surviving the report scope, including records without supported PPE findings. | Correct observation unit. |
| `summary.supported_ppe_findings`, `violation_breakdown`, `work_areas[].violation_count` | Supported detected-hazard rows whose source label maps to the persisted canonical hazard type. | These are findings, not unique observations, workers, cases, or assessment versions. Multiple matching rows in one observation count separately. |
| `risk_distribution` | One bucket per supported hazard row, selecting the greatest `assessment_version`; uses stored `risk_band` for any completed record and maps absent/pending/unrecognized values to `pending`. | **Confirmed authority gap:** it does not validate the latest numeric score or reclassify through Phase 8.1D's `latest_assessment_result`. The `pending` bucket therefore conflates Pending, missing, malformed/incomplete, and invalid completed results. |
| `findings[].risk_score/risk_band` and `assessment_status` | Latest version by assessment version; score and stored band are exposed for completed rows without Phase 8.1D validation. | Can display an invalid score or inconsistent stored band as completed. Does not show all assessment versions or correction audit history. A current test fixture uses score 18 with stored `Moderate`; the canonical policy classifies score 18 as `Low`, giving a concrete regression case for this gap. |
| `summary.pending_assessments` | Number of supported findings whose latest assessment exists and has status exactly `pending`. | **Confirmed incompleteness:** missing assessments and other incomplete/invalid latest assessments are omitted; no distinct incomplete count is exposed. |
| Overall observation risk | Not included. | **Confirmed gap:** report does not use `overall_risk_summary`; it cannot report the maximum valid completed score, band, provisional flag, all-Pending state, or no-supported-findings state from Phase 8.1D. |
| `summary.actionable_alerts` | `len(alerts)` for every alert attached to selected observations, regardless of `open`, `acknowledged`, `resolved`, or `dismissed`. | **Confirmed misleading label:** it counts all individual alert records, not actionable/unresolved alerts. The detailed lifecycle counts are separate and correctly include all four statuses. Rename compatibly to `individual_alerts`/`total_alerts`, or define unresolved separately; do not silently treat the existing total as actionable. |
| `alert_status_counts`, `alerts[]` | Individual persisted Alert rows, including IDs, observation, status, historical band, and lifecycle timestamps. | Does not report unique safety-case count, derived case status, per-case unresolved count, or review-required aggregation. An alert is not a case. When one finding has multiple related alerts, `findings[].alert_status` currently exposes only the first related alert's status; the separate alert list retains every child alert. |
| `recurrence[]`, `repeated_work_area_count` | Existing recurrence helper: supported canonical category + normalized named area + distinct observation IDs, repeated at two or more IDs. | Definition is reused correctly. Excludes unknown placeholders; preserves area case/internal spelling after edge trimming. It returns contributing IDs but no evidence references or per-observation evidence. |
| Work-area ranking | Supported finding-row frequency; tied highest areas are shown. | Current label says “Highest recorded PPE-violation count,” which correctly communicates frequency. It is not a risk ranking. |
| Safety decision counts | Per-observation `raw_metadata.safety_decision.outcome` snapshot; unknown values become unavailable. | Historical snapshot, not a newly evaluated decision. Preserve this distinction and do not recompute decision policy for reporting. |
| Evidence | No image/evidence availability fields or bytes are placed in the report. | **Confirmed gap:** the report says “preview the recorded evidence,” but the preview is text-only and the PDF contains no images. Existing authenticated observation image routes are available for future on-demand or opted-in image inclusion. |

The PDF labels its finding risk distribution as “supported finding rows” and
decision counts as “per observation,” which is useful. It does not explain
that stored finding bands may be invalid or that Pending presently combines
several states. It lists recurrence as informational and says it does not
modify decisions, but should additionally state it does not identify workers,
show individual non-compliance, or indicate accident probability. The general
disclaimer says the report does not certify compliance or establish overall
site safety; retain and strengthen this guardrail.

## PDF quality and reliability

The renderer creates A4 pages with automatic page breaks and a 15 mm bottom
margin. It emits plain text in sequential sections, not structured tables or
charts. It has no visible page numbers, repeated table headers, explicit
document title/author/subject metadata, evidence-image handling, or deliberate
visual hierarchy beyond font size. Long records are emitted as wrapped text;
there is no section-aware break handling or per-section row layout. It has a
no-results message and distinguishes the reporting period, but empty finding,
recurrence, and alert sections are not all individually annotated in the PDF.

Font availability depends on a short list of machine-specific paths. When no
font is found, text outside Latin-1 is replaced, so operator-entered area names
and emails can lose characters. User-controlled values are passed through
FPDF's text API; no app-level length limit or explicit normalization for very
long/unusual control characters is evident in report formatting. The HTTP
filename uses UTC report time to minute precision; normal browser naming
handles same-minute repeats, but collisions are possible. The frontend parses
only a quoted `filename="..."` form, which matches the current endpoint.
Download errors are shown through the existing API error parser; an unexpected
renderer exception has no report-specific recovery/fallback path.

The PDF also prints the generating user's email and role. This is current
provenance behavior, but the intended privacy policy for reports shared outside
the authenticated application should be explicit. In detailed findings,
`alert_status` selects `related_alerts[0]` when multiple alerts belong to one
finding, while the separate lifecycle section retains every alert record; do
not interpret that single detail-column value as an aggregate alert state.

The existing test checks a `%PDF-` header and minimum byte length, not page
count, metadata, extracted text, image rendering, font fallback, long content,
or visual layout. **The PDF was not rendered and visually inspected during
this audit.** Its simple content can support a basic mentor demonstration, but
it is not yet verified for print-scale readability and is not an adequate
evidence-linked integrated report.

## Authoritative source mapping for Phase 8.4

| Report content | Authoritative implementation to reuse |
| --- | --- |
| Observation IDs, timestamps, work areas, detected findings, assessment lineage, evidence availability | Existing Observation/DetectedHazard relationships and authenticated observation/detail/evidence contracts. Keep observation count distinct from finding-row count. |
| Latest valid finding score/status | `latest_assessment_result` in [`backend/app/assessment_queries.py`](../backend/app/assessment_queries.py); do not use the report's private `_latest_assessment` shortcut for classification. |
| Overall observation score/band/provisional/pending/incomplete/no-supported state | `overall_risk_summary` in `assessment_queries.py`; it selects the maximum valid latest completed finding score, uses existing risk-band policy, and preserves Pending/incomplete distinctions. |
| Finding frequency, work-area comparison, per-finding risk and alert metrics | `get_safety_analytics` / `summarize_violation_records` in [`backend/app/analytics.py`](../backend/app/analytics.py), with documented units from the Phase 8.3B contract. Apply the report window before aggregation. |
| Recurrence | `summarize_work_area_recurrence` / `get_work_area_recurrence` in `analytics.py`; same category/area and distinct-observation rules, same unknown-area exclusion and `[start,end)` observation-time window. |
| Individual alert lifecycle and unresolved count | Existing Alert rows and the status rules in [`backend/app/safety_cases.py`](../backend/app/safety_cases.py); unresolved individual alerts are `open` or `acknowledged`. Preserve historical alert bands/timestamps and review-required markers. |
| Unique safety cases and case lifecycle summary | Existing read-time safety-case grouping/service. One unique observation with at least one alert is one case. Use derived case status rules; a case with mixed closed children is not simply resolved. |
| Evidence | Existing authenticated image/evidence access helpers and availability metadata. Do not leak filesystem paths or copy private storage metadata into the PDF payload. |
| Decisions | Existing persisted decision snapshots, clearly labeled as recorded snapshots. Do not recalculate or change LangGraph/decision policy for report generation. |

Every section should name its unit and origin: observations, supported
finding rows, latest valid assessment results, individual alert rows, unique
safety cases, or distinct observation IDs in recurrence groups. Individual
alert counts and case counts overlap by design and must not be summed. A case's
derived lifecycle state must be shown separately from the observation risk
band. Finding/overall risk is heuristic and not a probability of injury or
accident. A Pending or provisional risk value is explicitly non-final.

## Proposed report experience

Keep one filterable report-generation flow and one server-side payload builder.
The default report should include the following, in this order:

1. **Executive Safety Summary:** report period, timezone, generation timestamp,
   observation count, supported finding-row count, latest assessment status
   counts, overall observation-risk distribution, and explicit limitations.
2. **Observation and Assessment Overview:** distinct observations; supported
   finding rows; per-finding latest valid score/band; overall observation
   score/band separately; Pending, incomplete and provisional counts; safety
   decision snapshots clearly identified as snapshots.
3. **Safety Cases and Alert Lifecycle:** unique observation-level cases,
   derived case status counts, case review-required count, individual alert
   totals by Open/Acknowledged/Resolved/Dismissed, unresolved individual alerts
   (Open + Acknowledged), and child-level lifecycle/timestamp detail where
   useful. Never call unresolved alerts “unresolved cases.”
4. **Zone Analytics:** finding-row frequency, distinct observations, valid
   latest finding assessments, observation-level risk distribution, work-area
   comparisons, and alert/case counts with units. Do not rank frequency as risk.
5. **Recurrence Analytics:** same supported category in same named area across
   at least two distinct observations; report window and unknown-area rule;
   no worker identity or accident-probability inference.
6. **Supporting Evidence:** observation ID, timestamp, work area, finding and
   assessment status, current overall risk/provisional marker, available
   original/annotated image indicators, and optional small embedded thumbnails
   only when requested and available. The default PDF may use compact evidence
   availability links/references rather than embedding every full image.
7. **Methodology and Limitations:** source modules, units, half-open time
   semantics, free-text area identity, heuristic-risk disclaimer, missing
   evidence/assessment handling, and no compliance/certification claims.

For the first implementation, keep realistic filters: report period (all
history or start/end), all or selected named work areas, and optionally include
unassigned observations. Do not add case-status/category filters until the
report service can apply them consistently to every related section. Optional
section toggles or an “include evidence thumbnails” checkbox can be considered
after payload size and PDF limits are measured. Preserve the existing endpoint
and parameters; add fields additively and do not silently redefine existing
field names.

If evidence thumbnails are enabled, define a deterministic cap and selection
order before implementation (for example: unresolved-case observations first,
then highest valid overall risk, then newest timestamp and observation ID).
Report eligible, included, omitted, and unavailable image counts. The exact
cap and ordering are a product decision to settle in 8.4B; never imply that a
small selected appendix is the complete evidence set.

## Recommended architecture and implementation sequence

### Keep

- Keep `reporting.py` as the read-only payload assembly/service boundary and
  `report_pdf.py` as a presentation-only renderer.
- Keep the existing route paths and auth dependency; preview and download must
  use identical applied filters and the same data payload.
- Keep existing analytics, assessment-query, safety-case, image, and risk
  classification helpers as the only authorities for their respective data.
- Keep existing non-certification wording and explain that these records are
  generated model-supported findings requiring qualified review.

### Extend/refactor

- Replace the all-observations load with scoped query services or a report
  assembler that applies validated observation-time/work-area filters in SQL,
  eager-loads only needed related data, and performs bounded/streamed detail
  assembly where possible. Maintain parity of counts and IDs. Avoid N+1 while
  limiting memory growth; do not add a duplicate scoring/analytics algorithm.
- Call Phase 8.1D `latest_assessment_result` and `overall_risk_summary` for
  validated finding and observation risk values. Add explicit `incomplete`,
  `pending`, and `provisional` fields/counts. Keep the existing risk field
  during compatibility transition, document its legacy semantics, and only
  deprecate it after frontend migration.
- Reuse `get_safety_analytics` for zone statistics and recurrence service for
  the exact report window. Reuse safety-case grouping rules for unique cases,
  case statuses, review-required and unresolved child-alert counts. Ensure
  each service receives the same filtered observation scope; do not infer
  global metrics from a page of detail rows.
- Rename `actionable_alerts` additively: introduce a clearly defined
  `individual_alert_count` (all child records) and `unresolved_alert_count`
  (Open + Acknowledged), retain the old key for an explicit deprecation period,
  and update UI labels. `resolved_alerts` remains a lifecycle-state count.
- Add evidence availability/reference fields via existing safe helpers. Never
  expose file-system paths. If embedding images, fetch through trusted local
  storage code, validate type/size, handle missing/corrupt files explicitly,
  and bound total image count and report bytes.
- Keep PDF rendering deterministic for a fixed payload and `generated_at`.
  Use a bundled/licensed Unicode font with predictable fallback, helper methods
  for headings/tables/page numbers, repeated table headings, ellipsis/wrapping
  rules, PDF title/author/subject metadata, and safe filenames. Add renderer
  error logging without logging sensitive report contents; return a sanitized
  HTTP 500 on rendering failures.
- Keep user-supplied values as text, constrain unusually long output fields,
  and ensure FPDF text APIs—not raw PDF markup—encode content. Avoid logging
  full report contents, emails, tokens, or evidence paths.
- Extend `SafetyReport` and API client types in lockstep with the additive JSON
  contract. The frontend preview should show the exact sections/units that the
  PDF will contain and distinguish alerts from cases and frequency from risk.

### Phase 8.4B — Authoritative report data contract

1. Add the typed, additive report schema for assessment completeness,
   observation risk, unique cases, case lifecycle, alert lifecycle, and evidence
   availability. Define count units and provenance in endpoint documentation.
2. Refactor `reporting.py` to apply the selected time/area scope before
   aggregation and reuse Phase 8.1D/8.2/8.3 authorities. Correct incomplete and
   “actionable alert” semantics without removing legacy response keys.
3. Add focused backend tests for distinct observations/findings, latest valid
   corrections, invalid/missing/Pending, provisional/all-Pending/no-supported,
   mixed alert/case statuses, review-required, date boundaries, area rules,
   recurrence denominator and compatibility keys.

### Phase 8.4C — PDF and preview integration

1. Update the existing Reports page/types to render metric units, current
   authoritative overall-risk states, safety cases versus child alerts, and
   the selected reporting period/generation time.
2. Improve the PDF renderer's section hierarchy, tables, repeated headers,
   page numbers, metadata, Unicode font behavior, empty states and long-row
   layout. Add evidence references and optionally bounded thumbnails; do not
   require external rendering services or new chart libraries.
3. Test PDF signature, parseability, metadata/text, page count, Unicode/fallback,
   missing/corrupt image handling, long tables and deterministic generation.
   Render isolated fixture reports to PNG and visually inspect A4 page scale;
   never use or mutate live database records for PDF inspection.

### Phase 8.4D — Connected verification and checkpoint

1. Verify live OpenAPI and authenticated preview/download against the current
   backend only if the environment is available; do not repeatedly restart or
   retry authentication. Use read-only filters and compare report results to
   source analytics/case APIs for the same time/area scope.
2. Check all roles permitted by current authentication, date/area filters,
   empty/large reports, download filename/error behavior, preview/PDF parity,
   mobile preview layout, and representative evidence availability.
3. Capture read-only before/after observation, assessment, alert lifecycle,
   and case snapshots. Run isolated backend, frontend build/lint/test, PDF
   render/visual inspection and diff checks. Record connected blockers
   separately from automated results.
4. Review and stage only Phase 8.4 code/tests/docs in a separately authorized
   checkpoint; exclude `.env`, databases, model weights, evidence, and unrelated
   `docs/figures/` assets.

## Regression and visual-inspection strategy

Build deterministic in-memory or disposable SQLite fixtures with multiple
findings per observation, multiple versions per finding, mixed risk/Pending/
incomplete rows, multiple alerts per observation, mixed case statuses, and
missing/corrupt evidence. Check exact IDs and denominators; use fixed report
timestamps for byte/content-stability tests. Verify unauthorized JSON/PDF
requests return 401 and valid authenticated exports share the same scope.
Exercise inverted/naive date bounds and selected-area validation. Include empty
and multi-page fixture data with very long and non-ASCII work-area/hazard text.

For visual inspection, generate a fixture report in an isolated test command,
save it only in a disposable temp directory, rasterize pages with a locally
available PDF renderer if present, inspect every page at A4 scale, and remove
only the known temporary outputs. Do not install an external service or render
from production records. If no local PDF rasterizer exists, document that as a
verification limitation rather than claiming visual review.

## Confirmed gaps and boundaries

1. Report risk uses legacy stored-band bucketing rather than valid-score
   classification and does not expose Phase 8.1D overall observation risk.
2. Pending summary omits missing/incomplete assessment states; invalid
   completed values are not separately surfaced.
3. `actionable_alerts` includes every alert lifecycle status, so the label is
   inaccurate. Cases are not counted or summarized separately.
4. No original/annotated evidence availability, preview, or PDF image exists;
   the UI's “preview recorded evidence” wording overstates current behavior.
5. The report does not expose correction lineage/review-required state or
   explain alert snapshots versus corrected current assessment.
6. The report loads all records/lineage in memory before filtering; it avoids
   N+1 but is unbounded and can become expensive for larger datasets.
7. PDF validity is unit-tested only by header/size; print layout, page breaks,
   metadata, fonts, Unicode, long values, and images have not been visually or
   structurally validated here.
8. No live data or authenticated preview/PDF was examined in this audit. These
   are source-confirmed implementation gaps, not claims about a particular
   runtime PDF appearance.

Additional source-verified details from the supplied audit package were
reconciled against this checkout: the reporting fixture contains a completed
score of 18 with stored band `Moderate`, while the canonical thresholds classify
18 as `Low`; preview and PDF are separate requests and can see different
records or generation times; one finding's `alert_status` field chooses the
first related alert even though the separate alert collection retains all
alerts; and the PDF currently includes the generator's email and role. The
existing safe image resolver is
[`get_observation_image_path`](../backend/app/image_storage.py), which enforces
the observation-derived storage key and root containment and should be reused
if image inclusion is added.

Phase 8.4A is an architecture audit only. Phase 8.4B implementation has not
started. Phase 8.3 connected browser/live-data sign-off remains outstanding
and must not be marked complete based on this report audit.
