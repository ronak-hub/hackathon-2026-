# Kirana Connect Project Handbook

This handbook describes the current Kirana Connect application: its purpose, screens, user workflows, implemented modules, technical architecture, development commands, verification, and known limitations. It is an implementation guide, not a promise that every product requirement or production gate is complete.

## 1. Product at a glance

Kirana Connect is a mobile-first neighbourhood business platform for small shops, local service providers, reuse organisations, customers, job seekers, and tourists. It brings day-to-day shop tools together with local discovery and community services. Waste-to-Value (module 97) is the central marketplace workflow: businesses can offer surplus materials, while eligible buyers can discover listings and coordinate verified pickups.

The local build includes 12 in-scope product modules: 91–98 and 101–104. Modules 99 and 100 are intentionally out of scope.

### Product goals

- Help small businesses track stock, expiry, sales, cash flow, and invoices.
- Keep usable surplus in circulation through nearby listings and coordinated pickups.
- Make local service, fair-price, job, banking, group-buying, and tourism information easier to use.
- Apply account ownership and role checks to user-specific actions.
- Work as a responsive web application, with a browser-only demo mode for selected workflows.

## 2. Application map and pages

The desktop app has a grouped left navigation and a top bar with location, marketplace shortcut, sign-in/sign-out, and notifications. On narrow screens, the primary navigation is Overview, Stock & expiry, Waste marketplace, Safety, and Banking guide; other screens are in More.

| Navigation page | What users do there | Main modules |
|---|---|---|
| **Overview** | See a shop snapshot, stock and restock indicators, nearby reuse opportunities, and shortcuts into stock or marketplace actions. | 91, 97, 104 |
| **Stock & expiry** | Create and edit products, receive batches, record sales and wastage, review stock reports and expiry priorities, import/export CSV, scan a bill in the browser, and turn an eligible batch into a surplus listing. | 91, 104 |
| **Waste marketplace** | Browse and filter surplus; manage personal listings; set reuse-organisation details/preferences; request and process pickups; exchange messages, confirm pickup, rate completed exchanges, and view impact. | 97 |
| **Money** | Record income/expenses, manage accounts and recurring bills, and view summaries, forecasts, cash gaps, and advice. | 93 |
| **Invoices** | Maintain clients, create and print invoices, share invoice links, schedule in-app reminders for active invoices, and record mock payments against balances. | 94 |
| **Safety** | Use public scam checks, learn through short lessons/quizzes, track learning progress, submit reports, and view published scam alerts. | 95 |
| **Discover** | Search local vendor profiles, use distance/verification/open filters, view services, favourite providers, submit leads/reviews, and manage an owned profile. | 92 |
| **Fair prices** | Publish and compare price observations, compare normalized unit prices, view stale/source information and history, and compare a basket. | 96 |
| **Group buying** | Create or join a group, organize a pooled order, add quantities while it is open, review MOQ and per-member totals, and advance the order through its lifecycle. | 102 |
| **Jobs & skills** | Maintain a seeker profile, browse ranked matches and training suggestions, apply to jobs, or publish jobs as an employer. | 98 |
| **Banking guide** | Browse educational English/Hindi guides, use the glossary/read-aloud experience and grounded guide Q&A, and save guide progress. | 101 |
| **Local trips** | Discover local tourism services, set/view availability, book with capacity checks and transparent pricing, and manage or cancel bookings according to role. | 103 |

### Shared interface elements

- **Location:** location label/address and saved coordinates support distance-based discovery. OpenStreetMap links are used; embedded maps and typed-address geocoding are not implemented.
- **Notifications:** the signed-in inbox shows persisted, user-scoped inventory/expiry notices and worker-created reminders/digests. Read state is stored. External push and SMS are not implemented.
- **Sign-in:** select a role and enter a phone number, request an OTP, then verify the code. Local mock OTP is `123456`; it is not production authentication.
- **Dialogs:** shared dialogs support Escape to close, keyboard focus containment, and focus restoration to the opener.

## 3. Roles and access

The sign-in flow offers these roles:

| Role | Typical capabilities |
|---|---|
| `shop_owner` | Manage owned stock, listings, vendor/shop functions, cash flow, invoices, jobs, group orders as an organiser, and tourism services/bookings where applicable. |
| `customer` | Discover services, join groups, contribute group-order quantities, request eligible pickups, compare prices, book tourism services, and use public safety/banking features. |
| `org_buyer` | Configure a reuse organisation and request eligible food-surplus or regulated-material pickups when verified. |
| `vendor` | Publish/manage a vendor or tourism-service profile, availability, and applicable operator workflows. |
| `job_seeker` | Save a seeker profile, review job matches/training, and apply for open jobs. |
| `admin` | Access specifically protected moderation and verification operations; this role is not exposed as a selectable public login role. |

The API is authoritative for authorization. Frontend visibility is a usability aid, not an access-control boundary. A user should only be able to modify owned records or perform role-appropriate actions; sensitive cross-account lookups generally return 404 to avoid exposing record existence.

## 4. Core user workflows

### 4.1 Sign in and session lifecycle

1. Select the account role and provide a phone number.
2. The frontend calls `POST /api/v1/auth/otp/request`.
3. Enter the one-time code and call `POST /api/v1/auth/otp/verify`.
4. The API returns an access token and session/CSRF material. The frontend stores access-session state in browser session storage and uses the API client for authenticated calls.
5. Sign out calls the server logout endpoint and clears local session state. Refresh-token rotation and revocation are handled by the API.

Local development uses the mock code `123456`. Production requires a real OTP provider and strong secret configuration.

### 4.2 Stock, FEFO, and expiry-to-listing

1. Add a product with unit, reorder threshold, food/storage details, and optional batch expiry.
2. Receive additional stock as a new dated batch or record a sale.
3. Sales consume eligible stock in FEFO order (earliest expiry first); expired stock is rejected.
4. Review low-stock notices, movement/report data, and the expiry dashboard. Effective expiry can incorporate storage and opened-on shelf-life information.
5. Log wastage when needed. For an eligible batch, create a draft marketplace listing and publish it; listing quantity is deducted from the source batch. Cancelling an eligible listing returns remaining quantity.
6. CSV import/export and browser-side bill OCR are available. OCR output is reviewed before the user confirms inventory changes.

### 4.3 Waste marketplace pickup

1. A supplier creates a listing with category, quantity, price type, and availability window.
2. The listing is published and matching logic scores eligible reuse organisations using their profile/preferences and location.
3. A buyer requests an available quantity. Food-surplus and regulated-material rules restrict requests to verified eligible organisations.
4. The supplier accepts/rejects and can schedule pickup. The buyer and supplier each confirm pickup using the pickup code; completion and impact are recorded only after the confirmation rules are met.
5. Participants can message and rate the exchange. Listing and request ownership/participant rules are enforced by the API.

### 4.4 Invoice and payment

1. Create a client, then create an invoice with line items, tax, discount, due date, and notes.
2. A draft can be marked sent; active invoices can have reminders scheduled.
3. The worker dispatches due reminders to the in-app inbox. Reminders are cancelled for draft, paid, or cancelled invoices.
4. Mock payments can be recorded only for active invoices. Payments accumulate against the outstanding balance; an overpayment is rejected. This is a demo flow and does not collect real money.
5. Paid and cancelled invoices are terminal in the current status workflow.

### 4.5 Group order lifecycle

1. A user creates a group and shares its join code.
2. Members join; the organiser creates an order with cutoff, minimum quantity, terms, and optional price tiers.
3. Members add quantities while the order is open. The organiser locks it to stop item entry.
4. The organiser confirms after MOQ is reached, or cancels when MOQ is missed.
5. Confirmed orders can advance to ordered, delivered, and closed. Mock payments are available only after confirmation.

### 4.6 Jobs and tourism

- **Jobs:** an employer posts an opportunity; a seeker sets skills, availability, and preferences, reviews ranked matches, and applies. Only the employer who owns the job can change an application, using allowed application transitions.
- **Tourism:** an operator publishes a service and availability. A tourist books a date and participant count subject to capacity. Tourists may cancel their own pending/confirmed booking; the operator confirms/declines pending bookings or completes confirmed bookings. Booking lists are scoped to the logged-in tourist or operator.

## 5. Module capabilities

| Module | Name | Implemented local capabilities |
|---|---|---|
| **91** | Inventory | Products/batches, FEFO sales, stock adjustments and wastage, reorder alerts, movements, catalogue metadata, reports, CSV import/export, browser OCR bill review/confirmation. |
| **92** | Vendor discovery | Vendor profiles, category/search and distance filters, verification workflow, favourites, leads, reviews, and owner dashboard. |
| **93** | Cash flow | Accounts, transactions, recurring items, summaries, 30/60/90-day forecast snapshots, projected cash gaps, and advice. |
| **94** | Invoices | Clients/line items, share token, print/share UI, status transition validation, active invoice reminders, in-app reminder worker, cumulative mock/partial payments. |
| **95** | Scam Shield | Public heuristic checks and rate limits, job-offer checks, lessons/quizzes, saved progress, consent-based reports, identifier aggregation, admin moderation, published alerts. |
| **96** | Fair prices | Price submissions/listings, unit normalization, source/staleness indicators, distance search, history, and basket comparison. |
| **97** | Waste-to-Value | Listings, verified reuse-organisation profiles/preferences, explainable matching, request/pickup lifecycle, participant messages/ratings, moderation, and impact. |
| **98** | Jobs and skills | Seeker profile, ranked skill/location/language matching, training suggestions, employer posts, application lifecycle, and scam guard. |
| **101** | Banking guide | English/Hindi guide content, glossary, step navigation, browser read-aloud, grounded Q&A, and per-user progress. |
| **102** | Group buying | Groups/members, organiser-created orders, quantity tiers, MOQ progress, member totals/delivery split, state transitions, and mock payments. |
| **103** | Tourism | Operator services and availability/blackouts, category/language/price discovery, capacity-safe bookings, price breakdown, participant booking list, review workflow. |
| **104** | Expiry monitor | Effective expiry, storage/opened-on shelf life, category rules, priority dashboard, grounded suggestions, daily digest, monthly wastage reporting, inventory listing handoff. |

For detailed acceptance requirements and planned functionality, see the [Build Guide](KIRANA_CONNECT_BUILD_GUIDE.md). The build guide includes future product requirements that may not be implemented; this table intentionally describes the local implementation.

## 6. Technical architecture

### Frontend

- Next.js App Router, React, and TypeScript in `frontend/`.
- The main shell and screen routing are currently composed in `frontend/app/page.tsx`; reusable page workspaces are sibling components.
- The API client is in `frontend/lib/api.ts`. Set `NEXT_PUBLIC_API_URL` to the API base, normally ending in `/api/v1`.
- Location helpers are in `frontend/lib/location.ts`.
- Browser-only demo data uses local browser storage and is device-local. API-backed records are persisted by the backend. Not every workspace has an equivalent demo-only workflow; for example, the marketplace requires the API.
- Bill OCR uses browser-side `tesseract.js`; the user reviews parsed data before saving.

### Backend

- FastAPI application and routes: `backend/app/main.py`.
- SQLAlchemy models: `backend/app/models.py`.
- Database connection/configuration: `backend/app/db.py`.
- Alembic migrations: `backend/alembic/`.
- Seed data: `backend/app/seed.py`.
- Background notification worker: `backend/app/worker.py`.
- Tests: `backend/tests/`.

All persistent schema changes are migration-backed. Do not edit migrations that have already been applied; create a new revision for schema changes.

### Background notifications

Run the worker as a separate process with `python -m app.worker`. It polls on a configurable interval (default 60 seconds) and uses a Redis lock to coordinate worker instances. It queues in-app invoice reminders, group-order cutoff reminders, job-deadline reminders, and daily expiry digests. It requires `REDIS_URL`. Live PostgreSQL/Redis runtime and delivery have not yet been verified locally; external push/SMS delivery is not implemented.

### Runtime data and services

- SQLite is supported for local development.
- Docker Compose configures PostgreSQL, Redis, API, and notification worker.
- Production API rate limiting uses atomic Redis counters; production startup requires `REDIS_URL`.
- Render configuration describes API/database/worker services. A hosted deployment has not been completed.
- GitHub Actions configuration exists for PostgreSQL, Redis, backend, and frontend checks; a hosted CI run remains unverified.

## 7. Start the project locally

### Option A: API with local SQLite (PowerShell)

Open a terminal in the repository root and start the backend:

```powershell
Set-Location 'C:\Users\Lakshi\source\repos\kirana-connect\backend'
$env:APP_ENV = 'development'
$env:DATABASE_URL = 'sqlite:///./local-api.db'
$env:CORS_ORIGINS = 'http://localhost:3000'
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

In a second terminal, start the frontend:

```powershell
Set-Location 'C:\Users\Lakshi\source\repos\kirana-connect'
Copy-Item frontend\.env.example frontend\.env.local
npm --prefix frontend run dev
```

Open `http://localhost:3000`. The development API health endpoint is `http://127.0.0.1:8000/api/v1/health`; interactive API docs are at `http://127.0.0.1:8000/docs`.

The frontend's `NEXT_PUBLIC_API_URL` must be set in `frontend/.env.local` for API-backed functionality. See `frontend/.env.example`. The browser-only demo can run without an API URL, but it does not persist data to the API and is not equivalent to every API-backed workflow.

### Option B: Docker Compose services

After Docker Desktop is running and `docker info` succeeds:

```powershell
Set-Location 'C:\Users\Lakshi\source\repos\kirana-connect'
docker compose up --build db redis api notification-worker
```

Then start the frontend in another terminal:

```powershell
Copy-Item frontend\.env.example frontend\.env.local
npm --prefix frontend run dev
```

If the database has not been seeded:

```powershell
docker compose exec api python -m app.seed
```

Do not run the worker manually in addition to the Compose worker unless you intend to test multi-instance coordination. The Redis lock coordinates dispatch, but worker operations still need production-database verification.

### Local demo access

In development with mock OTP enabled, use `123456`. This fixed code is only for local testing. Do not deploy with mock OTP or example secrets.

## 8. Configuration and deployment

Important configuration:

| Variable | Purpose |
|---|---|
| `APP_ENV` | Select development/production behavior. |
| `DATABASE_URL` | SQLAlchemy database connection string. |
| `JWT_SECRET` | Secret used for signed authentication tokens; must be strong and unique outside local development. |
| `CORS_ORIGINS` | Comma-separated exact browser origins allowed by the API. |
| `REDIS_URL` | Shared Redis for production rate limits and notification-worker locking; required by the production API and worker. |
| `NEXT_PUBLIC_API_URL` | Frontend API base URL, normally `https://host/api/v1`. |
| `OTP_PROVIDER` and Twilio variables | Configure real phone verification; credentials belong in the host secret manager. |

Deployment outline:

1. Establish tracked Git history and authenticate/configure the intended remote.
2. Run the GitHub workflow and verify migrations, seed idempotency, backup/restore, and production CORS against the deployment origin.
3. Provision PostgreSQL and private Redis, configure secrets and real OTP credentials, and start the background worker.
4. Deploy the frontend (for example, Vercel) with the deployed API base; deploy API/PostgreSQL/worker using the supplied host configuration (for example, Render).
5. Verify health, login, core workflows, notification behavior, CORS, monitoring, accessibility, and real-device behavior before release.

This project is not yet production-ready. Hosted CI and deployment, production credentials, PostgreSQL/Redis worker runtime verification, backups/restore, complete localization/accessibility, upload storage/validation, and real-device acceptance are still open.

## 9. Development and verification commands

Frontend:

```powershell
npm --prefix frontend ci
npm --prefix frontend run lint
frontend\node_modules\.bin\tsc.cmd --noEmit -p frontend\tsconfig.json
npm --prefix frontend run build
```

Backend, from the repository root:

```powershell
backend\.venv\Scripts\python.exe -m compileall backend\app
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
backend\.venv\Scripts\ruff.exe check backend
```

The Redis integration test may be skipped when no reachable Redis service is configured. The current suite also emits a non-fatal Starlette/httpx deprecation warning in the test client.

At the latest recorded local verification, the backend suite passed 19 tests with 1 Redis integration test skipped; backend Ruff, frontend lint, TypeScript, and production build passed. Hosted CI and live PostgreSQL/Redis integration remain separate, unverified gates.

For latest test counts and current open gates, use [PROJECT_COMPLETION_CHECKLIST.md](PROJECT_COMPLETION_CHECKLIST.md). It is the status record and should be updated whenever verification changes.

## 10. Known gaps and non-goals

- Production deployment, hosted CI run, PostgreSQL backup/restore, managed Redis, production CORS, and real-phone OTP are not verified.
- Mock OTP and mock payment flows are demonstrations, not production identity/payment services.
- Notification delivery is in-app only. Push/SMS are not implemented.
- Upload storage/private URLs and upload validation are not implemented; therefore no upload-validation claim is made.
- Full English/Hindi localization and a complete WCAG AA/screen-reader review remain open; selected keyboard, modal, and narrow-screen checks have been performed.
- Typed-address geocoding, embedded maps, server-side OCR/AI image assistance, invoice PDF generation, and several other guide-level requirements remain planned or incomplete.
- Privacy operations (audit trail, user export/delete), request-ID logging, broader monitoring, and device-specific release testing remain open.
- Browser-demo state is local to that browser/device; it is not shared account persistence.

## 11. Related documentation

- [Project status summary](kirana.md)
- [Build Guide and product acceptance contract](KIRANA_CONNECT_BUILD_GUIDE.md)
- [Completion checklist and verification status](PROJECT_COMPLETION_CHECKLIST.md)
- [README and deployment overview](README.md)
