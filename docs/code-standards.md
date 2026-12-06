# HiristAI Code Standards, Directory Structure & Module Rules

> **Audience:** All AI coding agents and human contributors working in this repository.  
> **Rule of Thumb:** Read [context.md](context.md) for current project state and this document for **how and where** to write code before creating any file or module.

---

## Table of Contents

- [1. Core Architectural Principles](#1-core-architectural-principles)
- [2. Monorepo Directory Structure](#2-monorepo-directory-structure)
- [3. Core API (`apps/api`) — Modular Monolith Blueprint](#3-core-api-appsapi--modular-monolith-blueprint)
  - [3.1 Directory Layout](#31-directory-layout)
  - [3.2 Mandatory Module Blueprint](#32-mandatory-module-blueprint)
  - [3.3 Layer Responsibilities (One-Way Dependency Flow)](#33-layer-responsibilities-one-way-dependency-flow)
  - [3.4 Inter-Module Communication & Boundary Rules](#34-inter-module-communication--boundary-rules)
  - [3.5 Automated Boundary & Test Enforcement](#35-automated-boundary--test-enforcement)
- [4. Workers (`apps/workers`) & Shared Python Packages (`packages/`)](#4-workers-appsworkers--shared-python-packages-packages)
- [5. TypeScript Apps (`apps/api-gateway`, `apps/web`, `packages/auth`)](#5-typescript-apps-appsapi-gateway-appsweb-packagesauth)
- [6. SOLID & Code Reuse Rules (Mandatory)](#6-solid--code-reuse-rules-mandatory)
- [7. Naming Conventions](#7-naming-conventions)
- [8. Error Handling, Security & Testing Rules](#8-error-handling-security--testing-rules)
- [9. Known Legacy Exceptions (Queued for Alignment)](#9-known-legacy-exceptions-queued-for-alignment)

---

## 1. Core Architectural Principles

1. **Modular Monolith First:** Domain capabilities live as isolated vertical slices (`modules/<domain>/`) inside `apps/api`, sharing one deployable runtime and one PostgreSQL database while preserving strict boundaries so high-load modules can be extracted later without contract rewrites.
2. **Domain-Centric Organization:** Organize code by **business domain** (`user`, `jobs`, `matching`, `resumes`, `applications`, `assistant`), **not** by global horizontal layers (`all_routers/`, `all_services/`).
3. **Single Entry Point:** `apps/api-gateway` is the only public backend entry point. Clients never call `apps/api` directly.
4. **Never Duplicate Infrastructure or Business Logic:** Check `apps/api/src/core/` and `packages/*` before writing helpers, adapters, config loaders, or auth guards.

---

## 2. Monorepo Directory Structure

```text
HiristAI/
├── apps/
│   ├── api/                    # FastAPI modular monolith (Python 3.12, port 4001)
│   ├── api-gateway/            # Express 5 reverse proxy & Clerk auth boundary (TS, port 4000)
│   ├── web/                    # Next.js 16 App Router candidate frontend (TS, port 3000)
│   └── workers/                # Celery workers + Beat scheduler (Python 3.12)
│
├── packages/
│   ├── ai/                     # `hirest_ai` — LiteLLM gateway, prompt templates, cost/PII policies
│   ├── auth/                   # `@hiristai/auth` — Clerk Account Portal link helpers
│   ├── database/               # `hiristai_database` — SQLAlchemy models, Alembic migrations, S3/R2 storage
│   ├── documents/              # `hirest_documents` — Docling PDF/DOCX parsing (worker-only runtime)
│   ├── eslint-config/          # Shared ESLint configs
│   ├── typescript-config/      # Shared TSConfig presets
│   └── ui/                     # `@repo/ui` — Shared React UI primitives
│
├── docs/                       # Project specifications, architecture, standards & context
├── database/                   # Legacy placeholder (active DB package lives in `packages/database`)
├── shared/                     # Legacy TS placeholder directories (prefer `packages/*` for shared libs)
├── AGENTS.md                   # Turborepo agent rules
├── package.json                # Root npm workspace + Turborepo scripts
└── turbo.json                  # Turborepo task graph
```

### Package Placement Rule

| What are you building? | Where does it go? |
|---|---|
| Domain endpoint, business workflow, or module-specific logic | `apps/api/src/modules/<domain>/` |
| Shared FastAPI app plumbing (auth, config, exceptions, HTTP security) | `apps/api/src/core/` |
| Background Celery task or Beat schedule | `apps/workers/src/hirest_workers/tasks/` |
| SQLAlchemy ORM models, Alembic migrations, object storage client | `packages/database/src/hiristai_database/` |
| LLM prompts, model routing, structured AI outputs | `packages/ai/src/hirest_ai/` |
| Heavy document parsing (Docling, OCR) | `packages/documents/src/hirest_documents/` |
| Gateway routing, rate limits, Clerk verification, internal JWT minting | `apps/api-gateway/src/` |
| Candidate UI pages, components, design tokens | `apps/web/` (reusable primitives in `packages/ui/`) |

---

## 3. Core API (`apps/api`) — Modular Monolith Blueprint

### 3.1 Directory Layout

```text
apps/api/src/
├── main.py                      # FastAPI app creation, lifespan, router mounting, /health, /ready
│
├── core/                        # Platform infrastructure ONLY (zero domain business logic)
│   ├── __init__.py
│   ├── config.py                # Validated env/settings helpers
│   ├── auth.py                  # Internal Ed25519 JWT/JWKS verification, User & Admin dependencies
│   ├── database.py              # Session factory & FastAPI DB session helpers
│   ├── exceptions.py            # Unified error envelope & global FastAPI exception handlers
│   ├── middleware.py            # Cache-Control, correlation/request IDs, structured logging
│   ├── storage.py               # Lazy private S3/R2 client initialization
│   ├── http_security.py         # Outbound SSRF protection, safe_http_get, HTML sanitization
│   └── events.py                # Transactional OutboxEvent helper interface
│
└── modules/                     # Isolated domain bounded contexts
    ├── user/                    # Candidate account, preferences, Clerk sync, resume upload intake
    ├── jobs/                    # Job sources, discovery adapters, normalization, enrichment, search
    ├── resumes/                 # (Planned) Parsed resume views, tailoring drafts, approval packages
    ├── matching/                # (Planned) Deterministic eligibility + semantic ranking & explanations
    ├── assistant/               # (Planned) Chrome extension fill sessions & platform adapters
    └── applications/            # (Planned) Application lifecycle & immutable submission records
```

### 3.2 Mandatory Module Blueprint

Every domain module under `apps/api/src/modules/<domain>/` **must** follow this uniform structure:

```text
apps/api/src/modules/<domain>/
├── __init__.py          # Public API ONLY (exports `router` and optional `facade` / `contracts`)
├── router.py            # Thin HTTP endpoints (FastAPI APIRouter). Zero SQL, zero S3, zero business logic.
├── schemas.py           # Pydantic v2 request/response DTOs (API boundary contracts)
├── service.py           # Business rules, use-case orchestration, transaction boundaries
├── repository.py        # SQLAlchemy queries for THIS module's owned tables only
├── facade.py            # (Optional) Public synchronous interface for other modules
├── contracts.py         # (Optional) Internal DTOs, Protocols (ports), and event payload schemas
├── <domain_helpers>.py  # Focused pure-logic submodules (e.g., normalizer.py, ghost_signals.py)
├── providers/ or adapters/  # (Optional) Concrete external adapters implementing contracts.py Protocols
├── scripts/             # (Optional) Manual dev/seed scripts (never imported by runtime modules)
└── tests/               # Module-scoped unit & integration tests (test_<feature>.py)
```

**Rules for placeholder folders:**
- Do **not** create empty `controllers/`, `routes/`, `services/`, or `middlewares/` folders. In FastAPI, `router.py` serves as the HTTP controller layer via Pydantic + `Depends`.
- Only create optional files (`facade.py`, `contracts.py`, `providers/`) when the module actually uses them.

### 3.3 Layer Responsibilities (One-Way Dependency Flow)

Dependencies inside a module flow strictly downward:

```text
router.py  ──▶  service.py  ──▶  repository.py  ──▶  ORM Models (packages/database)
                   │
                   ├──▶  pure helpers (normalizer, scoring, validators)
                   └──▶  external ports (contracts.py Protocols / packages/*)
```

| Layer | Allowed | Forbidden |
|---|---|---|
| **`router.py`** | Parse HTTP params/headers, enforce `User`/`Admin` auth dependencies, open DB unit-of-work or pass session to service, call `service.py`, return `schemas.py` DTOs. | Inline SQLAlchemy queries (`select(...)`), `.all()` in-memory pagination/filtering, direct S3/R2 calls, multi-step business logic. |
| **`service.py`** | Business rules, transaction orchestration, calling `repository.py`, calling `core/storage.py` / `hirest_ai`, writing `OutboxEvent` rows, calling peer module `facade.py`. | Importing `fastapi.Request` directly (prefer passing explicit values/dependencies), querying another module's tables. |
| **`repository.py`** | SQLAlchemy `select` / `insert` / `update` / `delete`, `with_for_update()`, SQL-level filtering/sorting/pagination (`LIMIT`/`OFFSET` or cursor) on **owned tables only**. | Raising `HTTPException`, calling external HTTP APIs or S3, querying tables owned by another module. |
| **`schemas.py`** | Pydantic v2 validation models (`ConfigDict(extra="forbid")` on strict inputs) and API response models. | Importing SQLAlchemy models or performing DB/IO work. |

### 3.4 Inter-Module Communication & Boundary Rules

The #1 failure mode of a modular monolith is **domain leakage**. Follow these rules without exception:

1. **No Cross-Module Internal Imports:**
   - `modules/A` must **never** import `modules/B/repository.py`, `modules/B/service.py`, `modules/B/router.py`, or internal helpers.
   - Modules depend **inward** on `core/` and `packages/*`, never sideways on another module's private code.
2. **Synchronous Cross-Module Calls → `facade.py` + `contracts.py`:**
   - If Module A needs data or an action from Module B synchronously, Module B exposes a small `Facade` (e.g., `UserFacade`, `JobsFacade`) and typed DTOs in `contracts.py`, re-exported via `modules/<domain>/__init__.py`.
   - Callers import **only** from `src.modules.<domain>` or `src.modules.<domain>.facade` / `.contracts`.
3. **Asynchronous Cross-Module Workflows → `OutboxEvent` + Celery Workers:**
   - Domain events (`job.discovered`, `resume.parsed`, `candidate.profile.updated`, etc.) are written transactionally to `outbox_events` in the same DB transaction as the state change, then dispatched asynchronously via `apps/workers`.
4. **Database Table Ownership:**
   - ORM models live in `packages/database/src/hiristai_database/` so both `apps/api` and `apps/workers` share schema definitions and Alembic migrations.
   - Split ORM models by domain file (e.g., `models_user.py` / `models.py`, `job_models.py`, etc.) and **never** write `INSERT`/`UPDATE`/`DELETE` against tables owned by another module.
5. **Single Adapter Boundaries in Shared Packages:**
   - Only `hirest_ai/litellm_adapter.py` may import `litellm`.
   - Only `hirest_documents/docling_adapter.py` may import `docling`—and `packages/documents` must **never** be imported by synchronous `apps/api` HTTP handlers (worker-only runtime).
   - Every external job board / ATS integration in `modules/jobs/providers/` must implement the `JobProvider` Protocol in `contracts.py` and route HTTP calls through `safe_http_get` (SSRF-protected).

### 3.5 Automated Boundary & Test Enforcement

- **Pytest Monorepo Import Mode:** In `pyproject.toml`, configure `addopts = "--import-mode=importlib"` (or distinct module test paths) so identically named test files across modules/packages never collide.
- **Architectural Boundary Linting (`import-linter`):** When adding boundary contracts in `apps/api/pyproject.toml`, enforce module independence:
  - `src.modules.user` and `src.modules.jobs` (and future modules) must be declared independent, allowing shared imports only from `src.core` and `packages/*` (or explicit `facade`/`contracts` entry points).

---

## 4. Workers (`apps/workers`) & Shared Python Packages (`packages/`)

1. **No `sys.path` Manipulation:**
   - Workers must **never** mutate `sys.path` (e.g., `sys.path.insert(0, ...)`).
   - Share code via `uv` workspace / editable package dependencies in `pyproject.toml` (e.g., `hiristai-database`, `hirest-documents`, `hirest-ai`, and `hiristai-core` if workers call core module services).
2. **Queue Isolation:**
   - Route tasks to their designated Celery queues (`discovery`, `verification`, `enrichment`, `ai`, `matching`, `application`, `tracking`, `resume`, `browser`, `notifications`, `analytics`, `maintenance`) defined in `hirest_workers/queues.py`.
3. **Idempotency & Locking:**
   - Periodic Beat tasks must use distributed locks (`_distributed_lock`) and database claim tokens (`claim_token`, `claim_expires_at`) so duplicate deliveries or crashed workers recover safely.
4. **Package Naming Standard:**
   - Use **`hiristai-*` / `hiristai_*`** for all new Python packages and modules. Keep existing `hirest_*` names (`hirest_ai`, `hirest_documents`, `hirest_workers`) until a coordinated rename PR.

---

## 5. TypeScript Apps (`apps/api-gateway`, `apps/web`, `packages/auth`)

### `apps/api-gateway`
Follows a strict layered SOLID design inside `apps/api-gateway/src/`:
- `config/` — Zod startup env validation (fail-fast)
- `errors/` — Typed `GatewayErrorCode` + `GatewayError` + `sendGatewayError()` (guards `headersSent`)
- `auth/` — `InternalJwtSigner` (EdDSA/Ed25519 signing, JWKS, key rotation)
- `middleware/` — Factory functions (`createRequestContextMiddleware`, `registerSecurityMiddleware`, `createRateLimitMiddleware`, `createMethodPolicyMiddleware`, `authentication/clerk-authentication.ts`)
- `proxy/` — `ProxyRegistry` (lazy cached handlers), `header-policy.ts` (allowlist forwarding, strips client `Authorization`), `core-webhook-forwarder.ts`
- `routes/` — Route registration (`registerHealthRoutes`, `registerInternalJwksRoute`, `registerClerkWebhookRoute`, `registerGatewayRoutes`)
- **Strict Rule:** The gateway never parses proxy request bodies, queries databases, or implements domain logic. New backend routes are exposed by configuring `CORE_SERVICE_NAMES` or `AI_SERVICE_NAMES`.

### `apps/web`
- Uses Next.js App Router (`app/`), Clerk (`@clerk/nextjs` + `@hiristai/auth`), and design tokens (`styles/tokens.css`, `styles/theme.css`).
- Follow [design-system.md](design-system.md) for styling tokens (`--brand-accent`, `--brand-ink`, etc.)—never hardcode competing palette colors.
- Keep API client helpers typed in `lib/` (`lib/profile.ts`, `lib/jobs.ts`) and always call `NEXT_PUBLIC_GATEWAY_URL/api/v1/<service-name>/...` (never call `apps/api` directly).

---

## 6. SOLID & Code Reuse Rules (Mandatory)

1. **Single Responsibility (S):** One concern per file, class, and function. Split long route handlers into `router.py` + `service.py` + `repository.py`.
2. **Open/Closed (O):** Extend behavior via registries, Protocols (`JobProvider`, `DocumentParser`), and configuration (`CORE_SERVICE_NAMES`, `ProviderType` registry) rather than `if/elif` chains across core code.
3. **Liskov Substitution (L):** All adapters (`GreenhouseProvider`, `LeverProvider`, `AshbyProvider`, `JobSpyProvider`) and injected test dependencies (`GatewayDependencies`, `httpx.Client` injection) must honor the exact same Protocol/interface contract.
4. **Interface Segregation (I):** Pass only the dependencies a unit needs (e.g., `createRateLimitMiddleware(requestsPerMinute)` or `Provider` receiving `config: dict | None` rather than the entire `FastAPI` app).
5. **Dependency Inversion (D):** Services depend on abstract Protocols (`contracts.py`) and injected clients/sessions, never hard-coding concrete vendor SDKs inside domain logic.
6. **Zero Duplication (DRY):**
   - Reuse `core/auth.py` (for `User`, `Admin`, `claims`), `core/http_security.py` (for SSRF checks & HTML sanitization), `core/exceptions.py`, and `GatewayError` / `sendGatewayError`.
   - Never re-implement URL validation, JWT verification, pagination envelopes, or storage client creation inside a domain module.

---

## 7. Naming Conventions

| Element | Python Convention | TypeScript Convention | Examples |
|---|---|---|---|
| **Files** | `snake_case.py` | `kebab-case.ts` / `.tsx` | `ghost_signals.py`, `header-policy.ts`, `job-discovery.tsx` |
| **Test files** | `test_<name>.py` | `<name>.test.ts` | `test_jobs_engine.py`, `server.test.ts` |
| **Directories** | `snake_case` (Python pkg) / `kebab-case` (app root) | `kebab-case` | `modules/jobs/`, `apps/api-gateway/` |
| **Classes / Types / Schemas** | `PascalCase` | `PascalCase` | `JobSummaryView`, `GatewayError`, `ProxyRegistry` |
| **Functions / Methods** | `snake_case` | `camelCase` | `run_source_discovery`, `createGatewayApp` |
| **Constants / Env Vars** | `UPPER_SNAKE_CASE` | `UPPER_SNAKE_CASE` | `CIRCUIT_FAILURE_THRESHOLD`, `CORE_API_URL` |
| **Route URL paths** | `kebab-case` | `kebab-case` | `/api/v1/job-ingestion/jobs`, `/api/v1/users/profile` |
| **Domain Events (`outbox_events`)** | `domain.past_tense` | `domain.past_tense` | `job.discovered`, `resume.parsed`, `user.deleted` |
| **Error Codes** | `UPPER_SNAKE_CASE` | `UPPER_SNAKE_CASE` | `AUTHENTICATION_REQUIRED`, `VALIDATION_FAILED` |

---

## 8. Error Handling, Security & Testing Rules

- **Consistent Error Envelope:** All HTTP errors from both `api-gateway` and `api` return:
  ```json
  { "error": { "code": "ERROR_CODE", "message": "Human-readable message", "requestId": "..." } }
  ```
- **Never Leak Internals:** Never return stack traces, internal URLs (`127.0.0.1:4001`), raw SQL errors, or S3 keys in error responses or logs.
- **SSRF Protection:** Every outbound URL submitted by users/admins or fetched from external feeds must pass `validate_outbound_url` and `safe_http_get` (blocks private/loopback/metadata IPs, embedded credentials, and unsafe redirects).
- **AI Grounding & Untrusted Input:** Wrap external job descriptions and user-uploaded resume text with `wrap_untrusted_text(...)` before sending to LLMs. Never fabricate candidate experience, skills, or credentials.
- **Tests Before Completion:** Every module must cover happy path, validation errors, ownership/auth failures (`401`/`403`), conflict/idempotency (`409`), and failure/retry paths using SQLite/in-memory or disposable PostgreSQL fixtures (never mock away core security checks without also testing the security path).

---

## 9. Known Legacy Exceptions (Queued for Alignment)

Agents reading existing code today will observe the following temporary deviations from Section 3—**do not replicate these patterns in new modules**, and migrate them incrementally:

1. `apps/api/src/modules/user/config.py` and `auth.py` currently live inside `modules/user/` and are imported by `main.py` and `modules/jobs/routes.py` (target: move to `apps/api/src/core/`).
2. `apps/api/src/modules/jobs/security.py` lives inside `modules/jobs/` (target: move to `apps/api/src/core/http_security.py`).
3. `apps/api/src/modules/user/routes.py` and `modules/jobs/routes.py` contain inline orchestration/SQL queries, and empty folders exist at `apps/api/src/{config,core,middlewares}` and `apps/api/src/modules/user/{controllers,routes,services}` (target: clean up empty folders and split into `router.py` + `service.py` + `repository.py`).
4. `apps/workers/src/hirest_workers/tasks/jobs.py` uses `sys.path.insert` to import `apps/api/src/modules/jobs/ingestion.py` (target: replace with editable `uv` workspace dependency).

- **Browser Agent & Tool Authorization (TASK-08A):** Never expose unrestricted `browser_evaluate`, shell, or filesystem paths to browser-automation LLMs. Bind `browser_fill` / `browser_select` to the specific approved field (`approved_field_map`) rather than a global bag of values, enforce `validate_destination_url` on every Playwright route, never click or bypass CAPTCHAs, and preserve `SUBMISSION_UNCERTAIN` without automatic retries.
