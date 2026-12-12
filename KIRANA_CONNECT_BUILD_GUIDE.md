# Kirana Connect — Complete Build Guide & Project Requirements

> A mobile-first, multilingual PWA that gives small shops, microbusinesses, freelancers and neighbourhood customers one place to manage stock, money, vendors, safety and surplus.
> **Flagship module:** Problem 97 — Waste-to-Value Marketplace.
> **Supporting modules:** 91, 92, 93, 94, 95, 96, 98, 101, 102, 103, 104.
> **Out of scope:** 99 (Freelancer Project Tracker), 100 (Women-Owned Business Directory).

This document is the single source of truth to build the product from an empty repo to a fully working app: **landing → signup/OTP login → role-based app → every module → logout**.

> **Status note:** Sections 1–18 specify the intended product, not a claim that every criterion is shipped. The local implementation and remaining acceptance/release gates are tracked in §19, §23, and `PROJECT_COMPLETION_CHECKLIST.md`. Unchecked items are still open or unverified.

---

## Table of Contents

1. [Product Vision & Scope](#1-product-vision--scope)
2. [Problem Statement Mapping](#2-problem-statement-mapping)
3. [Users, Roles & Permissions](#3-users-roles--permissions)
4. [System Architecture (5 Layers)](#4-system-architecture-5-layers)
5. [Tech Stack & Dependencies](#5-tech-stack--dependencies)
6. [Repository Structure](#6-repository-structure)
7. [End-to-End User Journey (Login → Logout)](#7-end-to-end-user-journey-login--logout)
8. [Flagship: 97 Waste-to-Value Marketplace](#8-flagship-97-waste-to-value-marketplace)
9. [Module Specifications (91–98, 101–104)](#9-module-specifications)
10. [Cross-Module Integrations](#10-cross-module-integrations)
11. [Database Design](#11-database-design)
12. [API Design](#12-api-design)
13. [Frontend Design](#13-frontend-design)
14. [Workers & AI Layer](#14-workers--ai-layer)
15. [Security, Privacy & Compliance](#15-security-privacy--compliance)
16. [Environment Variables & Config](#16-environment-variables--config)
17. [Local Setup — Step by Step](#17-local-setup--step-by-step)
18. [Seed Data & Demo Accounts](#18-seed-data--demo-accounts)
19. [Build Plan (Phases & Order)](#19-build-plan-phases--order)
20. [Testing Strategy](#20-testing-strategy)
21. [Deployment](#21-deployment)
22. [Non-Functional Requirements](#22-non-functional-requirements)
23. [Definition of Done / Acceptance Checklist](#23-definition-of-done--acceptance-checklist)
24. [Demo Script (10 minutes)](#24-demo-script-10-minutes)
25. [Risks, Assumptions & Open Decisions](#25-risks-assumptions--open-decisions)

---

## 1. Product Vision & Scope

**Problem:** Small shop owners and microbusinesses run on paper, memory and WhatsApp. They lose money to expired stock, cash gaps, late payments, scams and wasted by-products — and customers cannot easily find trusted vendors or fair prices.

**Solution:** One PWA with two experiences:

| Experience | Who | Core value |
|---|---|---|
| **Shop Owner App** | Kirana/retail/food shops, microbusinesses, freelancers, producers of by-products | Stock + expiry, cash-flow, invoices, safety, surplus selling, jobs, banking help |
| **Customer App** | Neighbourhood buyers, groups, tourists, job seekers | Find vendors, compare unit prices, group buy, book tourism services, scam checks |
| **Organisation (Reuse Buyer)** | NGOs, farms, recyclers, compost units, small manufacturers | Discover and claim surplus/by-products (flagship 97) |
| **Admin Console** | Platform team | Verify vendors/orgs, moderate reports, analytics |

**Design principles**

- Mobile-first, one-hand use, large touch targets, low-bandwidth friendly (PWA, caching, image compression).
- Multilingual (English, Hindi minimum; Marathi/Gujarati/Tamil/Bengali pluggable) + **voice input** for key forms.
- Plain-language outputs: every number or AI result has a short human explanation ("why").
- **Mock payments only** — no real money movement anywhere.
- AI assists but never silently decides: rule/forecast engines are deterministic; LLM is used for parsing, drafting, explaining, translating.

**In-scope outcomes (MVP "fully working")**

- Phone-OTP signup/login, role select, shop/org profile, JWT session, secure logout.
- All 12 modules usable end-to-end with real DB persistence.
- Seeded demo data so every screen has content on first run.
- Deployed publicly (Vercel + Render/Railway) and installable as a PWA.

---

## 2. Problem Statement Mapping

| # | Module | Role in project | Primary users | One-line deliverable |
|---|---|---|---|---|
| 91 | Small Shop Digital Inventory | Core | Shop owner | Stock, expiry, sales, low-stock alerts, bill scan (OCR) |
| 92 | Local Vendor Discovery | Core | Customer, Vendor | Verified artisans/repair/small business search with map |
| 93 | Microbusiness Cash-Flow Planner | Core | Shop owner | Income, expenses, bills, forecast & cash-gap warnings |
| 94 | Invoice & Payment Reminder | Core | Freelancer/shop | Create invoice PDFs + polite reminders (WhatsApp/SMS/in-app) |
| 95 | Scam Awareness Assistant | Core | Everyone | Scam learning, public scam checker, risk score, report flow |
| 96 | Fair Price Comparison | Core | Customer | Same item across nearby sellers with **unit price** |
| **97** | **Waste-to-Value Marketplace** | **FLAGSHIP** | Businesses + orgs | List by-products/surplus, match reuse buyers, pickup, impact metrics |
| 98 | Local Job Skill Matcher | Module | Job seeker, Shop owner | Entry-level roles matched by skills, location, training |
| 101 | Accessible Banking Guide | Module | Everyone | Multilingual step-by-step banking & digital payment safety |
| 102 | Cooperative Buying Platform | Module | Neighbourhood groups | Pooled orders with transparent price + delivery terms |
| 103 | Tourism Microbusiness Booking | Module | Guides/operators, tourists | Service listing, availability, transparent booking (mock pay) |
| 104 | Food Business Expiry Monitor | Core (shares engine with 91) | Food shops/kitchens | Ingredient expiry + FEFO rotation suggestions |

> **Change vs. original architecture diagram:** 97, 98 and 103 were marked "Stretch (slides only)". They are now **in scope and built**. 97 is upgraded to the flagship and gets the deepest implementation.

**Priority tiers for build order**

- **P0 (must work):** Auth, Shop profile, 91, 104, 97, 95
- **P1:** 93, 94, 92, 96, 102
- **P2:** 98, 101, 103
- Always keep P0 fully demo-able before starting P1/P2.

---

## 3. Users, Roles & Permissions

| Role | Description | Key permissions |
|---|---|---|
| `shop_owner` | Owns a shop/microbusiness | Full access to own shop: inventory, cash-flow, invoices, listings (97), group buy host, jobs posting |
| `customer` | Buyer/community member | Search vendors, compare prices, join group buys, book tourism, scam check, save favourites |
| `vendor` | Artisan/repair/guide listed in 92/103 | Manage own vendor profile, services, availability, bookings |
| `org_buyer` | NGO/farm/recycler/manufacturer (97) | Browse waste listings, send requests, schedule pickups, log reuse outcome |
| `job_seeker` | Looking for entry-level roles (98) | Skill profile, job matches, apply |
| `admin` | Platform moderator | Verify vendors/orgs/shops, moderate scam reports/listings, view analytics |

- A user can hold **multiple roles** (e.g. a shop owner who is also a vendor). Store as `user_roles`.
- RBAC enforced at the API gateway/dependency layer; frontend hides, backend enforces.
- **Resource ownership rule:** every write endpoint checks `resource.owner_id == current_user.id` (or admin).

---

## 4. System Architecture (5 Layers)

```
┌──────────────────────────────────────────────────────────────────┐
│ 1. CLIENT LAYER  Next.js PWA (mobile-first, i18n, voice input)   │
│    Landing+Public Scam Check | Login/OTP | Shop Owner App |      │
│    Customer App | Org/Reuse App | Admin Console                   │
├──────────────────────────────────────────────────────────────────┤
│ 2. API GATEWAY / SECURITY                                         │
│    JWT Auth + RBAC | Rate Limiting | Input Validation | Audit Log │
├──────────────────────────────────────────────────────────────────┤
│ 3. BACKEND SERVICES  FastAPI modular monolith                     │
│    auth | shops | inventory(91) | expiry(104) | cashflow(93) |    │
│    invoices(94) | scam(95) | vendors(92) | prices(96) |           │
│    waste(97) | jobs(98) | banking(101) | groupbuy(102) |          │
│    tourism(103) | notifications | admin                            │
├──────────────────────────────────────────────────────────────────┤
│ 4. WORKERS & AI LAYER                                             │
│    Scheduler (expiry/cash/invoice jobs) | OCR (bill → items) |    │
│    LLM wrapper (parse, draft, explain, translate) |               │
│    Rule/Forecast engine | Notification dispatcher                 │
├──────────────────────────────────────────────────────────────────┤
│ 5. DATA LAYER                                                     │
│    PostgreSQL | Object storage (bill/listing images) | Redis      │
└──────────────────────────────────────────────────────────────────┘
External: OTP/SMS provider · Maps (OSM/Leaflet) · Hosting · Mock payments only
```

**Layer responsibilities**

1. **Client** — React/Next.js App Router PWA. Role-based route groups: `(public)`, `(auth)`, `(shop)`, `(customer)`, `(org)`, `(admin)`. Service worker caches shell + last-viewed lists. Web Speech API for voice input.
2. **Gateway/Security** — FastAPI middleware/dependencies: JWT verification, role guards, slowapi rate limits (stricter on OTP and public scam check), Pydantic validation, structured audit log table.
3. **Backend services** — one deployable FastAPI app; each module is a package with `router.py`, `service.py`, `schemas.py`, `models.py`. Modules talk via service functions (not HTTP) to keep it a simple monolith.
4. **Workers & AI** — a separate Redis-lock-coordinated worker handles scheduled in-app reminders/digests; OCR pipeline, LLM wrapper and web push/SMS remain future work.
5. **Data** — PostgreSQL (single DB, schema per concern or prefixed tables), S3-compatible storage (Supabase Storage / Cloudinary / S3) for images, and Redis for production rate limits and worker coordination.

---

## 5. Tech Stack & Dependencies

### 5.1 Frontend

| Concern | Choice |
|---|---|
| Framework | Next.js 14+ (App Router), React 18, TypeScript |
| Styling/UI | Tailwind CSS, shadcn/ui, lucide-react icons |
| State/data | TanStack Query (server state), Zustand (UI/auth state) |
| Forms/validation | react-hook-form + zod |
| i18n | next-intl (en, hi required; JSON message files) |
| PWA | `next-pwa` (or Serwist), `manifest.webmanifest`, offline fallback page |
| Maps | Leaflet + react-leaflet + OpenStreetMap tiles (no API key) |
| Charts | Recharts |
| PDF (client preview) | `@react-pdf/renderer` or server-generated PDF download |
| Voice | Web Speech API (`SpeechRecognition`) with graceful fallback |
| Date | date-fns |
| Camera/upload | `browser-image-compression` + native `<input capture>` |

```bash
npm i next react react-dom typescript tailwindcss postcss autoprefixer \
  @tanstack/react-query zustand react-hook-form zod @hookform/resolvers \
  next-intl next-pwa leaflet react-leaflet recharts date-fns lucide-react \
  browser-image-compression clsx tailwind-merge axios
npm i -D @types/node @types/react @types/leaflet eslint prettier \
  vitest @testing-library/react playwright
```

### 5.2 Backend

| Concern | Choice |
|---|---|
| Framework | FastAPI + Uvicorn (Python 3.11+) |
| ORM/migrations | SQLAlchemy 2.x, Alembic |
| Validation | Pydantic v2, pydantic-settings |
| Auth | python-jose (JWT), passlib (admin password), OTP via provider |
| Rate limiting | Implemented: atomic Redis counters in production; in-memory counters for local development |
| Scheduler | Separate Redis-lock-coordinated polling worker; in-app reminder/digest delivery is implemented |
| OCR | `pytesseract` + Tesseract binary **or** LLM vision fallback |
| PDF | WeasyPrint or ReportLab (invoice PDF) |
| Storage | boto3 / supabase-py / cloudinary SDK |
| HTTP | httpx |
| LLM | `anthropic` SDK (default model: a Haiku-class model for cheap parsing/drafts) |
| Geo | `geopy` or plain Haversine in SQL/Python (PostGIS optional) |
| Testing | pytest, pytest-asyncio, httpx TestClient, factory-boy |
| Lint | ruff, black, mypy |

```text
# requirements.txt
fastapi>=0.110
uvicorn[standard]>=0.29
sqlalchemy>=2.0
alembic>=1.13
psycopg[binary]>=3.1
pydantic>=2.6
pydantic-settings>=2.2
python-jose[cryptography]>=3.3
passlib[bcrypt]>=1.7
python-multipart>=0.0.9
slowapi>=0.1.9
apscheduler>=3.10
httpx>=0.27
anthropic>=0.40
pytesseract>=0.3.10
Pillow>=10.2
weasyprint>=61        # or reportlab
boto3>=1.34           # or supabase / cloudinary
redis>=5.0             # required by production rate limiting
pywebpush>=2.0        # web push (optional)
geopy>=2.4
python-dateutil>=2.9
pytest>=8.0
pytest-asyncio>=0.23
factory-boy>=3.3
ruff>=0.4
```

### 5.3 Infrastructure / external services

| Need | Free-tier friendly option | Dev fallback |
|---|---|---|
| Database | Neon / Supabase / Render Postgres | Docker Postgres 16 |
| Object storage | Supabase Storage / Cloudinary / S3 | local `./uploads` folder |
| OTP/SMS | MSG91 / Twilio Verify / Firebase Auth phone | **Mock OTP** (`123456`, logged to console) |
| Web push | VAPID keys + pywebpush | in-app notifications only |
| Rate-limit store | Private Redis 7 | in-memory limiter in development |
| Maps | OpenStreetMap + Leaflet | — |
| LLM | Anthropic API | rule-based templates when key absent |
| Hosting | Vercel (frontend) + Render/Railway (API) | `docker compose up` |
| Payments | **Mock only** (status flips, no gateway) | — |

### 5.4 System prerequisites (developer machine)

- Node.js 20 LTS, npm/pnpm
- Python 3.11+, pip/uv
- Docker Desktop (Postgres + Redis)
- Tesseract OCR installed (Windows: UB-Mannheim installer; add to PATH) — optional if using LLM vision
- Git

---

## 6. Repository Structure

```text
kirana-connect/
├── README.md
├── docker-compose.yml
├── .env.example
├── frontend/
│   ├── app/
│   │   ├── (public)/            # landing, public scam check, about
│   │   ├── (auth)/              # login, otp, role-select, onboarding
│   │   ├── (shop)/              # home, stock, money, market, safety, jobs, banking
│   │   ├── (customer)/          # search, prices, vendors, group-buy, tourism
│   │   ├── (org)/               # waste browse, requests, pickups, impact
│   │   └── (admin)/             # verify, moderate, analytics
│   ├── components/ (ui/, forms/, charts/, map/, voice/)
│   ├── lib/ (api.ts, auth.ts, i18n.ts, offline.ts)
│   ├── messages/ (en.json, hi.json, ...)
│   ├── public/ (manifest.webmanifest, icons/, sw.js)
│   └── tests/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/ (config.py, security.py, deps.py, rbac.py, audit.py, rate_limit.py)
│   │   ├── db/ (base.py, session.py, seed.py)
│   │   ├── modules/
│   │   │   ├── auth/  shops/  inventory/  expiry/  cashflow/  invoices/
│   │   │   ├── scam/  vendors/  prices/  waste/  jobs/  banking/
│   │   │   ├── groupbuy/  tourism/  notifications/  admin/
│   │   ├── workers/ (scheduler.py, jobs/*.py, notifier.py)
│   │   ├── ai/ (llm.py, ocr.py, prompts/, rules.py, forecast.py)
│   │   └── storage/ (s3.py, local.py)
│   ├── alembic/ (versions/)
│   ├── tests/
│   └── requirements.txt
└── docs/ (architecture.png, api.md, demo-script.md)
```

Each module package follows the same shape: `models.py`, `schemas.py`, `service.py`, `router.py`, `tests/`.

---

## 7. End-to-End User Journey (Login → Logout)

This is the "fully working" path every role must complete.

### 7.1 Public (no login)
1. **Landing page** — value pitch, language switcher, "Check a message for scams" box, Login/Get Started.
2. **Public Scam Check (95)** — paste text/UPI ID/link → risk score + explanation (rate limited, no PII stored).

### 7.2 Signup / Login
1. Enter **mobile number** → `POST /auth/otp/request` (mock OTP in dev).
2. Enter **OTP** → `POST /auth/otp/verify` → returns `access_token` (15 min) + `refresh_token` (7 days, httpOnly cookie).
3. If new user → **Role select** (Shop owner / Customer / Vendor / Organisation / Job seeker).
4. **Onboarding** per role:
   - Shop owner: shop name, type (kirana, bakery, restaurant, tailor, etc.), address + map pin, language, GST optional, opening hours.
   - Org buyer: org name, type, materials of interest, pickup radius, documents (optional) → pending verification.
   - Vendor: category, services, area, contact, photos.
   - Customer/Job seeker: name, area, language, skills (job seeker).
5. Redirect to role home.

### 7.3 Daily use (Shop owner example)
- **Home** — today's cards: expiring soon, low stock, cash today, invoices due, group-buy deadlines, nearby waste matches.
- **Stock** — add item (voice/manual/bill scan), sell/adjust, batches & expiry, alerts.
- **Money** — log income/expense, bills, 30-day forecast, cash-gap alerts.
- **Market** — create waste/surplus listing (97), group buys (102), price publishing (96).
- **Safety** — scam learning/check/report (95), banking guide (101).
- Notifications bell (in-app, optionally push/SMS).

### 7.4 Logout
- `POST /auth/logout` → revoke refresh token (server-side `refresh_tokens.revoked_at`), clear cookie, clear client store + TanStack cache + service-worker private caches, redirect to landing.
- "Log out of all devices" revokes all refresh tokens for the user.
- Idle timeout (e.g. 30 min on admin console).

### 7.5 Session rules
- Access token refresh happens silently on 401 once; failure → forced logout.
- Role switching (if multi-role) via profile menu without re-login.

---

## 8. Flagship: 97 Waste-to-Value Marketplace

> *Connect businesses with other organisations that can reuse their by-products or surplus materials.*

### 8.1 Why it is the flagship
It touches every other module: inventory (dead/near-expiry stock → listing), expiry monitor (food surplus → donate/sell), group buy (pooled pickups), scam shield (safe dealing), notifications, maps, AI parsing, and produces measurable **impact metrics** (kg diverted, ₹ recovered, CO₂e avoided) — ideal for demo and judging.

### 8.2 Actors
- **Supplier** (shop owner/food business/workshop) lists by-products.
- **Reuse Buyer** (`org_buyer`: NGO, farm, compost unit, recycler, craft maker, biogas plant, animal feed unit) discovers and claims.
- **Admin** verifies orgs and moderates listings.

### 8.3 Material taxonomy (seed data)

| Category | Examples | Typical reusers |
|---|---|---|
| Food surplus (edible) | bread, cooked meals, near-expiry packaged | NGOs, food banks, community kitchens |
| Food scraps (non-edible) | veg peels, spent coffee, tea leaves, stale grains | Farms, composters, biogas, animal feed |
| Packaging | cartons, pallets, glass jars, bottles, plastic crates | Recyclers, small manufacturers, reusers |
| Textile | cuttings, off-cuts, damaged garments | Craft makers, quilt/patch groups |
| Wood/Metal/Construction | sawdust, off-cuts, scrap metal | Carpenters, fabricators |
| Used oil / liquids | used cooking oil | Biodiesel/soap makers (**regulated**) |
| Paper/Cardboard | newspaper, boxes | Recyclers, packaging makers |
| Other | custom | — |

Each category carries: `hazard_level`, `requires_license` flag, default unit (kg/litre/piece), `shelf_life_hours` (for food), reuse suggestions (static JSON + LLM expansion).

### 8.4 Core features (must build)

1. **Create listing** (supplier)
   - Fields: title, category, description, quantity, unit, condition (fresh/near-expiry/used/scrap), available-from/until, pickup address + lat/lng, photos (≤5), price type (`free` | `fixed` | `negotiable`) and price/unit, recurring (daily/weekly), hazardous flag.
   - **AI-assisted creation:** voice/typed sentence "20 kg wheat bran daily from my flour mill" → LLM extracts structured fields → user confirms/edits.
   - **Photo assist:** upload image → LLM vision suggests category, condition and quantity guess (user confirms).
   - Validation: food safety rules (edible food must have `available_until` ≤ shelf life), block prohibited items (see §8.9).
2. **Browse & search** (org buyer / anyone verified)
   - Filters: category, distance (km radius via Haversine), quantity range, free/paid, availability window, verified-supplier only.
   - Map view + list view; sort by distance, freshness, quantity, match score.
3. **Smart matching**
   - Org sets **material preferences** (categories, min/max quantity, radius, pickup days, vehicle capacity).
   - Match score (0–100) = weighted: category fit (40) + distance (25) + quantity fit (15) + timing overlap (10) + supplier trust (10).
   - New listing → push/in-app alert to top N matching orgs (`waste_matches` table). Daily digest of new matches.
4. **Request / claim flow (state machine)**
   ```
   listing: draft → active → reserved → completed | expired | cancelled
   request: pending → accepted | rejected | withdrawn → pickup_scheduled → picked_up → completed | no_show
   ```
   - Buyer sends request (quantity wanted, proposed pickup slot, message).
   - Supplier accepts/rejects; partial quantity allowed (listing quantity decrements, status → `reserved` when fully allocated).
   - **Pickup slot** scheduling + reminder notifications to both sides.
   - **Handover confirmation:** both sides mark done (optionally 4-digit pickup code to prevent fraud).
   - **Mock payment** for paid listings (status `mock_paid`) — no real money.
5. **In-app messaging** (per request thread; text only, phone numbers masked until accepted).
6. **Ratings & trust**
   - 1–5 stars + tag (on-time, quantity accurate, polite) after completion.
   - `trust_score` shown on profile; verified badge from admin.
7. **Impact dashboard**
   - Supplier: kg diverted, ₹ recovered, listings completed, CO₂e avoided (factor table per category), streak badges.
   - Org: kg reused, pickups, repeat suppliers.
   - Platform (admin): totals by category, city heatmap.
8. **Reuse ideas** — for each listing show "What can this become?" (static map + LLM-generated suggestions; cached).
9. **Expiry-driven nudges** — near-expiry stock (91/104) shows **"List on Waste-to-Value"** / "Donate to NGO" button prefilled.
10. **Moderation** — report listing, admin takedown, auto-flag prohibited keywords.

### 8.5 Data model additions (see §11 for DDL summary)
`waste_categories`, `waste_listings`, `waste_listing_images`, `org_profiles`, `org_preferences`, `waste_matches`, `waste_requests`, `waste_messages`, `waste_ratings`, `impact_events`, `listing_reports`.

### 8.6 Key endpoints
```
POST   /waste/listings                    create (supplier)
POST   /waste/listings/parse              LLM: text/voice → structured fields
POST   /waste/listings/image-assist       vision → suggested fields
GET    /waste/listings                    search (q, category, lat, lng, radius_km, free, sort, page)
GET    /waste/listings/{id}
PATCH  /waste/listings/{id}               edit / pause / cancel
GET    /waste/listings/mine
GET    /waste/matches                     my matches (org)
PUT    /waste/org/preferences
POST   /waste/listings/{id}/requests      buyer request
PATCH  /waste/requests/{id}               accept|reject|withdraw|schedule|confirm
GET    /waste/requests?role=supplier|buyer
GET/POST /waste/requests/{id}/messages
POST   /waste/requests/{id}/rating
GET    /waste/impact/me                   dashboard
GET    /waste/impact/platform             admin
POST   /waste/listings/{id}/report
```

### 8.7 Matching algorithm (deterministic, explainable)
```python
score = (
  40 * category_fit(listing, prefs) +          # 1.0 exact, 0.6 related, 0 none
  25 * distance_score(km, prefs.radius) +      # 1 - km/radius, clamp 0..1
  15 * quantity_fit(listing.qty, prefs.min, prefs.max, prefs.vehicle_cap) +
  10 * time_overlap(listing.window, prefs.pickup_days) +
  10 * trust(listing.supplier.trust_score)
)
```
Return `reasons[]` ("Within 3.2 km", "Matches your Food scraps preference") so the UI can explain every match.

### 8.8 Impact formulas (document assumptions in UI)
- `kg_diverted = Σ completed request quantities converted to kg`
- `co2e_avoided = kg_diverted × factor[category]` (factors in a config table; label as **estimate**)
- `value_recovered = Σ (price_per_unit × qty)` for paid completions

### 8.9 Safety & compliance guardrails
- Prohibited list: expired medicines, hazardous chemicals, asbestos, e-waste with batteries (unless flagged category), raw meat beyond safe window, anything illegal.
- Edible food: show food-safety disclaimer, require `available_until`, recommend NGO verification; do not allow free-text claims like "safe to eat".
- Used cooking oil: only to `requires_license` orgs flagged by admin.
- Phone/address masked until request accepted. Report + block flow.
- Admin must verify org before it can claim **edible food** or **regulated** categories.

### 8.10 Flagship acceptance criteria
- [x] Supplier can create, edit, and publish listings through the UI/API; [ ] sentence parsing and photo assist are not implemented.
- [x] Organisation preferences and explainable matching are implemented; [ ] event-driven match notifications are not wired.
- [x] Two-account request, acceptance, pickup confirmation, rating, and impact paths are covered by migration-backed API tests.
- [x] Coordinate/radius filtering and OpenStreetMap links are implemented; [ ] embedded-map and seeded-distance browser acceptance is not verified.
- [x] Impact calculations are covered in the marketplace API lifecycle tests.
- [x] Expiry-to-listing handoff creates a prefilled listing and is covered by API tests.
- [x] Prohibited listings are rejected and listing reports are covered by moderation API tests.

---

## 9. Module Specifications

For every module: **Goal · Features · Screens · Key rules · API · Tables · Acceptance.**

### 9.1 — 91 Small Shop Digital Inventory
**Goal:** Track stock, expiry, sales and low-inventory alerts on a phone.

**Features**
- Product catalogue per shop: name, category, unit, MRP, cost price, selling price, barcode (optional), image, reorder level, supplier (link to vendors 92).
- **Batches:** each stock-in creates a batch with quantity, cost, `mfg_date`, `expiry_date`.
- Stock movements: purchase (in), sale (out), adjustment, wastage, donation/listing (→97).
- Quick sale entry (tap product, qty) + daily sales summary; optional cart-style bill.
- **Bill scan (OCR):** photo of supplier bill → OCR → LLM/regex parse into line items → review screen → bulk stock-in.
- **Alerts:** low stock (`qty ≤ reorder_level`), out-of-stock, expiring soon (see 104).
- Voice add: "5 kg sugar, 50 rupees per kg, expires June".
- Reports: stock value, fast/slow movers, profit by product (ties into 93).
- CSV import/export.

**Rules:** FEFO consumption (earliest expiry first) when selling; negative stock blocked unless setting enabled; all stock changes create `stock_movements` rows (audit trail).

**API**
```
GET/POST /inventory/products          GET/PATCH/DELETE /inventory/products/{id}
POST /inventory/products/{id}/batches
POST /inventory/sales                 (items[], payment_mode) → decrements via FEFO
POST /inventory/adjustments
POST /inventory/bill-scan             upload image → job id → parsed items
POST /inventory/bill-scan/{id}/confirm
GET  /inventory/alerts
GET  /inventory/reports/summary
```
**Tables:** `products`, `stock_batches`, `stock_movements`, `sales`, `sale_items`, `bill_scans`.
**Acceptance:** add product, scan a sample bill, sell items with FEFO, see low-stock alert, export CSV.

### 9.2 — 92 Local Vendor Discovery
**Goal:** Customers find verified local artisans, repair workers and small businesses.

**Features**
- Vendor profile: name, category (plumber, tailor, electrician, mobile repair, carpenter, caterer, artisan…), services + price range, area/radius, photos, working hours, languages, phone (click-to-call/WhatsApp), social links.
- Search: keyword, category, distance, rating, verified-only, open-now; map + list.
- **Verification:** vendor uploads ID/business proof (optional) → admin approves → verified badge. Show verification level (phone-verified / admin-verified).
- Reviews & ratings (only from logged-in users, one per vendor per 30 days, report abuse).
- Favourites, "recently viewed", share vendor link.
- Vendor dashboard: profile completeness, leads (call/message taps), reviews.

**API**
```
GET  /vendors?q&category&lat&lng&radius_km&verified&open_now&sort
GET  /vendors/{id}      POST /vendors      PATCH /vendors/{id}
POST /vendors/{id}/reviews     POST /vendors/{id}/favourite
POST /vendors/{id}/verify-request      PATCH /admin/vendors/{id}/verify
POST /vendors/{id}/lead   (tracks contact taps)
```
**Tables:** `vendors`, `vendor_services`, `vendor_reviews`, `vendor_favourites`, `vendor_leads`, `verification_requests`.
**Acceptance:** vendor onboards, admin verifies, customer finds on map and leaves a review.

### 9.3 — 93 Microbusiness Cash-Flow Planner
**Goal:** Simple view of income, expenses, upcoming bills and cash gaps.

**Features**
- Quick **income/expense entry** (voice/manual), categories, payment mode (cash/UPI/card/credit), attachments.
- Auto-income from inventory sales (91) and paid invoices (94); auto-expense from stock purchases.
- **Recurring bills** (rent, electricity, supplier dues, EMI, salary) with due dates and reminders.
- **Receivables/payables** view (from invoices & supplier credits).
- **Forecast (30/60/90 days):** opening balance + expected inflows (avg daily sales by weekday + due invoices) − expected outflows (recurring bills + avg expense). Shows **projected balance line + red "cash gap" days**.
- **Gap guidance** (rule-based + LLM explanation): "Cash dips below ₹0 on 18 Jan. Collect ₹12,000 from 2 overdue invoices or delay supplier payment."
- Weekly summary card ("You earned ₹X, spent ₹Y, profit ₹Z").

**Rules:** forecast is deterministic (`ai/forecast.py`); LLM only narrates results; show assumptions and confidence band.

**API**
```
POST/GET /cashflow/transactions        PATCH/DELETE /cashflow/transactions/{id}
POST/GET /cashflow/recurring           POST /cashflow/accounts (cash, bank, wallet)
GET  /cashflow/summary?period=
GET  /cashflow/forecast?days=30|60|90
GET  /cashflow/gaps                    GET /cashflow/advice
```
**Tables:** `accounts`, `transactions`, `recurring_items`, `forecast_snapshots`.
**Acceptance:** log 2 weeks of data → forecast shows a gap → advice references real invoices/bills.

### 9.4 — 94 Invoice & Payment Reminder
**Goal:** Easy invoices + polite reminders for freelancers and small firms.

**Features**
- Clients (name, phone, email, address, GSTIN optional).
- Create invoice: line items (from product catalogue or free text), tax %, discount, due date, notes, invoice number series per shop.
- **PDF generation** + share link + WhatsApp/SMS/email share (wa.me deep link for MVP).
- Status transitions are enforced: `draft → sent → viewed → partially_paid → paid`, with overdue/cancelled branches and terminal paid/cancelled states. Mock payments accumulate against the remaining balance and reject overpayment; reminders are limited to active invoices and stop when paid or cancelled.
- **Reminders:** schedule (3 days before, on due, +3, +7 days overdue); **tone selector** (friendly / formal / firm); LLM drafts message in client's language; user reviews before send (or enables auto-send).
- Overdue dashboard + aging buckets (0–7, 8–30, 30+).
- Reminder history per invoice; stops on payment.

**API**
```
CRUD /invoices/clients
POST/GET /invoices        GET /invoices/{id}   GET /invoices/{id}/pdf
POST /invoices/{id}/send   POST /invoices/{id}/payments
POST /invoices/{id}/reminders/draft   (tone, language) → text
PUT  /invoices/{id}/reminder-schedule
GET  /invoices/overdue
GET  /public/invoices/{token}   (client view page, no login)
```
**Tables:** `clients`, `invoices`, `invoice_items`, `invoice_payments`, `reminders`.
**Acceptance:** create invoice → PDF → send link → overdue job generates reminder draft → payment marked → reminders stop & cash-flow updated.

### 9.5 — 95 Scam Awareness Assistant ("Scam Shield")
**Goal:** Teach users to recognise payment and job scams with examples and safe reporting guidance.

**Features**
- **Learn:** card-based lessons (fake UPI collect request, QR scam, KYC/SIM-block SMS, fake job fee, lottery, delivery/OTP, fake customer-care numbers, advance-payment fraud). Each: story, red flags, "what to do", quiz.
- **Scam Checker (public + in-app):** paste message / UPI ID / URL / phone → returns **risk score (0–100)**, level (Low/Medium/High), **matched red flags**, plain-language advice. Hybrid: keyword/regex/URL heuristics + known-scam DB lookup + LLM explanation. Never claims 100% certainty.
- **Report a scam:** category, description, scammer identifier (phone/UPI/URL), screenshot → stored; counts raise risk of that identifier (crowd signal). Show **"what to do now"** steps: stop contact, don't share OTP, call bank/1930 (India cyber helpline), report at cybercrime.gov.in.
- Job-offer scam checker (fee asked? WhatsApp-only? unrealistic pay?) — checklist-style.
- Alerts feed: latest local scam trends (admin-published).
- Quiz scores and "Scam-savvy" badge.

**Rules:** do **not** store raw messages from the public checker beyond hashed features unless the user opts to report; rate-limit; no PII in logs.

**API**
```
POST /public/scam/check          (no auth, rate limited)
POST /scam/reports               GET /scam/reports/mine
GET  /scam/lessons               POST /scam/lessons/{id}/quiz
GET  /scam/alerts                POST /admin/scam/alerts
GET  /scam/identifier/{value}    (report counts / risk)
```
**Tables:** `scam_lessons`, `scam_quiz_attempts`, `scam_reports`, `scam_identifiers`, `scam_alerts`.
**Acceptance:** known-scam sample messages score High with correct red flags; benign messages score Low; report increments identifier risk.

### 9.6 — 96 Fair Price Comparison
**Goal:** Compare essential goods across nearby sellers with **unit prices**.

**Features**
- Canonical **item catalogue** (atta, rice, dal, oil, sugar, milk, vegetables…) with normalised units.
- Shops publish prices (from inventory 91 with "publish to marketplace" toggle, or manual); crowd-submitted prices flagged as `community`.
- **Unit price engine:** convert pack size to base unit (e.g. ₹240 / 5 kg → ₹48/kg; 500 ml vs 1 L); handle "buy 2 get 1".
- Search an item → ranked list: seller, distance, **price per kg/L/piece**, last updated, verified badge; cheapest highlighted; price history sparkline.
- Basket compare: add 5 items → shows cheapest single shop vs split-shop total.
- Stale-price warning (>7 days).

**API**
```
GET /prices/search?q&lat&lng&radius_km&sort=unit_price
POST /prices (shop publishes)  POST /prices/community
GET /prices/items/{id}/history
POST /prices/basket/compare
```
**Tables:** `catalog_items`, `price_listings`, `price_history`, `unit_conversions`.
**Acceptance:** same item at 3 shops with different pack sizes ranks correctly by unit price.

### 9.7 — 98 Local Job Skill Matcher
**Goal:** Match job seekers with entry-level roles by skills, location and training opportunities.

**Features**
- Job seeker profile: skills (tag picker + free text → normalised by LLM), education, languages, availability, expected wage, location radius, resume-lite (no file needed).
- Employers (shop owners/vendors) post jobs: title, skills required/preferred, wage range, hours, location, openings, deadline.
- **Match score** = skill overlap (Jaccard weighted) + distance + language + availability; show **missing skills** and suggested **training** (static catalogue: free courses, local ITI/NGO programmes, short videos).
- Apply (one tap), employer shortlist/reject, status tracking, in-app chat-lite or masked contact.
- **Job scam guard:** postings asking fees/deposits are blocked and flagged (reuse 95 rules). Show "Safe hiring tips".
- Voice-based profile creation ("I can drive, speak Hindi and Marathi").

**API**
```
PUT /jobs/profile            GET /jobs/matches
POST/GET /jobs (employer)    POST /jobs/{id}/apply
PATCH /jobs/applications/{id}   GET /jobs/training?skills=
```
**Tables:** `seeker_profiles`, `skills`, `seeker_skills`, `job_posts`, `job_skills`, `applications`, `training_resources`.
**Acceptance:** seeded seeker sees ranked jobs with reasons + training for gaps; employer posts and receives applications.

### 9.8 — 101 Accessible Banking Guide
**Goal:** Explain basic banking processes and digital payment safety in simple, multilingual steps.

**Features**
- Guide library: open account (Jan Dhan/basic savings), KYC, UPI setup, sending/receiving money, QR payments, reading a passbook/statement, ATM use, loans basics (Mudra), reporting fraud, blocking card, safe UPI practices.
- Each guide: numbered steps with icons, estimated time, documents needed, "common mistakes", **safety tips**, audio read-aloud (Web Speech `speechSynthesis`), language switch.
- **Ask-a-question** box (LLM answers **only** from guide content + general safe practice; refuses to request PINs/OTPs; disclaimer "not financial advice").
- Interactive **UPI practice simulator** (fake screens, no real money) so users can rehearse.
- Glossary (UPI, IFSC, KYC, NEFT…), nearest bank/ATM links (maps search link).
- Checklist progress saved per user.

**API**
```
GET /banking/guides?lang=   GET /banking/guides/{slug}
POST /banking/ask           GET /banking/glossary
POST /banking/progress
```
**Tables:** `banking_guides` (+ translations JSON), `guide_progress`.
**Acceptance:** guides render in en/hi, read-aloud works, Q&A stays grounded.

### 9.9 — 102 Cooperative Buying Platform
**Goal:** Neighbourhood groups pool orders for essentials with transparent prices and delivery terms.

**Features**
- **Group creation** (society/lane/shop-owner group): name, area, join code/link, organiser.
- **Group order (campaign):** item list with unit price tiers (e.g. 1–10 units ₹52, 11–30 ₹48), supplier/shop, **cut-off time**, minimum total quantity, delivery date/location/fee, payment terms (mock).
- Members add quantities to their cart; live progress bar to MOQ; price auto-drops at tier thresholds.
- **Transparency panel:** unit price, fees, delivery charge split, supplier name, refund/cancel terms, who pays what (auto-split).
- Lifecycle: `open → locked → (confirmed (MOQ met) → ordered → delivered → closed | cancelled (MOQ missed))`; item entry stops when locked, and payments are available only after confirmation.
- Organiser tools: lock order, export per-member bill, mark delivered, record collections (mock payments).
- Shop owners can **publish group deals** and receive pooled orders (ties to 91/96).

**API**
```
POST/GET /groups     POST /groups/join
POST /groups/{id}/orders     GET /group-orders/{id}
POST /group-orders/{id}/items   (member qty)
PATCH /group-orders/{id}/status     GET /group-orders/{id}/summary
POST /group-orders/{id}/payments/mock
```
**Tables:** `coop_groups`, `group_members`, `group_orders`, `group_order_tiers`, `group_order_items`, `group_order_payments`.
**Acceptance:** 3 members join, the organiser locks the order, MOQ determines confirmation or cancellation, and per-member totals are exact.

### 9.10 — 103 Tourism Microbusiness Booking
**Goal:** Local guides/small operators present services, availability and transparent booking details.

**Features**
- Operator profile (guide, homestay, tuk-tuk/cab, craft workshop, food tour…): services with **duration, inclusions/exclusions, price breakdown (base + taxes + fees), group size limits, languages, meeting point on map, cancellation policy**, photos.
- **Availability calendar** (slots/day, blackout dates).
- Tourist flow: browse/filter (category, date, price, language, rating) → select slot → participants → review **price breakdown** → **mock payment/pay-on-arrival** → confirmation with booking code (QR).
- Operator inbox: accept/decline (or auto-confirm), manage capacity, mark completed.
- Reviews after completion; trust badges; scam-safe booking tips (95).
- Itinerary view; share booking via link.

**API**
```
CRUD /tourism/services       GET/PUT /tourism/services/{id}/availability
GET /tourism/search          POST /tourism/bookings
GET /tourism/bookings/mine   PATCH /tourism/bookings/{id} (operator confirm|decline|complete; tourist cancel)
POST /tourism/bookings/{id}/reviews
```
**Tables:** `tour_services`, `tour_availability`, `tour_bookings`, `tour_reviews`.
**Acceptance:** double-booking prevented by capacity check; price breakdown totals match; only operators manage booking outcomes and tourists may cancel their own pending or confirmed booking.

### 9.11 — 104 Food Business Expiry Monitor
**Goal:** Track ingredient expiry and suggest stock rotation to reduce avoidable food waste. (Shares batches with 91; adds food-specific logic.)

**Features**
- Ingredient/batch tracking with storage type (ambient/chilled/frozen) and **opened-on date** (shelf life after opening).
- **Priority Engine:** ranks batches by urgency = days to expiry, quantity, value, and usage rate →
  - 🔴 *Use today*, 🟠 *Use in 2–3 days*, 🟡 *Watch*, 🟢 *OK*.
- **FEFO rotation suggestions:** "Use Batch B (expires in 2 days) before Batch A", "Move to front shelf".
- **Recipe/usage suggestions** (LLM, grounded on listed ingredients): "Use 3 kg paneer + tomatoes → paneer butter masala special today".
- **Discount / donate / list actions:** suggest markdown %, donate to NGO, or **create 97 listing** (one-click).
- Daily digest notification (morning): "5 items need action today".
- Wastage log (reason: expired, spoiled, over-prepared) → monthly **waste report** (₹ lost, kg, top items) and trend chart.
- Optional par-level suggestion to reduce over-buying.

**Rules:** expiry threshold windows configurable per category; dates stored in shop timezone; alerts deduped.

**API**
```
GET /expiry/dashboard           GET /expiry/priority
GET /expiry/suggestions/{batch_id}   POST /expiry/wastage
GET /expiry/reports/waste?month=
POST /expiry/batches/{id}/to-listing   → creates 97 draft
```
**Tables:** reuses `stock_batches`; adds `wastage_logs`, `expiry_rules`, `daily_digests`.
**Acceptance:** seeded batches show correct priority colours; one-click donation/listing works; monthly waste report totals match logs.

---

## 10. Cross-Module Integrations

| From | To | Behaviour |
|---|---|---|
| 91 sales/purchases | 93 | Auto-create income/expense transactions |
| 94 invoice paid | 93 | Auto income entry; cash forecast updates |
| 91/104 near-expiry or dead stock | **97** | "List / Donate" prefilled listing |
| 97 completed (paid) | 93 | Income entry; impact event logged |
| 91 prices | 96 | Optional publish-to-marketplace toggle |
| 92 vendors | 91 | Supplier link on products |
| 102 group order | 91/96 | Shop fulfils pooled order; unit price shown in 96 |
| 95 rules | 98, 97, 103, 92 | Scam checks on job posts, listing messages, vendor/tour contact claims |
| 101 | 95 | Cross-links safety tips |
| All | Notifications | One dispatcher, per-user channel preferences |
| All | Audit log | Sensitive actions recorded |

---

## 11. Database Design

PostgreSQL 16. All tables: `id UUID PK default gen_random_uuid()`, `created_at`, `updated_at`, soft delete (`deleted_at`) where listed. Money as `NUMERIC(12,2)`. Coordinates as `lat/lng DOUBLE PRECISION` (add PostGIS later if needed). Index every FK + `(shop_id, …)` query paths.

### 11.1 Identity & shops
```
users(id, phone UNIQUE, name, email NULL, language, avatar_url, is_active, last_login_at)
user_roles(user_id, role)                     -- shop_owner|customer|vendor|org_buyer|job_seeker|admin
otp_codes(id, phone, code_hash, expires_at, attempts, consumed_at)
refresh_tokens(id, user_id, token_hash, device, expires_at, revoked_at)
shops(id, owner_id, name, type, address, lat, lng, gstin NULL, timezone, hours JSONB, is_verified)
notification_prefs(user_id, channel, enabled, quiet_hours JSONB)
notifications(id, user_id, type, title, body, data JSONB, read_at, created_at)
audit_log(id, actor_id, action, entity, entity_id, ip, meta JSONB, created_at)
files(id, owner_id, url, kind, mime, size)
```

### 11.2 Inventory / expiry (91, 104)
```
products(id, shop_id, name, category, unit, mrp, cost_price, sell_price, barcode, reorder_level, image_url, is_food, shelf_life_days_after_open NULL, supplier_vendor_id NULL)
stock_batches(id, product_id, shop_id, qty_remaining, qty_received, cost_price, mfg_date, expiry_date, opened_on NULL, storage_type, received_at)
stock_movements(id, shop_id, product_id, batch_id, type, qty, ref_type, ref_id, note, created_by)
sales(id, shop_id, total, payment_mode, customer_name NULL, sold_at)
sale_items(id, sale_id, product_id, batch_id, qty, price)
bill_scans(id, shop_id, image_url, ocr_text, parsed JSONB, status, created_at)
wastage_logs(id, shop_id, product_id, batch_id, qty, reason, value_lost, logged_at)
expiry_rules(id, shop_id, category, red_days, orange_days, yellow_days)
```

### 11.3 Money (93, 94)
```
accounts(id, shop_id, name, type, opening_balance)
transactions(id, shop_id, account_id, type[income|expense], amount, category, mode, source[manual|sale|invoice|purchase|waste], ref_id, note, occurred_on)
recurring_items(id, shop_id, title, amount, type, frequency, next_due, reminder_days)
forecast_snapshots(id, shop_id, horizon_days, generated_at, series JSONB, gaps JSONB)
clients(id, shop_id, name, phone, email, address, gstin)
invoices(id, shop_id, client_id, number, issue_date, due_date, subtotal, tax, discount, total, status, share_token, notes)
invoice_items(id, invoice_id, description, qty, rate, tax_pct)
invoice_payments(id, invoice_id, amount, mode, paid_on, is_mock)
reminders(id, invoice_id, scheduled_for, tone, language, body, channel, status[draft|approved|sent|skipped], sent_at)
```

### 11.4 Safety, vendors, prices (95, 92, 96, 101)
```
scam_lessons, scam_quiz_attempts, scam_reports(id, reporter_id NULL, category, description, identifier, identifier_type, evidence_url, status)
scam_identifiers(value_hash, type, report_count, risk_score, last_reported_at)
scam_alerts(id, title, body, area, published_by, published_at)
vendors(id, owner_id, name, category, description, lat, lng, radius_km, phone, hours JSONB, photos JSONB, verified_level, avg_rating, rating_count)
vendor_services, vendor_reviews, vendor_favourites, vendor_leads, verification_requests
catalog_items(id, name, category, base_unit), unit_conversions(item_id, pack_label, factor_to_base)
price_listings(id, item_id, shop_id NULL, source[shop|community], pack_size, pack_unit, price, unit_price, observed_at)
price_history(id, listing_id, unit_price, observed_at)
banking_guides(id, slug, category, steps JSONB, translations JSONB), guide_progress(user_id, guide_id, step_done JSONB)
```

### 11.5 Flagship 97
```
waste_categories(id, name, hazard_level, requires_license, default_unit, shelf_life_hours NULL, co2e_factor, reuse_ideas JSONB)
waste_listings(id, supplier_id, shop_id NULL, category_id, title, description, qty_total, qty_available, unit, condition, price_type, price_per_unit, available_from, available_until, recurring JSONB NULL, address, lat, lng, status, hazardous, source_ref_type NULL, source_ref_id NULL, ai_meta JSONB)
waste_listing_images(id, listing_id, url)
org_profiles(id, user_id, org_name, org_type, license_no NULL, is_verified, trust_score, address, lat, lng)
org_preferences(org_id, category_ids[], min_qty, max_qty, radius_km, pickup_days[], vehicle_capacity_kg)
waste_matches(id, listing_id, org_id, score, reasons JSONB, notified_at, seen_at)
waste_requests(id, listing_id, buyer_id, qty, unit, message, status, pickup_slot, pickup_code, mock_paid, completed_at)
waste_messages(id, request_id, sender_id, body, created_at)
waste_ratings(id, request_id, rater_id, ratee_id, stars, tags[], comment)
impact_events(id, listing_id, request_id, supplier_id, org_id, kg, co2e_kg, value_recovered, occurred_on)
listing_reports(id, listing_id, reporter_id, reason, status)
```

### 11.6 Jobs, coop, tourism (98, 102, 103)
```
skills(id, name), seeker_profiles(id, user_id, bio, languages[], availability, expected_wage, lat, lng, radius_km), seeker_skills(seeker_id, skill_id, level)
job_posts(id, employer_id, title, wage_min, wage_max, hours, lat, lng, openings, deadline, status), job_skills(job_id, skill_id, required bool)
applications(id, job_id, seeker_id, status, applied_at), training_resources(id, title, url, skill_id, mode, cost, location)
coop_groups(id, name, area, join_code, organiser_id), group_members(group_id, user_id, role)
group_orders(id, group_id, shop_id, title, cutoff_at, min_total_qty, delivery_date, delivery_fee, delivery_location, terms, status)
group_order_tiers(id, order_id, item_id, min_qty, unit_price), group_order_items(id, order_id, member_id, item_id, qty), group_order_payments(id, order_id, member_id, amount, is_mock, paid_at)
tour_services(id, operator_id, title, category, description, base_price, taxes_pct, fees, duration_min, max_group, languages[], inclusions, exclusions, cancel_policy, lat, lng, photos)
tour_availability(id, service_id, date, slots JSONB, capacity), tour_bookings(id, service_id, tourist_id, date, slot, pax, price_breakdown JSONB, status, code, is_mock_paid), tour_reviews(...)
```

### 11.7 Migration discipline
- One Alembic revision per module; never edit applied revisions.
- `seed.py` idempotent (upsert by natural key).

---

## 12. API Design

- Base: `/api/v1`. JSON only. OpenAPI auto-docs at `/docs` (disable or protect in prod).
- **Auth:** `Authorization: Bearer <access>`; refresh via httpOnly cookie `POST /auth/refresh`.
- **Auth endpoints**
```
POST /auth/otp/request       {phone}
POST /auth/otp/verify        {phone, code} → tokens, is_new_user
POST /auth/refresh           POST /auth/logout     POST /auth/logout-all
GET  /me                     PATCH /me             POST /me/roles
POST /shops                  GET/PATCH /shops/{id}
GET  /notifications          PATCH /notifications/{id}/read     PUT /notifications/prefs
POST /uploads                (multipart, returns url; size/type validated)
```
- **Conventions:** pagination `?page&page_size` (max 50) returning `{items,total,page}`; errors `{error:{code,message,fields?}}`; idempotency key header on payment-like POSTs; ISO-8601 UTC timestamps; money as strings/decimals.
- **Admin:** `/admin/*` requires `admin` role — verifications, moderation queues (listings, scam reports, reviews), analytics, user management, scam alert publishing.

---

## 13. Frontend Design

### 13.1 Navigation
**Shop owner bottom tabs:** `Home | Stock | Money | Market | Safety` (+ profile drawer: Jobs, Banking, Settings, Language, Logout).
- **Market** = Waste-to-Value (97), Group Buy (102), Publish Prices (96), Vendors.
**Customer tabs:** `Search | Prices | Vendors | Group Buy | Me` (+ Tourism, Jobs, Safety, Banking in menu).
**Org tabs:** `Matches | Browse | Requests | Pickups | Impact`.
**Admin:** sidebar layout (desktop-first).

### 13.2 Screens checklist
- Public: Landing, Scam Check, About, Login, OTP, Role select, Onboarding (per role).
- Shop: Home dashboard, Product list/detail/add, Batch add, Quick Sale, Bill Scan + review, Expiry board, Cash dashboard, Add transaction, Forecast, Bills, Clients, Invoice list/create/detail, Reminder drafts, Waste listings (mine/create/AI assist), Requests inbox, Impact, Group buy host, Price publish, Jobs posting, Settings.
- Customer: Global search, Price compare, Vendor map/list/detail, Group join/order, Tourism browse/book, Job profile/matches, Learn scams, Banking guides + simulator.
- Org: Preferences, Match feed, Listing detail + request, Pickup schedule, Chat, Impact.
- Admin: Verification queue, Moderation queues, Scam alerts editor, Analytics (charts), Users.

### 13.3 UX requirements
- Touch targets ≥ 44px; font ≥ 16px; high contrast; support dark mode optional.
- **Mic button** on forms with speech support; always editable result.
- Empty states with a single clear action; skeleton loaders; optimistic UI for quick sale/transactions.
- Offline: cached read of stock/cash dashboards; queued writes for quick sale/transaction (IndexedDB) with sync indicator — *stretch but recommended*.
- Accessibility: WCAG AA, labels for inputs, screen-reader friendly, no colour-only meaning (icons + text for priority colours).
- Every AI output shows an "AI suggestion — please verify" chip and an explanation.
- Language switcher persistent; numbers/dates localised; ₹ formatting (`en-IN`).

### 13.4 Auth on the client
- Zustand `authStore` (user, roles, activeRole); axios interceptor handles refresh; route-group middleware redirects unauthenticated users to `/login` and wrong-role users to their home.
- Logout clears stores, caches, `localStorage` flags, unregisters push subscription.

---

## 14. Workers & AI Layer

### 14.1 Scheduler jobs

Implemented by `python -m app.worker`: due invoice reminders, group-order cutoff reminders, job-deadline reminders, and daily expiry digests are queued into the in-app inbox. The worker polls every 60 seconds by default and uses a Redis lock to coordinate multiple instances. SMS and web-push delivery are not implemented.

The following additional jobs are product requirements, not currently implemented:

| Job | Schedule | Action |
|---|---|---|
| `low_stock_scan` | every 6h | Low-stock alerts |
| `cashflow_forecast` | nightly | Refresh forecast snapshots, detect gaps, notify |
| `bill_due_reminders` | daily 09:00 | Recurring bills due soon |
| `invoice_overdue` | daily 10:00 | Mark overdue, draft reminders per schedule |
| `waste_matcher` | on publish + every 15 min | Compute matches, notify orgs |
| `listing_expiry` | hourly | Expire listings past `available_until` |
| `pickup_reminders` | every 15 min | Remind 2h/30min before slot |
| `price_staleness` | daily | Flag old prices |
| `cleanup` | daily | Purge expired OTPs/tokens |

Make jobs **idempotent** and log runs (`job_runs` table).

### 14.2 OCR pipeline (bill → items)
1. Client compresses image → `POST /inventory/bill-scan`.
2. Pre-process (grayscale, deskew, threshold) → Tesseract (`eng+hin`) **or** send to LLM vision.
3. LLM/regex parser → JSON `[{name, qty, unit, rate, amount, expiry?}]`.
4. Fuzzy-match names to existing products (rapidfuzz) → user review → confirm.
5. Store original image + parsed JSON; failures return partial results + manual entry fallback.

### 14.3 LLM wrapper (`ai/llm.py`)
- Single entry: `generate(task, input, schema, lang)`.
- Tasks: `parse_inventory_voice`, `parse_waste_listing`, `waste_image_assist`, `draft_reminder`, `explain_cash_gap`, `explain_scam_risk`, `recipe_suggestions`, `banking_qa`, `translate`, `normalise_skills`, `reuse_ideas`.
- **Guardrails:** JSON-schema outputs validated with Pydantic; max tokens; timeouts + retry; response cache keyed by hash; **graceful fallback** to templates/rules when API key missing or call fails (app must work without LLM).
- Prompt files versioned in `ai/prompts/`. Never include PII beyond necessary; strip phone numbers before sending.
- Cost control: use the small/fast model by default; per-user daily limit; log token usage.

### 14.4 Rule/Forecast engine
- Pure Python, unit-tested: priority scoring, unit-price conversion, cash forecast, match score, scam heuristics, impact calc. LLM never changes numbers.

### 14.5 Notification dispatcher
Order: in-app (always) → web push (if subscribed) → SMS (critical only, e.g. overdue/pickup). Respect quiet hours and channel prefs; dedupe by `(user, type, entity, day)`.

---

## 15. Security, Privacy & Compliance

- **Auth:** OTP 6 digits, hashed, 5-min expiry, max 5 attempts, resend throttle 60 s, per-phone & per-IP limits. Access JWT 15 min; refresh 7 days, rotated and stored hashed; reuse detection → revoke family.
- **RBAC** dependency on every router; ownership checks; admin actions audited.
- **Input validation:** Pydantic everywhere; file uploads: type allow-list (jpg/png/webp/pdf), size ≤ 5 MB, re-encode images, random filenames, no public listing of buckets.
- **Rate limits:** OTP (3/hour/phone), public scam check (20/hour/IP), LLM endpoints per user/day, general 100/min.
- **OWASP:** parameterised queries (ORM), output escaping, CORS allow-list, secure headers (CSP, HSTS, X-Content-Type-Options), CSRF protection for cookie flows (SameSite=Lax/Strict + double-submit), no secrets in repo.
- **Privacy:** minimum PII, mask phone/address until acceptance (97), user data export & delete (`DELETE /me`), consent text on signup, logs free of OTP/PII, optional anonymised public scam checks.
- **Payments:** *mock only* — banner "Demo payments — no real money"; no card/bank data fields anywhere.
- **Safety disclaimers:** food safety, banking info is educational, scam score is advisory, tourism listings are operator-provided.
- **Audit log:** logins, role changes, verifications, takedowns, deletions.
- **Backups:** daily DB snapshot on host; test restore once.

---

## 16. Environment Variables & Config

`.env.example`
```ini
# --- App ---
APP_ENV=development
APP_NAME=KiranaConnect
API_BASE_URL=http://localhost:8000
FRONTEND_URL=http://localhost:3000
CORS_ORIGINS=http://localhost:3000

# --- Database / cache ---
DATABASE_URL=postgresql+psycopg://kirana:kirana@localhost:5432/kirana
REDIS_URL=redis://localhost:6379/0

# --- Auth ---
JWT_SECRET=change-me-long-random
JWT_ALGORITHM=HS256
ACCESS_TOKEN_MINUTES=15
REFRESH_TOKEN_DAYS=7
OTP_PROVIDER=mock            # mock | msg91 | twilio
OTP_MOCK_CODE=123456
MSG91_AUTH_KEY=
TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
TWILIO_VERIFY_SID=

# --- Storage ---
STORAGE_BACKEND=local        # local | s3 | supabase | cloudinary
S3_BUCKET=
S3_REGION=
S3_ACCESS_KEY=
S3_SECRET_KEY=
UPLOAD_MAX_MB=5

# --- AI ---
LLM_ENABLED=true
ANTHROPIC_API_KEY=
LLM_MODEL=claude-haiku-5-5
LLM_DAILY_LIMIT_PER_USER=50
OCR_ENGINE=tesseract         # tesseract | llm_vision
TESSERACT_CMD=C:\\Program Files\\Tesseract-OCR\\tesseract.exe

# --- Notifications ---
VAPID_PUBLIC_KEY=
VAPID_PRIVATE_KEY=
VAPID_SUBJECT=mailto:admin@example.com
SMS_ENABLED=false

# --- Frontend (NEXT_PUBLIC_*) ---
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
NEXT_PUBLIC_DEFAULT_LANG=en
NEXT_PUBLIC_VAPID_PUBLIC_KEY=
NEXT_PUBLIC_MAP_TILE_URL=https://tile.openstreetmap.org/{z}/{x}/{y}.png
```

---

## 17. Local Setup — Step by Step

1. **Clone & prepare**
   ```bash
   git clone <repo> kirana-connect && cd kirana-connect
   cp .env.example .env
   ```
2. **Start infra**
   ```bash
   docker compose up -d db redis
   ```
   `docker-compose.yml` services: `db` (postgres:16, volume, healthcheck), `redis` (redis:7), optional `api` and `web`.
3. **Backend**
   ```bash
   cd backend
   python -m venv .venv && .venv\Scripts\activate      # Windows
   pip install -r requirements.txt
   alembic upgrade head
   python -m app.db.seed
   uvicorn app.main:app --reload --port 8000
   ```
   Open http://localhost:8000/docs.
4. **Frontend**
   ```bash
   cd frontend
   npm install
   npm run dev          # http://localhost:3000
   ```
5. **Run the notification worker** in a separate process: `python -m app.worker` (requires `REDIS_URL`).
6. **Login** with a demo phone (see §18); OTP is `123456` in mock mode.
7. **Verify install:** `pytest` (backend), `npm test` (frontend), `npx playwright test` (e2e smoke).

---

## 18. Seed Data & Demo Accounts

| Role | Phone | Notes |
|---|---|---|
| Admin | 9000000001 | Verification & moderation |
| Shop owner (kirana) | 9000000002 | 60 products, batches with mixed expiry, 30 days of sales |
| Shop owner (bakery/food) | 9000000003 | Food ingredients, wastage logs, waste listings |
| Org buyer (NGO) | 9000000004 | Verified, prefers edible food, 10 km |
| Org buyer (farm/compost) | 9000000005 | Verified, prefers food scraps |
| Vendor (plumber) | 9000000006 | Verified, reviews |
| Customer | 9000000007 | Saved group, favourites |
| Job seeker | 9000000008 | Skills + 3 matching jobs |
| Tourist operator | 9000000009 | 2 services with availability |

Seed also: 100 catalogue items + prices at 5 shops, 10 scam lessons + 30 labelled sample messages, 12 banking guides (en/hi), waste categories + 15 listings, 3 group orders, training resources, glossary.
Use a **single city** with real-looking coordinates so map/radius demos work. Add `python -m app.db.seed --reset` for fresh demo state.

---

## 19. Build Plan (Phases & Order)

> Each phase ends with a working, demo-able slice. Do not start the next phase with the previous one broken.

### Phase 0 — Foundations (Day 1–2)
- [x] Repository structure, Dockerfiles/Compose, environment examples, app folder skeleton, and CI workflow definition; [ ] first hosted CI run
- [x] FastAPI app, config, DB session, Alembic, and health check
- [x] Next.js App Router, mobile-first layout, API client, error/toast UI, PWA manifest, and offline fallback
- [ ] Complete role-based route groups, English/Hindi coverage, and accessibility review

### Phase 1 — Auth & Profiles (Day 2–3)
- [x] Mock OTP, JWT, refresh rotation, logout, and logout-all
- [x] Role selection and `/me`; [ ] complete role-specific onboarding
- [x] Role guards, non-admin denial tests, and OTP/public-check rate-limit tests; production uses a shared Redis limiter; [ ] audit log and comprehensive negative permission tests
- [x] Local sign-up/login/logout path verified; [ ] all-role onboarding acceptance

### Phase 2 — Inventory & Expiry (91 + 104) (Day 3–6)
- [x] Products, batches, movements, and FEFO sales
- [x] Stock/expiry alerts, priority dashboard, and wastage reports
- [x] Browser OCR bill scan and review/confirm flow
- [ ] Voice add
- [x] Core stock → sale → alert/wastage API lifecycle covered by smoke tests

### Phase 3 — Flagship 97 (Day 6–11)
- [x] Listing CRUD, categories, search, coordinate/radius filtering, and OpenStreetMap links; [ ] images/embedded maps
- [ ] AI listing sentence parsing and image assist
- [x] Organisation profile/preferences and explainable matching; [ ] event-based match notifications
- [x] Request lifecycle, pickup scheduling, messaging, and ratings
- [x] Impact dashboard, verification/moderation, and inventory/expiry listing handoff
- [x] Core two-account API lifecycle passes migration-backed smoke tests; [ ] full browser E2E

### Phase 4 — Money (93 + 94) (Day 11–14)
- [x] Transactions and recurring bills; [ ] automatic links from sales/invoices
- [x] Forecast, gap detection, and advice
- [x] Invoice clients/line items, public share token, browser print, manual reminders, and payment lifecycle
- [ ] Generated PDF export and scheduled reminder/overdue job

### Phase 5 — Safety (95 + 101) (Day 14–16)
- [x] Scam heuristics, public checker, report flow, lessons/quizzes, and alerts
- [x] Banking guides, read-aloud, and grounded Q&A; [ ] UPI simulator

### Phase 6 — Marketplace modules (92 + 96 + 102) (Day 16–20)
- [x] Vendor discovery, verification, reviews, and coordinate/OSM links
- [x] Price catalogue, unit-price engine, distance search, compare, and basket
- [x] Groups, group orders, tiers, lifecycle, and transparency panel

### Phase 7 — Jobs & Tourism (98 + 103) (Day 20–23)
- [x] Seeker/employer flows, matching, training resources, and scam guard
- [x] Tour services, availability, booking capacity checks, and mock payment

### Phase 8 — Polish & Release (Day 23–26)
- [x] Persisted in-app stock/expiry notification inbox, unread count, read state, and ownership checks
- [x] Worker schedules due invoice reminders, group-order cutoff reminders, job-deadline reminders, and daily expiry digests as in-app notifications; [ ] verify worker on PostgreSQL/Redis and deploy push/SMS delivery
- [x] Atomic Redis-backed production rate limiting; [ ] configure managed Redis credentials for deployment
- [x] 390px browser smoke check: no horizontal overflow or unnamed controls; modal Escape, Tab trapping, and focus restoration verified; [ ] full WCAG/physical-device review
- [x] Scheduled in-app invoice/group/job reminders and daily expiry digests; [ ] web push/SMS, complete i18n, and accessibility pass
- [ ] Empty/error/loading states, offline cache, performance (Lighthouse ≥ 85 mobile)
- [ ] Security review, seed data, docs, demo script, deploy, smoke test on real phone

*(Compress per team size. A 3–4 person team can parallelise: A = auth+97, B = 91/104/93/94, C = frontend shell + 92/96/102, D = 95/101/98/103 + QA.)*

---

## 20. Testing Strategy

- **Unit (pytest):** forecast, priority engine, unit conversion, match score, scam heuristics, FEFO, impact math, state machines. Target ≥ 80 % on `ai/rules` and services.
- **API integration:** per-module happy path + permission failures (wrong role, other user's resource), validation errors, rate-limit behaviour.
- **Frontend:** component tests (forms, price card, priority badge), i18n key coverage script (fails if `hi.json` lacks keys).
- **E2E (Playwright), minimum suite:**
  1. Signup → onboarding → logout → login
  2. Add product + batch → sell → low-stock alert
  3. Supplier lists waste → org matched → request → accept → pickup → rate → impact updated
  4. Create invoice → mark overdue (time travel via test hook) → reminder draft → pay
  5. Public scam check on known scam text
  6. Group order reaches MOQ and tier price drops
- **AI tests:** golden inputs with fallback paths (LLM disabled) must still return valid structures.
- **Security checks:** OTP brute-force blocked, IDOR attempts return 403/404, file-upload abuse rejected, JWT tamper rejected.
- **Manual device test:** real Android phone, 3G throttling, Hindi UI, voice input.

---

## 21. Deployment

| Piece | Target | Notes |
|---|---|---|
| Frontend | Vercel | set `NEXT_PUBLIC_*`; custom domain optional |
| Backend | Render / Railway (Docker) | start: `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| DB | Neon/Supabase/Render Postgres | enable backups, SSL |
| Storage | Supabase/S3/Cloudinary | private bucket + signed URLs |
| Redis | Private Upstash/Render Redis | required in production for shared atomic rate limits; configure `REDIS_URL` |
| Scheduler | Not implemented | Add a single worker/managed scheduler with deduplication when reminder delivery is built |
| Secrets | Host env vars | rotate `JWT_SECRET` before launch |

**Release checklist:** migrations applied · seed run (demo env only) · CORS set to prod domain · private Redis configured · HTTPS only · `/docs` protected · error monitoring (Sentry free tier) · uptime ping · PWA installable on Android · OTP provider switched from mock (or mock disabled + banner if demo).

---

## 22. Non-Functional Requirements

| Area | Target |
|---|---|
| Performance | API p95 < 400 ms (excl. LLM/OCR); first load < 3 s on 4G; Lighthouse mobile ≥ 85 |
| Availability | Free-tier hosting; graceful cold-start message |
| Scalability | Handles ~1k users MVP; indices on hot paths; pagination everywhere |
| Compatibility | Android Chrome 100+, iOS Safari 15+, desktop for admin |
| Accessibility | WCAG 2.1 AA, keyboard + screen-reader for core flows |
| i18n | en + hi complete; others via JSON drop-in |
| Observability | Structured logs with request id; Sentry; job-run table; LLM usage log |
| Data quality | Required-field validation, duplicate detection (products, vendors) |
| Reliability | Idempotent workers, retry with backoff, LLM/OCR fallbacks |

---

## 23. Definition of Done / Acceptance Checklist

**Platform**
- [x] OTP login, refresh, logout, and logout-all; protected API access is revoked after logout
- [ ] All roles complete onboarding and land on their validated role-specific home
- [ ] en/hi switch covers all visible strings
- [x] PWA manifest and offline fallback page exist; [ ] installability verified on a real device
- [x] Stock/expiry notifications are persisted, listed, and mark-readable with per-user ownership; push remains optional

**Modules**
- [x] 91 stock, sales, FEFO, OCR review/confirm, and alerts have migration-backed API coverage
- [x] 104 expiry priority, rotation tips, waste report, and one-click listing handoff have API coverage
- [ ] **97 flagship acceptance (§8.10) fully passed**; photo assist, event-based matches, embedded-map/browser acceptance remain open
- [x] 93 forecast, cash-gap, and advice lifecycle has API coverage
- [ ] 94 invoice → generated PDF → scheduled in-app reminder → payment-to-cashflow loop (PDF generation and payment-to-cashflow remain open)
- [x] 95 checker, reports, lessons, and alerts have API coverage
- [x] 92 vendor verification, search, and reviews have API coverage
- [x] 96 unit-price ranking and basket compare have API coverage
- [x] 98 job matches, reasons, and training resources have API coverage
- [ ] 101 guides, read-aloud, and grounded Q&A are implemented; UPI simulator remains open
- [x] 102 group order MOQ/tier/lifecycle and exact split have API coverage
- [x] 103 booking capacity checks and transparent breakdown have API coverage

**Quality**
- [ ] Security review completed; secrets audit and critical/high finding closure not verified
- [x] Local backend tests (17 API smoke + 2 migration tests), Ruff, frontend lint/type/build pass; CI workflow is configured
- [ ] Hosted CI run green and browser E2E suite configured
- [x] Fresh SQLite migration and repeated demo seeding verified; [ ] PostgreSQL and true zero-manual setup verification
- [x] README, build guide, checklist, and local API docs updated
- [ ] Deployed URLs working on a physical phone

---

## 24. Demo Script (10 minutes)

1. **(1 min)** Landing → paste a scam SMS in public checker → High risk with red flags.
2. **(1 min)** Login as bakery owner (OTP) → Home shows 3 red expiry items and a cash alert.
3. **(2 min)** Scan a supplier bill → items added → sell with FEFO.
4. **(3 min) Flagship:** tap near-expiry bread → "List on Waste-to-Value" → AI fills fields from a spoken sentence → publish → switch to NGO account → instant match with reasons → request → accept → pickup code → complete → impact dashboard updates (kg, CO₂e, ₹).
5. **(1 min)** Cash-flow forecast shows a gap; advice links overdue invoice; send polite reminder.
6. **(1 min)** Customer account: unit-price compare + group buy hitting MOQ.
7. **(1 min)** Switch language to Hindi, play banking guide read-aloud, **logout**.

---

## 25. Risks, Assumptions & Open Decisions

**Risks & mitigations**

| Risk | Mitigation |
|---|---|
| Scope too large (12 modules) | Strict P0→P2 order; share components (list/map/status-badge/form kit); ship thin-but-complete flows |
| LLM/OCR failures or cost | Fallbacks, caching, small model, per-user limits |
| OTP provider cost/approval delays | Mock OTP default; provider adapter interface |
| Free-tier cold starts / sleep | Health ping, loading copy, keep demo warm before judging |
| Food-safety / legal liability (97) | Disclaimers, verified-org gating, prohibited list, admin moderation |
| Scam score false positives | Advisory wording, show reasons, feedback button |
| Data realism for demo | Rich seeded single-city dataset |

**Assumptions** (change if wrong)
- India-first (₹, UPI, +91 phone OTP, English + Hindi first).
- Mock payments only; no payment gateway or KYC integration.
- Single PostgreSQL DB; modular monolith is acceptable.
- Scope excludes 99 and 100; 97 is the flagship; 98 and 103 are promoted from "stretch" to built modules.

**Open decisions to confirm early**
1. Final tech choice for OTP (mock vs Firebase vs MSG91) for the demo.
2. LLM provider/model and whether vision is used for OCR/photo assist.
3. Exact languages beyond en/hi.
4. Whether APScheduler-in-process is acceptable or Celery+Redis is required.
5. Hosting accounts (Vercel + Render/Railway) and domain.
6. Team size/roles to finalise phase parallelisation.

---

*End of guide. Treat the checklists in §8.10 and §23 as the contract for "complete".*
