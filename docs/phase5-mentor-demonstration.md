# SafeSite Risk Intelligence - mentor demonstration

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

Prepared 2026-12-07 for the existing local application. No repository presentation file was found. The older local mentor guide describes a different Milestone 2 demo environment; do not use its database/bootstrap commands for this presentation.

## Before presenting

- Keep the existing local services running: frontend http://127.0.0.1:5173/ and backend http://127.0.0.1:8000/health.
- Sign in normally as the existing Safety Officer if the session has expired. Do not create accounts, rerun bootstrap, migrate, reset or reseed.
- Use observation **GF-M3-OBS-01**, work area **GF-M3 Synthetic - Ground Assembly**, and incident **GF-M3-INC-01**. These are fictional teaching records, not real workers, detector output, injuries or expenses.
- Rehearse read-only navigation. Do not click Save Evaluation, save draft, verify/unverify applicability, submit review or change an alert during the saved-record presentation.

## Six-minute sequence

1. **Sign-in and Dashboard:** introduce SafeSite Risk Intelligence and the five workspaces. Show the saved observation, finding, alert and case totals; these count different kinds of records, not people or accidents.
2. **Safety & Site Risk:** open Cases and alerts, then GF-M3-OBS-01. The wider case workspace separates risk, evidence, findings and alert actions. Explain High 60 for the helmet finding and Moderate 24 for the mask finding; the overall risk uses the highest score, not their sum. View the two clearly labelled synthetic cards. The mask-negative finding is deliberately disputed for the review exercise.
3. **Compliance:** open [the synthetic observation](http://127.0.0.1:5173/#compliance?observation_id=GF-M3-OBS-01). Show the complete C001-C012 catalogue and saved evaluation. Applicability (Applicable, Not applicable, Unverified) is separate from the four assessment statuses. C004's original Non-compliant result remains visible alongside the later Compliant inspection; eight policies remain unresolved and gloves remain Not checked. Show configuration history without saving a revision.
4. **Insurance:** open GF-M3-INC-01 and assessment v1. Show draft revision 1, the frozen Compliance context, hypothetical INR 1,340.00, minor/reported-unverified severity, and the separate human review. Open the saved report/history without creating a new snapshot. Recorded and hypothetical financial bases remain distinct.
5. **Reporting:** select Consolidated Reporting and GF-M3-OBS-01. Generate the preview, show Site Risk, Safety, Compliance and conditional linked Insurance, then download the PDF. Routine observations do not need an Insurance incident. A source-change warning requires regenerating the preview, not bypassing fingerprint validation.
6. **Close:** explain that people verify site requirements, evidence, incident statements and expenses. The product supports internal review; it does not certify legal compliance, confirm insurance coverage or approve claims.

## Implemented presentation changes

- Shared crane/building brand mark and matching favicon, forest/jade identity, professional sign-in copy, five navigation groups without the old footer copy.
- Dashboard without the date/work-area panel, evidence spotlight or recent-observation feed; functional KPI icons, equal card heights, and compact recent alerts.
- Wider responsive Safety Case workspace; full dynamic policy catalogue near the top of Compliance; unchanged configuration, evaluation and review APIs.
- Insurance incident register precedes expandable portfolio analytics; errors remain visible outside the collapsed analytics. Saved financial components have readable labels and separate panels.
- Consolidated preview presents Site Risk before Safety, then Compliance and conditional Insurance. The existing PDF renderer/source-protection architecture is retained.

## Verification and limitations

- Frontend suite: **309 passed, 0 failed** using Node's test runner, serial execution and installed dependencies. Updated assertions reflect the explicitly removed controls; value/error/history checks remain. An existing extensionless TypeScript import was made explicit so the Insurance action/preview tests resolve under Node.
- Backend: **55 passed** with the existing isolated Phase 3 runner, private-configuration/network guards and in-memory fixtures. No protected-database tests or migrations were run.
- Lint passes with four existing warnings: two App effect warnings, one AuthContext fast-refresh export warning and one ObservationHistory effect warning.
- Production build passes; the existing minified bundle-size advisory remains (approximately 652 kB before gzip). No unrelated architecture/code-splitting change was introduced.
- Live Safety Officer session, C001-C012 catalogue, synthetic case/evidence, incident register, assessment v1, frozen Compliance outcome and Insurance review were inspected without saving changes.
- Actual consolidated preview and PDF requests returned HTTP 200. A browser-intercepted HTTP 409 test (not a database change) cleared the stale preview and disabled download; regeneration recovered against the live API. Existing automated tests verify PDF bytes and fingerprint paths. The browser response inspector did not expose the downloaded body's bytes in this run; no manual PDF pagination review is claimed.
- Layout checked at 1440, 768 and 390 CSS pixels for Dashboard, Compliance, Insurance, case details and Reporting. No page-level horizontal overflow was found; wide registers retain local scrolling. KPI heights match within each tested viewport. Keyboard focus and modal-close behavior retain the existing shared focus manager.
- Read-only comparison against the Phase 4 baseline: all 15 application tables unchanged, including all 32 synthetic records, 78 policy-history rows (70 prior plus 8 approved synthetic rows), and account IDs/roles/activity. Credential columns were excluded. Both evidence SHA-256 hashes match the Phase 4 receipt.
- No presentation or original crane reference asset was found in the repository. The shared vector mark uses the requested crane/building motif rather than an unrelated stock logo. Existing hand-drawn construction illustrations were reused, including the evidence-upload state.
- The selected screenshots below are genuine captures from the embedded running browser at its available viewport, not generated mockups. Responsive width measurements were performed separately. No claim of a separate physical-device test is made.

## Selected screenshots

These project-generated captures illustrate limited presentation states. They do not independently prove authentication, persistence, full workflow completion, responsive behavior at every width or PDF pagination.

- [Sign-in](./screenshots/phase5/login.png) - branding and an empty login form.
- [Safety Case workspace](./screenshots/phase5/safety-case.png) - a partial view of the labelled synthetic observation, risk and alert context.
- [Insurance register](./screenshots/phase5/insurance-dashboard.png) - a narrow, partial register/workspace view containing the synthetic incident.

The Dashboard, Compliance and Consolidated Reporting screenshots are excluded from this evidence package and retained locally pending review. The Dashboard capture contains loading placeholders; the unusually tall Compliance capture needs inspectability/privacy review; the Reporting capture exposes an internal account identifier and other observation references.

The separately recorded test and browser results retain their original dates and limitations. The selected screenshots do not extend those claims.

All pre-existing working-tree changes were retained. No database/schema/configuration changes, new demo data, authentication bypass or additional phase was introduced.
