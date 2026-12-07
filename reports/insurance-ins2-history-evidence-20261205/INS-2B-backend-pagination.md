# INS-2B — Simple backend history pagination

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

Date: 2026-12-05. Completed INS-2B only. Frontend integration and evidence changes remain unimplemented and require separate approval.

## 1. Scope and files

| File | Change |
| --- | --- |
| [main.py](../../backend/app/main.py) | Add optional `limit`/`before` to `list_insurance_draft_revisions` and `list_insurance_assessments`. Preserve legacy branches; paginated assessments use a column projection plus grouped review counts. |
| [test_insurance_history_pagination.py](../../backend/tests/test_insurance_history_pagination.py) | Ten focused tests using the inspected existing in-memory fixture; includes SQL capture, compatibility, authorization, append/refresh and immutable detail checks. |
| This report | Implementation, verification and preservation record. |

No other application/test/model/frontend/configuration file was intentionally changed. Existing [INS-2A](./INS-2A-preflight.md), [INS-0](../insurance-ins0-integrity-20261205/implementation-report.md) and [INS-1](../insurance-ins1-workspace-20261205/implementation-report.md) reports were inspected and retained, not rewritten to imply their original proposals were approved.

## 2. API behavior before and after

Both GET routes:

- `/insurance/incidents/{incident_id}/draft-revisions`
- `/insurance/incidents/{incident_id}/assessments`

| Request | Before | After |
| --- | --- | --- |
| No page parameters | Complete ascending collection, `{items, total}`; assessments include full snapshots/source references/reviews | **Unchanged**, including ascending order and all existing payload fields |
| `?limit=20` | Undeclared parameter did not paginate | Latest 20 maximum, descending, `{items, limit, has_more, next_before}` |
| `?before=6` | Undeclared parameter did not paginate | Keys strictly below 6, descending, default limit 20 |
| `?limit=20&before=6` | Undeclared parameters did not paginate | Same older traversal with explicit page size |

Either parameter opts in. Omitting both deliberately means legacy mode, not a bounded default request. For a new initial page, callers should send `limit=20`. If only `before` is supplied, page size defaults to 20. `limit` must be an integer 1–100; `before` must be a positive integer at most 2147483647, matching the PostgreSQL Integer revision/version domain. Empty, fractional noninteger, negative, zero or nonnumeric values fail validation with 422; out-of-range values also fail. A positive boundary need not identify an actual row; it is a strict numeric bound on this authorized parent's records.

`has_more` comes from the extra fetched row; `next_before` is the last **returned** record key only when more records exist, otherwise null. Empty pages are successful and contain `items: []`, effective limit, false and null. No paginated response contains `total`, offset, signed cursor or anchor metadata.

### Examples

Initial revisions request: `GET /insurance/incidents/INC-42/draft-revisions?limit=20`.

For revisions 1–25, it returns existing revision payloads for 25 through 6:

```json
{
  "items": ["existing revision payloads for revision_number 25 through 6"],
  "limit": 20,
  "has_more": true,
  "next_before": 6
}
```

The string in `items` above is an abbreviated illustration, not the wire item type: actual items retain `draft_revision_id`, `incident_id`, `revision_number`, `mutation_type`, `actor_user_id`, `idempotency_key`, `draft_snapshot`, and `created_at` from `_insurance_revision_payload` unchanged.

Next request: `GET /insurance/incidents/INC-42/draft-revisions?limit=20&before=6`; returns revisions 5–1, `has_more: false`, `next_before: null`.

Assessment request: `GET /insurance/incidents/INC-42/assessments?limit=1` (illustrative valid summary response when only one assessment exists):

```json
{
  "items": [{
    "assessment_id": "ad653e82-7944-4967-83ef-e488cfb7c8d1",
    "incident_id": "INC-42",
    "assessment_version": 1,
    "draft_revision_number": 1,
    "observation_id": null,
    "compliance_evaluation_id": null,
    "report_schema_version": "insurance-incident-report-v1",
    "severity_rule_version": "insurance-severity-v1",
    "exposure_rule_version": "insurance-exposure-v1",
    "created_by_user_id": "officer-42",
    "created_at": "2026-12-05T09:00:00Z",
    "review_count": 2
  }],
  "limit": 1,
  "has_more": false,
  "next_before": null
}
```

Schema/rule fields come from the stored model, not new constants or regenerated snapshots. No `input_snapshot`, `report_snapshot`, `source_references`, `review_history` or `latest_review` appears in summaries. GET `/insurance/assessments/{assessment_id}` still retrieves the complete immutable historical assessment with complete ascending `review_history`. GET `/insurance/assessments/{assessment_id}/reviews` still returns all reviews with `{items, total}`. No review route or write behavior changed.

## 3. Queries and indexes

Revision paging retains parent equality, optionally adds `revision_number < before`, orders `revision_number DESC`, then applies SQL `LIMIT limit+1`. Existing `_insurance_revision_payload` serializes at most the requested limit. The Python slice only removes the bounded lookahead row; it is not pagination of a fully loaded history.

Assessment paging selects only eleven scalar columns from `InsuranceAssessmentSnapshot`: identifiers, version/draft revision, provenance IDs, schema/rule IDs, creator and timestamp. It filters the incident, applies optional `assessment_version < before`, orders DESC and uses SQL `LIMIT limit+1`. Large JSON fields are absent from the SQL projection as well as the response. UUID values are serialized consistently with existing detail helpers.

For the returned page only (excluding lookahead), one `GROUP BY assessment_id` query counts `InsuranceHumanReview.review_id` using `assessment_id IN (page IDs)`. Missing groups become explicit zero. An empty page skips that query. There is no N+1 and no history-wide COUNT; review-count aggregation still processes the selected assessments' reviews, as required. Legacy full-list queries remain unchanged.

Inspected existing [db_models.py](../../backend/app/db_models.py) and [0005](../../alembic/versions/0005_insurance_persistence.py): `uq_insurance_draft_revision` covers `(incident_id, revision_number)` and `uq_insurance_assessment_version` covers `(incident_id, assessment_version)`. These unique ordered keys support parent equality and numeric traversal; the review FK already has an assessment index. No necessary missing index was identified for this phase. No model/index/migration was created or edited, no EXPLAIN or database inventory was run, and deployed index existence was not dynamically verified.

## 4. Compatibility and authorization

Inspected current consumers, not only earlier reports: [client.ts](../../frontend/src/api/client.ts), `fetchInsuranceDraftRevisions`/`fetchInsuranceAssessments`; [InsuranceIncidentWorkspace.tsx](../../frontend/src/components/InsuranceIncidentWorkspace.tsx), initial load/reload/save refresh; [ConsolidatedReportingPage.tsx](../../frontend/src/components/ConsolidatedReportingPage.tsx), assessment selection; [drivers.py](../../backend/tests/integration_harness/drivers.py), named history steps; persistence/analytics/reporting tests and live verification runners. Existing consumers omit page parameters and therefore retain their full data/order/total contract. No frontend caller or type was changed.

`require_safety_manager`, `get_current_user`, `_ensure_insurance_draft_access` and the existing parent lookup execute before either query branch. The incident creator or Admin remains required; ordinary `user` is still denied. Both paginated queries constrain the authorized incident in addition to `before`. Review counts operate only on IDs from that parent-scoped page. `before` confers no permission.

Unchanged errors include absent incident 404, role/nonowner 403, missing credentials 401 and database-not-configured 503. Existing direct assessment authorization and review parent traversal remain unchanged. Tests exercise owner, nonowner Safety Officer, ordinary user, Admin, missing credentials, unknown parents, separate authorized incidents and direct-ID detail/review denial.

## 5. Verification and safety

Read [test_insurance_persistence.py](../../backend/tests/test_insurance_persistence.py) imports, setup and teardown before executing: it clears both DATABASE_URL/TEST_DATABASE_URL **before application import**, uses `create_engine('sqlite://', StaticPool)`, creates metadata in memory, overrides database/auth dependencies, writes only synthetic fixtures and disposes the engine afterward. [test_insurance_analytics.py](../../backend/tests/test_insurance_analytics.py) reuses that fixture and clears URLs; [test_insurance_agent.py](../../backend/tests/test_insurance_agent.py) uses standalone pure domain/Decimal objects. Inspected the lazy [database.py](../../backend/app/database.py) environment/engine behavior. No environment file or credentials were printed or edited. New tests reuse fixture methods rather than inheriting and rerunning all fixture test methods.

Configured the existing interpreter through environment tools; installed nothing. Commands from repository root:

```powershell
& '.venv-yolo/Scripts/python.exe' -B -m unittest backend.tests.test_insurance_history_pagination -v
& '.venv-yolo/Scripts/python.exe' -B -m unittest backend.tests.test_insurance_persistence backend.tests.test_insurance_analytics backend.tests.test_insurance_agent -v
```

| Check | Result |
| --- | --- |
| Focused new tests | **10 passed** |
| Existing persistence/analytics/domain tests | **49 passed** |
| Total | **59 passed**, no failures |
| Editor diagnostics for both changed Python files | No errors found |
| `git diff --check -- backend/app/main.py` | Passed; only Git's existing LF/CRLF conversion notice |

New coverage includes legacy shapes/full nested snapshots, newest-first pages, strict older boundaries/no duplicates, repeated fetch, newly appended records versus refresh, default 20 through before-only requests, maximum/minimum validation, invalid boundaries, empty assessment/history tails, exact boundary exhaustion, complete historical detail/reviews, summary fields/counts and role/ownership checks.

SQLAlchemy execution capture verifies actual SQL LIMIT with the correct lookahead bound (3 for limit 2, 2 for limit 1), omitted large JSON columns and exactly one grouped review-count query with only returned-page IDs. SQLite renders its dialect's `LIMIT ? OFFSET ?` with zero offset internally; the application uses `.limit()` only, never `.offset()`, an offset query parameter or offset-based traversal.

Skipped PostgreSQL integration/integrity suites, all existing Insurance browser/API/PostgreSQL runners, broad discovery, migration execution and frontend builds/browser checks. Their protected-database writes/service operations or unrelated frontend outputs are not authorized. No connection or command targeted `safesite_local`, `safesite_demo`, `safesite_restore_test`, `safesite_compliance_test` or `safesite_insurance_test`. Only disposable in-memory SQLite was used. These tests do not establish live PostgreSQL constraints, trigger enforcement, lock behavior, query plans or deployed performance.

## 6. Why simpler than INS-2A / known limits

The user's simplified INS-2B decisions supersede the earlier design proposal. This implementation uses ordinary validated numeric boundaries, existing unique sequential revision/version numbers and one lookahead row. It deliberately has **no** signed/opaque cursor, anchored count, materialized membership, history-wide count, latest-review metadata, review pagination, review lock/ID change, new concurrency protocol or new migration.

- New higher-numbered revisions/versions do not shift older strict-boundary pages; refresh includes new records. No cross-request snapshot or anchored total is promised.
- Complete reviews remain intentionally unbounded on selected detail and the review endpoint; no concurrent review-pagination guarantee is claimed.
- Legacy history endpoints remain unbounded by design until callers explicitly adopt pagination. Existing INS-1 functionality is preserved, not automatically accelerated before frontend integration.
- Revision snapshots remain full existing payloads; page bounds limit record count, not bytes. Review counts may grow in cost with reviews for the selected page.
- Count/detail state can change between requests as new reviews append; snapshots themselves are not rewritten.
- Existing GET return annotations remain dictionaries; no new strongly typed response schema was introduced for the union of legacy/page contracts.

## 7. Git preservation and stop boundary

Initial branch: `milestone-3/compliance-agent`; HEAD: `ae21cf62396a8f5ba7a1a2454913cccc13f6cb81`. Complete initial status was recorded in the tool transcript: 38 pre-existing modified tracked files and extensive untracked Insurance/Compliance/reporting/frontend/test work. No repository `AGENTS.md` was found in the hidden-file search; previously inspected ancestor instructions remained absent. The existing Python fact-grounded coding skill was followed using source, SQL capture, tests and diagnostics.

Before edits, relevant tracked/untracked backend/frontend/migration/document files and INS-0/INS-1/INS-2A reports were SHA-256 inventoried. After tests, the only changed existing content in that inventory was [main.py](../../backend/app/main.py); the new focused test was the only added content before this report. In particular, INS-0 arithmetic/serialization/tests, frontend, models, migrations and previous reports matched baseline hashes. This is a targeted inventory, not an assertion that unrelated ignored files were exhaustively hashed.

Final status/branch/HEAD and hash inventory were rechecked after creating the report. Intended task delta: one existing file changed and exactly two new files (test and this report). No existing status entry was removed. No reset, clean, stash, branch switch, rebase, staging, commit or push occurred. No protected database, stored historical assessment or configuration was touched. Stop here for user review and explicit approval before any INS-2C or INS-2D work.
