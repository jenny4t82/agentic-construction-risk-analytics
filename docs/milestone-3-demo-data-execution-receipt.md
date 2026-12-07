# Milestone 3 - Approved lean demo-data execution receipt

## Overall recorded outcome and chronology

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

The resumed execution section below records completion on 2026-12-06. The initial attempt created six approved database rows and both synthetic evidence cards, then stopped before the remaining operations. The resumed execution records the remaining 26 rows. Both stages are retained below; earlier partial-status statements describe the interruption, not the final recorded outcome.

The [Phase 4 reconciliation receipt](./phase4-execution-receipt.md) records the later read-only verification on 2026-12-07.

## Initial attempt - historical status at interruption

**PARTIALLY COMPLETED - STOPPED BEFORE POLICY API WRITES, 2026-12-06.** User explicitly approved the revised 32-row proposal and two 640x320 synthetic cards. The proposal's historical NOT APPROVED label is superseded by that explicit conversation authorization; its approved payloads are unchanged.

## Verified preflight

- Canonical proposal: [32-row plan](./milestone-3-demo-data-plan.md); older 55/112-row alternatives were not selected. Historical acceptance-audit limitations were checked against current source/schema, not treated as current runtime facts.
- Existing target: safesite_local; PostgreSQL 18.6; approved loopback ::1:5432; Alembic 0006_insurance_integrity.
- Required model columns/named constraints present; all seven Insurance integrity/immutability triggers enabled. Four Insurance tables exist and are empty.
- Normal authenticated Safety Officer: <SAFETY_OFFICER_ACTOR_ID>; /auth/me, policy catalogue and assignment APIs returned HTTP 200. The same officer may configure/self-verify; no separate Admin session or account change is required.
- Zero approved ID/key/derived-alert/work-area collisions; both asset destinations' parent keyed directory absent; this receipt did not previously exist.
- Existing Phase 2 history has 70 assignment rows, not the proposal's historical two-row baseline. This is expected approved intervening work: all 70 must remain unchanged; add eight to reach 78.
- Before counts: observations 43; findings 72; risk assessments 72; alerts 25; assignments 70; Compliance evaluations/results/reviews 1/12/0; four Insurance tables 0/0/0/0; recommendations/workflow runs 0/0; existing accounts 4.
- Baseline row-content fingerprints captured for non-credential business tables; account IDs/roles/activity captured without credentials. No secret values or connection strings were printed or hashed.
- Git branch milestone-3/compliance-agent; HEAD ae21cf62396a8f5ba7a1a2454913cccc13f6cb81; existing modified/untracked work preserved. No stage/commit operation.

## Recovery backup

- Full custom-format database archive: <LOCAL_BACKUP_ROOT>/phase4-pre-lean-20261206T172455602222Z/safesite_local-before-lean.dump.
- Size 116604 bytes; pg_dump exit 0; pg_restore --list exit 0; complete archive decode to the null device exit 0. No restore, migration or database mutation was performed by backup verification. Readability is verified, not a restore rehearsal.
- Archive is outside Git. Credentials were confined to the backup child's environment and were not printed or written into this receipt.

## Execution stages and returned identifiers

### Stage 1 confirmed: observation bundle and cards

Six new business rows committed through SiteRiskAgent and persist_observation_bundle; zero rows reused. No direct business-record SQL INSERT/UPDATE was issued. Storage used save_observation_images with a process-local exclusive-create write guard; application source was not modified. New files were associated before the new observation transaction committed.

- O1: GF-M3-OBS-01.
- F1 / A1: finding 78 / assessment 78, no_helmet / missing_safety_helmet, score 60 High, assessment version 1.
- F2 / A2: finding 79 / assessment 79, no_mask / missing_protective_mask, score 24 Moderate, assessment version 1.
- H1: alert 28, references O1/F1/A1, open High; service-derived key observation-violation:4bd26f79ef633a1529bc7c6877de5b7f7e055a5ed07fb41c34c4d85e66ac0866.
- Both PNG cards are 640x320, stored under data/observations/ab9804336c64d490af39d57eca1ea043a2b5426134aba16bc1b27425619039f4/.
- original.png: 28,787 bytes; SHA-256 27410c6fd1ba8b2112c9b94ccfc13191ea90101772273ac8ea97befa0c10146b.
- annotated.png: 29,733 bytes; SHA-256 420b5bd0f58106ff89058ff2be6051895aa98cc19f88388f6b43485d0f209727.

IDs came from database-generated values; sequence gaps are not row counts. Files are deterministic schematic teaching cards, not model inference. Subsequent stages remain unconfirmed until recorded below. Never overwrite files, use fresh retry keys, delete history or clean up speculatively after interruption.

## Interruption and exact remaining stages

The fresh browser /auth/me check immediately before the first policy request returned HTTP 401, Authentication required. It no longer established the approved Safety Officer session. The API execution stopped at its actor guard before sending any policy creation/verification request. No authentication bypass, token creation, credential reset or silent retry was attempted.

Confirmed additions: six database rows (O1, F1/F2, A1/A2, H1) and the two approved PNG files. Reused rows/files: zero. Remaining: eight assignment-history rows; one Compliance evaluation plus twelve results; one Compliance review; one Insurance draft plus its initial revision, one assessment and one review = 26 rows.

Required next action: normal Safety Officer browser sign-in, then resume only missing stages after fresh identity/actor/payload/file checks. Reuse the exact committed six-row bundle and both files after comparison with this receipt and the canonical plan. Do not invoke the image writer or observation persistence again on existing targets. Use unchanged approved request keys. Stop on any mismatch; no speculative cleanup, deletion or overwrite.

No Compliance evaluations/results/reviews, synthetic policy assignments or Insurance rows have been created by this execution.

## Independent final verification - partial execution

A separate database-enforced read-only connection reconfirmed safesite_local, PostgreSQL 18.6, approved ::1:5432 endpoint and transaction_read_only=on. Queries were SELECT only, with bounded timeouts, rollback and close.

| Table | Before | After | Approved rows added so far |
| --- | ---: | ---: | ---: |
| observations | 43 | 44 | 1 |
| detected_hazards | 72 | 74 | 2 |
| risk_assessments | 72 | 74 | 2 |
| alerts | 25 | 26 | 1 |
| work_area_policy_assignments | 70 | 70 | 0 |
| compliance_evaluations | 1 | 1 | 0 |
| compliance_evaluation_results | 12 | 12 | 0 |
| compliance_reviews | 0 | 0 | 0 |
| insurance_incident_drafts | 0 | 0 | 0 |
| insurance_incident_draft_revisions | 0 | 0 | 0 |
| insurance_assessment_snapshots | 0 | 0 | 0 |
| insurance_human_reviews | 0 | 0 | 0 |
| safety_recommendations / agent_workflow_runs | 0 / 0 | 0 / 0 | 0 |
| user_accounts | 4 | 4 | 0 |
| **Total added** | | | **6** |

After excluding only the approved O1 bundle through its observation/finding foreign keys, every pre-existing business-table row-content fingerprint matches the fresh preflight baseline. This includes all 70 Phase 2 assignment-history rows and all existing observations, findings, assessments, alerts and Compliance records. Existing account IDs, roles and activity are unchanged; credential fields were not read or hashed. No unrelated concurrent row change was detected.

O1's retained image metadata matches the expected storage key and filenames. Both files decode as 640x320 PNG, their hashes match the recorded stage-1 values, and the keyed directory contains exactly original.png and annotated.png. Visual inspection confirmed the synthetic warning, fictional schematic, helmet omission and explicitly disputed mask callout. No real inference or worker photograph is represented.

Consolidated preview/PDF with the proposed linked Insurance assessment was **not run** because E1, CR1, I1, its revision, S1 and IR1 do not exist yet. Do not represent Phase 4 as complete or add placeholder Insurance values.

## Scope boundary

Only the approved 32 rows, two PNG cards and this receipt are authorized task deliverables. Source/configuration/schema, the canonical proposal, existing Zone A-D history and existing data must remain unchanged. Report preview/PDF generation is read-only and creates no report rows. No Phase 5 work.

## Resumed execution — completed 2026-12-06

This section supersedes the historical partial status above; previous execution history is retained. **Phase 4 COMPLETED: 32 approved rows present.** This resume created 26 rows and reused the exact six existing Stage 1 rows and both existing cards; zero new files or replacement business records. Cumulative creation across both executions is 32 rows and two cards.

### Fresh preflight and execution

Read the canonical revised 32-row plan and this receipt. Explicit user authorization supersedes the proposal's historical approval label. A database-enforced read-only connection verified safesite_local, PostgreSQL 18.6, ::1:5432, revision 0006_insurance_integrity. All ORM table columns and named unique/check/foreign-key constraints were checked against deployed schema. Seven Insurance integrity/immutability triggers were enabled. No remaining GF-M3 identifier, area assignment or gf-m3 idempotency-key collisions were found.

The six-row bundle matched its approved timestamp, source, synthetic provenance, exposure inputs, finding confidence, scores, versions, alert and relationships. Both evidence SHA-256 values matched Stage 1. Existing history contained 70 policy-assignment rows. A non-credential temporary baseline captured all 15 application tables; account comparison used only IDs, roles and active status.

The existing browser session authenticated through /auth/me as safety_officer. All created rows use actor <SAFETY_OFFICER_ACTOR_ID>. No token was printed or saved. No service was restarted.

Creation followed the approved order: each unverified policy configuration then its verified successor; evaluation/results; positive-inspection review; incident/initial revision; assessment; Insurance review. Before each operation, relevant API list/history/detail reads checked absence or the expected predecessor. Exact canonical payloads and original five request keys were used. Creation endpoints returned HTTP 201; verification endpoints returned HTTP 200. No failed or uncertain write occurred and no mutation was retried.

### Actual generated identifiers

| Alias | Actual ID / relationship |
| --- | --- |
| C001 configuration / verified successor | 71 / 72, revisions 1 / 2 |
| C004 configuration / verified successor | 73 / 74, revisions 1 / 2 |
| C005 configuration / verified successor | 75 / 76, revisions 1 / 2 |
| C006 configuration / verified successor | 77 / 78, revisions 1 / 2 |
| E1 | d7d8042d-442d-45c5-b85e-7b13d4db2c1d |
| C001–C012 result IDs, in policy order | 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24 |
| CR1 | review 1, result 16 (C004) |
| I1 | GF-M3-INC-01, owner is authenticated officer |
| Initial Insurance revision | draft_revision_id 1, revision_number 1, mutation_type created |
| S1 | f79db1bc-ac28-46ee-8eef-5ac04a313a42, assessment_version 1 |
| IR1 | review 1, references S1 |

The actual initial Insurance revision ID is an integer returned by the supported API/schema, not a UUID as loosely described in the plan's generated-ID inventory. No identifier was preallocated or converted.

Server timestamps (local +05:30): configurations/verification successors 23:51:27; E1 23:51:36.948417; CR1 23:51:46.917890; initial incident revision 23:52:00.865085; S1 23:52:09.017088; IR1 23:52:17.121174. No generated timestamps were backdated.

### Independent before/after verification

| Table | Resume before | Final | New this resume |
| --- | ---: | ---: | ---: |
| observations | 44 | 44 | 0 |
| detected_hazards | 74 | 74 | 0 |
| risk_assessments | 74 | 74 | 0 |
| alerts | 26 | 26 | 0 |
| work_area_policy_assignments | 70 | 78 | 8 |
| compliance_evaluations | 1 | 2 | 1 |
| compliance_evaluation_results | 12 | 24 | 12 |
| compliance_reviews | 0 | 1 | 1 |
| insurance_incident_drafts | 0 | 1 | 1 |
| insurance_incident_draft_revisions | 0 | 1 | 1 |
| insurance_assessment_snapshots | 0 | 1 | 1 |
| insurance_human_reviews | 0 | 1 | 1 |
| user_accounts | 4 | 4 | 0 |
| safety_recommendations | 0 | 0 | 0 |
| agent_workflow_runs | 0 | 0 | 0 |
| **New rows** | | | **26** |

Every baseline business row's complete content matched after insertion, including the original six Phase 4 records and all 70 Phase 2 policy-history rows. Existing account IDs, roles and activity matched; credential fields were deliberately excluded. No unrelated concurrent changes were detected in compared data.

Verified successor/predecessor relationships and original twelve-policy statuses match the plan. C004 GET read-back returned effective COMPLIANT with one review while original NON_COMPLIANT remains unchanged. C001 remains Non-compliant; eight unresolved policies remain Needs verification; C005 remains non-applicable, not compliant; C006 remains Not checked. The frozen original evaluation metrics are not rewritten by human review.

S1 links I1, draft revision 1, O1 and E1, capturing CR1 in its Compliance context. Financials are complete, hypothetical INR 1340.00, with no missing components; severity minor/reported_unverified. IR1 remains separate from the immutable assessment. Existing schemas use integer revision/review IDs and UUID assessment/evaluation IDs.

Both existing PNG hashes still match the Stage 1 values after execution. No image writer was invoked; no card was created, overwritten or renamed during this resume.

### Consolidated report verification

Observation selection GF-M3-OBS-01 preview returned HTTP 200. Insurance was available conditionally through linked I1/S1, with assessment version 1, revision 1, hypothetical INR 1340.00 and one separate Insurance review. Download using the preview's exact source fingerprint returned HTTP 200, application/pdf, 157630 bytes, and a %PDF- signature.

Returned filename: SafeSite_Consolidated_observation_GF-M3-OBS-01_20261206T182245Z.pdf.
Accepted source fingerprint: ed297de237a45fd2f9dbfcae2e7f224628caba87e1d283e84d0738c6df554f23.

PDF response was consumed in memory for verification, not saved as an additional deliverable. A fresh independent read-only connection compared all 15 tables before and after preview/download: identical row contents, zero report or other rows created.

### Limitations and boundaries

No failed or skipped insertion remains. PDF HTTP/signature verification was performed; no manual visual pagination review or regulator/claim certification is asserted. Historical exact policy-lineage and evidence-archival product limitations remain as documented in the acceptance audit. Account preservation comparison excludes sensitive credential fields.

No direct SQL business-record INSERT/UPDATE, migrations, schema edits, application-code/configuration/dependency changes, account/role changes, database reset, cleanup, service restart or Phase 5 work. Only this receipt was intentionally updated in the repository; pre-existing working-tree edits were left untouched.

Publication privacy note: the existing Safety Officer actor identifier is consistently pseudonymized as `<SAFETY_OFFICER_ACTOR_ID>`. This does not change the recorded actor role, ownership relationships or execution results.

Publication privacy note: personal workstation and backup-root prefixes are redacted. Archive names, dates, byte counts and recorded verification outcomes are unchanged.
