# Phase 8.4B — Canonical Reporting Data and API

Date: 2026-11-14

Branch: `revamp/milestone-2`
Scope: backward-compatible backend report-data extensions; no PDF or Reports UI redesign.

## Contract and compatibility

`GET /reports/work-areas`, `GET /reports/safety`, and `GET /reports/safety.pdf` retain their existing authentication, filters, legacy response fields, and half-open observation-time window (`start` inclusive, `end` exclusive). JSON preview and PDF continue to use the same `get_safety_report()` → `summarize_report()` assembly. They are separate requests, so they are not a transactionally consistent snapshot and may have different generation times or source records.

The existing `risk_distribution` remains the legacy analytics distribution based on stored finding labels. New clients should use `validated_finding_risk_distribution` and `assessment_status_counts` for valid latest per-finding assessments, and `overall_observation_risk` for one authoritative summary per selected observation. Thus an inconsistent stored score/band remains visible only in the explicitly named legacy field; e.g. score 18 stored as Moderate is reported as canonical Low in validated fields.

## New payload groups

- `summary`: explicit `individual_alert_count`, `unresolved_individual_alert_count`, `safety_case_count`, `unresolved_safety_case_count`, `incomplete_assessments`, `missing_assessments`, and `provisional_observations`. Legacy `actionable_alerts` is retained unchanged and still counts every individual alert regardless of lifecycle state.
- `findings`: latest assessment ID/version, validated status/score/band, and `related_alerts` with every related alert ID, lifecycle state/timestamps, historical alert band, and correction review marker. Legacy `alert_status` remains the first related alert's status for compatibility; it is not a complete lifecycle representation.
- `assessment_status_counts` and `validated_finding_risk_distribution`: counts use supported finding rows and their latest effective assessment. Scores and bands come from `latest_assessment_result()`; invalid, pending, missing, or incomplete values do not produce a fabricated numeric score or risk band.
- `overall_observation_risk`: `observation_count`, per-observation status/band distribution, and provisional count. Values use `overall_risk_summary()` and include selected observations even when they have no supported findings; those are classified as `no_supported_findings`, not safe. Pending and incomplete states remain distinct.
- `safety_cases`: read-time grouping by observation ID with one or more unique persisted alert IDs. Includes case identifier, derived `case_status`, child alert IDs/counts, unresolved child alert count, and review-required indicator. `case_status()` is authoritative: any Open child makes the case Open; otherwise any Acknowledged makes it Acknowledged; all Resolved yields Resolved; all Dismissed yields Dismissed; other closed mixtures are `mixed_closed`. Open and Acknowledged alerts are unresolved. Case counts are not alert counts and risk band is not case status.
- `alerts` and `findings.related_alerts`: unique alert IDs and all lifecycle timestamps. A correction/reconciliation review marker is read from existing observation metadata; no alert is rewritten or changed.
- `observation_references` and `evidence_summary`: observation ID, timestamp, normalized display work area, authoritative overall risk, and booleans for original/annotated file availability. The report does not return paths or image bytes. Evidence availability uses the existing observation-bound `get_observation_image_path()` resolver.
- `zone_analytics`: the existing `summarize_violation_records()` definitions, explicitly separating supported finding rows, distinct observations, valid latest assessments, pending/incomplete assessments, the legacy finding-level distribution, overall observation-risk distribution, provisional observations, individual alerts and unique safety cases. Per-area metrics retain those units. Frequency rankings are not risk rankings.
- `recurrence_analytics`: the existing `summarize_work_area_recurrence()` results, including named work-area/category groups, distinct observation IDs, repeat marker/threshold, window, and observation references. It is informational frequency, not risk severity or worker identification. The legacy repeated-only `recurrence` remains unchanged.

All additions are JSON-compatible metadata; no image payloads or new persisted safety-case records are created. Alert rows are deduplicated by persisted alert ID before aggregate counts and case grouping. Work-area and date filters are applied to observations before all report metrics, and output ordering is deterministic for identical records and an explicitly supplied `generated_at`.

## Implementation and query behavior

The report builder reuses `latest_assessment_result()`, `overall_risk_summary()`, `summarize_violation_records()`, `summarize_work_area_recurrence()`, and `case_status()`. It does not implement risk scoring or recurrence independently. Existing eager `selectinload` relationships load hazards, assessments, finding alerts, and observation alerts without per-row lazy-load queries. The established report architecture still loads the observation cohort and applies date/work-area filtering in memory; bounded SQL pagination and a transaction-level consistent snapshot remain possible Phase 8.4C improvements if report sizes require them.

JSON and PDF remain authenticated by the existing report route dependency. The PDF renderer is intentionally unchanged and continues to consume the canonical payload; it does not yet render every new field. Phase 8.4C should choose which new sections to present and use the same report assembly, rather than adding PDF-specific metric calculations. A single-request preview/download flow or explicit report snapshot could be considered if cross-request snapshot consistency becomes a product requirement.

## Regression evidence

Focused in-memory tests cover canonical Low for score 18 with stored Moderate, latest-version selection, invalid score handling, pending/incomplete/missing/no-supported-finding states, provisional overall risk, deduplicated findings/alerts/cases, mixed closed lifecycle states, review-required reconciliation metadata, distinct-observation recurrence, empty/filter/date cases, backward-compatible response fields, authentication, and PDF response validity. No live records were written.

Validation on 2026-11-14: full isolated backend suite **231 passed, 9 skipped** (PostgreSQL integration cases were skipped because no disposable test database was configured); frontend TypeScript/Vite build passed; frontend lint passed with five existing warnings in unchanged files; focused reporting, zone, and recurrence tests passed; `git diff --check` passed. Browser-based PDF visual review was not part of this backend API phase. Phase 8.3 connected/live-data sign-off remains outstanding and must not be inferred from these checks.

## Phase 8.4C notes

- Keep the existing Reports page, route names, legacy payload keys, PDF content type/download handling, and half-open date filters working.
- Design a stable, mentor-readable presentation that labels count units and separates frequency, validated finding risk, overall observation risk, provisional states, safety-case lifecycle, and individual alert lifecycle.
- Clearly explain heuristic risk and recurrence limitations; do not claim compliance, accident probability, or worker identity.
- Decide whether the PDF should include bounded selected evidence; if so, reuse the secure image resolver, handle missing files without failing the report, and test image/page-break behavior with disposable fixtures.
- Add deterministic PDF metadata, page numbers/table handling, filename and error tests as applicable; render and visually inspect representative, empty, and multi-page PDFs before sign-off.
