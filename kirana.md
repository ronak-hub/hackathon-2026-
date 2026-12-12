# Kirana Connect — Project Status

## Overview

Kirana Connect is a mobile-first neighbourhood business platform. The local build includes a Next.js App Router PWA, a FastAPI API, SQLAlchemy persistence, Alembic migrations, and a browser-only demo mode. Modules 99 and 100 are intentionally out of scope.

The local implementation covers modules 91–98 and 101–104. This is not a claim that every product-guide acceptance criterion or production gate is complete; see the linked checklists below.

## Implemented Modules

| Module | Local implementation |
|---|---|
| 91 — Inventory | Products and batches, FEFO sales, adjustments, wastage, reorder alerts, movements, reports, CSV import/export, browser bill OCR review and confirmation |
| 92 — Vendor discovery | Vendor profiles, verified/search filters, radius search, reviews, favourites, leads, and verification workflow |
| 93 — Cash flow | Accounts, transactions, recurring items, summaries, 30/60/90-day forecasts, gap warnings, and advice |
| 94 — Invoices | Clients, line items, enforced invoice transitions, share token, browser print, active-invoice reminders, and cumulative partial/mock payments |
| 95 — Scam Shield | Public heuristic checks, lessons/quizzes, progress, reports, moderation, and scam alerts |
| 96 — Fair prices | Price listings, normalized unit comparisons, source/stale indicators, distance search, history, and basket comparison |
| 97 — Waste-to-Value marketplace | Listings, organisation preferences, explainable matching, requests, pickup confirmation, messaging, ratings, moderation, and impact |
| 98 — Jobs and skills | Seeker profiles, ranked matches, training resources, employer posts, applications, and scam guard |
| 101 — Banking guide | English/Hindi guides, glossary, read-aloud, grounded Q&A, and saved progress |
| 102 — Group buying | Groups, members, quantity tiers, MOQ progress, organiser-gated order transitions, confirmed-only mock payments, and per-member totals |
| 103 — Tourism | Operator services, availability/blackouts, capacity-safe bookings, participant booking inbox, operator-managed outcomes, tourist cancellation, price breakdown, and reviews |
| 104 — Expiry | Effective shelf life, category rules, priority dashboard, usage guidance, wastage reports, and inventory-to-listing handoff |

## Shared Features Added

- Mock OTP login (`123456` locally), JWT access/refresh sessions, logout/revocation, and role selection.
- Persisted, user-scoped stock/expiry notifications with unread counts, read state, deduplication, and ownership checks.
- A separate worker schedules due invoice reminders, group-order cutoff reminders, job-deadline reminders, and daily expiry digests into the in-app inbox. It uses a Redis lock to coordinate worker instances; PostgreSQL/Redis runtime verification and push/SMS delivery remain open.
- Invoice, group-order, job-application, and tourism-booking status transitions are validated by the API. Invoice payments accumulate against the balance and reject overpayment; tourism operators manage booking outcomes while tourists may cancel their own bookings.
- GPS coordinate persistence used by marketplace, vendor, and fair-price radius searches; OpenStreetMap links are used instead of embedded map tiles.
- CORS allows the frontend's `X-CSRF-Token` header for authenticated cross-origin requests.
- OTP and public scam-check limits use an atomic shared Redis counter in production; production startup requires `REDIS_URL`. Local Compose includes Redis.
- GitHub Actions CI is configured for PostgreSQL migrations, repeatable seeding, backend tests, Redis limiter integration, and frontend checks; the hosted workflow has not yet run.
- Migration-backed schemas, local SQLite demo seed, Dockerfiles/Compose, Render API/Postgres blueprint, and PWA offline fallback.

## Run Locally

Frontend:

```powershell
npm --prefix frontend run dev
```

Backend, from the repository root:

```powershell
Set-Location backend
$env:APP_ENV = 'development'
$env:DATABASE_URL = 'sqlite:///./local-api.db'
$env:CORS_ORIGINS = 'http://localhost:3000'
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The current local URLs are `http://localhost:3000` (frontend) and `http://127.0.0.1:8000/api/v1/health` (API health). API docs are available at `http://localhost:8000/docs` in development.

## Verification

The latest local checks passed:

```powershell
npm --prefix frontend run lint
frontend\node_modules\.bin\tsc.cmd --noEmit -p frontend\tsconfig.json
npm --prefix frontend run build
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
backend\.venv\Scripts\ruff.exe check backend
```

The migration-backed suite has 17 API smoke tests and 2 migration tests. A fresh SQLite migration and two seed runs completed with stable row counts. Worker tests cover all four in-app delivery types, one-time dispatch, and skipping reminders for paid invoices. Browser checks covered local sign-in/sign-out, notification read state across reload, location filtering, CORS preflight, and a 390px viewport check with no horizontal overflow or missing accessible names. The shared modal now supports Escape dismissal, keeps keyboard focus inside, and restores focus on close. No runtime errors occurred after reloading the shared local page.
The Redis integration test skips without `REDIS_URL`; run it against a disposable Redis instance with `backend\.venv\Scripts\python.exe -m pytest backend\tests\test_rate_limit_redis.py -q`.

## Remaining Before Production

- **Repository/deployment:** project files are currently untracked in Git; establish tracked history and the authenticated remote before deploying.
- **Database/operations:** verify migrations, seed idempotency, backups/restore, and CI on PostgreSQL; configure production monitoring and error/request logging.
- **Credentials/services:** configure Twilio Verify and host secrets; replace mock payments where real payment is required. No public deployment has been performed.
- **Notifications:** verify the worker against PostgreSQL/Redis and configure its hosted runtime; web push/SMS delivery remains unimplemented.
- **Security/privacy:** continue expanding route-level IDOR/permission coverage; add private upload storage/validation, audit logs, and user export/delete. Upload validation is blocked until upload endpoints/storage are implemented.
- **Product acceptance:** finish full English/Hindi coverage and WCAG review, embedded maps/address geocoding, voice entry, photo/AI listing assist, UPI simulator, invoice PDF and external reminder channels, and physical-device testing.

## Project References

- [Project handbook: pages, workflows, features, architecture, and setup](./PROJECT_HANDBOOK.md)
- [Project completion checklist](./PROJECT_COMPLETION_CHECKLIST.md)
- [Build and acceptance guide](./KIRANA_CONNECT_BUILD_GUIDE.md)
- [README and deployment instructions](./README.md)
