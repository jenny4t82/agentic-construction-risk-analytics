# Milestone 3 Insurance Persistence and API

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

Status: backend persistence and Stage 1/2 integrity implemented locally. The chain
through `0006_insurance_integrity` is verified in a separate disposable Insurance
PostgreSQL container only. No application database or completed Compliance test
container was migrated. Deployment status elsewhere is not assumed.

## Data model

Migration `0005_insurance_persistence` follows `0004_compliance_management` and adds four tables:

| Table | Purpose and identifiers |
|---|---|
| `insurance_incident_drafts` | Editable incident draft keyed by a caller-supplied `incident_id`; optional FK to an existing `observation_id`; explicit timestamp, attributed severity statements, financial inputs, owner/editor and current revision. |
| `insurance_incident_draft_revisions` | Append-only snapshot for each accepted draft revision. Unique incident/revision and actor/idempotency-key constraints preserve retries and history. |
| `insurance_assessment_snapshots` | Immutable report snapshot keyed by UUID `assessment_id`, linked to the draft `incident_id`, optional observation and optional saved compliance evaluation. Stores per-incident version, rule/schema versions, exact JSON input/report snapshots, source references, creator and idempotency fingerprint. |
| `insurance_human_reviews` | Append-only review history keyed by `review_id`, linked to an assessment and reviewer. Permitted decisions are only `reviewed` and `more_information_required`; neither means claim approval or denial. |

The distinct identifiers are intentional: `incident_id` is the insurance draft key, `observation_id` is an existing safety observation, `assessment_id` is one immutable insurance report snapshot, and `review_id` identifies one human review action. Alerts are derived from the selected observation in the existing preview assembler and retained as source references; no duplicate alert or safety-case rows are created. Evidence remains references/availability metadata, never image bytes or filesystem paths.

Severity statements are stored as explicitly attributed, unverified user inputs. Financial values are stored as decimal strings with currency, source and `recorded`/`hypothetical` basis. Missing values remain null. At save time the existing `insurance_service` reuses the current read-only observation assembler or unlinked draft assembler and the existing `insurance_agent.generate_report()` rules. Saved compliance results and reviews are copied into the report snapshot as source evidence; they are not re-evaluated or changed.

## API

All endpoints require the existing Safety Officer/Admin authorization. A draft is readable/updatable by its creator or an Admin. The endpoints require a configured database and return 503 when persistence is unavailable.

| Method and path | Behavior |
|---|---|
| `POST /insurance/incidents` | Create a draft and its first revision. Body includes a distinct `incident_id`, optional existing `observation_id`, optional timezone-aware incident time, explicit severity statements, financial inputs and an idempotency key. Returns 201. |
| `PUT /insurance/incidents/{incident_id}/draft` | Replace current draft inputs only when `expected_revision` matches. Appends a revision; retries with the same key and identical fingerprint return the original revision. Stale revisions or key reuse with different content return 409. |
| `GET /insurance/incidents/{incident_id}` | Read the current authorized draft. |
| `GET /insurance/incidents/{incident_id}/draft-revisions` | Read ordered immutable draft history. |
| `POST /insurance/incidents/{incident_id}/assessments` | Explicitly build and persist a versioned report snapshot for `expected_draft_revision`. Idempotency prevents duplicate snapshots on retry. This does not change the draft or any safety/compliance source record. |
| `GET /insurance/incidents/{incident_id}/assessments` | Read ordered assessment/report history with review history. |
| `GET /insurance/assessments/{assessment_id}` | Read one immutable assessment snapshot and its review history. |
| `POST /insurance/assessments/{assessment_id}/reviews` | Append a separate review action with note and optional evidence reference. Idempotency returns the original review for an exact retry. The API rejects claim approval/denial decisions. |
| `GET /insurance/assessments/{assessment_id}/reviews` | Read ordered append-only review history. |

The existing `POST /insurance/observations/{observation_id}/preview` remains non-persistent and unchanged. Preview is not a saved assessment. Assessment/report snapshots mark persistence and retain provenance, evidence references, alert/case context and the latest linked compliance evaluation ID when one exists.

## Safety and compatibility

### Stage 2: persistence integrity

0004 and 0005 remain unchanged. Since 0005's deployment status cannot be established
globally, forward revision `0006_insurance_integrity` adds:

- A unique Compliance `(evaluation_id, observation_id)` target and matching
  Insurance composite FK. A nullable evaluation remains valid; a supplied
  evaluation requires its matching non-null observation.
- Non-null assessment `draft_revision_number` and a composite incident/revision
  FK. Backfill populates only the new column from original input JSON. Missing,
  invalid or dangling legacy provenance aborts the transactional migration rather
  than guessing or deleting history.
- An assessment INSERT trigger requiring the exact referenced revision input.
- UPDATE/DELETE and TRUNCATE rejection triggers on assessment snapshots, draft
  revisions and Insurance reviews. INSERT remains allowed. Privileged owners can
  still disable/drop triggers with DDL; this is an operational trust boundary.

0006 downgrade retains all rows and original JSON, removing only new enforcement
and derived metadata. Existing 0005's table-dropping downgrade is unchanged. The
updated Insurance persistence API requires 0006 before enabling persistence.

Draft updates recheck actor/key/fingerprint after the incident row lock, allowing
identical concurrent retries to return the original successful revision. Existing
assessment version locks and review uniqueness/retry handling remain in place.
Assessment assembly uses a separate read-only PostgreSQL REPEATABLE READ
transaction because authentication has already opened the writer transaction.
All source queries share one snapshot: later Compliance reviews appear only in a
new assessment. This does not pin external image/document bytes or guarantee the
latest source at writer commit; references/availability remain capture-time data.

The guard retains its default Compliance target. Its explicit Insurance opt-in
permits only `safesite_insurance_test`, role `safesite_insurance_test_runner`, and
`127.0.0.1:55440`, rejecting Compliance/application targets. Role checks include
replication and bypass-RLS privileges. Run the Insurance-specific
`backend/tests/run_insurance_postgres_verification.py`: it checks full container
identity, labels, anonymous storage, SCRAM TCP authentication, empty schema,
ownership, role privileges and TCP/container identity before migration. Passwords
remain in process memory/SQL stdin. No application .env is loaded; the guard may
read configured application URLs for comparison only. An explicit resume accepts
only a reverified empty Insurance container; populated targets are never reset.

Verification: 13 PostgreSQL tests passed on PostgreSQL 16.16, including actual
constraints, history mutation rejection, concurrent writes/retries, consistent
Compliance source reads, and 0006→0005→0006 with unchanged snapshots. A broader
206-test in-memory backend run passed with no failures or skips.

Retained disposable database: `safesite_insurance_test`; container:
`safesite-insurance-pgtest-20261129-113638-b513f2`; full ID:
`d9321dee064c0008de87fac6714a4f67a275aa1eddea696866cd7fd434b60679`.

### Stage 1: assessment-time Compliance interpretation

Insurance now shares the canonical saved-review decoder and effective-outcome
calculation with the Compliance API. Supported automatic PPE results retain their
original snapshot and raw review history, alongside decoded inspection history,
the latest review, verified applicability context, and the effective three-state
outcome. Legacy policy versions remain untranslated (`effective_outcome: null`);
their original results and reviews remain available. Missing evaluations remain
explicitly unavailable. No Compliance record is updated by this assembly.

Saved Insurance reports freeze this interpretation, the exact evaluation ID,
review identities/timestamps/evidence, and assessment-time provenance. Later
Compliance reviews require a new assessment to appear in an Insurance report;
retrieval and exact idempotent retries retain the earlier snapshot.

The assembler validates an explicitly selected evaluation against its observation.
Assessment saving independently checks both the database evaluation/observation
relationship and the assembled snapshot observation before inserting a snapshot.
The default source remains the latest saved evaluation; no new API selection or
frontend persistence workflow is introduced in this stage.

The independent 0005 foreign keys initially left observation/evaluation agreement
unenforced. Stage 2's forward migration and source-read transaction above address
that gap without editing 0004/0005 or rewriting saved Compliance decisions.

- No injury, person identity, medical cost, liability, coverage, or claim outcome is inferred from a PPE finding, risk score, alert or compliance result.
- Missing/conflicting injury evidence and partial/missing financial inputs remain review-required under the existing versioned rules.
- Decimal amounts remain exact strings in API JSON and snapshots.
- The assessment save endpoint locks the draft while allocating its next per-incident version and checks the expected draft revision.
- Draft and assessment writes are tied to authenticated users; unauthorized roles and non-owner draft access are rejected.
- Source observations, hazards, assessments, alerts, evidence, compliance evaluations and compliance reviews are only read by the save path. The save path adds insurance rows only.
- The migration is additive and has a reverse downgrade, but downgrade would remove insurance tables and their data. It must only be tested against the guarded disposable PostgreSQL database, never an application database.
- The initial 0005 increment had static/SQLite coverage only; Stage 2 PostgreSQL verification above supersedes that limitation for the new disposable Insurance environment.

## Verification and next steps

Synthetic in-memory tests cover draft ownership, create/update revision history, idempotency, exact money strings, partial exposure, saved-compliance linkage without recalculation, evidence/alert provenance, immutable report snapshots, review append-only behavior, invalid costs and unauthorized access. Static migration tests check the revision chain, table identifiers, FKs and idempotency/version constraints. Existing insurance preview and domain tests are also run with database URLs cleared.

Use only the Insurance-specific guarded runner for PostgreSQL verification;
confirm `current_database()` is exactly `safesite_insurance_test`. Never upgrade or
reset the populated Compliance test container. Frontend persistence and browser
save/review verification remain Stage 3 work. Application migration requires a
separately reviewed rollout and legacy-data preflight.
