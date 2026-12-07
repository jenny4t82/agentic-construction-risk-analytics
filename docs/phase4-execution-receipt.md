# Phase 4 reconciliation receipt

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

Date: 2026-12-07 (Asia/Calcutta). Outcome: **verified already complete**.

## Authorization and fresh preflight

Reconciled the approved [GF-M3-LEAN-v1 proposal](./milestone-3-demo-data-plan.md): exactly 32 business rows and two synthetic PNG cards. No older inventory was executed. The historical [execution receipt](./milestone-3-demo-data-execution-receipt.md) was preserved.

- Approved local resolver returned database `safesite_local`, PostgreSQL **18.6**, loopback `::1`, port 5432; Alembic **0006_insurance_integrity**.
- All 15 application tables, required model columns, primary keys and named foreign-key/unique/check constraints were present. All four Insurance tables and seven enabled Insurance integrity triggers were verified. No report table exists.
- Inspections used read-only repeatable-read transactions, 5-second connection/statement timeouts and 1-second lock timeout. No SQL business writes were issued.
- Existing browser `/auth/me` returned HTTP 200, role `safety_officer`; the corresponding database account was active. No authentication or role changes.
- Recovery archive `<LOCAL_BACKUP_ROOT>/phase4-pre-lean-20261206T172455602222Z/safesite_local-before-lean.dump`, 116604 bytes, exists. Fresh `pg_restore --list` and offline decode to NUL both exited 0. No restore was performed; restore rehearsal was intentionally not attempted.

## Inventory and counts

All 32 logical rows were individually reconciled against the exact proposal, including synthetic wording, payloads, actors, timestamps, relationship links, immutable snapshots and original idempotency keys. No missing operation, duplicate key, ambiguous partial state or conflicting synthetic identifier was found.

| Table | Pre-lean baseline | Approved historical addition | Current before | Current after |
| --- | ---: | ---: | ---: | ---: |
| observations | 43 | 1 | 44 | 44 |
| detected_hazards | 72 | 2 | 74 | 74 |
| risk_assessments | 72 | 2 | 74 | 74 |
| alerts | 25 | 1 | 26 | 26 |
| work_area_policy_assignments | 70 | 8 | 78 | 78 |
| compliance_evaluations | 1 | 1 | 2 | 2 |
| compliance_evaluation_results | 12 | 12 | 24 | 24 |
| compliance_reviews | 0 | 1 | 1 | 1 |
| insurance_incident_drafts | 0 | 1 | 1 | 1 |
| insurance_incident_draft_revisions | 0 | 1 | 1 | 1 |
| insurance_assessment_snapshots | 0 | 1 | 1 | 1 |
| insurance_human_reviews | 0 | 1 | 1 | 1 |
| user_accounts | 4 | 0 | 4 | 4 |
| safety_recommendations | 0 | 0 | 0 | 0 |
| agent_workflow_runs | 0 | 0 | 0 | 0 |
| **Approved scenario rows** | | **32** | **32** | **32** |

**This reconciliation: 0 rows created, 32 exact existing scenario rows reused; 0 rows updated/deleted.** The original six Site Risk rows remain unchanged. Full noncredential row contents across all 15 tables matched both the prior post-insertion snapshot and the fresh before/after snapshot. All 70 prior Zone A–D assignment-history rows matched the earlier pre-resume baseline exactly; the eight synthetic rows are separate. No unrelated concurrent changes were detected in compared data. Account comparison deliberately excluded credential columns; no credential-changing operation was invoked.

## Actual IDs and relationships

- O1: `GF-M3-OBS-01`, area `GF-M3 Synthetic - Ground Assembly`.
- F1/A1: finding **78**, assessment **78**, version 1, completed, 5 × 4 × 3 = **60 / High**. F2/A2: finding **79**, assessment **79**, version 1, completed, 2 × 4 × 3 = **24 / Moderate**. Both link to O1 through their findings.
- H1: alert **28**, open/High, links O1/F1/A1. Its exact service-derived deduplication identity matches the proposal; no mask alert was added.
- Assignments: C001 **71 → 72**, C004 **73 → 74**, C005 **75 → 76**, C006 **77 → 78**, each unverified revision 1 followed by verified revision 2 with the correct predecessor and actor. C005 is not applicable; the other three are applicable.
- E1: `d7d8042d-442d-45c5-b85e-7b13d4db2c1d`, O1, policy version `safesite-catalogue-check-v1`; results **13–24** map in order to C001–C012.
- CR1: review **1**, result **16 / C004**, attributed positive inspection, confirmed present. Original automated C004 remains NON_COMPLIANT; effective reviewed outcome is COMPLIANT. C001 remains Non-compliant; C005 N/A; C006 Not checked; eight unresolved policies remain Needs verification. Applicability and Compliance status remain separate; original evaluation metrics are unchanged.
- I1: `GF-M3-INC-01`, O1, draft revision **1**; initial revision row **1**, mutation `created`.
- S1: `f79db1bc-ac28-46ee-8eef-5ac04a313a42`, assessment version **1**, links I1/draft revision 1/O1/E1 and captures CR1. Immutable input matches I1. Severity **minor / reported_unverified**. Hypothetical INR components **1250.25 + 80.10 + 0.00 + 9.65 = 1340.00**, complete, no missing components. This is not a claim, coverage or verified-injury determination.
- IR1: review **1**, links S1, decision `reviewed`, evidence `GF-M3-HYPOTHETICAL-CASE-01`; exact approved review note preserved separately from the snapshot.

The existing schema uses integer revision/review row IDs and UUID evaluation/Insurance assessment IDs. The proposal's generic generated-ID wording does not change those actual schema types.

All five approved keys exist exactly once in their respective operation tables:

- `gf-m3-lean-v1-eval-obs01`
- `gf-m3-lean-v1-review-e1-c004`
- `gf-m3-lean-v1-inc01-create`
- `gf-m3-lean-v1-inc01-assess1`
- `gf-m3-lean-v1-ins-review-i1v1`

Policy operations have no client idempotency-key field; exact history comparison was used. No write/replay requests were necessary.

## Evidence files

Both files remain associated through O1's exact image metadata and snapshot evidence references. Directory contains only the two expected files; both are valid **image/png, 640 × 320** with matching byte counts and SHA-256:

| Path | Bytes | SHA-256 |
| --- | ---: | --- |
| `data/observations/ab9804336c64d490af39d57eca1ea043a2b5426134aba16bc1b27425619039f4/original.png` | 28787 | `27410c6fd1ba8b2112c9b94ccfc13191ea90101772273ac8ea97befa0c10146b` |
| `data/observations/ab9804336c64d490af39d57eca1ea043a2b5426134aba16bc1b27425619039f4/annotated.png` | 29733 | `420b5bd0f58106ff89058ff2be6051895aa98cc19f88388f6b43485d0f209727` |

**0 evidence files created, replaced, renamed or deleted; 2 exact existing cards reused.**

## Reporting and Phase 5 verification

Reused the prior successful observation-selected live preview HTTP 200 and PDF download HTTP 200/application-pdf (157630 bytes, valid PDF signature), as authorized. A fresh authorized read-only load with the same PostgreSQL repeatable-read provenance returned exactly the historical source fingerprint `ed297de237a45fd2f9dbfcae2e7f224628caba87e1d283e84d0738c6df554f23`, with one conditionally linked Insurance assessment. No additional PDF or report row was created. The initial comparison used the helper's default fixture consistency label, which changes the overall fingerprint; matching the original PostgreSQL provenance resolved that comparison without changing data or configuration.

Phase 5 implementation remains present: branding/login/favicon, five-workspace navigation, simplified Dashboard, wider Safety Case, full C001–C012 Compliance, Insurance register/assessment presentation, and Reporting fingerprint/409 handling. **132 frontend/documentation/screenshot files match the prior verified repository baseline byte-for-byte.** Existing [Phase 5 evidence](./phase5-mentor-demonstration.md) records 309 passing frontend tests, 55 passing isolated backend tests, lint passing with four existing warnings, production build passing with an approximately 652 kB bundle advisory, and desktop/tablet/mobile checks. These suites/build/layout checks were not rerun for this read-only reconciliation. No new Phase 5 regression was found in this inspection.

The later PDF-renderer privacy/layout work and existing five-page verification artifacts were left untouched. This reconciliation does not assert that the already-running backend has reloaded that later renderer, and does not claim a fresh live download or new manual pagination review. Existing report evidence was reused, not regenerated. Fresh `git diff --check` passed, with existing LF/CRLF notices only.

## Preservation and intentionally skipped actions

Branch `milestone-3/compliance-agent`, HEAD `ae21cf62396a8f5ba7a1a2454913cccc13f6cb81`. All 53 pre-existing modified tracked paths and unrelated untracked files were preserved; initial repository file hashes matched before this receipt was added. This receipt is the only intended repository addition for this task.

No application/test/proposal/configuration/dependency edits, migrations, schema changes, account/role changes, database writes/reset/restore, service restarts, seed scripts, evidence generation, new reports, Phase 5 rebuild, staging, commits or pushes were performed. No failed insertion remains. Recovery restore rehearsal, credential inspection, repeated test/build execution and repeated report generation were deliberately skipped.

Publication privacy note: personal workstation and backup-root prefixes are redacted. Archive names, dates, byte counts and recorded verification outcomes are unchanged.
