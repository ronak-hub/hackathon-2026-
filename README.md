# Kirana Connect

Mobile-first neighbourhood business tools, with the Waste-to-Value marketplace (Problem 97) as the flagship. Modules 91-98 and 101-104 are implemented in the local build; modules 99 and 100 are intentionally out of scope.

## Current build

The frontend is a Next.js App Router PWA with API-backed workspaces for inventory/expiry, waste marketplace, Scam Shield, vendors, cash flow, invoices, fair prices, group buying, jobs, banking guides, and tourism. The browser-only demo remains available when `NEXT_PUBLIC_API_URL` is not configured.

The FastAPI backend implements mock OTP/JWT sessions, FEFO inventory and expiry, Waste-to-Value matching/request/impact, vendor discovery, cashflow, invoices, prices, cooperative groups, jobs, banking guides, tourism bookings, Scam Shield, and persisted read-state notifications for current stock/expiry alerts. OTP and public scam checks use a shared Redis rate limiter when `REDIS_URL` is configured; production startup requires Redis. A separate worker schedules in-app invoice reminders, group-order cutoff reminders, job deadline reminders, and daily expiry digests using a Redis lock. Push/SMS delivery remains unconfigured. All schema changes are migration-backed and the local SQLite demo is seeded with idempotent data.

## Local development

Prerequisites: Node.js 20+, Python 3.11+, Docker Desktop (or a PostgreSQL 16 instance).

1. Copy `.env.example` to `.env` for Compose, set a unique `JWT_SECRET`, and copy `frontend/.env.example` to `frontend/.env.local`.
2. Start PostgreSQL, Redis, the API, and notification worker: `docker compose up --build db redis api notification-worker`.
3. In `frontend/`, run `npm install` and `npm run dev`.
4. Open `http://localhost:3000`. The mock OTP is `123456`; seeded phone `9000000002` is the bakery shop owner.
5. Seed the API database with `docker compose exec api python -m app.seed`.

The browser-only demo works without the API. Its localStorage data is device-local and is not shared across accounts or devices.

## API

The API base path is `/api/v1`; local interactive docs are at `http://localhost:8000/docs`. The backend exposes auth/session, inventory/expiry, notifications, marketplace, Scam Shield, vendors, cash flow, invoices, prices, group buying, jobs, banking, and tourism endpoints.

## Deploy

### Frontend

Import the repository into Vercel with the root directory set to `frontend`. Configure `NEXT_PUBLIC_API_URL` to the deployed API base, such as `https://your-api.example.com/api/v1`, then deploy.

### API and database

The included `render.yaml` provisions a Render web service, background notification worker, and PostgreSQL database. Configure a private Redis URL for both services, `CORS_ORIGINS` to the exact Vercel origin, and a real OTP provider and credentials before production traffic. The mock OTP is for development only. Replace all local/example secrets. Never enable mock payments as real payment processing.

Alembic owns the database schema. The API container runs `alembic upgrade head` before startup; local API development should run the same migration command before seeding or serving requests. Future schema changes must add a new revision and must not edit applied migrations.

## Run frontend checks

```powershell
npm --prefix frontend run build
npm --prefix frontend run lint
```

Python/Docker checks require the backend prerequisites above. See `KIRANA_CONNECT_BUILD_GUIDE.md` for the full product contract and phased acceptance criteria.

See `PROJECT_COMPLETION_CHECKLIST.md` for local implementation status, external production gates, prerequisites, and setup commands. Run backend API and migration tests with `backend\.venv\Scripts\python.exe -m pytest backend\tests -q`.

For a fuller explanation of the app pages, roles, user workflows, architecture, modules, configuration, and known gaps, see [PROJECT_HANDBOOK.md](PROJECT_HANDBOOK.md).
