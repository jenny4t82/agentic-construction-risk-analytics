# Milestone 3 — Compliance Management (historical implementation snapshot)

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

Date: 2026-11-20<br>
Branch: `milestone-3/compliance-agent`

## Scope and safety

This is an additive compliance-management layer over the existing observation and authentication models. It does not replace `check_compliance()`, alter YOLO mappings, risk scoring, alert decisions, Safety Cases, or stored observations. The policies are project examples, not verified statutory requirements or certifications. The public preview/evaluation API accepts no client-supplied inspection assertions, worker identities, arbitrary evidence paths, or regulatory claims.

The latest catalog is `milestone3-policy-demo-v3`. It retains C001–C004 and adds C005–C012. `backend/app/detector.py` maps only the configured negative PPE classes for helmet, safety vest, and mask into the application's normalized findings. Those three checks are detector-supported for explicit *absence* evidence; absence of a detection is never a Pass. C002 and C005–C012 require explicit component inspection, human inspection, or document review and do not claim detector support. Every catalog entry remains `operational: false`.

## Policy catalog

| ID | Project-example policy | Evaluation support |
|---|---|---|
| C001 | Safety Helmet Requirement | Exact `missing_safety_helmet` / `no_helmet` violation finding can support Violation only with a verified applicable assignment. Pass requires explicit authorized inspection evidence with a reference. |
| C002 | Complete PPE Kit | Needs Review until a verified assignment supplies a non-empty component list and an authorized, referenced component-by-component inspection is supplied to the pure evaluator. The persisted-observation endpoint has no such inspection data today and therefore remains Needs Review. |
| C003 | High-Visibility Safety Vest | Exact `missing_safety_vest` / `no_vest` finding can support Violation only with verified applicability; Pass needs explicit attributed inspection evidence. |
| C004 | Protective Face Mask | Exact `missing_protective_mask` / `no_mask` finding can support Violation only with verified applicability; Pass needs explicit attributed inspection evidence. |
| C005 | Eye Protection / Goggles | Human inspection; no supported detector class. |
| C006 | Protective Gloves | Human inspection; no supported detector class in the configured YOLO mapping. |
| C007 | Safety Footwear | Human inspection; no supported detector class. |
| C008 | Fall Protection / Harness | Task/work-at-height inspection; no supported detector class. |
| C009 | Scaffolding and Platform Inspection | Human inspection-record review; no supported detector class. |
| C010 | Restricted Zone Access | Human access-policy review; no access-control/identity integration. |
| C011 | Emergency Access Clearance | Human inspection; obstruction recognition is not configured. |
| C012 | Safety Procedures and Training | Human document review; no worker identity/training-system integration. |

All rules declare category, requirement, applicability conditions, evidence expectations, policy version, automatic assessment support, and human review requirements. C001–C004 identifiers and finding mappings are retained. `Not Applicable` remains separate from Pass. Unknown, missing, or unverified applicability cannot support a Violation or Pass in the persisted API. A verified `not_applicable` assignment returns `Not Applicable`.

## Persistence model

Alembic revision `0004_compliance_management` adds four tables:

- `work_area_policy_assignments`: append-only revisions keyed to an existing observed work-area name, policy ID/version, applicability, source reference, configuration actor/time, verification actor/time, and optional C002 components. A correction creates a new revision with a `supersedes_assignment_id`; it does not rewrite older configuration.
- `compliance_evaluations`: one saved evaluation snapshot with an observation FK, actor, unique actor/idempotency key, timestamp, work area, policy version, event/evidence metadata, verified assignment references, and the complete policy definition snapshot.
- `compliance_evaluation_results`: immutable per-rule outcome and JSON snapshot for each saved evaluation.
- `compliance_reviews`: append-only reviewer decisions and notes, each with reviewer, timestamp, optional text evidence reference, and actor/idempotency key. A review never overwrites the original result.

Work areas are references to normalized existing `observations.work_area` text. There is no work-area table or invented project/worker FK. Matching trims and collapses whitespace and compares case-insensitively; the canonical saved spelling is returned. Assignment setup rejects a name not found on a saved observation. Source references are recorded as user-provided references; Admin verification is an internal workflow step and does not establish legal validity.

The migration is additive and has not been applied to any database. `safesite_local` and `safesite_demo` remain untouched. No `TEST_DATABASE_URL` was configured, so PostgreSQL upgrade/rollback execution remains an integration prerequisite. Offline migration SQL generation and static model/migration checks pass. Before applying anywhere, provision a disposable PostgreSQL database, set both the migration target and test configuration only to that database, run upgrade, tests, and downgrade/re-upgrade there, then separately arrange a verified backup and explicit authorization before any local/demo migration.

## API contracts

All routes require existing authentication. Configuration, saved evaluations, evaluation history, and review routes require Safety Officer or Admin; only Admin can verify a configuration revision. The server enforces roles.

| Method and route | Behavior |
|---|---|
| `GET /compliance/policies` | Backward-compatible catalog response; old fields remain and category/automatic/manual flags plus aggregate verified/unverified assignment counts are additive. Area names are not exposed in the aggregate catalog view. |
| `GET /compliance/observations/{observation_id}/checklist` | Existing read-only preview; now uses only latest verified assignments. No assertion in the request can affect policy applicability. |
| `GET /compliance/work-area-policies?work_area=...` | Lists current assignment revision(s), optionally for one existing area. |
| `POST /compliance/work-area-policies` | Safety Officer/Admin records a new unverified revision; `work_area`, `rule_id`, `applicability`, `source_reference`, optional C002 `required_components`. |
| `POST /compliance/work-area-policies/{assignment_id}/verify` | Admin records a new verified revision. Stale revisions are rejected. |
| `GET /compliance/work-area-policies/{assignment_id}/history` | Lists append-only revisions for the same area/rule/version. |
| `POST /compliance/observations/{observation_id}/evaluations` | Saves a snapshot using `{ "idempotency_key": "..." }`; same key/request returns the saved snapshot, key reuse for another observation is 409. |
| `GET /compliance/evaluations` | Paginated list with optional `observation_id` and `evaluation_status` filters. |
| `GET /compliance/evaluations/{evaluation_id}` | Full immutable event/policy/result snapshots plus append-only review histories. |
| `GET /compliance/overview` | Backend-derived assignment/evaluation/result/review counts, with counting units. |
| `POST /compliance/evaluation-results/{result_id}/reviews` | Safety Officer/Admin adds `decision` (`approved`, `rejected`, `more_evidence`), required note, idempotency key, and optional text reference. The disposition remains separate from Pass/Violation. |
| `GET /compliance/evaluation-results/{result_id}/reviews` | Returns append-only review history. |

Evaluation snapshots include existing observation/finding/alert IDs and statuses, evidence-availability booleans, current policy definitions, and verified assignment IDs/source references. They do not duplicate image bytes or filesystem paths. Original/annotated images remain fetched through existing authenticated evidence routes. Idempotency uniqueness is enforced per actor; a request fingerprint rejects key reuse with a different payload. Reviewer changes are appended, not destructive status transitions.

## Frontend

The existing `#compliance` page retains its saved-observation selector, deep-link, evidence viewer, and read-only preview. It now shows twelve categorized policies with detector/manual support labels. Safety Officers/Admins see work-area policy configuration sourced from existing `/reports/work-areas`, verification state/history, actual saved record metrics, a paginated/searchable evaluation list, saved evaluation evidence/incident/case links, and reviewer controls. Ordinary users cannot see these controls, and server role checks remain authoritative. Changing a work-area policy creates a new unverified revision; only Admin verification can make it influence future checklist previews. Review decisions do not change risk, alert, case, or evaluator data.

## Verification and limitations

Focused compliance tests cover all twelve catalog entries, detector/manual split, verified versus missing applicability, C002 component requirements, positive inspection attribution, existing C001–C004 behavior, role authorization, append-only configuration/review behavior, idempotency conflicts, API authentication, and unchanged alert/risk records. One end-to-end API persistence test uses only an in-memory SQLite database: it creates an assignment revision, verifies it as Admin, previews and saves an evaluation snapshot, retries idempotently, records a separate review, and confirms the evaluator result remains unchanged. No live application database was used.

Migration upgrade and downgrade SQL were generated offline against a placeholder URL and did not connect. A PostgreSQL `TEST_DATABASE_URL` is not configured, so actual PostgreSQL migration execution, PostgreSQL-specific foreign-key/index/concurrency behavior, and authenticated browser verification remain unverified. Manual checks should use an isolated PostgreSQL database and a Safety Officer/Admin session; never apply revision 0004 to `safesite_local` or `safesite_demo` without backup verification and separate authorization.
