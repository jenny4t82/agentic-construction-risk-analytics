# Phase 8.5A — Profile, Settings, Branding and UI Architecture Audit

Date: 2026-11-14
Branch: `revamp/milestone-2`
Checkpoint: `3e79d1e54da4ba186591ec30c3971c469c4ce640`
Scope: source audit and implementation plan only. No application code, account, safety record, database, or Git history was changed.

## Audit summary

SafeSite is a React 19 and TypeScript single-page application built with Vite 8 and Tailwind CSS 4 utilities. The authenticated workspace is routed through hash URLs, with a responsive dark-teal sidebar and one shared shell around Overview, AI Safety Analysis, Safety Incidents, Alert Register, Zone Analytics, Recurrence Analytics, and Reports. Authentication and authorization are implemented, but the account experience is limited to sign-in/sign-up, an email/role display in the shell, and sign-out. There is no profile or settings page, no password-change or email-change operation, no account listing interface, and no persisted preference API.

The existing foundation supports a small Phase 8.5B without a database migration: a read-only profile from the current-user response and a few explicitly local UI preferences. Account mutation, notification settings, dark mode, and multi-device preference sync are not currently supported and should not be simulated in the UI.

## Existing application architecture

| Area | Current source | Implemented behavior |
| --- | --- | --- |
| Route and application composition | [`frontend/src/App.tsx`](../frontend/src/App.tsx) | Reads `location.hash`, maps legacy `history` to `incidents` and `experimental` to `analysis`, renders authenticated pages, and redirects signed-out users to login. Existing incident/case deep links use query parameters on the hash route. There are no `profile` or `settings` routes. |
| Shared navigation and identity | [`frontend/src/components/AppShell.tsx`](../frontend/src/components/AppShell.tsx), [`frontend/src/components/BrandLockup.tsx`](../frontend/src/components/BrandLockup.tsx) | Shared workspace sidebar/header, responsive mobile drawer, desktop collapse, active section, email/role label, initial avatar, and sign-out. All current sections are visible to every authenticated role; the backend remains the authorization authority. Sidebar collapse is stored in `sessionStorage`. |
| Dashboard | [`frontend/src/components/OverviewPage.tsx`](../frontend/src/components/OverviewPage.tsx) | Fetches Zone Analytics and recent alert records; summarizes finding/risk/alert/area data, with links into Alert Register and Zone Analytics. It is an overview, not a guided investigation or activity feed. |
| Safety workflow | [`frontend/src/components/ObservationHistory.tsx`](../frontend/src/components/ObservationHistory.tsx), [`frontend/src/components/ObservationRow.tsx`](../frontend/src/components/ObservationRow.tsx), [`frontend/src/components/AssessmentContextEditor.tsx`](../frontend/src/components/AssessmentContextEditor.tsx) | Observation filtering, expansion, persisted assessment details/corrections, evidence, direct observation/assessment navigation, and pending completion. |
| Safety Cases and analytics | [`frontend/src/components/AlertsPage.tsx`](../frontend/src/components/AlertsPage.tsx), [`frontend/src/components/ZoneAnalyticsPage.tsx`](../frontend/src/components/ZoneAnalyticsPage.tsx), [`frontend/src/components/RecurrenceAnalyticsPage.tsx`](../frontend/src/components/RecurrenceAnalyticsPage.tsx), [`frontend/src/components/ZoneObservationDrawer.tsx`](../frontend/src/components/ZoneObservationDrawer.tsx) | Case review, lifecycle actions, evidence-linked observations, and established Zone/Recurrence definitions. These areas reuse case/observation/deep-link contracts; their risk, lifecycle, frequency, and recurrence semantics must remain unchanged. |
| Reports | [`frontend/src/components/ReportsPage.tsx`](../frontend/src/components/ReportsPage.tsx), [`frontend/src/components/ObservationEvidenceViewer.tsx`](../frontend/src/components/ObservationEvidenceViewer.tsx) | Filtered report preview/download and evidence inspection with observation/case links. Preview and PDF are separate requests and may differ if records change between them. |
| Auth state and forms | [`frontend/src/auth/AuthContext.tsx`](../frontend/src/auth/AuthContext.tsx), [`frontend/src/auth/AuthPages.tsx`](../frontend/src/auth/AuthPages.tsx), [`frontend/src/api/client.ts`](../frontend/src/api/client.ts) | Login/signup, bearer-token storage, current-user restoration, logout, and session-expiry handling. |
| Styling and components | [`frontend/src/index.css`](../frontend/src/index.css), [`frontend/src/utils/formatters.ts`](../frontend/src/utils/formatters.ts) | Tailwind utility classes plus a small global layer for panels, status badges, auth controls, and metric colors; shared date, risk-band, and hazard formatting helpers. No separate component library or formal token package. |

`Navbar.tsx` is a legacy standalone dark-slate navigation component. A repository search finds no import/use outside its own declaration; the active application uses `AppShell`. If Phase 8.5C removes it, first retain this reference as confirmation that it remains unused and ensure no external/demo entry point imports it.

### Visual system and usability findings

- The recognizable identity is a shield/hard-hat lockup, deep teal sidebar (`#102f33`), teal actions, amber accents, and white/slate content. The favicon and `BrandLockup` support a consistent product mark in the current authentication and workspace shells.
- Typography currently uses the system sans-serif stack. Cards, badges, table layouts, input treatments, and buttons are mostly repeated Tailwind class strings. A few global CSS helpers (`.panel`, `.panel-heading`, `.status-badge`, `.auth-*`) are reused, but there is no central semantic token/variant layer.
- Most newer investigation surfaces use responsive grids, table overflow containers, explicit loading/error/empty copy, and shared modal focus management. The app shell includes reduced-motion transition handling; modal/drawer behavior is centralized in `useModalFocus`. Older analysis/dashboard elements have less uniform focus and status styling, so a targeted audit is preferable to another visual redesign.
- The app uses a responsive left navigation and one persistent header. A `Bell` icon is the Alert Register navigation icon; it is not a notification inbox or delivery feature.
- Date/time formatting defaults to the browser locale/time zone through `Intl`/`toLocaleString`; date filters serialize local UI values to timezone-aware ISO bounds. No user-selected display time zone exists. Keep this behavior unless a future request justifies a coordinated, tested time-zone preference.
- Overview calls the finding metric “Total violations” and “Highest-violation area,” while analytics pages use more explicit “supported hazard findings” and frequency wording. Align labels in a later polish phase without changing the underlying metric or implying area frequency is severity.

## Profile, authentication and access control

The SQLAlchemy `UserAccount` in [`backend/app/db_models.py`](../backend/app/db_models.py) stores `user_id`, unique `email`, `password_hash`, `role`, `is_active`, and `created_at`. There is no display name, profile photo, locale, time zone, or settings column/table. The API's `UserResponse` contains only `user_id`, `email`, and `role`; it deliberately omits password hash and account-active state.

Current endpoints in [`backend/app/main.py`](../backend/app/main.py):

| Endpoint | Access and behavior |
| --- | --- |
| `POST /auth/signup` | Public signup accepts email/password only and always creates role `user`; the strict request model rejects extra fields such as a caller-supplied role. |
| `POST /auth/login` | Verifies active account and password; returns a one-hour bearer token. |
| `GET /auth/me` | Requires an authenticated, active account; returns user ID, email, and authoritative current role. Role is loaded from the database per request rather than trusted from the JWT claim. |
| `PATCH /auth/users/{user_id}/role` | Admin-only role assignment for a known user ID. This is a backend capability, not a frontend account-management workspace; no user-list endpoint or role-management UI was found. |

Password hashes use the existing `scrypt` helper. `get_current_user` rejects missing/invalid/expired tokens and inactive accounts. `require_safety_manager` protects Safety Officer/Admin actions; `require_admin` protects role assignment. The frontend stores the access token in origin-scoped `localStorage`, restores identity by calling `/auth/me`, and clears the token on a 401/session-expired event. Signup and login are the only password flows. There is no self-service password change/reset or email verification/change endpoint.

**Recommendation:** Phase 8.5B should start with a read-only Profile page showing only the authenticated identity fields already returned by `/auth/me` (email and role; user ID can remain hidden). Do not present account status as a separately verified profile field until the API explicitly exposes a safe status contract. Do not add editable name/email fields without schema, validation, email-verification, and audit decisions. Password change/reset has meaningful credential lifecycle implications: it should be a separate, explicitly scoped security change with current-password verification, hashing, rate limits, and a token-revocation/expiry policy. It is not a cosmetic profile form.

Keep authorization server-side. Navigation visibility may explain an unavailable action, but must never replace the existing backend role checks. Preserve public signup as regular-user-only and never expose password hash or signing/token material.

## Settings inventory and scope

No account-level or application-settings endpoint/table exists. The only current UI state persistence is:

- The access token in `localStorage` (authentication state, not a user preference).
- Sidebar collapsed state and pending-analysis recovery ID in `sessionStorage` (temporary per-tab experience state).
- Filters, selected rows, expansion state, and date inputs held in component state until navigation/reload.

There is no dark theme, user-selected locale/time zone, default report template, user-specific dashboard setting, or notification preference. The application records and reviews alert lifecycle events, but has no notification delivery subsystem; notification settings would have no effect.

**Realistic local preferences for 8.5B:**

1. Persist desktop sidebar collapsed/expanded preference across browser sessions, with a reset action. It already changes the interface and needs no account/schema change.
2. Offer a small default landing-page choice (for example Overview, Safety Incidents, or last-used workspace) stored as a versioned local preference. Apply it only after successful auth when the URL has no explicit valid route; an explicit deep link must always win.
3. Keep the current light theme and browser-local date/time display. Do not add dark mode, custom time-zone controls, or report presets until every relevant page and generated report can honor them consistently.

These preferences are device/browser-local, not synced to an account and not appropriate for sensitive data. Parse stored JSON defensively, tolerate unavailable storage, version the key, and provide reset/default behavior. A future multi-device preference requirement would need an authenticated API/schema and conflict policy; it is outside this small phase.

## Investigation workflow and navigation

The core route sequence is already supported: image upload in AI Safety Analysis creates a persisted observation and assessment; Safety Incidents can open that observation, its finding details, evidence, and assessment history; alert-grade findings are reviewed in Alert Register as observation-level Safety Cases; Zone and Recurrence Analytics link to supporting observations and cases; Reports link to source observations/evidence and cases. The hash route preserves direct incident/assessment links and case navigation.

The workflow is reachable through navigation and deep links, but Overview does not provide a single guided “continue investigation” path or direct shortcuts to Safety Incidents, Recurrence, Reports, and AI Analysis. Terminology also varies between “violations,” “findings,” “alerts,” “cases,” and “risk.” The refinement should add concise unit/help text and a small set of appropriate shortcuts, not a wizard or new summary metric. Keep assessment score, observation-level risk, alert lifecycle, case status, hazard frequency, and recurrence distinct.

## Prioritized opportunities

Scale: value/demo/security/regression use **High**, **Medium**, or **Low**; complexity is relative to the current codebase.

| Priority | Candidate | User / demo value | Complexity | Security / regression notes |
| --- | --- | --- | --- | --- |
| 1 | Read-only authenticated Profile surface (email and role) with clear role explanation and sign-out access | Medium / High | Low | Reuse `/auth/me` and AuthContext; no new account writes or schema migration. |
| 2 | Settings surface for persistent sidebar state and default landing view, with reset | Medium / High | Low–Medium | Local-only, versioned preference; honor explicit hash/deep links and storage failure. |
| 3 | Consistent labels, shared badge/button/form variants, focus states, and concise dashboard workflow links | High / High | Medium | Preserve all API and metric semantics; broad visual regression risk if applied globally, so change in small components. |
| 4 | Self-service password change/reset and email editing | High / Medium | High | No current contract; requires credential lifecycle, verification/revocation, abuse controls, tests, and likely new API/schema decisions. Defer unless explicitly required. |
| 5 | Dark theme, account-synced preferences, notification settings, report-template preferences | Low today / Medium | High | No current behavior or delivery system to control; would add settings without a real effect or broaden schema/security scope. Defer. |

## Recommended implementation architecture

- Keep `AuthContext` as the source of the active `AuthUser`; do not maintain a second profile cache. A profile view should use current `/auth/me` state and display role in human-readable form.
- Add a small `UserMenu`/account navigation control to `AppShell`, with keyboard-operable Profile, Settings, and Sign out actions. Alternatively add a clear “Account” entry, but avoid duplicating a profile link in both sidebar and a menu.
- Add `profile` and `settings` to the typed hash route only in Phase 8.5B; maintain all current aliases and direct observation/case links. Unknown/invalid preference values should fall back to Overview.
- Store only non-sensitive local preferences in a namespaced, versioned key. Suggested shape: `{ version: 1, sidebarCollapsed: boolean, defaultSection: 'overview' | 'incidents' | ... }`. Keep auth token keys separate. Do not store profile data, password, role, or safety observations in the preference object.
- Use one shared preference helper that validates data, handles malformed JSON and storage exceptions, and exposes reset. Keep the system theme light until a complete accessible theme implementation exists.
- Keep user/account mutation out of this phase. If later approved, introduce a dedicated request/response schema, authorization and audit policy before implementing account edits. Any password operation must verify the existing password with current hashing helpers and define token invalidation behavior.
- In Phase 8.5C, centralize only stable semantic tokens/variants already repeated (brand colors, page background, panel, button variants, status/risk badge, form control). Continue using Tailwind; do not introduce a design-system dependency. Preserve the existing shield/hard-hat mark and amber/dark-teal identity.
- Treat `Navbar.tsx` as obsolete only after confirming its lack of references; remove it in the targeted cleanup, not as part of the 8.5A audit.

## Phase 8.5B/C/D breakdown

### Phase 8.5B — Profile and Settings

1. Add accessible Profile and Settings routes/views; expose email and role from the current authenticated user.
2. Add the local sidebar and default-landing preferences with schema validation, reset, and deep-link precedence.
3. Do not add profile/account writes or notification preferences. Keep password change/reset explicitly out of scope unless a separate auth design is approved.
4. Validate route restoration, signed-out redirects, storage failure/corruption, explicit hash precedence, responsive menu behavior, role display, and no token/PII in preferences.
5. If the backend contract remains untouched, no migration or live account write is needed. If `UserResponse` is extended, keep additions backward compatible and test with `backend/tests/test_auth.py`.

### Phase 8.5C — Branding and UI Refinement

1. Define a small semantic color/spacing/type layer using current Tailwind/CSS capabilities; standardize primary/secondary/danger buttons, fields, panels, and status/risk badges.
2. Reuse `BrandLockup`; retire the unused Navbar after a repository reference check.
3. Align Overview and workflow terms to existing metric units; add compact navigation shortcuts to the investigation workflow without changing calculations.
4. Check focus visibility, accessible names, reduced-motion behavior, contrast, error/empty/loading states, and 390/768/1280px layouts page by page.
5. Avoid redesigning reports or analytics semantics, adding a UI library, or introducing notification/dark-mode features.

### Phase 8.5D — Verification and GitHub Checkpoint

1. Run backend auth tests if API code changes, frontend TypeScript/Vite build, lint, available frontend checks, and `git diff --check`.
2. Verify local preference behavior and authenticated role presentation in the connected browser, including direct links and responsive navigation.
3. Confirm accounts, safety records, reports, evidence, and baseline refs are unchanged; capture read-only evidence where connected verification is authorized.
4. Review intended files, exclude unrelated assets/secrets/local data, then create a separately authorized checkpoint. Document connected-browser limitations instead of claiming full UI sign-off.

## Test strategy and limitations

The frontend package currently defines `build` (`tsc -b && vite build`) and `lint` (`oxlint`), but no frontend test script or test-runner dependency. Avoid adding a framework solely for simple preference validation; if a preference helper is extracted, test it with an existing project-supported strategy or add a test dependency only with clear value. Backend auth tests already cover signup role restriction, password hashing/validation, login, token authentication/expiry, inactive accounts, admin role changes, and role-based access. No test or application code was changed in this architecture audit.

Phase 8.4 remains automated-verified only: full PDF visual review and connected Reports UI sign-off are documented as outstanding in [`docs/phase-8-4d-reporting-verification.md`](./phase-8-4d-reporting-verification.md). Phase 8.3 connected/live-data sign-off also remains outstanding. This Phase 8.5A audit did not start either follow-up verification or implementation work.
