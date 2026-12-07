# SafeSite local application setup

> Historical documentation snapshot. Scope, status, database-state statements and test/browser results describe the recorded date or stage, not fresh verification for this commit. Later source and execution records supersede earlier pending/deferred statements. Commands are not authorization to migrate, bootstrap, seed or change data.

This is the normal local educational prototype environment. It uses `safesite_local` on a local PostgreSQL server and the existing YOLO checkpoint. At the original setup verification, the fresh database was verified with zero safety observations, hazards, assessments, and alerts; those records appear only after actual submissions through the application. An empty result does not establish that any site is safe.

Those historical empty-database counts are not a present inventory. See the later [Phase 4 reconciliation receipt](./phase4-execution-receipt.md). No database was queried for this documentation packaging.

## Prerequisites

- Local PostgreSQL, the repository's `.venv-yolo/Scripts/python.exe`, `weights/best.pt`, and frontend dependencies installed with `npm install` in `frontend/`.
- Supply `DATABASE_URL` privately through the process environment or repository-root dotenv, targeting **exactly `safesite_local`**, PostgreSQL port **5432**, and `localhost`, `127.0.0.1` or `::1`. The shared resolver validates the URL; wrong database names are **rejected, never rewritten**. Remote/omitted/socket/multi-host targets and URL query options are refused. The supported driver forms are `postgresql+psycopg` (preferred installed project driver) and `postgresql`.
- Selection uses variable presence: an inherited value wins, including an empty value that now **fails** rather than falling back. Dotenv is read only when needed, without interpolation or process-environment mutation. Duplicate declarations, appended setting text, missing/empty values and invalid URL structure fail with fixed messages that do not print configuration.
- Application and Alembic use the same profile selection. Explicit `SAFESITE_DATABASE_PROFILE=test` requires a nonempty approved `TEST_DATABASE_URL` paired exactly with `DATABASE_URL`; it never falls back to local. A present-but-empty test URL is an error even without a profile flag. Leave test-selection variables **absent**, not empty, for local/demo operation. Conflicting explicit profiles and test selectors are rejected.
- Supply a valid `SAFESITE_JWT_SECRET` separately through the authorized private setup process. Launchers no longer generate secrets or append settings to private files, even when the last line lacks a newline. Malformed configuration requires separate authorized correction, never automatic repair.
- Create a database named `safesite_local` once in pgAdmin or another PostgreSQL administration tool if it does not exist. Check for an existing database first; do not replace one that already contains data. Do not copy records from `safesite_demo`.

## Migrate and create local accounts

Run from the repository root in PowerShell:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File '.\scripts\migrate_local_database.ps1'
& '.\.venv-yolo\Scripts\python.exe' -m backend.app.bootstrap_local_accounts
```

These commands are **execution instructions, not authorization**: obtain backup/recovery verification, migration rehearsal and explicit execution approval first. The local wrapper validates the exact target; Alembic verifies database identity and role on the **same connection** used for migration. A generic local Alembic invocation uses the same resolver. Account bootstrap retains current-database and migration-head checks and refuses conflicting existing accounts. No schema update or bootstrap was performed during the code-only remediation.

Set `SAFESITE_LOCAL_ADMIN_PASSWORD`, `SAFESITE_LOCAL_OFFICER_PASSWORD`, and
`SAFESITE_LOCAL_USER_PASSWORD` privately in the ignored repository-root `.env`
or process environment. Each must have at least eight characters.
Identities are `admin`, `officer`, and `user` at `safesite.local`.
For existing accounts supply their current passwords; conflicting values cause
an error and never reset an account. Missing settings fail before creation.
Ordinary backend startup does not require bootstrap passwords.


These accounts are for local academic development only. Keep their passwords private. Public signup still creates only a regular user.

## Start the application

In one PowerShell terminal at the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File '.\scripts\start_local_backend.ps1'
```

In a second terminal:

```powershell
cd frontend
npm.cmd run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173/#login` and sign in as the local Safety Officer. The backend listens on `127.0.0.1:8000`; Vite proxies its API calls. The backend script validates `safesite_local`, loads `weights/best.pt`, and requires separately configured signing material. It neither provisions signing settings nor runs migrations. Missing database configuration no longer silently enables a stateless local operation; isolated API tests must explicitly override the database dependency.

The local safety records from the earlier connected verification were cleared on 2026-11-06 while the schema and three local accounts were retained. Phase 7A subsequently submitted four existing real images through the normal persisted workflow to verify work-area editing and report filters. Those four named Phase 7A verification observations and their linked safety records were then removed from `safesite_local`; their eight owned stored image files were also removed. At the end of that historical Phase 7A verification, the local database again had zero observations, detected hazards, risk assessments, and alerts, with all three active local accounts retained. Use **AI Safety Analysis** for fresh manual uploads. Empty results for any selected period or work area do not establish site safety.

## Preserved mentor fallback

The existing `safesite_demo` database is a distinct optional reference environment with separate `.demo` accounts and the [mentor walkthrough](./local-mentor-demo.md). Demo entry points require an explicitly configured **exact demo target**; they cannot derive it from a local URL. The demo bootstrap's historical migration-head guard is unchanged and may prevent bootstrapping against a newer schema; do not bypass it. No demo database was contacted during remediation.

PostgreSQL integration runners keep their explicit paired `DATABASE_URL` / `TEST_DATABASE_URL` selection and dedicated role/endpoint guards. There is no fallback from a test target to local. Compliance tests require their dedicated role; Insurance tests retain `127.0.0.1:55440` and their restricted runner role. Existing disposable-database preflight/ownership/schema protections remain required; URL validation is not permission to run tests or migrations. Do not run the full backend suite to validate configuration.

The database-disconnected configuration checks are in [test_database_configuration_isolated.py](../backend/tests/test_database_configuration_isolated.py). Run that file directly with the selected interpreter and `-I -B`. The runner creates its own allowlisted child environment and installs guards before application/test imports; it refuses ordinary test collection and blocks private configuration variants/catalogued secret paths, drivers, sockets, real engines/sessions and SQL. Only synthetic/fake dependencies are tested. Legacy tests which relied on empty-environment stateless behavior need explicit dependency injection before running; no live verification is implied by pure tests.
