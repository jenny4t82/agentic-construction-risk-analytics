# Phase 8.5B — Profile and Functional Settings

Date: 2026-11-14
Branch: `revamp/milestone-2`
Scope: authenticated read-only Profile and browser-local Settings. Authentication APIs, database models, and account permissions are unchanged.

## Implemented

The authenticated shell now has `#profile` and `#settings` routes in addition to the existing workspace routes. Profile reads the active `AuthUser` supplied by the existing `/auth/me`-backed context and displays only email, role, and user identifier. It does not invent a display name, creation date, or account-status field and provides no account or credential editing controls.

Settings provides two functional preferences:

- **Default landing page:** Overview, AI Safety Analysis, Safety Incidents, Safety Cases / Alert Register, Zone Analytics, Recurrence Analytics, or Safety Reports.
- **Desktop sidebar collapsed:** persistent expanded/collapsed preference. The mobile drawer's temporary open state is never persisted.

Changing the default landing page does not navigate away from the current view. The preference is applied only when the app opens without a valid explicit app route. Explicit hashes and deep links, including observation/assessment query parameters, take precedence. Existing `history` and `experimental` aliases remain supported. When startup has no explicit route, the selected route is written into the current history entry with `replaceState`, avoiding an extra navigation entry; subsequent navigation continues to use normal hash history for Back/Forward.

## Preference storage and account isolation

Preferences use a small typed, version-1 object in browser `localStorage` under `safesite.user-preferences.v1.<encoded-user-id>`. The object contains only `version`, `sidebarCollapsed`, and `defaultLandingPage`; it contains no token, password, email, role, profile data, or safety records. Invalid JSON/fields/routes fall back safely to defaults. Storage access and writes are guarded; if unavailable, the UI still updates in memory and explains that persistence is unavailable.

The old unscoped `sessionStorage` sidebar key is not migrated because it cannot be safely attributed to an account. Preferences are local to this browser/profile and are not synchronized across devices. A different authenticated `user_id` loads a separate preference key.

## Navigation, accessibility, and security

Profile and Settings are available from the shared authenticated sidebar and receive the active-page heading/state. Selecting an item closes the mobile navigation as before. Existing route protection and auth redirects remain in `App.tsx`; Profile and Settings only render inside the authenticated shell. No role is read from preferences, and the backend remains authoritative for privileged operations. The profile fields are plain text with definition-list labels; settings use a labelled native select, checkbox, status feedback, and a reset action. Existing mobile focus trapping and Escape handling for the navigation drawer remain in `useModalFocus` and `AppShell`.

No backend endpoint, authentication behavior, authorization rule, database schema, or persisted application record changed. The frontend package has no configured test runner, so no additional test dependency was introduced.

## Verification

- `npm.cmd run build`: passed (TypeScript project build and Vite production build).
- `npm.cmd run lint`: passed with five pre-existing warnings in `App.tsx`, `AuthContext.tsx`, `OverviewPage.tsx`, and `ObservationHistory.tsx`; no new warnings were introduced.
- Editor diagnostics for changed frontend files: no errors.
- `git diff --check`: passed.
- Backend auth suite: not rerun because no backend/auth contract or behavior changed.
- Connected browser verification: unavailable. The provided shared browser tab reported `chrome-error://chromewebdata/`; no service restart or login attempt was made. Thus visual, keyboard, responsive, browser-storage-denial, and live account-switching checks remain unverified.
- No database, user account, observation, assessment, alert, evidence, model weight, or API contract was modified.

## Manual verification checklist

1. Sign in, visit `#profile`, and confirm only email, role, and account identifier are displayed; verify ordinary-user and Safety Officer/Admin role labels using their respective accounts.
2. Visit `#settings`; choose each landing route and confirm the current page does not change. Open SafeSite at its base URL with no hash and confirm the selected route loads; repeat with a valid explicit route and an observation/case deep link to confirm each wins.
3. Collapse/expand the desktop sidebar, refresh, close/reopen the browser, and confirm the preference persists. Confirm mobile menu open/closed state is temporary and navigation closes it.
4. Use browser Back/Forward through selected workspace routes. Reset preferences and confirm Overview/expanded-sidebar defaults.
5. Sign in as a second account in the same browser and verify its preferences are independent; return to the first account and confirm its values remain.
6. With browser storage disabled or blocked, confirm login and navigation remain usable, preferences work for the current session, and the storage warning is shown.
7. At mobile/tablet widths, use keyboard-only navigation; check focus visibility, active route state, labels, and that Profile/Settings remain reachable.

## Remaining work

Phase 8.5C remains separate: focused branding and shared UI refinement. Phase 8.5D should perform the connected/manual scenarios above and final regression review. Phase 8.3 live analytics sign-off and Phase 8.4 connected Reports/PDF visual sign-off remain outstanding as previously documented.
