# Kirana Connect Completion Checklist

This checklist maps the current local build to `KIRANA_CONNECT_BUILD_GUIDE.md`. Modules 99 and 100 remain intentionally out of scope. A checked item means implemented in this build; acceptance is not complete until the full guide's criteria are verified.

## Current Status

- [x] Next.js 16 App Router frontend scaffold and mobile-first navigation.
- [x] Browser demo and API-backed workspaces for inventory, marketplace, safety, vendors, cash flow, invoices, prices, group buying, jobs, banking, and tourism.
- [x] FastAPI health, OTP/JWT, all 12 module API lifecycles, and public scam-check endpoints.
- [x] FEFO batch consumption logic in API sales.
- [x] Render API/Postgres blueprint, Dockerfiles, Compose database/API services, PWA manifest/offline fallback.
- [x] Frontend build and lint pass.
- [x] Backend Python compilation, full backend Ruff checks, frontend lint/type/build, 17 migration-backed API smoke tests, and 2 migration tests pass against SQLite.
- [x] 390px browser check found no horizontal overflow, unnamed buttons, unlabeled inputs, missing image alt text, or runtime errors after reload; modal Escape dismissal, Tab trapping, and focus restoration verified; [ ] full WCAG/physical-device review.
- [x] CORS preflight permits the frontend's `X-CSRF-Token` header; a regression test covers authenticated cross-origin requests.
- [x] Saved GPS coordinates feed marketplace, vendor, and fair-price distance searches; signed-in expiry alerts load for the notification panel without first opening Stock & expiry.
- [x] Persisted per-account stock/expiry notifications support unread counts, read state, deduplication, and ownership checks.
- [x] OTP and public scam-check rate limits have regression tests; Redis-backed atomic limits are implemented for production, which now requires `REDIS_URL`.
- [x] A separate Redis-lock-coordinated worker schedules due invoice reminders, group-order cutoff reminders, job-deadline reminders, and daily expiry digests as in-app notifications; [ ] worker runtime and delivery require PostgreSQL/Redis verification.
- [x] GitHub Actions workflow configured for PostgreSQL migration/seed checks, backend tests, Redis limiter integration, and frontend lint/type/build; [ ] first hosted workflow run remains unverified.
- [x] P1/P2 persistence and API lifecycles exist for vendors, cashflow, invoices, prices, cooperative groups, jobs, guides, and tourism.
- [ ] PostgreSQL migration/seed/backup-restore verification, production account/security operations, managed Redis, real Twilio credentials, public hosting, and real-phone smoke tests.

## Module Work Remaining

### P0: Auth, 91 Inventory, 104 Expiry, 97 Marketplace, 95 Scam Safety

- [x] Auth: multiple persisted roles, rotating/revoked refresh sessions, server logout/logout-all, bearer revocation, role switching, CSRF protection, and mock OTP/JWT.
- [x] 91 Inventory: product/batch APIs, FEFO sales, adjustments, wastage, configurable reorder alerts, movement history, catalogue metadata, stock reports, CSV import/export, and browser OCR bill review/confirm. The dashboard uses saved reorder thresholds and the earliest batch expiry.
- [x] 104 Expiry: effective expiry, storage/opened-on shelf life, configurable category rules, priority dashboard, grounded usage/recipe suggestions, deduplicated daily digest, monthly wastage report, and inventory-to-97 listing handoff.
- [x] 97 Marketplace: browse/search, verified-supplier filtering, coordinates/OpenStreetMap links, organisation settings/preferences and reload, explainable matches, recurring listings and repeat drafts, request lifecycle, dual pickup confirmation, messaging, mock payment UI, ratings, impact, verification/report moderation, and lifecycle tests.
- [x] 95 Scam Shield: public heuristic checker/rate limit, eight lessons/quizzes and Scam-savvy badge, saved progress, consent-based reports, keyed identifier aggregation, admin report moderation, job-offer checklist, and published-alert API/UI. Screenshot object storage and production alert operations remain external gates.
- [x] P0 core acceptance: migration-backed two-account lifecycle, FEFO expiry, match reasons, pickup code, and impact tests.

### P1: 92, 93, 94, 96, 102

- [x] 92 Vendors: profile create/update/search, coordinates/map links, verified/open/radius filters, services/pricing/languages, reviews, favourites, leads, verification request/admin approval, dashboard, and lifecycle tests.
- [x] 93 Cash flow: accounts, persisted transactions, recurring bills, summary totals, deterministic 30/60/90 forecasts, projected cash-gap days, advice, forecast snapshots, and UI.
- [x] 94 Invoices: clients with address/GSTIN, line items, status transitions, public share token, browser print, WhatsApp/email share, mock/partial payments, scheduled in-app reminders, aging summary, and lifecycle tests.
- [x] 96 Fair prices: catalogue, publish/community submission, normalized unit-price conversion, verified/source/stale flags, distance search, history, sorted public search, basket compare, and UI.
- [x] 102 Group buying: group creation/join, organiser orders, tiers, MOQ progress, exact member totals, delivery split, status lifecycle, transparency fields, mock payment, and UI.

### P2: 98, 101, 103

- [x] 98 Jobs: seeker profile, ranked skill/location/language matches, missing-skill training, employer posts, applications/status lifecycle, scam guard, and UI.
- [x] 101 Banking: 12 English/Hindi guides, metadata, step navigation, browser read-aloud, glossary, grounded Q&A API, persisted progress, and UI.
- [x] 103 Tourism: operator service details, availability/blackouts, category/language/price search, capacity-safe bookings, exact base/tax/fee breakdown, booking lifecycle, reviews, and UI.

### Shared Product/Release Gates

- [x] Add an initial Alembic migration and remove import-time `create_all`; future module schema changes still need separate revisions.
- [x] Migration-backed API smoke tests cover a lifecycle path for all 12 in-scope modules, plus CORS and notification ownership/read-state regressions.
- [x] Add regression coverage for admin-only routes, OTP attempt/request and public-check limits, plus cross-user access to inventory, vendor, cashflow, invoices, expiry, scam reports, listings, jobs, banking progress, group orders, and tourism bookings.
- [x] The API smoke suite disposes its SQLite engine and removes its unique temporary database under pytest and direct unittest runs.
- [x] Add negative pickup-request authorization/transition checks and verify non-organizers cannot update group orders.
- [x] Add representative same-role cross-account checks for inventory, expiry, marketplace listings/requests, vendors, cashflow, invoices, group orders, jobs, banking progress, tourism bookings, scam reports, and notifications. Price listings are public and have no owner mutation API.
- [x] Cover negative workflow edges for pickup actors/completed requests, group MOQ confirmation, and invalid status values for invoices, group orders, jobs, and tourism bookings.
- [x] Define and enforce allowed status transitions for invoices, group orders, job applications, and tourism bookings; tourism operators manage bookings and tourists can cancel their own.
- [ ] Upload validation is blocked until upload endpoints/storage are implemented; add size/type/private-storage validation and tests with that feature.
- [x] Fresh SQLite migration followed by two seed runs completes with stable row counts; PostgreSQL repeat-seed remains unverified locally.
- [x] Persisted stock/expiry notification inbox and expiry digest API exist.
- [x] Schedule invoice/group/job reminders and daily expiry digests as in-app notifications; [ ] web-push and SMS delivery are not implemented.
- [x] Add PostgreSQL/Redis CI workflow with migration, repeat-seed, API, and Redis-limiter checks.
- [ ] Run the hosted workflow and verify backup/restore and production CORS.
- [ ] Expand full English/Hindi translations and complete WCAG AA keyboard/screen-reader review.
- [x] PWA manifest and offline fallback are present; IndexedDB queued writes and safe read-only shell caching remain optional offline extensions.
- [ ] Add upload storage/private URLs, size/type validation, logging with request IDs, audit logs, user export/delete, and production monitoring.
- [ ] Deploy frontend to Vercel and API/database to Render; run a real-phone smoke test and complete the guide's Definition of Done.

## Prerequisites

| Requirement | Status | What to do |
|---|---|---|
| Node.js 20+ and npm | Installed: Node 20.18.0, npm 10.8.2 | Frontend dependencies are in `frontend/package-lock.json`; `npm ci` passes. One transitive ESLint package warns that Node 20.19+ is preferred; update from https://nodejs.org/en/download to 20.19+ or 22 LTS for a warning-free install. |
| Python 3.11+ | Installed: Python 3.12.10, user scope | Use `backend/.venv`; runtime packages from `backend/requirements.txt` are installed. |
| Git | Installed: Git 2.56.1.2, user scope | Git executable is under `%LOCALAPPDATA%\Programs\Git\cmd\git.exe`. Open a new terminal or add that directory to PATH, then run `git --version`. |
| Docker Desktop + WSL 2 | Docker Desktop is installed; Docker Engine was not running at last check | Start Docker Desktop and confirm `docker info` succeeds. Alternatively use a PostgreSQL 16 instance and point `DATABASE_URL` at it. |
| PostgreSQL 16 | Not installed locally | Docker Compose supplies it, or use a hosted PostgreSQL service for local API tests. |
| Redis 7 | Compose service configured; production service not provisioned | Compose starts Redis locally. Configure a private managed Redis URL as `REDIS_URL` for production; the API refuses production startup without it. |
| GitHub authentication | Not configured here | Sign in with Git Credential Manager/VS Code before connecting or pushing to `ronak-hub/hackathon-2026-`. Username alone is not authentication. |
| Twilio Verify | Needed only for production phone OTP | Create a Twilio Verify service and set `OTP_PROVIDER=twilio`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_VERIFY_SID`. Docs: https://www.twilio.com/docs/verify. Local development uses OTP `123456`. |
| Vercel + Render accounts | Needed to deploy | Vercel frontend docs: https://vercel.com/docs. Render blueprint/deploy docs: https://render.com/docs. Configure `NEXT_PUBLIC_API_URL` and exact `CORS_ORIGINS`. |
| Tesseract OCR | Browser OCR implemented with `tesseract.js` | Bill photos are read in the browser, parsed into reviewable line items, and confirmed through the API. Server-side OCR/LLM vision remains optional. |
| Anthropic API key | Optional; AI wrapper/photo assist is not implemented yet | Add only when the LLM tasks are implemented. Keep it in the host's secret manager, never in Git. |
| Object storage / VAPID | Optional later; upload and push notifications are not implemented | Select S3-compatible storage and generate VAPID keys when those modules are built. |
| Maps API key | Not required for OpenStreetMap | GPS coordinates can be saved and used by radius searches; geocoding typed addresses and embedded map tiles are not implemented. OSM links need no API key. |

## Frontend Dependencies

The current frontend uses Next.js, React, TypeScript, ESLint, and `tesseract.js` for browser bill OCR. Additional packages are not required for the local implementation.

## Install and Verify

Run in PowerShell from the project root (or use the absolute paths below if no project folder is open):

```powershell
npm --prefix frontend ci
npm --prefix frontend run build
npm --prefix frontend run lint
backend\.venv\Scripts\python.exe -m compileall backend\app
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
backend\.venv\Scripts\ruff.exe check backend
frontend\node_modules\.bin\tsc.cmd --noEmit -p frontend\tsconfig.json
```

Install developer test/lint tools with `backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt`. Planned OCR, storage, push and LLM packages are separated in `backend/requirements-optional.txt` and are not needed to run the current slice.

Start local services after Docker Desktop is running:

```powershell
docker compose up --build db redis api
docker compose exec api python -m app.seed
npm --prefix frontend run dev
```

For production, copy `.env.example` for Compose and `frontend/.env.example` to `frontend/.env.local`. Set strong secrets and provider credentials in the hosting dashboard, not in committed files. Do not deploy with `OTP_PROVIDER=mock` or the sample JWT secret.

## Recommended Completion Order

1. Establish tracked Git history and authenticate/configure the intended remote; current project files are untracked.
2. Run the hosted CI workflow; verify the migration chain, seed idempotency, and backup/restore on PostgreSQL.
3. Complete negative permission/security, upload validation/storage, i18n, accessibility, and monitoring gates.
4. Configure production secrets and real OTP/payment/storage services in host secret managers.
5. Deploy frontend/API/database, then run URL, PWA, and real-device acceptance checks.
