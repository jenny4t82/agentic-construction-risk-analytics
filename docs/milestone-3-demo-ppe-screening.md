# Project Demo PPE Policy — automatic provisional screening

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

The authenticated, read-only checklist endpoint now includes `demo_ppe_screening` alongside its unchanged site-policy `results`. No assignment, evaluation or review is created. The existing save workflow still saves the verified-site-policy evaluation, **not** the demo summary. Insurance continues to use saved compliance records, never this unsaved summary as a verified decision.

## Scope and provenance

- C001: `NO-Hardhat` → saved `no_helmet` / `missing_safety_helmet`.
- C003: `NO-Safety Vest` → saved `no_vest` / `missing_safety_vest`.
- C004: `NO-Mask` → saved `no_mask` / `missing_protective_mask`.
- The three requirements are assumed applicable for this educational prototype, even when the observation has no named work area. This does not claim site-policy verification, regulatory compliance or certification.
- Rule version: `project-demo-ppe-v1`. The existing catalog and deterministic `check_compliance()` matching are reused. Source IDs, recorded confidence, image availability and assessment references come from saved evidence.
- A 0.50 confidence cutoff is an explicit demo evidence-review heuristic. It does not change YOLO inference, risk scoring or the verified-assignment evaluator. Unknown, invalid or lower confidence, conflicting inspection evidence, and unavailable images remain uncertain. All results require human verification.

## Counts and formula

There are exactly three requirements, each counted once regardless of detection count or linked alerts.

- **Assessed count:** requirements with sufficient evidence for a potential violation or an attributed positive inspection supported by the existing evaluator.
- **Potential violations:** requirements with a matched negative detection, including uncertain detections. This can overlap the uncertain count.
- **Supported as met:** requirements supported by the evaluator's existing authorized, attributable positive-inspection contract. The saved-observation preview currently has no positive-inspection input path, so it cannot fabricate these results from absent detections.
- **Uncertain/unassessed:** three minus sufficiently assessed requirements. Unsupported labels do not match any rule and are reported separately as unmatched findings.
- **Percentage:** `100 × supported-as-met requirements / sufficiently assessed requirements`. The denominator is the assessed count, shown as `supported-met / assessed`, while coverage is separately shown as `assessed / 3`. If no requirement has sufficient evidence, the API returns null and the UI displays **Insufficient evidence**. A percentage is provisional and describes only the assessed subset, not all three requirements.

One clear helmet finding and no other findings therefore gives one potential violation, one assessed requirement, two uncertain requirements, and 0% supported as met among that one assessed requirement (coverage 1/3). If no requirement has sufficient evidence, the percentage is withheld. Three sufficiently evidenced negative categories give 0% provisionally supported as met. A 100% result is tested only with explicit synthetic trusted positive inspections; the live saved-observation path does not infer it.

## User flow and advanced controls

Safety Incidents → open Incident Review for the observation → automatic screening → Continue to Insurance. Policy Checklist also evaluates automatically when an observation is selected. No Admin switch or configuration is required for the demo preview. Backend authentication and all existing role restrictions remain intact, including insurance-preview permissions.

The complete twelve-rule catalog, site-policy preview, assignments, saved evaluations and review history remain under Advanced / Site Policy Management. A demo result never overwrites a saved result. Print / Save as PDF includes a separate, explicitly provisional demo section.

## Verification

Synthetic tests cover source matching, unknown areas, absence of findings, all-negative results, duplicate findings, confidence boundaries and malformed confidence, missing images, unsupported labels, positive-inspection attribution, conflicts and legacy API preservation. Application databases and migration 0005 are not used.

Authenticated browser verification remains pending while the shared page displays login. After the backend loads the changed source, manually confirm selection, automatic counts, evidence preview, Advanced sections, Continue to Insurance and the printed draft. An older backend response is shown as unavailable rather than scored in the frontend.

Validation on 2026-11-27: 84 focused backend tests passed (demo, compliance, compliance persistence and insurance regressions); 18 existing frontend checks passed; TypeScript/Vite build passed with the bundle-size warning; lint passed with five pre-existing warnings; changed-file diagnostics and `git diff --check` passed. Tests used synthetic fixtures with application/test database URL variables cleared. Live OpenAPI returned HTTP 200 but does not yet expose `demo_ppe_screening`: the running backend needs a controlled reload of the updated source. No server was stopped or restarted during this task.
