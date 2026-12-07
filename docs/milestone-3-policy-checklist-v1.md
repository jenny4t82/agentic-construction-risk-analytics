# Milestone 3.1 — Policy Checklist v1

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

Date: 2026-11-18<br>
Branch: `revamp/milestone-2`<br>
Scope: authenticated, read-only checklist previews over persisted observations. No Compliance Agent orchestration, Insurance Agent, durable review decisions, or database schema changes.

> Catalog history: this document records the original v1 C001/C002 design. The v2 addendum records C003/C004. The current source catalog is `milestone3-policy-demo-v3` with C001–C012 and persisted compliance management; see the [current Milestone 3 implementation](./milestone-3-compliance-management.md). Earlier v1/v2 statements are retained as historical context.

## Purpose and limits

This checklist is a small explainable foundation for the mentor's Compliance Agent presentation. Its project-defined examples are not verified OSHA, Indian statutory, or other regulatory requirements. A result is not an accident probability, a risk score, an insurance eligibility decision, or a saved inspection sign-off. Risk assessment, safety decision, alert state, and checklist result remain separate.

The implementation is in [`backend/app/compliance.py`](../backend/app/compliance.py), with authenticated read-only routes in [`backend/app/main.py`](../backend/app/main.py). The pure evaluator performs no inference, network access, or writes. The browser page is [`frontend/src/components/PolicyChecklistPage.tsx`](../frontend/src/components/PolicyChecklistPage.tsx).

## Versioned policy catalog

Catalog version: `milestone3-policy-demo-v1`.

| Rule | Requirement | Evidence/evaluation | Live preview behavior |
|---|---|---|---|
| C001 — Helmet Requirement | Helmet required in designated work zones | Requires an exact supported finding pair: `missing_safety_helmet` and `no_helmet`, plus an explicit trusted area-to-rule applicability mapping. | No authoritative site policy mapping or persisted inspection source currently exists. Live results therefore remain `Needs Review`; absence of a helmet finding never means Pass. |
| C002 — PPE Kit Requirement | PPE kit required in designated work zones | Manual policy review. Required kit components are undefined. | `Needs Review` until components and applicable policy are defined. It is not shorthand for every supported PPE category. |

Both rules are marked non-operational in the catalog response: the catalog is preview-only and there is no connected source of authoritative site policy. More PPE rules may be drafted later, but are not active until definitions and applicability are explicitly approved.

## Result meanings and logic

- **Pass** — applicable requirement positively verified by sufficient evidence or an authorized human inspection. In v1, the pure evaluator permits a trusted synthetic `manual_inspection` fixture only when `authorized: true` and `helmet_present: true`; the HTTP API does not accept that field, so real API previews cannot claim Pass.
- **Violation** — an explicit missing-helmet finding is present and a supplied trusted evaluation context confirms that C001 applies to the named work area. The public API has no such context source, so it will not produce a live C001 Violation solely from image evidence.
- **Needs Review** — applicability, evidence, rule definition, or human confirmation is incomplete; conflicting image and positive inspection evidence also requires review.
- **Not Applicable** — a supplied trusted context explicitly maps the named area without that rule. It is distinct from Pass and is never counted as compliance.

An unknown, blank, or existing unknown-area placeholder (`unknown`, `unspecified`, `unassigned work area`) cannot establish applicability. Area matching trims outer whitespace and compares case-insensitively; it does not merge differently named zones. The public endpoint supplies no `site_context`, so applicability is unknown by design. A missing positive finding is not evidence of PPE presence. Unsupported rule IDs, altered catalog definitions, malformed events, invalid IDs, and invalid alert states fail with controlled validation errors.

Repeated copies of the same persisted `detected_hazard_id` in an input event are de-duplicated. Distinct persisted finding IDs remain distinct checklist references. `check_id` is a stable SHA-256-derived **preview identifier** scoped to policy version, observation, rule, and finding (or observation-level item); it is not a database ID or audit record. `checked_at` is generated for each response.

## Event lineage and evidence

The evaluator receives an event with:

```json
{
  "observation_id": "persisted observation ID",
  "observed_at": "timezone-aware timestamp",
  "work_area": "persisted work area or null",
  "findings": [
    {
      "detected_hazard_id": 123,
      "hazard_type": "missing_safety_helmet",
      "source_label": "no_helmet",
      "alerts": [{"alert_id": 456, "status": "open"}]
    }
  ],
  "evidence": {"original_available": true, "annotated_available": false}
}
```

The HTTP handler constructs this from persisted `Observation`, `DetectedHazardRecord`, and related `Alert` rows. Direct finding links and assessment-linked alerts are associated through existing IDs. Evidence references contain observation/finding/alert IDs and original/annotated availability only. The client cannot submit a filesystem path; image availability is checked using the existing observation-bound resolver, and the UI uses the existing authenticated image endpoint/viewer. No image bytes, base64, password, token, or arbitrary path appears in the checklist response.

## API contract

Both endpoints require the existing authenticated-user dependency. Read access does not grant Safety Officer/Admin actions.

### `GET /compliance/policies`

Returns the catalog entries with `rule_id`, name, requirement, related finding/model label where defined, required components, evaluation method, `policy_version`, and `operational: false`.

### `GET /compliance/observations/{observation_id}/checklist`

Returns a read-only preview:

```json
{
  "observation_id": "persisted ID",
  "observed_at": "timezone-aware timestamp",
  "policy_version": "milestone3-policy-demo-v1",
  "preview_only": true,
  "checked_at": "timezone-aware timestamp",
  "related_alerts": [{"alert_id": 456, "status": "open"}],
  "results": [{
    "check_id": "preview:<stable digest>",
    "observation_id": "persisted ID",
    "detected_hazard_id": 123,
    "rule_id": "C001",
    "policy_version": "milestone3-policy-demo-v1",
    "result": "Needs Review",
    "applicability": "unknown",
    "reason": "Explainable reason",
    "evidence_references": [],
    "checked_at": "timezone-aware timestamp",
    "review_required": true,
    "review_status": "required"
  }]
}
```

`detected_hazard_id` is null for an observation-level rule result. Responses use 401 for unauthenticated access, 404 for missing observations, 422 for malformed stored preview input, 503 when the database is not configured, and a sanitized 500 for query failures. The endpoint issues only reads and does not add, commit, update, or delete records. There is no migration.

## UI behavior

The authenticated shared navigation now includes **Policy Checklist**. Each expanded Safety Incident observation includes a link that opens `#compliance?observation_id=...`. The page can also look up a saved observation by ID, displays the versioned catalog and result rationale, maps findings/alerts back to their persisted IDs, shows image-availability metadata and the existing evidence viewer, and links back to the Safety Incident and to the related Safety Case when alert lineage exists.

The page labels results as previews, distinguishes applicability from result, shows review requirements, and has loading/error/empty states. It exposes no inspector sign-off, editing, persistence, bulk action, or compliance approval control. C001 and C002 are not presented as a regulatory verdict.

## Verification

`backend/tests/test_compliance.py` adds isolated pure-function and FastAPI tests for C001 violation conditions, unknown applicability, absence-of-detection behavior, synthetic authorized inspection, conflicting evidence, C002 incompleteness, Not Applicable, unknown/modified rules, malformed input, duplicate finding IDs, persisted lineage, safe evidence metadata, authentication, 404/503 handling, and no mutation of risk or alert lifecycle values.

Focused result: **18 tests passed** with `DATABASE_URL` and `TEST_DATABASE_URL` cleared. The application test import required the existing `.venv-yolo` environment; the general `.venv` is missing the report renderer dependency. Full backend result: **258 passed, 9 PostgreSQL integration tests skipped** because no disposable `TEST_DATABASE_URL` was configured. Frontend TypeScript/Vite production build passed. Final lint passed with the same five pre-existing warnings in App/AuthContext/Overview/ObservationHistory; the new page adds no warning. No integrated browser was shared, so interactive visual/keyboard checks remain outstanding. No real local/demo database was accessed, and no saved observations, alerts, assessments, images, accounts, model weights, scoring policy, or decision policy were modified.

## Mentor demonstration (synthetic only)

Use an isolated fixture, never a saved observation, to show C001:

1. Create an in-memory event with `observation_id: "demo-helmet-001"`, a named area `North Tower`, and one finding `{detected_hazard_id: 1, hazard_type: "missing_safety_helmet", source_label: "no_helmet"}`.
2. Supply test-only context `{ "rules_by_work_area": { "North Tower": ["C001"] } }` to `check_compliance`.
3. The deterministic result is `Violation`, with the persisted-style finding ID reference and a human-review flag. This context is synthetic and is not accepted by the production HTTP endpoint.
4. Remove the applicability context or use an unknown area; the result becomes `Needs Review`. Remove the missing-helmet finding; the result remains `Needs Review` unless an authorized positive manual-inspection fixture is explicitly supplied.

## Limitations and next work

- No authoritative site policy/zone applicability source exists; consequently live C001 previews remain Needs Review.
- PPE Kit components are undefined; C002 remains Needs Review.
- Human review is neither recorded nor auditable; preview IDs are not durable check records.
- No checklist history, approval workflow, role-based reviewer action, policy administration, worker identity, project identity, or insurance relationship is implemented.
- Phase 9A validation caveats remain: detector coverage/performance and scoring-policy validity require separate evidence and expert review.

Milestone 3.2 should first establish approved per-site rule definitions and designated-area applicability, then define a persisted, authenticated human review/audit workflow before building the broader Compliance Agent. Insurance Agent functionality remains separate and deferred.

## Manual browser verification

When an authenticated browser session is available: open an existing observation in Safety Incidents and select **Open checklist for this observation**; confirm the hash deep link fills the observation ID; verify C001/C002 are labeled preview-only and default to Needs Review with current lack of authoritative policy context; compare observation/finding/alert IDs to the source detail; test original/annotated viewer behavior and links back to Safety Incidents/Safety Cases; try an unknown observation ID; use keyboard-only navigation and browser Back/Forward; inspect mobile/tablet widths. Do not submit or persist a review, and do not interpret a preview as a regulatory verdict.

## Catalog expansion addendum (v2)

The v2 catalog version was `milestone3-policy-demo-v2`. Existing C001 and C002 identifiers and their evaluation behavior were retained. The v2 catalog added:

| Rule | Persisted hazard type | Explicit normalized detector label | Positive evidence supported by the pure evaluator |
|---|---|---|---|
| C003 — Safety Vest Requirement | `missing_safety_vest` | `no_vest` | An authorized, explicit `safety_vest_present: true` inspection fixture |
| C004 — Face Mask Requirement | `missing_protective_mask` | `no_mask` | An authorized, explicit `face_mask_present: true` inspection fixture |

The mapping is grounded in `backend/app/detector.py` and `backend/app/risk_agent.py`. This addendum describes the earlier read-only state; the current implementation is documented in [Milestone 3 Compliance Management](./milestone-3-compliance-management.md). All catalog entries remain project examples and not verified legal requirements.

## Full-stack compliance management update (v3)

The current catalog version is `milestone3-policy-demo-v3`, retaining C001–C004 and adding C005–C012. Only C001/C003/C004 have explicit configured detector-negative classes; C002 and C005–C012 require component, human, or document review. Verified work-area applicability, append-only configuration revisions, saved evaluation snapshots, separate human-review history, role-gated APIs, and the integrated Policy Checklist management panels are described in [`docs/milestone-3-compliance-management.md`](./milestone-3-compliance-management.md). Alembic revision `0004_compliance_management` is additive but was not applied to any database. PostgreSQL migration and persistence integration remain unverified because no disposable test URL is configured.
