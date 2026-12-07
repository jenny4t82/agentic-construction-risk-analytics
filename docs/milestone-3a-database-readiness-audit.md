# Milestone 3A — Database Readiness Audit

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

Audit date: 2026-12-05 (Asia/Kolkata). Inspection only; no migration or seed authorization is implied.

## 1. Executive summary

**Blocked — NOT READY for demo-data insertion.** A fresh database-enforced read-only inspection established that the existing `safesite_local` database runs PostgreSQL **18.6**, is at **0004_compliance_management**, and has none of the four Insurance persistence tables. Repository migrations 0005/0006 are present but are not installed on this target.

**Blocked — operational authorization mismatch.** The requested Safety Officer can configure applicability but cannot verify it: the backend requires Admin and the frontend hides verification from officers. The previous seed proposal's separate Admin step conflicts with the clarified single-officer workflow. This report proposes a narrowly scoped change for separate review; implements nothing.

**Verified — configuration paths differ.** The local launcher and local migration script explicitly normalize the database name to `safesite_local`; generic application/Alembic resolution uses the raw environment value. The privately inspected root configuration does not resolve directly to that exact database name. No raw URL or sensitive text is reproduced. Configuration must be resolved before execution.

**Likely — an in-place upgrade is structurally appropriate**, because 0005 creates new tables and 0006 adds integrity enforcement rather than deleting current Safety/Compliance rows. Preservation under actual locks, permissions and operational failure remains **Unknown** until an authorized backup/recovery check and controlled migration rehearsal. Existing migration files alone do not establish readiness.

## 2. Scope and read-only safety statement

Classifications throughout: **Verified** = observed source or safe SELECT evidence; **Likely** = supported inference; **Unknown** = insufficient execution evidence; **Blocked** = concrete unmet prerequisite. Source verification is not a claim of passing tests or live UI behavior.

Read the current migrations, database resolution, authorization, observation persistence/storage paths, relevant test definitions, and the existing [demo-data plan](./milestone-3-demo-data-plan.md). Historical [acceptance audit](./milestone-3-acceptance-audit.md) and implementation reports are contextual evidence, not fresh execution proof.

Live access was confined to **safesite_local**, with PostgreSQL `default_transaction_read_only=on` supplied at connection startup, client read-only transaction mode, repeatable-read isolation, statement/lock timeouts, and SELECT statements only. The first SELECT asserted the actual database identity and read-only status. The connection was rolled back and closed. No other database was contacted. No API mutations, service persistence calls, migration commands, backups, schema changes, test execution, images, dependencies, account changes or configuration changes were performed.

Previously exposed sensitive configuration must be treated as potentially compromised. Its value was not repeated; rotation or repair was not attempted. An authorized configuration/security follow-up is separate from this audit.

## 3. Repository and Git baseline

**Verified:** branch `milestone-3/compliance-agent`; HEAD `ae21cf62396a8f5ba7a1a2454913cccc13f6cb81`. Initial full porcelain status had **976 entries**, including **38 modified tracked paths** and extensive untracked prior work. Staged diff was empty. This report did not exist. No applicable AGENTS.md was found in repository/ancestor inspection.

A SHA-256 inventory captured **1,103 accessible Git-enumerated files** before report creation. Existing Windows overlong-path warnings in older test-evidence directories limit exhaustive filesystem coverage. Complete status was captured for comparison; repeating hundreds of unrelated paths here would obscure the preservation check. No pre-existing change was staged, reverted or interpreted as audit-generated work. Final comparison is recorded at the end of this document.

## 4. Migration 0005 findings

**Verified — definition:** [0005_insurance_persistence.py](../alembic/versions/0005_insurance_persistence.py), revision `0005_insurance_persistence`, parent `0004_compliance_management`; no branch labels or extra dependencies. Actual migration directory is repository-level [alembic/versions](../alembic/versions/), not `backend/alembic/versions`.

### Columns, nullability and defaults

In these tables, **NN** means NOT NULL, **N** nullable; all PK fields are implicitly NN. Unless stated, **no server default exists**. `TZ` means PostgreSQL timestamp with time zone; JSON is JSONB. UUID generation and JSON contents are application concerns, not hidden database defaults.

| Table | Column definitions |
| --- | --- |
| `insurance_incident_drafts` | `incident_id VARCHAR(128) PK`; `observation_id VARCHAR(255) N`; `occurred_at TZ N`; `draft_revision INTEGER NN DEFAULT 1`; `severity_evidence JSONB NN`; `financial_inputs JSONB NN`; `created_by_user_id VARCHAR(36) NN`; `updated_by_user_id VARCHAR(36) NN`; `created_at TZ NN DEFAULT now()`; `updated_at TZ NN DEFAULT now()`. |
| `insurance_incident_draft_revisions` | `draft_revision_id BIGINT GENERATED ALWAYS AS IDENTITY PK`; `incident_id VARCHAR(128) NN`; `revision_number INTEGER NN`; `mutation_type VARCHAR(16) NN`; `actor_user_id VARCHAR(36) NN`; `idempotency_key VARCHAR(64) NN`; `request_fingerprint VARCHAR(64) NN`; `draft_snapshot JSONB NN`; `created_at TZ NN DEFAULT now()`. |
| `insurance_assessment_snapshots` | `assessment_id UUID PK`; `incident_id VARCHAR(128) NN`; `assessment_version INTEGER NN`; `observation_id VARCHAR(255) N`; `compliance_evaluation_id UUID N`; `report_schema_version VARCHAR(64) NN`; `severity_rule_version VARCHAR(64) NN`; `exposure_rule_version VARCHAR(64) NN`; `input_snapshot JSONB NN`; `report_snapshot JSONB NN`; `source_references JSONB NN`; `created_by_user_id VARCHAR(36) NN`; `idempotency_key VARCHAR(64) NN`; `request_fingerprint VARCHAR(64) NN`; `created_at TZ NN DEFAULT now()`. |
| `insurance_human_reviews` | `review_id BIGINT GENERATED ALWAYS AS IDENTITY PK`; `assessment_id UUID NN`; `reviewer_user_id VARCHAR(36) NN`; `decision VARCHAR(32) NN`; `note TEXT NN`; `evidence_reference TEXT N`; `idempotency_key VARCHAR(64) NN`; `request_fingerprint VARCHAR(64) NN`; `created_at TZ NN DEFAULT now()`. |

`updated_at` has an insertion default, not a database auto-update trigger. The snapshot UUID has no server UUID default. PostgreSQL does not validate JSON payload shape, decimal semantics, role permissions or minimum note length through these column declarations.

### Keys, constraints and indexes

**Verified:** every foreign key uses **ON DELETE RESTRICT**:

- Draft observation → `observations.observation_id`; draft creator/updater → `user_accounts.user_id`.
- Revision incident → draft incident; revision actor → user.
- Assessment incident → draft; observation → observation; Compliance evaluation → `compliance_evaluations.evaluation_id`; creator → user.
- Review assessment → snapshot assessment; reviewer → user.

Checks: `ck_insurance_draft_revision` (`draft_revision >= 1`); `ck_insurance_draft_revision_number` (`revision_number >= 1`); `ck_insurance_draft_mutation_type` (`created`/`updated`); `ck_insurance_assessment_version` (`assessment_version >= 1`); `ck_insurance_human_review_decision` (`reviewed`/`more_information_required`).

Unique constraints: `uq_insurance_draft_revision` (incident, revision number); `uq_insurance_draft_actor_idempotency` (actor, key); `uq_insurance_assessment_version` (incident, assessment version); `uq_insurance_assessment_actor_idempotency` (creator, key); `uq_insurance_review_actor_idempotency` (reviewer, key).

Six explicit nonunique indexes: `ix_insurance_incident_drafts_observation_id`; `ix_insurance_incident_draft_revisions_incident_id`; `ix_insurance_assessment_snapshots_incident_id`; `ix_insurance_assessment_snapshots_observation_id`; `ix_insurance_assessment_snapshots_compliance_evaluation_id`; `ix_insurance_human_reviews_assessment_id`. PostgreSQL additionally backs the four PKs and five unique constraints with indexes. No monetary NUMERIC columns are added: domain/API exact-decimal values reside in JSON snapshots.

### Upgrade, downgrade and operational concerns

**Verified:** upgrade creates the four tables in dependency order and their indexes. Existing observations, detections, risks, alerts, users and Compliance rows are not updated or deleted by this migration. It depends on their earlier PK/table definitions.

**Verified:** downgrade drops explicit indexes and all four tables in reverse dependency order. **It destroys all persisted Insurance drafts, revisions, assessments and reviews.** It is not a safe post-seed recovery strategy. Additional external dependencies could also prevent a DROP; no blanket CASCADE is supplied.

**Likely:** clean in-place addition is feasible with adequate privileges and compatible prior schema. DDL/referenced-table locks and catalog changes still occur; no live lock rehearsal was performed. Migration 0005 alone does not supply the database-level append-only protections introduced in 0006. Do not permit application writes between the two upgrades.

## 5. Migration 0006 findings

**Verified — definition:** [0006_insurance_integrity.py](../alembic/versions/0006_insurance_integrity.py), revision `0006_insurance_integrity`, parent `0005_insurance_persistence`; no branch labels/extra dependencies.

### Upgrade operations and integrity meaning

| Operation | Verified definition and implications |
| --- | --- |
| Compliance candidate key | Adds `uq_compliance_eval_observation` on existing evaluations `(evaluation_id, observation_id)`. Evaluation UUID is already a PK; the additional composite unique key is needed as the composite FK target. It builds an additional unique index and can lock/scan existing Compliance data. |
| New snapshot column | Adds `draft_revision_number INTEGER` initially nullable, with **no default**. Backfills it from `(input_snapshot->>'draft_revision')::integer`, then makes it NN. This is an actual UPDATE during migration, **not executed in this audit**. |
| Checks | Adds `ck_insurance_assessment_draft_revision` (number >= 1) and `ck_insurance_compliance_observation` (evaluation null OR observation non-null). |
| Composite links | `fk_insurance_compliance_observation`: snapshot `(compliance_evaluation_id, observation_id)` → evaluation matching pair. `fk_insurance_assessment_draft_revision`: snapshot `(incident_id, draft_revision_number)` → revision `(incident_id, revision_number)`. Both RESTRICT deletion. Existing single-column FKs remain. |
| Insert provenance | Creates PL/pgSQL `insurance_check_revision_input()` and `insurance_revision_input` BEFORE INSERT row trigger on snapshots. Requires the JSON draft-revision text to equal the relational revision number and a matching revision whose `draft_snapshot` equals `input_snapshot` with the `draft_revision` key removed. Violations raise SQLSTATE `23514`. |
| Immutable history | Creates `insurance_reject_history_mutation()` raising SQLSTATE `55000`. On each of snapshots, draft revisions and human reviews, `insurance_history_immutable` blocks row UPDATE/DELETE and `insurance_history_no_truncate` blocks statement TRUNCATE. Six history triggers plus the one insert trigger: **seven triggers, two functions**. Editable current drafts are deliberately not immutable history. |

No other columns/defaults/PKs are added. No standalone new nonunique indexes are declared; the Compliance unique constraint supplies its backing index and the existing revision unique index supports the composite reference. Authorization remains application-level; these triggers do not implement owner privacy or role ACLs. Privileged owners/superusers able to alter triggers are outside this protection; it is not cryptographic tamper-proof storage.

**Verified — existing-data assumptions:** invalid integer text aborts the backfill; missing revision data fails NN/checks; absent referenced draft revisions or mismatched Compliance observation links fail FKs. The new insert trigger is created **after** backfill: it does **not retrospectively compare every existing JSON input with its revision snapshot**. Referential validation is not proof of complete historical JSON equivalence. Current target has no Insurance tables, so an uninterrupted 0005→0006 upgrade with writes quiesced should introduce empty Insurance history; this simplifying condition must be rechecked immediately before execution.

### Downgrade and preservation risks

**Verified:** downgrade removes six history triggers, the insert trigger, both functions, both composite FKs, both checks, `draft_revision_number`, and the Compliance composite unique key. It leaves original JSON and history rows but removes relational provenance/enforcement and the new column. This is mechanically reversible DDL, **not preservation of all semantics**. A subsequent 0005 downgrade destroys Insurance data.

**Likely:** adding a nullable integer without default is inexpensive structurally, but backfill writes create row versions/WAL; SET NOT NULL, FK validation and unique-index creation scan/lock data. No CONCURRENTLY/NOT VALID deployment strategy is present. ALTER TABLE can block writers, including Compliance operations. Plan a quiet window, bounded locking and recovery rather than claiming zero downtime or zero rewrite.

**Unknown:** actual migration role permissions, lock duration, disk/WAL headroom, trigger permissions and recovery behavior. PostgreSQL transactional DDL through Alembic's transaction context supports rollback on failure, but exact transaction boundaries and operational interruption must be rehearsed. Do not assume both revisions and external image storage form one atomic operation.

## 6. Migration-chain assessment

**Verified:** the source chain is linear: `0001_initial_schema → 0002_user_accounts → 0003_alert_dismissed_at → 0004_compliance_management → 0005_insurance_persistence → 0006_insurance_integrity`. See [versions](../alembic/versions/) and [Alembic environment](../alembic/env.py). Revision strings fit the normal version identifier length; static coverage exists in `test_all_revision_ids_fit_alembic_version_column`.

**Likely:** 0005/0006 are suitable candidates for a non-reset, in-place upgrade that retains current Safety/Compliance/account rows. They contain no deletion/replacement of those records. 0006 does modify the existing Compliance table's constraints/indexes and backfills new Insurance metadata; “additive” does not mean no writes or locks.

**Unknown:** `0004` in alembic_version alone does not prove every deployed column/constraint exactly matches migration source. This audit listed actual tables/counts but did not perform exhaustive deployed DDL equivalence or execute upgrades. No preservation guarantee, successful rehearsal, backup validity or restore proof is inferred from historical reports.

Static tests in [test_insurance_migration.py](../backend/tests/test_insurance_migration.py): `test_forward_integrity_revision_and_metadata_constraints`, `test_revision_is_additive_after_compliance_head`, `test_tables_preserve_distinct_ids_and_source_foreign_keys`, `test_idempotency_versioning_and_review_constraints_are_present`. Execution-oriented [test_insurance_postgres_integrity.py](../backend/tests/test_insurance_postgres_integrity.py) includes `test_composite_links_nullability_and_revision_provenance`, `test_database_history_rejects_update_delete_and_truncate`, `test_forward_migration_roundtrip_preserves_existing_snapshots` and concurrency tests. **Verified as source coverage only; not run.** The latter imports a database integration fixture and invokes migrations/writes; it is not permissible against this existing target during this audit.

## 7. Database configuration and target verification

**Verified — precedence:** [database.py](../backend/app/database.py) loads root dotenv only when `DATABASE_URL` is absent from the process environment. An inherited value wins, including an empty value. Empty configuration results in no DB session; otherwise the raw URL is passed into engine creation. Engine caching follows the URL. This is not a database-name allowlist.

**Verified — local normalization:** [bootstrap_local_accounts.py](../backend/app/bootstrap_local_accounts.py), `local_database_url`, validates PostgreSQL/loopback host and sets the database component to `safesite_local`. The [local launcher](../scripts/start_local_backend.ps1) uses that normalized URL. Do not execute bootstrap/launcher during an audit: startup can have other side effects.

**Verified — Alembic distinction:** [env.py](../alembic/env.py) imports `get_database_url`, not the local helper. A generic Alembic invocation uses raw environment/dotenv resolution. The existing [local migration script](../scripts/migrate_local_database.ps1) is safer: normalizes via the helper, connects, asserts `current_database() == 'safesite_local'`, then sets the process URL for Alembic. However, it immediately upgrades to `head`, has no backup/restore rehearsal check or pinned two-step review gate, and **must not be run now**.

**Blocked — raw configuration is not safe for blind execution.** A private parse found root dotenv as this audit process's source and confirmed its raw database component is **not exactly `safesite_local`**, consistent with the previously identified appended/malformed configuration. App/Alembic processes with different inherited values can resolve differently. A malformed path could fail or select another existing named database; no connection to that raw target was attempted and no unintended connection is claimed. Never print the raw database component, URL or driver exception text.

For this audit only, parsed PostgreSQL/loopback/port configuration was checked privately, the database component was fixed explicitly to the already identified allowed target, and the connection used that exact name. This was not a config repair, database switch or persisted change. Actual identity and read-only mode were then asserted by SELECT. **Verified:** `safesite_local` remains the correct existing local target; generic configuration remains unsuitable for an unguarded migration/seed invocation. Running-server process environment parity is **Unknown** from this new SELECT session; launcher source alone does not prove every running process uses it.

## 8. Existing database schema/readiness findings

**Verified — fresh live snapshot:** actual name `safesite_local`; PostgreSQL `18.6`; `transaction_read_only = on`; alembic_version contains only `0004_compliance_management`.

Public base tables: `agent_workflow_runs`, `alembic_version`, `alerts`, `compliance_evaluation_results`, `compliance_evaluations`, `compliance_reviews`, `detected_hazards`, `observations`, `risk_assessments`, `safety_recommendations`, `user_accounts`, `work_area_policy_assignments`. All four tables created by 0005 are absent, so 0006's Insurance column/constraints/triggers cannot be installed on them.

| Existing table | Current row count |
| --- | ---: |
| observations | 43 |
| detected_hazards | 72 |
| risk_assessments | 72 |
| alerts | 25 |
| work_area_policy_assignments | 2 |
| compliance_evaluations | 1 |
| compliance_evaluation_results | 12 |
| compliance_reviews | 0 |
| user_accounts | 4 |

**Verified:** prior proposal recorded 42 observations; now there are **43**. Other listed counts match earlier findings. This audit issued no writes; the difference establishes that historical counts are not a frozen baseline. **Unknown:** who added the extra observation or its purpose; unrelated personal content was not inspected. Recheck collisions and counts at execution time instead of assuming unchanged data or treating a prefix as ownership.

Eligible active existing roles read without password/hash/token fields: `officer@safesite.local` (`safety_officer`, user ID `<SAFETY_OFFICER_ACTOR_ID>`); `admin@safesite.local` (`admin`, ID `d14408bb-7408-40ab-a045-3536fb8d16ef`). These are existing application demo account identifiers, not newly created identities. **Unknown:** successful authenticated login; no credentials were requested or tested. No role/active flag was changed.

**Blocked:** the complete interconnected seed cannot start on this schema; do not insert a Safety-only partial dataset while Insurance is unavailable.

## 9. Safety Officer/Admin authorization findings

**Verified — current behavior:** [auth.py](../backend/app/auth.py) `require_safety_manager` permits `safety_officer` and `admin`; `require_admin` permits only Admin. [main.py](../backend/app/main.py) assignment creation `POST /compliance/work-area-policies` uses the former; `POST /compliance/work-area-policies/{assignment_id}/verify` uses the latter. Both remain authenticated. Creation requires a work area already represented by saved observations and appends an unverified assignment revision. Exact repeated configuration can return the matching current row.

Verification appends revision +1 with original `configured_by_user_id`, verifier/time and supersedes link; it does not edit the old row. Stale verification returns 409; an exact retry can return the already appended verified revision. [ComplianceManagementPanels.tsx](../frontend/src/components/ComplianceManagementPanels.tsx) uses `isAdmin(role)` for the Verify control and explicitly tells the user an Admin must verify. The API client itself does not override backend authorization.

**Verified test evidence:** [test_compliance.py](../backend/tests/test_compliance.py) `test_admin_verification_appends_new_verified_revision` explicitly asserts officer verification gets **403**, followed by Admin success. `test_repeated_admin_verification_returns_existing_verified_revision` checks retry behavior; `test_ordinary_user_cannot_configure_or_review` also checks ordinary-user verification denial. These establish the current intentional restriction in source, not compatibility with the newly clarified workflow.

**Blocked — intended workflow:** a Safety Officer cannot currently complete configuration→verification alone. Do not resolve this by promoting the officer, bypassing dependencies, using raw ORM writes or retaining a mandatory separate Admin step in the future plan.

**Smallest proposed change, not implemented:** change only the verify route dependency to the existing `require_safety_manager`; show its frontend control to the same manager-role set; update Admin-only notices. Retain authentication, ordinary-user denial, existing Admin capability, revision/latest checks, source requirements and audit attribution. No new role, assignment entity, endpoint or schema change is suggested.

**Security implications (Verified source / Likely impact):** this deliberately grants officers a permission they currently lack and permits self-verification. It is operational verification, **not independent dual approval**. Current configuration is not owner-scoped; simply changing the dependency would allow an officer to verify any otherwise eligible current work-area assignment, including one another actor configured. That scope must be explicitly accepted in separate change review; do not silently invent a different ownership model. Preserve configurator/verifier IDs even when equal. Do not broaden unrelated Admin endpoints or Insurance owner/Admin privacy.

Tests for the separately reviewed change: parameterize officer/Admin success and retry; retain ordinary/unauthenticated/inactive denial; retain stale 409 and revision lineage; verify self-verification attribution; exercise existing-other-configurator scope; frontend officer visibility/wording and ordinary-user hiding; regression-check evaluation applicability. Update the current officer-403 assertion intentionally, not by weakening all role tests. Relevant existing persistence checks are in [test_compliance_persistence.py](../backend/tests/test_compliance_persistence.py), including `test_assignment_evaluation_idempotency_and_review_history_are_persisted`.

**Likely:** the narrow authorization change needs no migration or historical data rewrite. Existing unverified assignments remain unverified until an explicit future authorized action; existing verified provenance remains unchanged. It must not silently verify existing records.

## 10. Observation persistence and evidence-storage findings

**Verified:** [persistence.py](../backend/app/persistence.py) `persist_observation_bundle` validates risk inputs before persistence, rejects existing observation IDs and caller-supplied persisted finding IDs, builds observation/hazard/risk/alert ORM relationships, adds and flushes them. It does **not commit**. [database.py](../backend/app/database.py) `get_db` commits a successful API request and rolls back exceptions; a direct service caller must provide equivalent explicit transaction handling.

Metadata includes supplied source/context plus generated Safety decision provenance. The [risk agent](../backend/app/risk_agent.py), [scoring](../backend/app/scoring.py) and [decision engine](../backend/app/decision_engine.py) derive risk and alert decisions from supported labels/context. Missing scoring inputs produce pending rows rather than invented zero scores. Alerts follow policy decisions, not one alert for every violation. No automatic workflow-run/recommendation row is implied by creating this bundle.

**Verified — synthetic entry points:** structured `POST /assessments` accepts explicit labels and normalizes/derives findings without running YOLO, but has no public image-metadata input. `POST /assessments/image` invokes the configured detector and cannot accept an arbitrary desired detection list. Service-level validated explicit synthetic labels plus existing storage/persistence helpers can represent the proposed records, but direct service calls have no route authorization dependency: the future executor must independently enforce the approved actor/target/synthetic provenance. Do not misdescribe service access as an authenticated API request or use it for arbitrary hand-built risk/alert rows.

**Verified — database atomicity:** all child DB records can share one caller-owned transaction. A flush is not a commit; exceptions must roll back the whole new bundle. The complete multi-API seed is not one transaction: later stages commit independently.

**Verified — files are not transactional:** [image_storage.py](../backend/app/image_storage.py) `save_observation_images` creates the observation-keyed directory and writes original/optional annotated files, returning metadata. Existing filenames can be overwritten if the helper is called again; it supplies no database rollback or comprehensive orphan cleanup. Image lookup constrains storage paths and checks current availability. Capture metadata is not permanent archival retention.

The live image route in [main.py](../backend/app/main.py) flushes the observation PK/children **before** writing images, protecting a duplicate/concurrent loser from overwriting the winner's files. It then stores image metadata and flushes again; final commit is supplied by `get_db`. File failure rolls back DB work through the request dependency, but partial files can survive. Later DB flush/commit failure can likewise leave files. There is no distributed transaction. The old proposal's images-before-bundle description is weaker than this route's ordering and needs explicit correction in a separately approved executor design.

**Likely — safe future pattern:** validate all five payloads and prerequisites first; serialize execution; check both IDs and asset paths; flush each new bundle under a transaction before file writes; use only fresh approved asset paths; attach consistent metadata; commit and verify readback. Record per-stage nonsecret receipts. If an error leaves orphan/partial files or DB rows without expected files, **stop for review**; do not overwrite, delete history or claim a complete rollback. Cleanup of only positively identified newly created assets would require separate explicit authorization and precise ownership tracking. No cleanup or executor was implemented here.

Direct SQL would bypass normalization, scoring, alert policy, risk consistency, actor/idempotency checks and snapshot assembly. It is inappropriate for this seed.

## 11. Demo seed workflow assessment

Cross-check target: [milestone-3-demo-data-plan.md](./milestone-3-demo-data-plan.md); it remains untouched and **not executable approval**.

### Synthetic observations, risk and alerts

**Verified proposal inputs / Likely derived outputs:** five stable IDs, fictional Greenfield site; explicit synthetic labels, not actual YOLO inferences. Preserve source/version markers and generic workers/areas; no real photographs or personal data.

| ID suffix (`GF-M3-OBS-`) | Labels; people / minutes / repetitions / confidence | Expected saved state | Evidence proposal |
| --- | --- | --- | --- |
| 01 | `no_helmet`, `no_vest`; 6 / 120 / 3 / .95 | Two completed risks (60 High, 48 High); two alerts | Original + annotated synthetic card |
| 02 | `no_vest`; 3 / 60 / 1 / .92 | Completed risk 24 Moderate; no alert | Original + annotated |
| 03 | `no_mask`; 2 / 45 / 0 / .42 | Completed risk 8 Low; low-confidence Compliance uncertainty; no alert | Original only |
| 04 | `no_helmet`; 2 / missing / 0 / .88 | Pending risk, no fabricated score/band; no alert | Original + annotated |
| 05 | `no_mask`; 1 / 10 / 0 / .90 | Completed risk 4 Low; evidence unavailable for Compliance; no alert | No files |

Expected six findings, six risk rows (five completed/one pending), two alerts. These are deterministic expectations from inspected scoring/policy and the prior proposal's calculations, **not inserted or freshly runtime-tested outputs**. No glove class, injury inference or implied site-wide compliance.

### Compliance

**Verified:** proposed two areas × C001/C003/C004 gives six configured applicability pairs and six verification successor rows. Existing work areas must first exist via new observations. **Blocked:** the plan's mandatory Admin verification step conflicts with the officer workflow; change review and a revised execution plan must precede seeding.

Proposed saved evaluations on 01/02/03 each have three automatic results: originals `(NON_COMPLIANT, NON_COMPLIANT, UNCERTAIN)`, `(UNCERTAIN, NON_COMPLIANT, UNCERTAIN)`, and `(UNCERTAIN, UNCERTAIN, UNCERTAIN)` respectively. Three separate reviews include confirmation of the helmet violation, an inconclusive mask inspection, and a positive mask inspection for 01. That last review changes the **effective** mask outcome to COMPLIANT without changing the original UNCERTAIN snapshot. Preserve actual returned evaluation/result IDs and supported review payloads; inspection notes must explicitly identify synthetic inspection assertions.

**Verified:** 04/05 have no proposed saved evaluation and remain **Not Checked**, not COMPLIANT. Needs verification reflects unresolved applicability/evidence; verified-not-applicable/N/A must not count as a pass. Missing findings do not establish compliance. [compliance.py](../backend/app/compliance.py), [compliance_reviews.py](../backend/app/compliance_reviews.py), and tests `test_absent_finding_is_not_compliance_without_positive_inspection`, `test_unverified_or_absent_area_policy_cannot_establish_applicability`, `test_known_non_applicable_policy_is_never_counted_as_pass` support these distinctions.

**Verified limitation:** assignment rows retain revision/source/verifier history, but automatic evaluation assembly in `save_observation_compliance_evaluation` does not bind the exact assignment revision/source as a relational evaluation reference. `_verified_policy_context` is not a complete frozen assignment-history link in the saved automatic snapshot. The proposal already acknowledges provenance and verified-not-applicable limitations; receipts/source notes do not repair the underlying semantics. Do not claim a complete revision-bound policy audit chain. All proposed rules are explicitly applicable, avoiding invented N/A passes.

### Insurance and reporting

**Verified as proposed contracts; Blocked on actual schema:** [insurance_service.py](../backend/app/insurance_service.py), [insurance_agent.py](../backend/app/insurance_agent.py), [models.py](../backend/app/models.py), and [main.py](../backend/app/main.py) provide draft creation, expected-revision saves, immutable snapshots and append-only review operations. Use `/insurance/incidents`, `/insurance/incidents/{incident_id}/assessments` and assessment review routes with the existing authenticated officer; retain owner/Admin access. Observation images remain shared among authenticated users, not made private merely by linking a private incident.

| Incident | Exact financial assumptions and interpretation | Versions/reviews |
| --- | --- | --- |
| `GF-M3-INC-01` → 01 | INR, **hypothetical**: medical 1250.25, property 80.10, business interruption 0.00, other 9.65. Complete sum/subtotal **1340.00**. Separately attributed hypothetical minor-sprain statement, not inferred from PPE; verification outstanding. | Draft revision 1; assessment v1 before the positive mask review and v2 afterward, still based on draft revision 1. One `reviewed` human review on v2; not claim approval. |
| `GF-M3-INC-02` → 03 | INR, **hypothetical**: medical missing, property 1500.00, business interruption 250.50, other missing. Supplied subtotal **1750.50**; complete total **null**, missing medical/other. Empty severity evidence means unknown, not an invented injury. | Draft revision 1; one assessment; `more_information_required` review. |

**Verified:** use decimal strings/Decimal processing, not binary floating-point addition. Missing is not zero. Preserve currency and financial basis separately; do not combine unlike groups. Latest-only proposed INR/hypothetical subtotal is **3090.50**, with complete contribution 1340.00 and one partial incident; historical v1 must not be counted again. This exposure means supplied expenses, **not insured exposure, claim liability, payout or probable loss**. Snapshot inputs/references/version identifiers must be generated through the service, not fabricated.

Proposed three Insurance snapshots/two reviews, three Compliance evaluations/nine results/three reviews, two initial draft revisions and seven image files remain proposals only. [reporting_api.py](../backend/app/reporting_api.py) `/reports/consolidated/preview` and `/reports/consolidated/download` generate an exact selected incident/assessment summary read-only; use returned expected source fingerprint. Source change/409 requires a new preview, not bypassing checks. **Zero report rows** are inserted. Full claims documentation, coverage/legal approval and regulatory certification are not supported by these limited internal summaries.

### Evidence, idempotency and partial failures

**Verified:** existing project fixture recipes can inform synthetic cards, but running browser/test fixtures can write/connect and was not attempted. No seven persistent demo assets have been created by this audit. Cards must say synthetic scenario/explicit labels; annotated versions must not imply live detector output. Intentionally absent 03 annotation and 05 images are availability cases, not simulated deletion or proof of archival loss.

**Likely — conditional rerun safety, not a blanket guarantee:** stable observation/incident IDs plus immutable actor-scoped mutation keys support retries. Prefix equality alone is insufficient. Before writes compare full approved source/version/input/child/asset state; abort on any user-data collision or mismatch. The persistence service rejects duplicates; do not call the storage helper on reused paths. Policy configuration has no key but exact matching retries return current rows; changed/latest mismatches require review, not automatic new revisions.

Save evaluations/reviews/incidents/assessments with the **same original actor, key and request** after lost acknowledgements. Fresh keys can create new versions. Recover I1 v1 before the later Compliance review; once context changes, a new-key replacement cannot honestly recreate the earlier snapshot. Receipts may map logical aliases to real UUIDs/timestamps/versions but must contain no tokens or secrets.

**Verified:** each API stage can commit independently. There is **no complete supported rollback** of a partially committed seed: immutable history forbids deletion and downgrade is not cleanup. Resume only proven missing matching stages; otherwise stop. Reports can regenerate without duplicate rows. **Unknown:** a future executor's actual fail-closed checks, receipts and crash recovery; no seeder exists as part of this audit. The present plan is not safely blindly rerunnable merely because it describes idempotency.

## 12. Risks, blockers and unresolved questions

| Priority | Classification | Finding / required resolution |
| --- | --- | --- |
| 1 | **Blocked** | 0005/0006 absent on existing target. Resolve through separately approved, preservation-oriented in-place migration, never reset/create/substitute a database. |
| 1 | **Blocked** | Officer verification conflicts with source and old plan. Review the narrow permission/UI/test change and intended self-verification scope separately. |
| 1 | **Blocked** | Raw config differs from the local target. Authorize sanitized configuration correction/credential handling separately and guarantee app/migration/executor target parity; do not echo sensitive values. |
| 2 | **Unknown** | Backup freshness, successful restore evidence, deployed-schema equivalence, migration privileges, locks/disk capacity and failure recovery are unverified. |
| 2 | **Verified / Unknown execution** | Files and DB are not atomic; future executor must handle collisions, orphan files and staged commits without overwrite/history deletion. |
| 2 | **Verified** | Observation count changed since proposal; recheck all scenario IDs, assets, actor and live data before execution. No frozen namespace guarantee from earlier inspection. |
| 3 | **Verified limitation** | Exact policy-assignment revision provenance is not frozen into automatic evaluations. Present honestly; do not expand scope into an architectural rewrite. |
| 3 | **Unknown** | Account authentication, end-to-end post-migration UI, installed-trigger behavior and completed matching rerun are not tested here. |

Questions for separate review: accept officer self-verification and current global manager scope? Which authorized backup/recovery evidence and maintenance window will govern migration? Who will approve config/security handling and the revised service/file execution plan? No answer is assumed to authorize action now.

## 13. Recommended prerequisite sequence

1. Review this audit. Keep seeding stopped; do not treat prior record approval as migration or role-change approval.
2. Separately authorize configuration/security handling without reproducing the exposed value. Establish one clean exact `safesite_local` target for app, migration and future executor with positive identity guards.
3. Obtain a recoverable backup and verify recovery procedures, including separate file storage. Review schema drift/permissions and rehearse exact 0004→0005→0006 preservation under a separately approved controlled plan. Do not contact/create any other database under the present authorization.
4. Separately approve/apply the minimal officer verification change and focused permission/revision/UI tests; retain technical roles and all unrelated privacy boundaries. No automatic verification of existing assignments.
5. During an authorized quiet window, apply the reviewed missing migrations in place with no application writes between 0005 and 0006. Do not run a blind generic Alembic command against raw configuration. Recheck version/tables/constraints/triggers and preserved baseline data afterward. A downgrade is not the normal recovery plan.
6. Revise the seed execution proposal to officer configure+verify, DB-flush-before-file ordering, explicit transaction/asset recovery and current counts/collision checks. Do not modify the existing plan silently. Review exact synthetic values and service/file approach.
7. Only after those gates, request/obtain explicit insertion approval. Future execution must append only and verify readback/rerun behavior; never overwrite user records. No implementation of these steps occurred in this phase.

## 14. Final readiness decision

**NOT READY.** Missing Insurance schema, the officer verification mismatch and unresolved raw configuration are concrete blockers. Static migration suitability does not remove them; migration execution/recovery and seed crash safety are not yet verified.

Verification limitations: no tests, login, browser runner, startup/bootstrap, API mutation, migration rehearsal or file generation was executed. Relevant test definitions were inspected, not reported as passing. The SELECT snapshot proves identity/revision/table presence/counts at inspection time, not every constraint or later concurrent state. Pylance-specific tooling was unavailable; findings rely on inspected source and bounded read-only facts under the previously read fact-grounded Python workflow.

### Final repository preservation record

**Verified:** final branch and HEAD exactly match the initial values. Full porcelain status now contains **977 entries**: the sole added entry is this audit report; no prior status entry was removed or changed. All **1,103 pre-existing inventoried file hashes match**. Staged diff remains empty. This final preservation paragraph edits only the same newly created report. No Git mutation commands were used. Existing overlong-path coverage limitations remain as stated in section 3.

**STOP — audit only. Await review before fixes, migrations, image generation or demo-data insertion.**

Publication privacy note: the existing Safety Officer actor identifier is consistently pseudonymized as `<SAFETY_OFFICER_ACTOR_ID>`. This does not change the recorded actor role, ownership relationships or execution results.
