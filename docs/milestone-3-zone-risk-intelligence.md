# Milestone 3 — Severity-Aware Zone Risk Intelligence

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

## Audit of the existing behavior

Before this update, `GET /analytics/zones` grouped supported PPE violation
finding rows by the observation's free-text `work_area`. Its “highest” and
“lowest” work-area fields were ranked by finding-row frequency. The API also
returned distinct observation counts, finding-level assessment counts,
overall observation-risk band counts, alert counts, and derived safety-case
counts. The overall-risk distribution was already produced by the Phase 8.1D
`overall_risk_summary()` helper, but the per-area response did not expose a
single highest observation-risk band or the observation IDs supporting it.
The Zone Analytics page showed risk distributions but had no compact,
severity-aware comparison indicator. There is no separate persisted injury
incident model or physical zone geometry; a PPE observation is not an injury
incident.

Missing, blank, and recognized unknown/unassigned work-area labels are grouped
under `Unspecified` in Zone Analytics. This is a display bucket, not an
identified construction zone. Finding frequency, distinct observations,
assessment states, individual alerts, and observation-derived safety cases
remain different metric units.

## Added read-only zone summary

`/analytics/zones` now adds these fields to each work-area item:

- `highest_observation_risk_score` and `highest_observation_risk_band`;
- `highest_observation_risk_provisional`;
- `highest_risk_observation_ids`, containing distinct IDs tied at the maximum.

The top-level response declares `zone_risk_summary_version` and
`zone_risk_summary_methodology`. The calculation uses only the existing
Phase 8.1D `overall_risk_summary()` result for each distinct observation that
has at least one supported PPE finding in the work-area group. Each such
observation's overall score is already the maximum valid latest completed
finding score, classified by the existing canonical risk-band policy. The
work-area indicator is the maximum of those observation-level scores; it is
not a sum or average and introduces no thresholds. Tied observation IDs are
sorted for deterministic output. With no valid score, the score/band are
`null`. The area summary is marked provisional when any contributing
observation is provisional, pending, or incomplete, because unresolved data
could change the maximum.

The existing `violation_count` continues to mean supported finding rows;
`observation_count` continues to mean distinct supporting observations;
assessment counts continue to be per supported finding, while the risk-band
distribution and pending/incomplete observation buckets are per distinct
observation. Alert and safety-case metrics retain their prior units. Existing
frequency rankings and response fields are unchanged.

The Zone Analytics page adds responsive work-area summary tiles with text and
color labels, the distinct-observation/finding counts, the maximum risk,
provisional and pending/incomplete information, and a button to inspect the
supporting observations in the existing evidence drawer. The display is a
comparison, not a geographic heatmap, injury-severity assessment, or claim
about accident probability. No database, saved record, alert decision,
compliance rule, insurance calculation, or scoring policy changed.

## Verification

Synthetic backend tests cover a high-frequency/low-risk area versus a
lower-frequency/high-risk area, multiple findings in one observation,
per-observation risk distributions, pending/incomplete and unknown areas,
ties, deterministic ordering, response lineage, and empty results. The original task recorded build/lint and browser-verification claims; no separately identified completion-report artifact is packaged here. These are historical claims, not checks rerun for this documentation commit. No live database writes were part of this enhancement.
