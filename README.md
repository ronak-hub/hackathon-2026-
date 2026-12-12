# Kirana Connect

**Local trade, less waste.**

**Live preview:** [Open Kirana Connect](https://kirana-connect-2351b.web.app)

This is a static Firebase-hosted PWA demo. Sign-in is simulated and data stays in the current browser; the API-backed multi-user services are not deployed.

Kirana Connect is a mobile-first neighbourhood business platform for independent shops, reuse organizations, customers, local vendors, job seekers, and tourism operators. It connects everyday shop operations with local discovery and a flagship **Waste-to-Value** workflow: identify eligible surplus, find a nearby reuse buyer, coordinate pickup, and record the outcome.

> **Project stage:** working local prototype with a public static demo; **not production-ready**. There are no confirmed paying customers, completed field pilot, or independently measured impact. Market, pricing, and adoption ideas below are hypotheses to validate.

**Pitch document:** [Kirana Connect 20-page pitch](./Kirana_Connect_Pitch_20_Pages.docx)

**Project details:** [Project handbook](./PROJECT_HANDBOOK.md) · [Build guide](./KIRANA_CONNECT_BUILD_GUIDE.md) · [Completion checklist](./PROJECT_COMPLETION_CHECKLIST.md)

## The problem

Small shops often manage inventory, expiry, sales, cash, invoices, and customer relationships using paper, spreadsheets, messaging apps, and disconnected software. Useful stock can expire before anyone acts on it; sellers and reuse organizations may lack a shared way to discover surplus and confirm a handover. Customers also face fragmented local options for finding services, comparing prices, learning about scams, joining pooled orders, and booking local experiences.

These are field hypotheses to validate with shop owners and community partners. The product is intended to make frequent local tasks clearer and more connected, not to replace every business or commerce platform.

## The solution

Kirana Connect brings several neighbourhood workflows into one responsive application:

1. **Track:** products, dated stock batches, sales, adjustments, wastage, and reorder needs.
2. **Prioritize:** use FEFO (first-expiring, first-out) and expiry guidance to act on short-dated stock.
3. **Connect:** publish eligible surplus or discover nearby listings, vendors, prices, and services.
4. **Coordinate:** request and manage pickups, group orders, job applications, invoices, and bookings.
5. **Learn:** review notification, cash-flow, safety, and impact information.

The central product thesis is the connection between shop context and local action. An expiry signal can lead to a reviewed surplus listing; an eligible nearby buyer can request it; both sides can confirm pickup; and the system records the result.

## Why Kirana Connect is different

Kirana Connect is not claiming to be the first retail app or a replacement for established accounting, billing, or commerce networks. Its differentiating hypothesis is a connected, neighbourhood-scale workflow:

- **Operational-to-community loop:** inventory and expiry workflows can hand eligible batches into a reuse marketplace.
- **Local, multi-sided experience:** shops, verified organizations, customers, vendors, job seekers, and operators have distinct roles and permissions.
- **Trust-aware coordination:** ownership, verification, capacity, and allowed workflow transitions are checked by the API.
- **Neighbourhood context:** location, pickup windows, local providers, and group activity are part of the product design.
- **Expandable portfolio:** adjacent tools can support retention after the flagship workflow earns trust; they are not all equal priorities on day one.

Potential advantages such as local network density, repeat participation, and trusted partner relationships are **not yet proven**. Defensibility would have to be earned through reliable operations and measurable user outcomes, not simply through a long feature list.

## Market context and competition

India Brand Equity Foundation's August 2026 retail-industry update reports India's retail market at **US$1.094 trillion in 2025** and says more than 90% of retail business is run by traditional, family-run stores [1]. This is broad sector context, **not** Kirana Connect's addressable market or a revenue forecast.

UNEP's *Food Waste Index Report 2024* describes updated measurement approaches and the role of measurement and public-private partnerships in reducing food waste [2]. It supports the problem context, but does not establish Kirana Connect's local impact.

The competitive landscape includes:

| Alternative | Typical strength | Kirana Connect's positioning |
|---|---|---|
| Billing and accounting products | Focused business management such as accounting, inventory, invoicing, POS, or OCR | Connect selected shop signals to local reuse and discovery; do not claim to replace mature systems without evidence |
| Digital commerce networks | Broad commerce infrastructure and buyer-seller discovery | Potentially complementary; Kirana Connect is not currently integrated with ONDC |
| Quick-commerce platforms | Convenience, assortment, and delivery | Different focus: independent local participants and surplus reuse, not delivery-scale competition |
| Messaging, spreadsheets, and paper | Familiar and flexible, often low setup cost | Structured ownership, quantity, status, and pickup records; the product must prove it is easier |
| Specialized reuse programs | Focused donation, recycling, or diversion workflows | Connect shop inventory context to local requests and handover confirmation |

Vyapar's public product pages list accounting, inventory, invoicing, POS, and OCR offerings [3]. ONDC describes its network as digital commerce infrastructure spanning retail and other sectors [4]. These are examples of adjacent categories, not proof that Kirana Connect outperforms them.

### Market sizing discipline

The national retail market is not Kirana Connect's TAM. A credible bottom-up estimate should be built from:

- eligible shops in a defined geography and business segment;
- validated shop subscription willingness and annual revenue per paid account;
- organizations or partners with a defined budget and measurable value;
- realistic reach, onboarding capacity, retention, and service costs.

TAM, SAM, and SOM should be calculated only after the target segment, geography, pricing, and pilot conversion assumptions are researched.

## Product scope: 12 in-scope modules

Modules **91-98 and 101-104** are in scope. Modules 99 and 100 are intentionally excluded.

| Module | Name | Local capabilities |
|---|---|---|
| **91** | Inventory | Products and batches, FEFO sales, adjustments, wastage, reorder alerts, movements, reports, CSV import/export, browser bill OCR review, and listing handoff |
| **92** | Vendor discovery | Search, category and distance filters, verification workflow, favourites, leads, reviews, and profile management |
| **93** | Cash-flow planner | Accounts, transactions, recurring items, summaries, 30/60/90-day forecasts, projected cash-gap indicators, and advice |
| **94** | Invoices | Clients, line items, share token, print/share workflow, status transitions, in-app reminders, and cumulative mock/partial payments |
| **95** | Scam Shield | Heuristic message/job checks, lessons and quizzes, progress, consent-based reports, moderation, rate limits, and alerts |
| **96** | Fair prices | Price listings and submissions, normalized unit-price comparison, source/staleness indicators, history, and basket comparison |
| **97** | Waste-to-Value | Listings, verified reuse-organization settings, matching, pickup request lifecycle, participant messaging, ratings, and impact |
| **98** | Jobs and skills | Seeker profiles, ranked matches, training suggestions, employer listings, and application lifecycle |
| **101** | Banking guide | English/Hindi guides, step navigation, glossary, browser read-aloud, grounded Q&A, and saved progress |
| **102** | Group buying | Groups, join codes, organizer-created orders, quantity tiers, MOQ progress, member totals, state transitions, and mock payments |
| **103** | Tourism | Operator services, availability/blackouts, search, capacity-safe bookings, price breakdown, and booking lifecycle |
| **104** | Expiry monitor | Effective expiry, storage/opened-on shelf life, priority dashboard, suggestions, digest, wastage reporting, and inventory handoff |

## Users and roles

- **Shop owner:** manages owned inventory, listings, cash flow, invoices, job posts, and applicable operator workflows.
- **Customer:** discovers services and prices, joins groups, requests eligible pickups, and books local experiences.
- **Reuse organization (`org_buyer`):** maintains its profile and preferences and can request eligible surplus when verified.
- **Vendor:** manages a local-service profile and applicable tourism-operator workflows.
- **Job seeker:** saves skills and preferences, explores matches, and applies to opportunities.
- **Admin:** performs protected verification and moderation tasks; it is not a public sign-in role.

The API is the authorization boundary. Hiding a button in the frontend is not sufficient access control; ownership, participant membership, role, and workflow state are checked server-side.

## Key workflows

### Inventory to reuse pickup

1. Add products and receive dated batches.
2. Record sales, wastage, or stock adjustments; eligible sales consume earliest-expiring stock first.
3. Review low-stock and expiry priorities.
4. Draft and publish eligible surplus from a batch.
5. An eligible buyer requests a quantity; supplier and buyer coordinate pickup.
6. Participants confirm handover under the workflow rules; completed quantities appear in impact views.

### Invoices and cash flow

Create clients and invoices, record income and expenses, schedule recurring items, review forecasts, and schedule in-app reminders. Mock payments can demonstrate partial balance handling, but **do not collect or transfer real money**.

### Other neighbourhood workflows

Users can search vendors, compare normalized prices, learn scam warning signs, use banking guides, join group buying, explore local jobs, and browse or manage tourism services according to role.

## Technology

- **Frontend:** Next.js App Router, React, TypeScript, responsive PWA-oriented interface.
- **Backend:** FastAPI versioned REST API, SQLAlchemy, and Alembic migrations.
- **Local database:** SQLite.
- **Deployment-oriented services:** Docker Compose configures PostgreSQL, Redis, API, and a separate notification worker.
- **OCR:** browser-side Tesseract.js; extracted bill data is reviewed before saving.
- **Notifications:** persisted user-scoped inbox; worker schedules invoice reminders, group-order cutoff reminders, job-deadline reminders, and daily expiry digests.
- **API base path:** `/api/v1`.

The worker uses Redis coordination. Push and SMS delivery are not implemented. Schema changes must use new Alembic revisions; do not edit migrations that have already been applied.

## Run locally

### Option A: API with SQLite

Prerequisites: Node.js 20+, Python 3.11+, and the repository's backend virtual environment.

In **PowerShell terminal 1**, from the repository root:

```powershell
Set-Location backend
$env:APP_ENV = "development"
$env:DATABASE_URL = "sqlite:///./local-api.db"
$env:CORS_ORIGINS = "http://localhost:3000"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

In **PowerShell terminal 2**, from the repository root:

```powershell
if (-not (Test-Path frontend\.env.local)) {
  Copy-Item frontend\.env.example frontend\.env.local
}
npm --prefix frontend ci
npm --prefix frontend run dev
```

Open [http://localhost:3000](http://localhost:3000). Local API health is [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health); interactive API docs are [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

On Windows, stop the frontend dev server before running `npm ci`; an active Next.js process can lock the native SWC binary. Run the server commands in separate terminals and keep those terminals open.

### Option B: Docker Compose

Start Docker Desktop first and confirm `docker info` succeeds. Configure a unique local `JWT_SECRET` in the Compose environment, then run:

```powershell
docker compose up --build db redis api notification-worker
```

Start the frontend in another terminal using the commands above. Seed the Compose API database with:

```powershell
docker compose exec api python -m app.seed
```

The browser-only demo can run without an API URL, but it uses device-local storage and does not provide equivalent persistence for every API-backed workflow.

## Firebase Hosting: free installable preview

The app already includes a web-app manifest and service worker. Its **PWA** is the recommended downloadable/installable option for this project: users can install it from a supported browser on Android and desktop, or add it to the Home Screen on iPhone. It remains a web app, requires internet for API-backed workflows, and is not an APK or app-store release.

The Firebase **Spark** plan can host a static frontend preview, but this deployment does not include the FastAPI backend, PostgreSQL, Redis, or notification worker. The hosted preview therefore runs in local-demo mode: sign-in is simulated and changes stay in that browser. Do not use it for real users or sensitive business/customer data. Firebase App Hosting for Next.js requires the pay-as-you-go Blaze plan; the full stack cannot be promised at $0.

1. Create a Firebase project in the [Firebase Console](https://console.firebase.google.com/) and keep it on the no-cost Spark plan. Enable Firebase Hosting. Record the project ID; do not share service-account keys or other secrets.
2. From the repository root, sign in to Firebase CLI:

   ```powershell
   npx -y firebase-tools@latest --interactive login --reauth
   ```

3. Build the static frontend and deploy Hosting, substituting your project ID:

   ```powershell
   $env:KIRANA_FIREBASE_STATIC = "1"
   $env:NEXT_PUBLIC_API_URL = ""
   npm --prefix frontend run build
   npx firebase-tools deploy --only hosting --project YOUR_FIREBASE_PROJECT_ID
   ```

   The command deploys the contents of `frontend/out`, using the project configuration in `firebase.json`. Install the PWA from the resulting HTTPS Firebase Hosting URL. When finished, close the terminal or clear the two environment variables.

This Firebase route is a public demo only. A complete multi-user release needs an API and persistent database/worker deployment, real OTP provider configuration, production CORS settings, and end-to-end testing. Moving the API to Cloud Run or using Firebase App Hosting requires enabling Google Cloud billing; free-tier quotas are not a guarantee of zero charges.

## Demo accounts and seeded data

All seeded demo accounts use the local mock OTP **`123456`**. Select the corresponding role in the sign-in flow.

| Phone | Role and demo identity |
|---|---|
| `9000000002` | Shop owner - Meera's Oven |
| `9000000003` | Shop owner - Green Basket Kitchen |
| `9000000004` | Verified reuse organization - Pune Community Food Bank |
| `9000000005` | Verified reuse organization - Deccan Urban Farm |
| `9000000006` | Verified vendor - Suresh Repairs |
| `9000000007` | Customer / group organizer |
| `9000000008` | Job seeker |

Examples include Fresh paneer (4 packs), Whole wheat flour (18 bags), bakery surplus (12 kg, free), vegetable scraps (18 kg at INR 4/kg), glass jars (46 pieces), seeded unit prices, a Bakery helper job, and the Old City Food Walk tourism service. The cooperative group join code is **`LANE14`**.

These are local demonstration identities and data, not production credentials or real customer traction.

## Testing and verification

Run checks from the repository root:

```powershell
# Backend tests
backend\.venv\Scripts\python.exe -m pytest backend\tests -q

# Backend lint
backend\.venv\Scripts\ruff.exe check backend

# Frontend lint
npm --prefix frontend run lint

# TypeScript
frontend\node_modules\.bin\tsc.cmd --noEmit -p frontend\tsconfig.json

# Production build
npm --prefix frontend run build
```

Latest recorded local verification: **19 backend tests passed and 1 Redis integration test skipped** because Redis was unavailable. Ruff, frontend lint, TypeScript, and the production build passed. Local browser smoke checks included sign-in/sign-out and representative module navigation. This is local engineering verification, not hosted CI or production acceptance.

## Business model and go-to-market hypotheses

No pricing or revenue model has been validated. Hypotheses to test include:

- freemium or paid shop plans for advanced reporting, reminders, or multi-user operations;
- organization tools or licenses where a reuse organization has a clear budget and measurable value;
- partner-supported onboarding through associations, CSR programs, or local initiatives;
- transparent service fees only where users receive clear value and trust is preserved.

The proposed launch approach is one compact neighbourhood, with a focused cohort of shops and verified reuse partners. A proposed 6-8 week pilot might recruit 20-30 shops and 2-3 organizations; these are planning targets, **not existing users or commitments**. Measure activation, repeat use, request-to-completion rate, quantity transferred, time to match, support burden, and willingness to pay before scaling.

## Success measures and impact

Track product outcomes separately from estimates:

- weekly active shops and organizations, onboarding completion, and 4/12-week retention;
- qualified requests, time to first request, acceptance, completed pickups, and repeat transactions;
- measured quantity transferred, with the measurement source and participant confirmation;
- onboarding/support cost, paid conversion, churn, revenue per account, and gross margin.

Report transferred quantities separately from estimated waste avoided. Publish assumptions for any environmental calculation; do not claim avoided emissions or social impact without suitable evidence.

## Current limitations and release gates

Kirana Connect is **not production-ready**. Outstanding gates include:

- public API deployment, first hosted CI run, and production CORS verification;
- PostgreSQL/Redis runtime checks, worker operations, and backup/restore drills;
- real OTP provider credentials, monitoring, incident response, and operational support;
- push/SMS delivery, upload storage and validation, request-ID/audit logging, and user export/delete controls;
- full localization, WCAG/screen-reader review, and physical-device acceptance.

Additional product limitations:

- OTP and payment flows are mock development features; no real phone verification or payments are processed.
- Notifications are in-app only; push and SMS are not implemented.
- Upload storage and upload-validation endpoints are not implemented.
- Browser bill OCR is reviewed by the user; server-side AI image assistance is not part of the current implementation.
- Typed-address geocoding and embedded maps are not implemented; map links use OpenStreetMap.
- During browser testing, existing group-buying orders were not surfaced for group members to browse in the current UI, although backend order lifecycle tests exist. Improve the UI before relying on multi-member order discovery in a pilot.
- Local browser-demo data is device-local and not shared across accounts or devices.

## Roadmap

1. Close the group-order discovery UI gap and complete role-specific acceptance testing.
2. Interview shop owners and reuse organizations; define baseline measures and consent for a narrow pilot.
3. Deploy a controlled staging environment and verify PostgreSQL, Redis, migrations, worker, CORS, and backup/restore.
4. Run a small pilot and publish a transparent report on retention, completed handovers, support cost, and willingness to pay.
5. Prioritize real OTP, monitoring, accessibility, localization, and uploads based on user and safety requirements.

## Sources and related documents

1. India Brand Equity Foundation, [Retail Industry in India](https://www.ibef.org/industry/retail-india), August 2026 update. Broad sector context only; not a Kirana Connect market-size calculation.
2. United Nations Environment Programme, [Food Waste Index Report 2024](https://wedocs.unep.org/handle/20.500.11822/45230).
3. Vyapar, [official business-management solutions](https://vyaparapp.in/).
4. Open Network for Digital Commerce, [official overview](https://ondc.org/). Kirana Connect is not currently integrated with ONDC.

Project documentation:

- [20-page pitch document](./Kirana_Connect_Pitch_20_Pages.docx)
- [Project handbook](./PROJECT_HANDBOOK.md)
- [Build guide and product contract](./KIRANA_CONNECT_BUILD_GUIDE.md)
- [Completion checklist and release gates](./PROJECT_COMPLETION_CHECKLIST.md)

## License and contribution

See the repository's license and contribution files, if present, before redistributing or contributing. Do not commit credentials, local environment files, or demo secrets.
