# HiristAI — Project Context & Living Reference

> **Last updated:** 2026-11-24  
> **Purpose:** Single source of truth for every AI agent, contributor, or founder touching this codebase. Read this file first before writing any code.
>
> Use the [private beta PRD](prd.md) for product scope, acceptance criteria, open decisions, and the first LLD task. The [architecture](architecture.md) and [development plan](development-plan.md) record the agreed design and delivery order.

---

## Table of Contents

- [1. Project Overview](#1-project-overview)
- [2. Architecture](#2-architecture)
  - [2.1 High-Level Architecture](#21-high-level-architecture)
  - [2.2 Request Flow](#22-request-flow)
  - [2.3 Module Boundaries](#23-module-boundaries)
  - [2.4 Module Dependency Order](#24-module-dependency-order)
- [3. Tech Stack](#3-tech-stack)
- [4. Repository Structure](#4-repository-structure)
  - [4.1 Monorepo Layout](#41-monorepo-layout)
  - [4.2 API Gateway Source Map](#42-api-gateway-source-map)
- [5. Development Completion Status](#5-development-completion-status)
  - [5.1 What Is Built & Working](#51-what-is-built--working)
  - [5.2 What Is Partially Built](#52-what-is-partially-built)
  - [5.3 What Is Pending (Not Started)](#53-what-is-pending-not-started)
- [6. Detailed Component Reference](#6-detailed-component-reference)
  - [6.1 API Gateway](#61-api-gateway)
  - [6.2 Authentication Layer](#62-authentication-layer)
  - [6.3 Internal JWT System](#63-internal-jwt-system)
  - [6.4 Webhook Forwarding](#64-webhook-forwarding)
  - [6.5 Proxy System](#65-proxy-system)
- [7. Configuration Reference](#7-configuration-reference)
- [8. Coding Rules & Conventions](#8-coding-rules--conventions)
  - [8.1 SOLID Principles (Mandatory)](#81-solid-principles-mandatory)
  - [8.2 Code Reuse Rules](#82-code-reuse-rules)
  - [8.3 Naming Conventions](#83-naming-conventions)
  - [8.4 File & Folder Conventions](#84-file--folder-conventions)
  - [8.5 Error Handling](#85-error-handling)
  - [8.6 Testing](#86-testing)
  - [8.7 TypeScript Rules](#87-typescript-rules)
- [9. Pending Tasks — Prioritized Roadmap](#9-pending-tasks--prioritized-roadmap)
- [10. Security & Data Rules](#10-security--data-rules)
- [11. Scaling Path](#11-scaling-path)

---

## 1. Project Overview

**HiristAI** is a production-grade SaaS platform that acts as an **autonomous job-hunting agent** for candidates. It automates the entire job search pipeline — from discovering listings and tailoring resumes, to preparing applications and tracking outcomes.

| Attribute | Value |
|---|---|
| **Market** | India-first private beta |
| **Target capacity** | Up to 100 active users |
| **Architecture style** | Modular monolith behind an API Gateway |
| **Monorepo tool** | Turborepo (TypeScript layer) |
| **Package manager** | npm (v11.5.2) |
| **Node.js** | ≥ 24 |
| **License** | Proprietary — All rights reserved |

### Core Capabilities

1. **Job Discovery** — Checks permitted company career pages and approved supplemental sources, then normalizes openings for matching.
2. **Automated Application Preparation** — Chrome extension + browser automation prepares job application forms on behalf of the user.
3. **Resume Tailoring** — LLM-driven resume customization per job description to maximize ATS pass-through rates.
4. **Application Tracking** — Unified dashboard: discovered → applied → screening → interview → offer.
5. **Scheduled Checks** — Workers check approved sources twice per weekday and once per weekend day within provider limits.

---

## 2. Architecture

### 2.1 High-Level Architecture

```text
                         ┌──────────────────────────────┐
                         │          Web App              │
                         │  Next.js 15 (App Router)      │
                         │  profile, jobs, review,       │
                         │  applications, tracker        │
                         └──────────────┬───────────────┘
                                        │ HTTPS
                         ┌──────────────▼───────────────┐
                         │        API Gateway            │
                         │  Express 5 reverse proxy      │
                         │  auth · validation · rate     │
                         │  limits · routing · audit     │
                         └──────────┬───────────────────┘
                                    │
 ┌──────────────────────────────────▼──────────────────────────────┐
 │                    HiristAI Modular Backend                      │
 │                                                                  │
 │  M1 Job Sources    M2 Job Ingestion    M3 Candidate              │
 │  M4 Resumes        M5 Matching         M6 Application Assistant  │
 │  M7 Applications                                                 │
 └──────────┬──────────────────────────────────────┬───────────────┘
            │                                      │
     ┌──────▼──────────┐                   ┌───────▼─────────┐
     │ Managed Postgres │                  │ Queue + Workers  │
     │ module-owned     │                  │ scans, parsing,  │
     │ schemas/tables   │                  │ matching, AI     │
     └──────┬───────────┘                  └───────┬──────────┘
            │                                      │
     ┌──────▼──────────┐                  ┌────────▼──────────┐
     │ Private object   │                 │ Chrome Extension   │
     │ storage: resumes │                 │ supported-form     │
     │ and exports      │                 │ auto-fill only     │
     └──────────────────┘                 └───────────────────┘
```

### 2.2 Request Flow

```text
Client Browser
    → Next.js (apps/web)
        → API Gateway (apps/api-gateway, port 4000)
            → Clerk session verification
            → Internal JWT minting (EdDSA/Ed25519)
            → Rate limiting (per-IP, 50 req/min)
            → Proxy to Core API (apps/api, port 4001) or AI services
                → Core Backend processes request
                    → Postgres / Redis / Workers / Object Storage
```

### 2.3 Module Boundaries

The platform comprises **7 domain modules**, each with strict ownership boundaries. Modules communicate through **internal interfaces and domain events** — never by directly accessing another module's database tables.

| # | Module | Purpose | Key Events |
|---|---|---|---|
| 1 | **Job Sources** | Integrate career pages and third-party providers via `SourceAdapter` interface | `source.fetch.completed`, `source.fetch.failed` |
| 2 | **Job Ingestion** | Normalize raw source output into canonical, deduplicated job postings | `job.created`, `job.changed`, `job.expired` |
| 3 | **Candidate** | Maintain user's structured career identity, preferences, and fact provenance | `candidate.profile.updated` |
| 4 | **Resumes** | Manage uploads, parsing, versioning, tailored generation, and approval | `resume.parsed`, `resume.version.approved`, `application.package.ready` |
| 5 | **Matching** | Rank jobs per candidate with deterministic eligibility + semantic scoring | `match.created`, `match.updated` |
| 6 | **Application Assistant** | Chrome extension prepares supported forms, stops before Submit | `application.prepared`, `application.needs.attention`, `application.assistant.failed` |
| 7 | **Applications** | Track application lifecycle and immutable submission records | Status: saved → applied → shortlisted → interview → offer/rejected/withdrawn |

### 2.4 Module Dependency Order

```text
API Gateway → Authentication (Clerk)

Job Sources → Job Ingestion
Candidate → Resumes
Job Ingestion + Candidate → Matching
Candidate + Resumes + Job Ingestion → Application Assistant
Job Ingestion + Resumes + Application Assistant → Applications
```

Build order: **Job Sources → Job Ingestion → Candidate → Resumes → Matching → Application Assistant → Applications**

---

## 3. Tech Stack

| Layer | Technology | Version / Notes |
|---|---|---|
| **Frontend** | Next.js (App Router) | v15 with Turbopack |
| **Styling** | Tailwind CSS + shadcn/ui | Design system in `packages/ui` |
| **Auth Provider** | Clerk | `@clerk/express` v2.1.96 |
| **API Gateway** | Express | v5.3.0 (reverse proxy) |
| **Core API** | FastAPI (planned) | Python 3.12, async REST + WebSocket |
| **Task Queue** | Celery + Redis (planned) | Distributed background processing |
| **Browser Automation** | Playwright (planned) | Headless browser for applications |
| **Scheduling** | APScheduler / Celery Beat (planned) | Cron-like job scheduling |
| **Database** | PostgreSQL 16 (planned) | Async via asyncpg + SQLAlchemy 2 |
| **Cache / Broker** | Redis 7 (planned) | `ioredis` v6.1.0 installed |
| **Validation** | Zod | v4.6.7 — config validation at gateway |
| **HTTP Proxy** | http-proxy-middleware | v4.2.2 |
| **Internal JWT** | jose | v6.2.18 — EdDSA/Ed25519 signing |
| **Rate Limiting** | rate-limiter-flexible | v11.5.0 — in-memory per-IP |
| **Security Headers** | helmet | v8.3.0 |
| **CORS** | cors | v2.8.6 |
| **Logging** | pino + pino-http | v10.4.0 / v11.0.0 |
| **Testing** | Vitest + Supertest | v5.1.1 / v7.3.2 |
| **Build** | Turborepo | v2.11.13 |
| **Language** | TypeScript | v7.0.2 (strict mode) |
| **AI** | OpenAI GPT-4o / Google Gemini (planned) | Resume tailoring, matching |
| **Storage** | S3-compatible / Cloudflare R2 (planned) | Resumes and exports |
| **Email** | Resend (planned) | Transactional emails |
| **Observability** | Sentry + OpenTelemetry (planned) | Error tracking, tracing |

---

## 4. Repository Structure

### 4.1 Monorepo Layout

```text
HiristAI/
├── apps/
│   ├── api/                    # Core backend (FastAPI) — placeholder (.gitkeep)
│   ├── api-gateway/            # ✅ Express 5 reverse proxy — BUILT & TESTED
│   ├── docs/                   # Next.js documentation app (Turborepo default)
│   ├── web/                    # Next.js customer-facing frontend (Turborepo default)
│   └── workers/                # Background task workers — placeholder (.gitkeep)
├── database/                   # Database migrations & seeds — placeholder (.gitkeep)
├── docs/
│   ├── api.md                  # API Gateway contract documentation
│   ├── architecture.md         # Full module architecture specification
│   ├── code-standards.md       # Coding standards (empty — pending)
│   ├── context.md              # THIS FILE — living project reference
│   └── development-plan.md     # Module-first build sequence plan
├── packages/
│   ├── eslint-config/          # Shared ESLint configurations
│   ├── typescript-config/      # Shared tsconfig presets (base, nextjs, react-library)
│   └── ui/                     # Shared React component library (button, card, code)
├── shared/
│   ├── analytics/              # Analytics adapter — placeholder (.gitkeep)
│   ├── authentication/         # Shared auth utilities — placeholder (.gitkeep)
│   ├── notification/           # Notification adapter — placeholder (.gitkeep)
│   ├── observability/          # Observability setup — placeholder (.gitkeep)
│   ├── payment/                # Payment integration — placeholder (.gitkeep)
│   └── schedulers/             # Scheduler utilities — placeholder (.gitkeep)
├── .gitignore
├── .npmrc
├── AGENTS.md                   # Turborepo agent guidance
├── package.json                # Root workspace config
├── turbo.json                  # Turborepo task definitions
└── README.md                   # Project overview
```

### 4.2 API Gateway Source Map

```text
apps/api-gateway/
├── src/
│   ├── server.ts               # HTTP server startup + graceful shutdown
│   ├── server.test.ts          # Integration tests (5 test cases, all passing)
│   ├── app.ts                  # Express app composition (middleware pipeline)
│   ├── auth/
│   │   └── internal-jwt-signer.ts   # Ed25519 JWT signing, JWKS endpoint, key rotation
│   ├── config/
│   │   ├── gateway-config.ts        # Zod-validated startup configuration
│   │   └── gateway-config.test.ts   # Config validation tests (3 cases)
│   ├── errors/
│   │   └── gateway-error.ts         # Typed error codes + JSON error envelope
│   ├── middleware/
│   │   ├── authentication/
│   │   │   └── clerk-authentication.ts  # Clerk session verify + internal JWT mint
│   │   ├── method-policy.ts         # HTTP method allowlist (7 methods)
│   │   ├── rate-limit.ts            # In-memory per-IP rate limiter
│   │   ├── request-context.ts       # X-Request-Id generation/propagation
│   │   └── security.ts             # Helmet, CORS, pino-http, trust proxy
│   ├── proxy/
│   │   ├── core-webhook-forwarder.ts    # Clerk webhook → Core API (with internal JWT)
│   │   ├── header-policy.ts             # Request/response header allow/blocklists
│   │   ├── header-policy.test.ts        # Header filtering tests (2 cases)
│   │   └── proxy-registry.ts           # Service resolution + cached proxy handlers
│   ├── routes/
│   │   ├── clerk-webhook-route.ts       # POST /webhooks/clerk (Svix verification)
│   │   ├── gateway-routes.ts            # /api/v1/:serviceName dynamic routing
│   │   ├── health-routes.ts             # GET /health + GET /ready (token-protected)
│   │   └── internal-jwks-route.ts       # GET /.well-known/hiristai-internal-jwks.json
│   ├── observability/           # Empty directory — planned
│   ├── rotues/                  # Empty directory — typo, unused
│   └── services/               # Empty directory — planned
├── tests/                       # Empty directory
├── .env                         # Local environment (gitignored)
├── .env.example                 # Template with all configuration keys
└── tsconfig.json                # TS config (ES2022, NodeNext, strict)
```

---

## 5. Development Completion Status

### 5.1 What Is Built & Working

| Component | Status | Details |
|---|---|---|
| **Monorepo foundation** | ✅ Complete | Turborepo, npm workspaces, shared configs |
| **API Gateway — Server** | ✅ Complete | Graceful shutdown (10s drain), SIGTERM/SIGINT handling, socket tracking |
| **API Gateway — App composition** | ✅ Complete | Layered middleware pipeline in correct order |
| **API Gateway — Config validation** | ✅ Complete | Zod schema validates all env vars at startup; fails fast on invalid config |
| **API Gateway — Error envelope** | ✅ Complete | 12 typed error codes, consistent JSON `{ error: { code, message, requestId } }` |
| **API Gateway — Request context** | ✅ Complete | UUID generation, X-Request-Id propagation, client-supplied ID reuse |
| **API Gateway — Security** | ✅ Complete | Helmet, CORS (origin-locked in prod), `x-powered-by` disabled, `trust proxy 1` |
| **API Gateway — Rate limiting** | ✅ Complete | In-memory per-IP, 50 req/min default, `/health` and `/ready` exempt |
| **API Gateway — Method policy** | ✅ Complete | GET/POST/PUT/PATCH/DELETE/HEAD/OPTIONS only; 405 with `Allow` header |
| **API Gateway — Proxy registry** | ✅ Complete | Lazy-cached proxy handlers, core + AI service resolution, timeout classification |
| **API Gateway — Header policy** | ✅ Complete | Allowlist-based forwarding, blocks forwarding/internal/hop-by-hop headers |
| **API Gateway — Health routes** | ✅ Complete | `/health` (liveness), `/ready` (readiness with timing-safe token + upstream probe) |
| **API Gateway — Dynamic routing** | ✅ Complete | `/api/v1/:serviceName/*` strips prefix, streams body/query unchanged |
| **API Gateway — Clerk authentication** | ✅ Complete | `clerkMiddleware` session verification, `getAuth` with session token |
| **API Gateway — Internal JWT** | ✅ Complete | Ed25519 key import, user tokens (sub=clerkUserId), service tokens (scoped), JWKS endpoint, key rotation support |
| **API Gateway — Clerk webhook route** | ✅ Complete | Svix signature verification, event filtering (user.created/updated/deleted), core forwarding |
| **API Gateway — Webhook forwarder** | ✅ Complete | Signed internal JWT delivery to core API, timeout handling |
| **API Gateway — JWKS endpoint** | ✅ Complete | `/.well-known/hiristai-internal-jwks.json` with 5-min cache |
| **API Gateway — Tests** | ✅ Complete | 10 test cases across 3 files; integration tests with real HTTP servers |
| **Shared packages** | ✅ Complete | ESLint configs, TypeScript configs, basic UI components |

### 5.2 What Is Partially Built

| Component | Status | Details |
|---|---|---|
| **Web app (`apps/web`)** | ⚠️ Scaffold only | Turborepo Next.js template; no custom pages/components yet |
| **Docs app (`apps/docs`)** | ⚠️ Scaffold only | Turborepo Next.js template; no custom documentation content |
| **UI package (`packages/ui`)** | ⚠️ Minimal | Only `button.tsx`, `card.tsx`, `code.tsx` — Turborepo defaults |
| **Gateway observability** | ⚠️ Empty dir | `src/observability/` exists but has no implementation |
| **Gateway services** | ⚠️ Empty dir | `src/services/` exists but has no implementation |

### 5.3 What Is Pending (Not Started)

| Component | Status | Blocking? |
|---|---|---|
| **Core API (`apps/api`)** | 🔴 Not started | `.gitkeep` only — FastAPI backend |
| **Workers (`apps/workers`)** | 🔴 Not started | `.gitkeep` only — Celery workers |
| **Database layer** | 🔴 Not started | `.gitkeep` only — PostgreSQL + migrations |
| **Module 1: Job Sources** | 🔴 Not started | Needs Core API first |
| **Module 2: Job Ingestion** | 🔴 Not started | Needs Job Sources |
| **Module 3: Candidate** | 🔴 Not started | Needs Core API |
| **Module 4: Resumes** | 🔴 Not started | Needs Candidate |
| **Module 5: Matching** | 🔴 Not started | Needs Ingestion + Candidate |
| **Module 6: Application Assistant** | 🔴 Not started | Chrome extension + form adapters |
| **Module 7: Applications** | 🔴 Not started | Needs all prior modules |
| **Shared analytics** | 🔴 Not started | `.gitkeep` only |
| **Shared authentication** | 🔴 Not started | `.gitkeep` only |
| **Shared notification** | 🔴 Not started | `.gitkeep` only |
| **Shared observability** | 🔴 Not started | `.gitkeep` only |
| **Shared payment** | 🔴 Not started | `.gitkeep` only |
| **Shared schedulers** | 🔴 Not started | `.gitkeep` only |
| **CI/CD (GitHub Actions)** | 🔴 Not started | No `.github/workflows` yet |
| **Infrastructure (Docker/Terraform/K8s)** | 🔴 Not started | No `infrastructure/` dir yet |
| **Code standards doc** | 🔴 Not started | `docs/code-standards.md` is empty |

---

## 6. Detailed Component Reference

### 6.1 API Gateway

The API Gateway is the **only public backend entry point**. It is an Express 5 reverse proxy at `apps/api-gateway`.

**Responsibilities:**
- Authenticate every request via Clerk session tokens
- Mint short-lived internal JWTs (Ed25519) carrying the user identity to upstream services
- Route `/api/v1/:serviceName/*` to core or AI upstreams
- Strip the public prefix before forwarding (e.g., `/api/v1/candidate/profile` → `/profile`)
- Apply rate limiting, security headers, CORS, and method restrictions
- Forward Clerk webhooks (user lifecycle events) to core API with signature verification
- Expose `/health` (liveness), `/ready` (readiness), and `/.well-known/hiristai-internal-jwks.json`
- Return consistent JSON error envelopes with request IDs

**Middleware pipeline order (defined in `app.ts`):**
1. `request-context` — Generate/propagate X-Request-Id
2. `security` — Helmet, CORS, pino-http logging, trust proxy
3. `health-routes` — `/health` and `/ready` (before rate limit)
4. `internal-jwks-route` — JWKS endpoint
5. `rate-limit` — Per-IP limiter (skips health routes)
6. `clerk-webhook-route` — `POST /webhooks/clerk` (raw body, Svix verification)
7. `clerk-session` — Clerk middleware on `/api/v1` routes
8. `gateway-routes` — Dynamic proxy routing with authentication
9. `method-policy` — Reject unsupported HTTP methods
10. 404 fallback — `ROUTE_NOT_FOUND`
11. Error handler — `GATEWAY_CONFIGURATION_ERROR` (500)

**Service routing is configuration-driven:**
- `CORE_SERVICE_NAMES` → proxy to `CORE_API_URL`
- `AI_SERVICE_NAMES` → proxy to matching entry in `AI_SERVICE_URLS`
- Unknown service → `404 ROUTE_NOT_FOUND`
- Declared AI name without URL → `503 AI_SERVICE_UNAVAILABLE`

### 6.2 Authentication Layer

**Clerk integration:**
- `createClerkSessionMiddleware()` — Wraps `clerkMiddleware` with the gateway's Clerk keys and authorized parties
- `createRequireClerkSessionMiddleware()` — Calls `getAuth()` to extract `userId` and `sessionId`, then mints an internal JWT
- OPTIONS requests bypass authentication (CORS preflight)
- Unauthenticated requests receive `401 AUTHENTICATION_REQUIRED`

**Internal JWT flow:**
```text
Client → Clerk session token → API Gateway
  → Clerk SDK verifies session
  → Gateway mints internal JWT (sub=clerkUserId, sid=sessionId, scope=["user:request"])
  → Proxy replaces Authorization header with internal JWT
  → Core API verifies JWT using JWKS endpoint
```

### 6.3 Internal JWT System

Implemented in `InternalJwtSigner` (`auth/internal-jwt-signer.ts`):

| Feature | Implementation |
|---|---|
| **Algorithm** | EdDSA (Ed25519) |
| **Key storage** | Base64-encoded PKCS#8 private key via env var |
| **Key rotation** | Active key ID + additional public JWKS for previous keys |
| **User tokens** | `sub=clerkUserId`, `sid=sessionId`, `scope=["user:request"]` |
| **Service tokens** | `sub="service:hiristai-api-gateway"`, scoped (e.g., `["webhooks:clerk:deliver"]`) |
| **TTL** | Configurable (default 300s / 5 min) |
| **Clock tolerance** | Configurable (default 30s) |
| **JTI** | Random UUID per token for replay protection |
| **JWKS endpoint** | `/.well-known/hiristai-internal-jwks.json` (5-min cache) |

### 6.4 Webhook Forwarding

**Clerk webhook route (`POST /webhooks/clerk`):**
1. Express `raw` body parser (preserves Buffer for Svix verification)
2. `verifyWebhook()` from `@clerk/express/webhooks` validates the Svix signature
3. Only processes: `user.created`, `user.updated`, `user.deleted`
4. Unsupported events return `204 No Content`
5. `CoreWebhookForwarder` delivers the raw body to core API with:
   - Internal service JWT (scope: `webhooks:clerk:deliver`, includes `event_id`)
   - `x-clerk-svix-id` header for idempotency
   - `x-request-id` header for correlation
6. Delivery failures: `502 WEBHOOK_DELIVERY_FAILED`
7. Signature failures: `400 WEBHOOK_SIGNATURE_INVALID`

### 6.5 Proxy System

**ProxyRegistry** (`proxy/proxy-registry.ts`):
- Resolves service name → target URL + timeout
- Creates `http-proxy-middleware` handlers lazily and caches them (one per service name)
- Applies request header policy (allowlist) and response header policy (blocklist) on every request
- Classifies upstream errors: `ETIMEDOUT`/`ESOCKETTIMEDOUT`/`ECONNABORTED` → `504`; others → `502`

**Header policy** (`proxy/header-policy.ts`):
- **Forwarded request headers:** `accept`, `content-type`, `user-agent`, `x-request-id`, plus safe `x-*` custom headers
- **Blocked request headers:** `host` (rewritten), `content-length`, `x-forwarded-*`, `x-real-ip`, `x-readiness-token`, `x-internal-*`
- **Blocked response headers:** `server`, `via`, `x-powered-by`, `x-aspnet-version`, `x-runtime`, `x-internal-*`, `x-upstream-*`
- Gateway injects `authorization` header with the internal JWT (replacing client's Clerk token)

---

## 7. Configuration Reference

All gateway configuration is set via environment variables and validated at startup by Zod. See `.env.example` for the full template.

| Variable | Required | Default | Description |
|---|---|---|---|
| `PORT` | No | `4000` | Gateway listen port |
| `NODE_ENV` | No | `development` | Environment mode |
| `CORE_API_URL` | **Yes** | — | Core backend URL (private) |
| `CORE_SERVICE_NAMES` | **Yes** | — | Comma-separated module names for core routing |
| `AI_SERVICE_NAMES` | No | `""` | Comma-separated AI service names |
| `AI_SERVICE_URLS` | No | `{}` | JSON map of AI service name → URL |
| `CORE_API_TIMEOUT_MS` | No | `30000` | Core API proxy timeout |
| `AI_SERVICE_TIMEOUT_MS` | No | `60000` | AI service proxy timeout |
| `READINESS_TIMEOUT_MS` | No | `5000` | Readiness probe timeout |
| `RATE_LIMIT_PER_MINUTE` | No | `50` | Per-IP rate limit |
| `CORS_ALLOWED_ORIGINS` | **Yes** (non-dev) | — | Comma-separated allowed origins |
| `READINESS_TOKEN` | **Yes** | — | Token for `/ready` endpoint (min 16 chars) |
| `CLERK_SECRET_KEY` | **Yes** | — | Clerk backend secret key |
| `CLERK_PUBLISHABLE_KEY` | **Yes** | — | Clerk frontend publishable key |
| `CLERK_AUTHORIZED_PARTIES` | **Yes** | — | Comma-separated authorized parties |
| `CLERK_WEBHOOK_SIGNING_SECRET` | **Yes** | — | Clerk Svix webhook secret |
| `INTERNAL_JWT_ISSUER` | No | `hiristai-api-gateway` | JWT `iss` claim |
| `INTERNAL_JWT_AUDIENCE` | No | `hiristai-core-api` | JWT `aud` claim |
| `INTERNAL_JWT_ACTIVE_KID` | **Yes** | — | Active signing key ID |
| `INTERNAL_JWT_ED25519_PRIVATE_KEY_BASE64` | **Yes** | — | Base64-encoded PKCS#8 Ed25519 private key |
| `INTERNAL_JWT_TTL_SECONDS` | No | `300` | JWT token lifetime (60-900s) |
| `INTERNAL_JWT_CLOCK_TOLERANCE_SECONDS` | No | `30` | Clock skew tolerance (0-120s) |
| `INTERNAL_JWT_ADDITIONAL_PUBLIC_JWKS` | No | `{"keys":[]}` | Previous public keys for rotation |
| `CORE_CLERK_WEBHOOK_PATH` | No | `/internal/webhooks/clerk` | Core API webhook receiver path |

**Configured core service names:** `job-sources`, `job-ingestion`, `candidate`, `resumes`, `matching`, `application-assistant`, `applications`

---

## 8. Coding Rules & Conventions

### 8.1 SOLID Principles (Mandatory)

Every new module, class, and function must follow SOLID:

1. **Single Responsibility (S):** Each file/class/function does one thing. The gateway demonstrates this — `proxy-registry.ts` resolves services, `header-policy.ts` filters headers, `rate-limit.ts` limits requests. Never combine concerns.

2. **Open/Closed (O):** Extend behavior without modifying existing code. Example: new service names are added via `CORE_SERVICE_NAMES` config — no source code changes needed. New AI services add an entry to `AI_SERVICE_URLS`. Use adapter/strategy patterns for future modules.

3. **Liskov Substitution (L):** Subtypes must be substitutable for their base types. The `GatewayDependencies` type in `app.ts` allows injecting test doubles for `clerkSessionMiddleware`, `authenticationMiddleware`, and `internalJwtSigner` without changing the app logic. All future module adapters (e.g., `SourceAdapter`) must follow this.

4. **Interface Segregation (I):** Depend only on what you use. The `ProxyRegistry` depends on `GatewayConfig` and `Logger`, not on the entire app. Each middleware factory takes only the config it needs (e.g., `createRateLimitMiddleware(requestsPerMinute: number)`).

5. **Dependency Inversion (D):** High-level modules do not depend on low-level details. `app.ts` receives dependencies through the `GatewayDependencies` interface. The `CoreWebhookForwarder` depends on `InternalJwtSigner` (abstraction), not on specific key implementation.

### 8.2 Code Reuse Rules

> **Cardinal rule: Do NOT rewrite existing functionality. Reuse it.**

- Before writing any utility, check if it exists in `shared/`, `packages/`, or the current module.
- Extract shared logic into the appropriate layer:
  - Cross-module utilities → `shared/<domain>/`
  - Shared TypeScript types/hooks → `packages/`
  - Module-internal helpers → module's own `utils/` or `helpers/` directory
- Use factory functions for middleware (see `createRateLimitMiddleware`, `createRequestContextMiddleware`).
- Use class-based registries for stateful singletons (see `ProxyRegistry`, `InternalJwtSigner`).
- Reuse the `GatewayError` + `sendGatewayError` pattern for consistent error responses; do not create new error formats.
- Reuse the `GatewayConfig` type; do not parse environment variables outside the config module.

### 8.3 Naming Conventions

| Element | Convention | Examples |
|---|---|---|
| **Files** | `kebab-case.ts` | `gateway-config.ts`, `rate-limit.ts`, `header-policy.ts` |
| **Test files** | `<name>.test.ts` | `server.test.ts`, `gateway-config.test.ts` |
| **Directories** | `kebab-case` | `api-gateway`, `request-context`, `job-sources` |
| **Classes** | `PascalCase` | `GatewayError`, `ProxyRegistry`, `InternalJwtSigner`, `CoreWebhookForwarder` |
| **Interfaces/Types** | `PascalCase` | `GatewayConfig`, `GatewayErrorCode`, `GatewayDependencies`, `ProxyTarget` |
| **Functions** | `camelCase` | `createGatewayApp`, `loadGatewayConfig`, `sendGatewayError` |
| **Factory functions** | `create<Name>` prefix | `createRateLimitMiddleware`, `createRequestContextMiddleware` |
| **Register functions** | `register<Name>` prefix | `registerHealthRoutes`, `registerSecurityMiddleware` |
| **Constants** | `UPPER_SNAKE_CASE` | `SHUTDOWN_GRACE_MS`, `SUPPORTED_METHODS`, `REQUEST_ID_PATTERN` |
| **Env variables** | `UPPER_SNAKE_CASE` | `CORE_API_URL`, `RATE_LIMIT_PER_MINUTE` |
| **Error codes** | `UPPER_SNAKE_CASE` | `ROUTE_NOT_FOUND`, `UPSTREAM_UNAVAILABLE` |
| **Domain events** | `dot.separated.past.tense` | `source.fetch.completed`, `job.created`, `resume.parsed` |
| **Route paths** | `kebab-case` | `/api/v1/job-sources`, `/api/v1/application-assistant` |

### 8.4 File & Folder Conventions

- **One concern per file.** A middleware, a route group, or a service gets its own file.
- **Group by architectural layer**, not by feature:
  ```text
  src/
  ├── auth/           # Authentication mechanisms
  ├── config/         # Startup configuration
  ├── errors/         # Error types and helpers
  ├── middleware/     # Express middleware factories
  ├── proxy/          # Proxy logic and policies
  ├── routes/         # Route registration functions
  └── observability/  # Logging, metrics, tracing (planned)
  ```
- **Tests live beside the code** they test: `header-policy.ts` → `header-policy.test.ts`
- **Index files:** Do NOT create barrel `index.ts` files unless the package explicitly exports from one. Import from specific files.
- **Exports:** Prefer named exports over default exports. Every file uses explicit imports with `.js` extensions (NodeNext module resolution).

### 8.5 Error Handling

- All gateway-owned errors use the `GatewayError` class with a typed `GatewayErrorCode`.
- Always include `requestId` in error responses via `sendGatewayError()`.
- Never expose internal URLs, stack traces, or upstream details in error responses.
- Classify upstream errors: timeout → `504`, connection failure → `502`.
- Unhandled errors → `500 GATEWAY_CONFIGURATION_ERROR` via the final Express error handler.
- Log errors with `pino` using structured fields (`{ err, requestId, serviceName }`).

### 8.6 Testing

- **Framework:** Vitest (v5.1.1) with Supertest (v7.3.2) for HTTP integration tests.
- **Test config:** `tsconfig.json` includes `"types": ["vitest/globals"]`.
- **Test patterns established:**
  - Create real HTTP servers for upstream stubs (see `server.test.ts`)
  - Use `GatewayDependencies` injection to bypass Clerk auth in tests
  - Helper functions: `gatewayConfig()` for test configs, `start()`/`stop()` for server lifecycle
  - Each test case tests one behavior and asserts specific error codes
- **Run tests:** `npm run gateway:test`
- **Type checks:** `npm run gateway:check-types`
- Tests must cover: success path, invalid input, auth violation, timeout/failure, rate limiting.

### 8.7 TypeScript Rules

- **Strict mode** is enabled (`"strict": true` in tsconfig)
- Target: `ES2022`, Module: `NodeNext`, Module resolution: `NodeNext`
- Use `type` imports where possible (e.g., `import type { RequestHandler } from "express"`)
- Use `.js` extensions in import paths (required by NodeNext)
- Use `as const` assertions for constant arrays (see `SUPPORTED_METHODS`)
- Prefer `readonly` for class properties that should not be reassigned
- Use `Promise<void>` explicitly for async functions with no return value
- Use Zod for runtime validation; TypeScript types for compile-time safety
- Do NOT use `any` — use `unknown` and narrow with type guards

---

## 9. Pending Tasks — Prioritized Roadmap

### Phase 1: Foundation Completion (Next)

| # | Task | Priority | Notes |
|---|---|---|---|
| 1.1 | Set up Core API (`apps/api`) with FastAPI | 🔴 Critical | Python 3.12, async, module routing |
| 1.2 | Set up PostgreSQL database layer | 🔴 Critical | SQLAlchemy 2 async, Alembic migrations |
| 1.3 | Implement internal JWT verification on Core API side | 🔴 Critical | Verify tokens from `/.well-known/hiristai-internal-jwks.json` |
| 1.4 | Implement Clerk webhook handler on Core API | 🔴 Critical | Receive `user.created/updated/deleted` events |
| 1.5 | Set up CI/CD (GitHub Actions) | 🟡 High | Lint, type-check, test, build for all apps |
| 1.6 | Write `docs/code-standards.md` | 🟡 High | Python + TypeScript conventions |
| 1.7 | Add observability to gateway | 🟡 High | Structured logging improvements, error tracking |
| 1.8 | Move rate limiter to Redis | 🟢 Medium | Required before running multiple gateway instances |
| 1.9 | Clean up empty dirs (`src/rotues/`, `src/services/`) | 🟢 Medium | Remove typo dir, clarify services intent |

### Phase 2: Core Modules (Milestone A — Trusted Job Catalog)

| # | Task | Priority | Notes |
|---|---|---|---|
| 2.1 | Module 1: Job Sources | 🔴 Critical | `SourceAdapter` interface, career page adapter, schedule |
| 2.2 | Module 2: Job Ingestion | 🔴 Critical | Normalization, deduplication, change detection, events |

### Phase 3: User Intelligence (Milestone B — Personalized Job Intelligence)

| # | Task | Priority | Notes |
|---|---|---|---|
| 3.1 | Module 3: Candidate | 🔴 Critical | Profile, preferences, fact provenance |
| 3.2 | Module 4: Resumes | 🔴 Critical | Upload, parsing, tailoring, approval |
| 3.3 | Module 5: Matching | 🔴 Critical | Eligibility filters, semantic scoring, ranking |

### Phase 4: Application Automation (Milestones C & D)

| # | Task | Priority | Notes |
|---|---|---|---|
| 4.1 | Module 6: Application Assistant | 🔴 Critical | Chrome extension, Greenhouse/Lever/Workday adapters |
| 4.2 | Module 7: Applications | 🔴 Critical | Lifecycle tracking, immutable records |

### Phase 5: Platform Services

| # | Task | Priority | Notes |
|---|---|---|---|
| 5.1 | Shared notification adapter | 🟡 High | Email (Resend) + web push |
| 5.2 | Shared AI adapter | 🟡 High | Provider-agnostic, cost caps, model routing |
| 5.3 | Shared observability | 🟡 High | Sentry + OpenTelemetry integration |
| 5.4 | Web app (`apps/web`) UI | 🟡 High | Dashboard, profile, job feed, application tracker |
| 5.5 | Background workers (`apps/workers`) | 🟡 High | Celery setup, task definitions |
| 5.6 | Infrastructure (Docker, Terraform) | 🟢 Medium | Containerization, cloud deployment |
| 5.7 | Payment integration | 🟢 Medium | Subscription/billing |

---

## 10. Security & Data Rules

1. **The user always makes the final Submit click.** The Chrome extension prepares forms but never auto-submits.
2. **No credential storage.** The extension uses the user's existing browser login. Job-site passwords are not stored in the beta.
3. **Resume privacy.** Files and generated documents are private, encrypted, and accessible only via short-lived, user-scoped tokens.
4. **AI grounding.** AI may rewrite truthful user facts but must **never invent** qualifications, employers, titles, dates, skills, or answers.
5. **No bypass.** Source adapters must comply with provider rules. No CAPTCHA bypass, login bypass, or unapproved scraping.
6. **Log hygiene.** Logs exclude resumes, passwords, tokens, and unnecessary personal data.
7. **Account deletion.** Removes all profile data, generated documents, and application history per retention policy.
8. **Timing-safe comparisons** for all token/secret checks (see readiness token verification).
9. **Internal JWTs** replace client tokens at the gateway boundary — upstream services never see Clerk tokens.
10. **Header sanitization** prevents internal headers from leaking to or from clients.

---

## 11. Scaling Path

The beta runs as a **modular monolith**. When operational evidence justifies it, extract in this order:

1. **Job Sources + Job Ingestion** — Provider traffic and source failures scale independently of user traffic.
2. **Matching + AI generation** — Compute- and cost-sensitive workloads.
3. **Application Assistant** — If extension activity becomes high-volume.

**Scaling prerequisites:**
- Move rate limiter from in-memory to Redis (required for multiple gateway instances).
- Public API contracts and domain events must remain stable through any extraction.
- Each module already owns its database tables and migrations — schema boundaries are ready for extraction.

---

> **For AI agents:** Always read this file before making changes. Follow the naming conventions, reuse existing patterns (factory functions, `GatewayError`, config validation), and do not duplicate existing code. When in doubt, check `apps/api-gateway/src/` for established patterns.
