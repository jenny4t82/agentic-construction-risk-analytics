# Phase 8.4C — Reports UI and Evidence-Backed PDF

Date: 2026-11-14

Branch: `revamp/milestone-2`
Scope: presentation and PDF generation using the Phase 8.4B canonical report data. No new analytics, schema, scoring, or alert policy.

## Reports workspace

The Reports page retains the authenticated work-area and date filters and adds clear/reset behavior, timezone labeling, loading/error/empty states, and a responsive report preview. The executive summary distinguishes distinct observations, supported PPE finding rows, individual alerts, unique observation-level safety cases, and unresolved alerts versus unresolved cases.

The preview presents overall observation risk separately from validated latest finding risk and the legacy stored-band distribution. Pending, incomplete, missing, provisional, and no-supported-finding states remain explicit; no missing score is converted to zero or to an all-clear. It explains that risk is a project-defined heuristic. Case lifecycle is separate from risk and displays individual alert lifecycle counts, mixed-closed cases, unresolved counts, and review-required flags. Zone rows distinguish finding frequency, distinct observations, assessments, alerts, cases, and overall observation risk; frequency is not described as severity. Recurrence lists the existing named-area/category groups with distinct observation IDs and the established non-worker-identifying definition.

Supporting observations use the report's persisted observation references, risk, evidence availability, and case association. Authenticated image requests reuse `ObservationThumbnail` and `ObservationEvidenceViewer`; unreadable image variants now disappear into the viewer's existing unavailable state. Links use the existing `#incidents?observation_id=...` contract and `#alerts?observation_id=...` case route. No image data is included in the JSON payload.

The date controls serialize browser-local date/time values as timezone-aware ISO values. Backend filtering remains observation-time, start-inclusive/end-exclusive. The preview includes generation time and actor metadata and tells users that download is a separate request whose contents may differ if records change between requests.

## PDF design and evidence selection

The existing `fpdf2` renderer now produces a text-first A4 report with metadata, dark navy section headers, teal title treatment, readable wrapped tables, repeated table headings, automatic page breaks, and page X of Y footers. It sets PDF title, subject, creator, author, and generation timestamp metadata. A local Arial/DejaVu Unicode font is used when available; the built-in Helvetica/Latin-1 replacement path remains available when no font is installed. User-entered text is wrapped and control characters are removed before rendering.

The report sections are executive summary; overall and finding-level risk; safety-case and alert lifecycle; zone analytics; recurrence patterns; selected evidence; and methodology/limitations. Metric units, timezone offsets, half-open date boundaries, heuristic-risk limitations, recurrence limitations, and preview/download snapshot behavior are stated in the document. Empty report and empty-section messages are explicit.

PDF evidence is selected deterministically from the newest eligible observations first, with observation ID as a stable tie-breaker. The server selects at most four observations and eight images, preferring the annotated image then the original for each selected observation. Candidate paths are resolved only from persisted observation IDs and image metadata through `get_observation_image_path()`; request-supplied paths are never accepted. Pillow applies EXIF orientation, bounds the longest image dimension to 1280 pixels, flattens transparency on white, and encodes an in-memory JPEG at quality 80. Source files are not overwritten. Missing or corrupt optional images are skipped and do not fail the PDF. The appendix labels each variant and states that it is a selection, not the complete population.

Preview and PDF remain separate authenticated requests using the same canonical `get_safety_report()` assembly and filters. The PDF performs one bounded evidence-metadata query for the selected observation IDs; there is no persisted report snapshot or transactional cross-request guarantee. PDF generation errors return a generic message and log only the exception class, not paths or exception details. Existing missing-database/filter errors and download error parsing remain in place.

## Verification

- Focused reporting, Zone, and Recurrence tests: **49 passed**.
- Full isolated backend suite with `DATABASE_URL` and `TEST_DATABASE_URL` cleared: **237 passed, 9 skipped**. The nine PostgreSQL integration tests were skipped; they are not counted as passes. Other suite output included expected image-decoding/database-failure fixture logs and a blocked optional Ultralytics GitHub asset check.
- Frontend TypeScript/Vite build: passed.
- Frontend lint: passed with five existing warnings in unchanged files; no Reports page or evidence viewer warnings.
- `git diff --check`: passed after final edits.
- PDF regression coverage validates the PDF header and structure/page tree, metadata, multiple pages from long work-area tables, evidence image objects, bounded/deterministic selection, orientation/dimension processing, corrupt/missing image tolerance, and sanitized generation failure. No new package was added.
- A synthetic multi-page report was opened in the integrated PDF viewer. The title/header and generation metadata were visually visible, but the integrated viewer viewport clipped the page and did not allow reliable full-page/layout inspection. Therefore complete PDF visual sign-off is still outstanding; the checks do not claim full visual quality from the PDF signature alone.
- The shared SafeSite browser page returned `chrome-error://chromewebdata/`. No authenticated Reports UI check was possible; no service restart or login attempt was made. Responsive and keyboard behavior received source/build checks only, not connected-browser sign-off.
- All test data was synthetic or mocked. No live database, observation, alert, assessment, image evidence, or account record was changed. Model weights and the baseline branch/tag were untouched.

## Remaining work for Phase 8.4D

1. Reopen the signed-in SafeSite browser and verify filter/reset behavior, preview values, image links/previews, and responsive layout at phone/tablet/desktop sizes.
2. Review representative first, middle, and final PDF pages in a full PDF viewer, including a report with valid images, missing/corrupt images, and an empty scope.
3. Confirm downloaded filename, metadata, page numbers, repeated table headers, and long identifier/work-area readability.
4. Capture read-only before/after snapshots if connected verification accesses a local database. Do not perform real record or lifecycle mutations.
5. Record any remaining limitations, run final regressions, and make the separate Phase 8.4D checkpoint decision. Phase 8.4D is not started by this document.
