# Phase 8.4D — Reporting Verification and Checkpoint

Date: 2026-11-14

Branch: `revamp/milestone-2`
Scope: final reporting regression, synthetic PDF QA, and checkpoint. Phase 8.5 is not started.

## Verification outcome

The Phase 8.4 reporting implementation passes the isolated backend suite and frontend build/lint. Targeted PDF QA exposed and fixed table contrast, a wrapped zone-table header, evidence caption/image page splitting, and a nearly empty methodology continuation page. A local Unicode fallback-font path was also added without a new package. The canonical report assembly remains shared by JSON preview and PDF download, and the score-18/stored-`Moderate` fixture continues to validate as canonical `Low`.

This is an **automated-verified checkpoint with partial synthetic PDF visual review**. It is not full PDF visual sign-off or connected Reports UI/data sign-off. Phase 8.3 connected/live-data verification also remains outstanding as recorded in the preceding phase reports.

## Report semantics and API checks

Source and regression-test review confirmed that the preview and PDF route call the same canonical report assembler, while remaining separate HTTP requests with no persisted snapshot/transaction mechanism. They may therefore observe different records and generation timestamps. The renderer does not introduce a second risk calculation.

Validated output distinguishes supported hazard-finding rows from distinct observations; canonical valid latest assessment scores from legacy stored finding bands; overall observation risk from finding risk; Pending, incomplete, missing, provisional and no-supported-finding states; individual alerts from unique observation-level cases; and unresolved alert counts from unresolved case counts. Zone frequency is not described as risk severity. Recurrence reuses distinct observation IDs per supported hazard/named area, with the established unknown-area exclusions and half-open observation-time window. The known score-18 fixture with inconsistent stored `Moderate` remains reported as canonical `Low` in validated fields.

The three existing authenticated endpoints remain in place: `GET /reports/work-areas`, `GET /reports/safety`, and `GET /reports/safety.pdf`. Existing query filters and legacy JSON fields are retained. PDF errors are sanitized; evidence candidates are selected deterministically from persisted observation IDs/metadata, resolved using the observation-bound image resolver, capped at four observations/eight images, processed in memory at bounded dimensions, and missing/corrupt optional files are skipped. No image bytes are added to JSON, and image source files are not overwritten.

## Synthetic PDF QA

Eight isolated synthetic report shapes were generated outside the application data path:

| Fixture | Scenario | Pages generated |
| --- | --- | ---: |
| A | Empty dataset | 2 |
| B | Typical small report | 2 |
| C | Large multi-page tables | 21 |
| D | Long work-area names and observation identifiers | 3 |
| E | Accented, CJK, Greek, Indic and special characters | 2 |
| F | Multiple evidence images | 5 |
| G | Missing and corrupt evidence files | 3 |
| H | Mixed risk, Pending/provisional and case statuses | 4 |

The generated outputs total 42 pages. No local Poppler, MuPDF, PDFium, or ImageMagick renderer was installed. Chromium's integrated PDF viewer was used as the temporary inspection path. Eighteen pages from the generated set were reviewed at page-fit scale: all pages of A and B, selected first/middle/later pages of C (pages 1–6, 9–10, 13–14), evidence pages 2–3 of F, and pages 1–2 of H. The visual checks found and fixed dark text inheriting a navy fill, a wrapped `Observations` column heading, captions separated from evidence images, and methodology text stranded on a nearly empty continuation page. Automated layout tests cover table colors and the evidence/methodology page preflight helpers.

The browser tool later stalled when asked to reopen the final regenerated PDF pages. Consequently the final D/E/G/H files and all unreviewed pages were not visually checked after the last layout adjustments. The 21-page fixture was sampled, not inspected page by page. Unicode fallbacks use fonts already available on the machine; FPDF emitted non-fatal `MERG NOT subset; don't know how to subset; dropped` warnings for the installed TTC fallback fonts. Glyph shaping and exact print rendering for all Unicode scripts therefore remain unverified. PDF visual QA is partial, not complete.

## Automated verification

- Focused reporting, Zone, and Recurrence tests: **52 passed**.
- Full isolated backend suite, with `DATABASE_URL` and `TEST_DATABASE_URL` cleared: **240 passed, 9 skipped**. The nine PostgreSQL integration tests were skipped because no disposable PostgreSQL test URL was configured; skipped tests are not counted as passes. The optional Ultralytics asset check logged a blocked GitHub network request; the suite still passed.
- Frontend TypeScript/Vite production build: **passed**.
- Frontend lint: **passed with five existing warnings** in `AuthContext.tsx`, `OverviewPage.tsx`, `App.tsx` (two), and `ObservationHistory.tsx`; no new Reports/evidence-viewer warnings.
- `git diff --check`: passed after final documentation updates.
- PDF tests cover PDF signature/page tree/metadata, long-table multipage generation, canonical report payload use, selected evidence, source-image preservation, dimension/orientation limits, missing/corrupt evidence tolerance, and sanitized generation failure. No dependency was added.

Test logs include expected malformed-image fixture messages and the non-fatal TTC subset warnings. The tests used isolated in-memory/mock fixtures and temporary images; no live database was used.

## Connected UI and saved-data checks

At the final environment check, ports 8000 and 5173 had no listeners. The shared SafeSite browser handle was unavailable/stalled (the prior SafeSite page had shown `chrome-error://chromewebdata/`). No services were started or restarted, no login was submitted, and no authenticated report API or Reports UI request was made. Thus download headers/filename, live preview/PDF comparisons, browser responsiveness/accessibility, and live before/after observation/assessment/alert/evidence snapshots were not verified in this phase.

No live application data was intentionally read or changed. Synthetic test data was isolated. This is not an independent before/after preservation comparison. The suite did not connect to `safesite_local` or `safesite_demo`; no YOLO model weights or baseline references were changed.

## Remaining checks

Before claiming full reporting sign-off, use an authenticated browser against the current services to verify the Reports filters, preview values, evidence links, PDF response/download metadata, and responsive behavior. Render the final representative PDFs (including every page of the large case and the final Unicode, missing-image, and mixed-status outputs) with a local PDF renderer, inspect long-table headings/page breaks/image captions, and validate the installed fallback-font behavior. If preview/download snapshot consistency becomes a requirement, introduce a single-request generation or explicit immutable report snapshot in a later scoped change; current separate requests do not promise identical snapshots.

Manual browser checklist: sign in at the same SafeSite origin as the running app; open Reports; test both date boundaries and work-area selection/Clear Filters; compare preview counts and units; download the PDF and check its filename, metadata, page count, repeated headers, page numbering, evidence labels and missing-image fallback; inspect at 390px, 768px and 1280px; verify keyboard navigation and Escape/focus behavior; capture read-only IDs/status/history snapshots before and after. Do not perform assessment or alert mutations.
