# Milestone 3 - Lean synthetic demo-data proposal

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

Approval and execution history are recorded in the [historical execution receipt](./milestone-3-demo-data-execution-receipt.md) and [Phase 4 reconciliation receipt](./phase4-execution-receipt.md). Retained proposal-status labels and planning baselines describe the proposal stage; approved synthetic payloads are unchanged.

**REVISED PROPOSAL — NOT APPROVED FOR INSERTION**

## 1. Executive summary

Phase 0 documentation only, revised 2026-12-06. This proposal supersedes the former 112-row / seven-card inventory. It proposes **exactly 32 new database rows and two synthetic PNG files**, using existing services, APIs, schema and accounts. No insertion, image creation, assignment verification or evaluation execution is authorized by this document.

Fictional site: **Greenfield Commercial Construction - Synthetic Demonstration Site, India**. Proposed work area: **GF-M3 Synthetic - Ground Assembly**. This is a new fictional name on the proposed observation, not a new work-area entity and not a change to Zone A, Zone B, Zone C or Zone D.

One observation demonstrates two scored Safety findings, one High alert, a twelve-policy Compliance evaluation with one append-only human inspection, one independent hypothetical Insurance case, and an observation-selected consolidated PDF. All names, findings, confidence values, policy assumptions, inspections, injury statements and amounts are **SYNTHETIC DEMONSTRATION DATA**. No real worker, real detector inference, actual injury, actual loss, legal certification or insurance claim is asserted.

**Technical feasibility: 32 rows is supported by current source contracts.** An incident-create request supplies its initial draft revision automatically (two rows, not a second draft-edit request). One positive-inspection Compliance review can establish the intended effective C004 result without replacing the original automatic result. No code or schema modification is needed.

## 2. Exact row-count breakdown

Counts below are from the successful read-only inspection in the preceding interrupted execution, not a new database connection during this resume. Expected totals assume no concurrent changes.

| Table | Existing rows | Proposed additions | Expected total |
| --- | ---: | ---: | ---: |
| observations | 43 | 1 | 44 |
| detected_hazards | 72 | 2 | 74 |
| risk_assessments | 72 | 2 completed | 74 |
| alerts | 25 | 1 derived open High alert | 26 |
| work_area_policy_assignments | 2 | 8: four initial + four verified successors | 10 |
| compliance_evaluations | 1 | 1 | 2 |
| compliance_evaluation_results | 12 | 12 | 24 |
| compliance_reviews | 0 | 1 | 1 |
| insurance_incident_drafts | 0 | 1 | 1 |
| insurance_incident_draft_revisions | 0 | 1 initial revision | 1 |
| insurance_assessment_snapshots | 0 | 1 | 1 |
| insurance_human_reviews | 0 | 1 | 1 |
| user_accounts | 4 | 0 | 4 |
| safety_recommendations | 0 | 0 | 0 |
| agent_workflow_runs | 0 | 0 | 0 |
| Site/work-area/worker/supervisor/report entities | No new entity required | 0 | Unchanged |

Category reconciliation: Site Risk 6 + Compliance evaluation/results 13 + policy history 8 + Compliance review 1 + Insurance 4 = **32**.

### Removed from the 112-row plan

| Table/category | Previous additions | Revised additions | Removed |
| --- | ---: | ---: | ---: |
| Observations | 5 | 1 | 4 |
| Findings | 6 | 2 | 4 |
| Risk assessments | 6 | 2 | 4 |
| Alerts | 2 | 1 | 1 |
| Policy-assignment history | 42 | 8 | 34 |
| Compliance evaluations | 3 | 1 | 2 |
| Compliance results | 36 | 12 | 24 |
| Compliance reviews | 3 | 1 | 2 |
| Insurance drafts | 2 | 1 | 1 |
| Insurance draft revisions | 2 | 1 | 1 |
| Insurance snapshots | 3 | 1 | 2 |
| Insurance reviews | 2 | 1 | 1 |
| **Total database rows** | **112** | **32** | **80** |

Remove observations 02-05, the vest finding, the pending-risk example, the second incident and incomplete-expense example, extra Compliance reviews, and the before/after Insurance snapshot comparison. Evidence is reduced from seven files/four created directories to two files/one directory. The retained observation changes its second finding from no_vest to no_mask and uses one new, narrowly scoped fictional work area. These are explicit proposal changes requiring approval, not changes to saved data. Existing Zone A-D configuration and the separate 48-cell illustrative matrix remain untouched.

## 3. Exact record inventory and identifiers

Caller-supplied identities:

| Logical alias | Exact identifier/value |
| --- | --- |
| O1 | GF-M3-OBS-01 |
| Work area | GF-M3 Synthetic - Ground Assembly |
| I1 | GF-M3-INC-01 |
| Scenario metadata version | GF-M3-LEAN-v1 |
| Observation source | SYNTHETIC GF-M3-LEAN-v1 teaching scenario - not YOLO inference |
| Detector provenance | detector_name = synthetic-scenario; detector_version = GF-M3-LEAN-v1 |
| Policy-assignment version | milestone3-policy-demo-v3 |
| Saved evaluation version | safesite-catalogue-check-v1 |

Generated IDs must be captured, never preallocated or guessed: F1/F2 detected-hazard IDs; A1/A2 risk-assessment IDs; H1 alert ID; eight assignment IDs; E1 evaluation UUID; twelve result IDs; CR1 Compliance review ID; initial Insurance revision UUID; S1 assessment UUID; IR1 Insurance review UUID.

O1 -> F1/F2 -> A1/A2; H1 references O1/F1/A1. All four policy pairs use O1's exact work-area string. E1 references O1 and its authenticated creator; each result references E1. CR1 references E1's actual C004 result ID. I1 references O1 and its owner. I1 revision 1 references I1 and the same actor. S1 references I1/revision 1, O1 and E1. IR1 references S1.

Stable actor-scoped request keys:

| Operation | Exact idempotency_key |
| --- | --- |
| Save E1 | gf-m3-lean-v1-eval-obs01 |
| Append CR1 | gf-m3-lean-v1-review-e1-c004 |
| Create I1/revision 1 | gf-m3-lean-v1-inc01-create |
| Save S1 | gf-m3-lean-v1-inc01-assess1 |
| Append IR1 | gf-m3-lean-v1-ins-review-i1v1 |

Policy configuration/verification has no client idempotency-key field. Use exact payload/revision/history comparison and actual returned IDs, as described below.

## 4. Exact Site Risk observation, findings and alert

Proposed observation inputs, supplied to the existing validated domain/persistence workflow:

    {
      "observation_id": "GF-M3-OBS-01",
      "timestamp": "2026-12-06T09:00:00+05:30",
      "source": "SYNTHETIC GF-M3-LEAN-v1 teaching scenario - not YOLO inference",
      "labels": ["no_helmet", "no_mask"],
      "people_count": 6,
      "duration_minutes": 120,
      "repeated_count": 3,
      "work_area": "GF-M3 Synthetic - Ground Assembly",
      "detection_confidence": 0.95
    }

Description: "SYNTHETIC classroom ground-assembly scenario: a staged helmet omission and a deliberately disputed mask-negative finding. A separate fictional human inspection will confirm mask presence at the observation time. No real person, inference or injury is represented."

Service-level raw_metadata: synthetic=true; scenario="GF-M3-LEAN-v1"; scenario_description equal to the preceding description; image equal only to the storage helper's actual returned metadata. Per-finding evidence: synthetic=true and reference="GF-M3-OBS-01:synthetic-scenario". These are supported metadata/service arguments, not additional public upload fields or schema columns. Do not include a precomputed positive inspection in the original event: CR1 is the one subsequent review.

| Finding | source_label | hazard_type | Severity | Likelihood | Exposure | Score | Band |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| F1 | no_helmet | missing_safety_helmet | 5 | 4 | 3 | 60 | High |
| F2 | no_mask | missing_protective_mask | 2 | 4 | 3 | 24 | Moderate |

Both findings have supplied synthetic confidence 0.95. Both risk rows have assessment_version=1, status=completed and scoring_rule_version=milestone1-v1; explanations, creation/assessment timestamps and IDs are generated by the existing service at actual creation time. Do not backdate server-generated fields.

Verified source rules: repetitions >=3 and <5 produce likelihood 4; people >=5 or duration >=120, below the next threshold, produce exposure 3. Score = severity x likelihood x exposure. High is 40-69; Moderate is 20-39. Confidence is not an input to this risk multiplication and is not an injury probability. Observation overall risk is High / maximum 60, not sum 84.

The existing notification policy maps High to alert and Moderate to warning. The complete observation is an alert case, but only F1 is alert-grade: **one row H1**, status=open, risk_band=High, alert_type=missing_safety_helmet, message="Detected missing safety helmet (source label: no_helmet).", with O1/F1/A1 foreign keys. The mask warning remains finding/decision history, not an additional alert. The service derives the unique alert key as observation-violation: + SHA256(UTF8("GF-M3-OBS-01" + NUL + "missing_safety_helmet" + NUL + "1")); do not manufacture a second alert.

Source: [SiteRiskAgent](../backend/app/risk_agent.py), [risk scoring](../backend/app/scoring.py), [decision policy](../backend/app/decision_engine.py), [domain validation](../backend/app/models.py) and [observation-bundle persistence](../backend/app/persistence.py).

## 5. Full Compliance result matrix

Fictional scope assumptions: the demo entry policy explicitly requires helmet and mask; manual material handling requires gloves; the narrowly defined task excludes cutting, grinding, splash and other specified eye-hazard activities, so C005 is proposed non-applicable for this teaching scope only. These assumptions are not real policy authority. No decisions are proposed for the other eight policies, even if a reader might infer a likely decision from the area name.

Exactly twelve saved results, one per C001-C012:

| Policy | Proposed final applicability | Original saved automatic/status value | Effective outcome after CR1 | Basis/limitation |
| --- | --- | --- | --- | --- |
| C001 Helmet | Applicable, verified | NON_COMPLIANT | Non-compliant | Explicit synthetic no_helmet 0.95 + retained scenario card + verified assignment |
| C002 PPE Kit | Unverified, no assignment | UNCERTAIN | Needs verification | No kit applicability/components decision |
| C003 High-visibility vest | Unverified, no assignment | UNCERTAIN | Needs verification | No applicability decision; absence of a vest finding is not compliance |
| C004 Face mask | Applicable, verified | NON_COMPLIANT | Compliant | One later attributed positive inspection resolves the deliberately disputed negative finding |
| C005 Eye protection/goggles | Not applicable, verified | NOT_CHECKED status; underlying compatibility outcome UNCERTAIN | N/A | Explicit limited fictional eye-hazard exclusion; never counted compliant |
| C006 Protective gloves | Applicable, verified | NOT_CHECKED status; underlying compatibility outcome UNCERTAIN | Not checked | Manual-only; no glove evidence or review is invented |
| C007 Safety footwear | Unverified, no assignment | UNCERTAIN | Needs verification | Applicability unresolved |
| C008 Fall protection/harness | Unverified, no assignment | UNCERTAIN | Needs verification | No verified task-specific decision |
| C009 Scaffolding/platform inspection | Unverified, no assignment | UNCERTAIN | Needs verification | No verified inspection-scope decision |
| C010 Restricted zone access | Unverified, no assignment | UNCERTAIN | Needs verification | No verified designation/access policy |
| C011 Emergency access clearance | Unverified, no assignment | UNCERTAIN | Needs verification | No verified route designation |
| C012 Safety procedures/training | Unverified, no assignment | UNCERTAIN | Needs verification | No verified procedure/training scope |

Automatic support remains limited to C001/C003/C004. All other policies retain manual-verification semantics. Before CR1: 0 Compliant, 2 Non-compliant, 8 Needs verification, 1 Not checked and 1 N/A. After CR1: **1 Compliant, 1 Non-compliant, 8 Needs verification, 1 Not checked and 1 N/A**. Applicability totals: 3 verified-applicable, 1 verified non-applicable, 8 unverified.

For this synthetic evaluation alone, after CR1 the resolved-applicable count is 2; Compliance rate is 1/2 = 50%; verification coverage is 2/3 = 66.67%; applicable-awaiting-assessment count is 1 (C006). These are expected future scoped figures, not present dashboard values.

The current catalogue uses separate original_status, applicability and effective fields in saved JSON. N/A is represented through applicability, not as a fifth compliance status. Legacy result-column values remain the service's Pass/Violation/Needs Review/Not Applicable encoding; do not directly insert or overwrite them.

Sources: [catalogue evaluator](../backend/app/compliance_catalogue.py), [supported PPE rules](../backend/app/compliance.py) and [canonical review interpretation](../backend/app/compliance_reviews.py).

## 6. Four policy pairs, eight revision rows, one human review

Create O1 first: the configuration API requires the area to match a saved observation. Do not create a new area entity or directly insert a verified assignment.

For C001, C004, C005 and C006, POST /compliance/work-area-policies with:

    {
      "work_area": "GF-M3 Synthetic - Ground Assembly",
      "rule_id": "<one exact rule ID above>",
      "applicability": "<applicable except C005=not_applicable>",
      "source_reference": "SYNTHETIC GF-M3-LEAN-v1 policy <rule ID> - classroom assumption, not legal authority",
      "required_components": null
    }

This template defines four exact payloads by literal substitution of the listed rule IDs; no other pairs are configured.

| Pair | Initial row | Verification successor | Final effective assignment |
| --- | --- | --- | --- |
| C001 | revision 1, applicable/unverified | revision 2, applicable/verified | revision 2 |
| C004 | revision 1, applicable/unverified | revision 2, applicable/verified | revision 2 |
| C005 | revision 1, not_applicable/unverified | revision 2, not_applicable/verified | revision 2 |
| C006 | revision 1, applicable/unverified | revision 2, applicable/verified | revision 2 |

For each returned initial assignment ID, POST /compliance/work-area-policies/{actual_initial_id}/verify, with no invented body fields. Each successor references its actual revision-1 predecessor via supersedes_assignment_id. The server supplies existing configuring/verifying user IDs and timestamps. Exactly eight rows; no edit/unverify/reverify cycle. Safety Officer and Admin have equal Compliance permissions, including self-verification. Existing Zone B assignment IDs 1/2 remain unmodified and unverified.

Save E1 with POST /compliance/observations/GF-M3-OBS-01/evaluations:

    {"idempotency_key":"gf-m3-lean-v1-eval-obs01"}

Then append CR1 to POST /compliance/evaluation-results/{actual_E1_C004_result_id}/reviews:

    {
      "review_kind": "positive_inspection",
      "inspection_result": "confirmed_present",
      "note": "SYNTHETIC GF-M3-LEAN-v1 inspection: fictional supervisor GF-SUP-01 confirms the mask shown on the scenario card at the observation time. The supplied no_mask finding is a deliberately disputed classroom finding, not real inference. This attributed teaching assertion is not inferred from missing detections.",
      "evidence_reference": "GF-M3-OBS-01:original:synthetic-mask-inspection",
      "idempotency_key": "gf-m3-lean-v1-review-e1-c004"
    }

**One review row is sufficient.** The existing API stores its positive-inspection metadata using the tagged-note encoding and the allowed compatibility decision more_evidence; canonical interpretation returns COMPLIANT when applicability is verified and supporting evidence is referenced. Do not send a fabricated SQL decision or change the original result/snapshot. The original C004 NON_COMPLIANT finding remains auditable; the effective Compliant outcome is a later fictional human assertion. GF-SUP-01 is only a fictional attribution, not an account/entity. The authenticated existing Safety Officer is the actual recorded reviewer.

Source: [configuration, evaluation and review routes](../backend/app/main.py), [review decoding](../backend/app/compliance_reviews.py). No C001 confirmation review or C006 manual assessment is included; adding either would exceed this inventory.

## 7. Insurance payload, calculation and snapshot

Independent fictional minor-sprain intake, not an injury inferred from or attributed to the helmet/mask findings. POST /insurance/incidents:

    {
      "incident_id": "GF-M3-INC-01",
      "observation_id": "GF-M3-OBS-01",
      "incident_occurred_at": "2026-12-06T09:05:00+05:30",
      "severity_evidence": [{
        "source_reference": "SYNTHETIC GF-M3 intake 01: fictional worker GF-W-01 reports a minor sprain in an independent staged access-way scenario. No injury is inferred from PPE findings.",
        "reported_severity": "minor"
      }],
      "financials": {
        "currency": "INR",
        "basis": "hypothetical",
        "source_reference": "SYNTHETIC GF-M3 cost sheet 01: teaching estimates, not invoices or liability.",
        "medical_cost": "1250.25",
        "property_damage_cost": "80.10",
        "business_interruption_cost": "0.00",
        "other_cost": "9.65"
      },
      "idempotency_key": "gf-m3-lean-v1-inc01-create"
    }

This single request creates I1 plus its initial revision_number=1, mutation_type=created. It is **not** followed by a draft PUT. The draft owner is the authenticated existing Safety Officer; subsequent Insurance access remains owner/Admin-only. No role or account is added or changed.

Save S1 only after CR1 using POST /insurance/incidents/GF-M3-INC-01/assessments:

    {"expected_draft_revision":1,"idempotency_key":"gf-m3-lean-v1-inc01-assess1"}

The server resolves saved observation/E1 context; no unsupported compliance_evaluation_id request field is supplied. Verify S1 links O1, actual E1 UUID, I1 and draft revision 1, and captures the reviewed C004 context. S1 has assessment_version=1 and immutable captured inputs/report. Do not resave a second version to demonstrate history.

| Supplied component | Exact decimal INR |
| --- | ---: |
| Medical | 1250.25 |
| Property damage | 80.10 |
| Business interruption | 0.00 |
| Other | 9.65 |
| Supplied subtotal / complete sum | **1340.00** |

The implementation accepts Decimal inputs and serializes them without binary floating-point conversion. Sum: 1250.25 + 80.10 + 0.00 + 9.65 = 1340.00. All four components are supplied, so expense status=complete and missing_components=[]; known_subtotal and total_exposure represent this same complete expense sum. Explicit zero is supplied zero, not missing. Expected severity=minor, status=reported_unverified; the client cannot assert verified medical evidence.

Append IR1 through POST /insurance/assessments/{actual_S1_UUID}/reviews:

    {
      "decision": "reviewed",
      "note": "SYNTHETIC GF-M3 review: the hypothetical INR inputs and the independent unverified injury statement were checked for classroom consistency. This does not approve a claim, verify medical facts or establish coverage.",
      "evidence_reference": "GF-M3-HYPOTHETICAL-CASE-01",
      "idempotency_key": "gf-m3-lean-v1-ins-review-i1v1"
    }

This one append-only human review does not mutate S1 or convert reported severity into verified medical fact. No policy, claim, coverage, reserve, premium, payment, settlement, payout, assignment/delegation or probable-loss entity is proposed. The API field total_exposure is an expense sum, not insured exposure or liability. This lean case intentionally omits the former incomplete-expense demonstration.

Sources: [Insurance contracts/routes](../backend/app/main.py), [exact arithmetic](../backend/app/insurance_agent.py), [source-context service and decimal serialization](../backend/app/insurance_service.py), [snapshot/revision/review models](../backend/app/db_models.py).

## 8. Two synthetic evidence files, zero additional database rows

Proposed files only; no images have been generated, written or downloaded.

| Asset | Dimensions/type | Exact future relative storage path |
| --- | --- | --- |
| Original scenario card | 640 x 320, PNG, image/png | data/observations/ab9804336c64d490af39d57eca1ea043a2b5426134aba16bc1b27425619039f4/original.png |
| Annotated scenario card | 640 x 320, PNG, image/png | data/observations/ab9804336c64d490af39d57eca1ea043a2b5426134aba16bc1b27425619039f4/annotated.png |

Both associate only with GF-M3-OBS-01. The directory is SHA256(UTF8(observation_id)), not a free-form caller path. Use [save_observation_images](../backend/app/image_storage.py) with original_media_type=image/png and base64 of the annotated PNG. Attach only its returned storage_key, original_filename, annotated_filename, original_media_type, width and height inside O1's existing raw_metadata.image. Do not create image-table rows or manually assert availability flags.

Both cards must visibly display:

**SYNTHETIC GF-M3 SCENARIO - NO REAL PERSON - NOT YOLO OUTPUT**

Original: schematic ground-assembly cue, fictional GF-W-01, staged helmet omission, visibly represented mask and a caption explaining the disputed synthetic no_mask label. Annotated: same schematic with supplied no_helmet 0.95 and no_mask 0.95 callouts; explicitly label the mask callout "disputed synthetic finding - inspect original and human review." Include O1 ID on both cards. Do not imply that generating an annotated card runs YOLO, independently validates PPE or proves an injury.

No real worker photo, personal data, external downloads or medical image. The mask-present teaching assertion and negative supplied finding deliberately conflict for the review exercise; they must not be presented as consistent machine evidence. Supporting image availability and >=50% supplied confidence are prerequisites for the intended original automatic NON_COMPLIANT results; if either card/evidence association is unavailable, stop rather than force the status.

Images remain shared across authenticated users. Insurance case facts/reviews retain owner/Admin privacy. Metadata/snapshot capture is not permanent image archival. Never overwrite a pre-existing path; the helper itself is not an overwrite-prevention mechanism.

## 9. Consolidated report selection

Primary preview request, after all approved records have been saved:

POST /reports/consolidated/preview

    {"kind":"observation","observation_id":"GF-M3-OBS-01"}

Optional existing Safety Case selection uses kind=case and observation_id=GF-M3-OBS-01; its case key is observation:GF-M3-OBS-01, derived from H1 rather than a newly created case entity.

The report must include O1's Site Risk (High 60; findings 60/24), Safety findings/one alert, E1's twelve-policy applicability/statuses and CR1 audit history, and Insurance only through associated I1/S1. No unrelated incident is selected. Review the preview, then POST /reports/consolidated/download with:

    {
      "selection": {"kind":"observation","observation_id":"GF-M3-OBS-01"},
      "expected_source_fingerprint": "<exact fingerprint returned by the accepted preview>"
    }

A source-change HTTP 409 requires a new preview and its fingerprint; do not bypass protection. PDF generation is a read-only output, creating **zero report database rows**. The summary is internal incident/assessment documentation, not a full claims-documentation lifecycle, legal certification or regulatory approval.

Sources: [reporting endpoints](../backend/app/reporting_api.py), [selection contracts](../backend/app/reporting_agent.py), [authorized source association](../backend/app/reporting_service.py).

## 10. Read-only database, collision and integrity findings

Previously completed successful inspection, 2026-12-06: approved get_database_url(profile="local") resolver; exact safesite_local; PostgreSQL 18.6; approved loopback server address ::1, port 5432; one Alembic revision marker **0006_insurance_integrity**. A DNS localhost target resolving to ::1 is permitted by the local profile, not a different database.

Read-only enforcement: default_transaction_read_only=on, explicit read_only=True, REPEATABLE READ; connection timeout 5 seconds, statement timeout 5 seconds, lock timeout 1 second; SELECT queries only, rollback and close. No URL, credential, signing material or secret hash was printed. An initial inspection guard stopped on textual inet-address formatting; subsequent host(inet_server_addr()) verification established the approved loopback identity. No configuration or data correction was made.

All four Insurance tables exist with zero rows; their current contents are therefore empty, not unavailable. Existing counts are listed in section 2. The 43 observation IDs were enumerated; none is GF-M3-prefixed. Existing assignment IDs **1 and 2** are Zone B/C001 and Zone B/C002, both revision 1, applicable/unverified, version milestone3-policy-demo-v3. No assignment for a GF-M3 area exists. The existing two unassigned observations remain img-obs-eaa862ea and img-obs-6e1080f7; neither is reassigned.

Collision checks found zero GF-M3 observation IDs or observation work-area names; zero GF-M3 policy assignments; zero gf-m3-% idempotency keys across Compliance evaluations/reviews and Insurance revisions/snapshots/reviews. Empty Insurance tables establish GF-M3-INC-01 is unused. The observation-keyed evidence directory above was absent, including metadata-only lexists checking. The new work-area name falls within the checked GF-M3 prefix. Existing Zone A-D decisions and records remain protected.

The newly retained derived alert key and any concurrent changes must be checked again at insertion preflight; this resume did not reconnect merely to reserve them. Current uniqueness checks do not reserve any identifier.

Actual deployed foreign keys/unique constraints inspected alongside source include:

- observations text primary key; finding -> observation and risk -> finding foreign keys; unique (detected_hazard_id, assessment_version).
- alerts observation/finding/assessment foreign keys and unique deduplication_key.
- unique work-area assignment (work_area_key, rule_id, policy_version, revision), with predecessor/configurer/verifier foreign keys.
- Compliance actor/key uniqueness; unique (evaluation_id, check_id); evaluation/observation pair uniqueness; result/evaluation/reviewer foreign keys.
- Insurance unique (incident_id, revision_number), actor/key, (incident_id, assessment_version), and assessment creator/key / review actor/key constraints.
- Insurance snapshot composite foreign keys (incident_id, draft_revision_number) -> saved revision and (compliance_evaluation_id, observation_id) -> matching Compliance evaluation, plus owner/source/review foreign keys.
- Relevant relationships use ON DELETE RESTRICT; nothing authorizes deleting a predecessor or unrelated record.

No new account or credential is required. At execution, confirm the active authenticated Safety Officer and use that same owner for I1 and its snapshots/review; Admin retains existing authorized access. Do not copy tokens or passwords into a seed script or receipt.

## 11. Future supported creation order and recovery precautions

**Future-only sequence; do not execute without separate approval of this exact inventory and the two cards.**

1. Fresh fail-closed resolver/database/revision/actor preflight, recent usable backup/recovery check, counts and exact ID/key/area/alert/asset collision checks. If state differs, stop. No migrations, reset or unrelated repairs.
2. Construct NormalizedObservation using section 4; call existing SiteRiskAgent.detect_hazards and assess, then validated persist_observation_bundle. This is the established service-level path, not arbitrary SQL and not a fabricated public upload API. Derive the two risk rows and one alert; do not insert children separately.
3. In that new-observation transaction, flush generated IDs, create only the two approved cards in the exclusively fresh directory via the storage helper, associate its returned metadata with the **new uncommitted O1**, then commit the new bundle. This does not require changing any pre-existing observation. Do not run model inference or add workflow/recommendation rows.
4. Through the normal authenticated Compliance API, create each of the four unverified revision-1 assignments and verify each via its returned ID, producing revision 2. Leave the eight unresolved policy pairs entirely unassigned. Read back exact history/source/component/version values.
5. Save exactly one twelve-policy E1 with its stable key; read back all twelve original statuses and assignment provenance. Stop on an unexpected result; do not add extra reviews or edit facts to force the matrix.
6. Append the single CR1 positive inspection using the actual C004 result ID. Verify original NON_COMPLIANT remains unchanged and effective outcome is Compliant. Read back the one-entry review history.
7. Create I1 using its stable key, which also creates revision 1. No draft edit. Save only S1 after CR1, expected_draft_revision=1. Verify the matching observation/E1/revision links and exact INR values.
8. Append only IR1 to S1 and read back immutable snapshot/review history. No second snapshot, second Insurance incident or medical-verification assertion.
9. Generate the observation-selected consolidated preview and PDF using its accepted fingerprint. Do not create a report row. Verify additions total exactly 32 rows and two files, and that all pre-existing record identities/content/counts are preserved.

Use stable keys and an external execution receipt identifying only the proposed scenario, approved payloads, returned IDs and file checksums (never secrets). Each completed matching rerun must add **zero rows and zero files**. APIs return prior matching idempotent operations; a changed payload/actor or conflicting ID requires a stop, not a fresh key or overwrite. Observation-bundle persistence rejects an existing ID: on rerun, compare/read back the matching existing synthetic bundle rather than call persistence again.

For assignments, compare exact latest payload, revision and predecessor history. An acknowledged matching revision 2 must be reused; do not reconfigure or reverify to manufacture rows. A partial revision-1 stage may be resumed only if receipt and exact approved payload/actor agree. Never guess generated numeric IDs or UUIDs.

Database transactions and file writes are not atomic together. If a file write, commit or API response fails, **stop and retain evidence of actual state**. Do not automatically delete orphan files, remove rows, roll back previously committed stages, reset sequences or overwrite assets. Reconcile the staged receipt and read-back state; obtain approval for any cleanup or deviation. A database rollback of an uncommitted new bundle does not remove created files.

## 12. Remaining blockers and explicit approval requirements

No model/API/schema blocker was identified for the **32-row** target. This is source-contract feasibility plus the already completed read-only identity/count/constraint inspection, not a claim that these new records, images or outcomes have been executed and verified live.

Required before insertion:

- Explicit user approval of the exact 32-row inventory, new fictional area/scope, disputed-mask teaching scenario, one positive-inspection assertion, independent sprain wording, amounts, timestamps, keys and two cards.
- Fresh execution-time identity/count/collision/backup checks, valid normal authenticated actor and authoritative receipt plan.
- Approval of actual future file creation and service/API writes. This Phase 0 task does not provide it.
- Acceptance of reduced demo coverage: no pending risk, partial expenses, missing-image variation, second Insurance case or multiple historical assessment snapshots.
- If the source, current database, ownership, returned statuses or evidence availability differ, stop and report the discrepancy. Do not change rules, invent data or exceed the inventory to make the count fit.

The original 43 observations and linked records, existing Zone A-D assignments, legacy evaluation/history, four accounts, credentials and existing image assets remain unchanged. No role changes, new agent, schema change, migration, seed, bootstrap or next-phase work is included.

### Resume/preservation record

On resume, git status --short and the canonical-path diff were inspected. The canonical document was untracked, so an empty git diff was not proof of completion; its actual contents still specified 112 new rows. It was therefore replaced with this lean proposal, rather than treating interrupted work as saved.

Branch: milestone-3/compliance-agent. HEAD: ae21cf62396a8f5ba7a1a2454913cccc13f6cb81. All existing tracked modifications and untracked work were preserved. Only this existing canonical proposal is changed by the resumed task. No extra document, image, seed script, receipt or application/configuration/test file was created or edited. No tests, mutations, launches or Compliance previews were run during this documentation resume; no new database connection was necessary.

**Final Phase 0 proposal: exactly 32 database rows + two synthetic PNG files. NOT APPROVED FOR INSERTION. Stop for user review.**
