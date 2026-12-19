# HiristAI — Project Understanding & Interview Guide

> **Purpose:** Comprehensive documentation for understanding and explaining the HiristAI codebase in interviews.
> **Scope:** Entire monorepo (apps, packages, shared, infrastructure, docs).
> **Status:** Current working tree as of 2026-12-15.

---

## Table of Contents

1. [Overview](#1-overview)
2. [Architecture](#2-architecture)
3. [Tech Stack](#3-tech-stack)
4. [Repository Structure](#4-repository-structure)
5. [Development Process & Lifecycle](#5-development-process--lifecycle)
6. [Features with Stages](#6-features-with-stages)
7. [Module Boundaries & Dependencies](#7-module-boundaries--dependencies)
8. [Request & Data Flows](#8-request--data-flows)
9. [Security Model](#9-security-model)
10. [Database Schema](#10-database-schema)
11. [Known Limitations & Production Gaps](#11-known-limitations--production-gaps)
12. [References](#12-references)

---

## 1. Overview

**HiristAI** is an India-first private beta autonomous job-hunting platform (target: up to 100 active users). It helps candidates discover relevant openings, verify and correct their career facts, approve tailored resume packages, prepare supported application forms via a Chrome extension, and track application outcomes — while the candidate always makes the final Submit click.

**Product goal:** Reduce repeat work in job applications while keeping claims truthful and submission history accurate.

**Key actors:**
- **Candidate** — finds openings, corrects facts, reviews documents, approves packages, submits personally, tracks outcomes.
- **Founder/Operator** — runs permitted sources, recovers failed scans/jobs/generations, enables providers/adapters, pauses/retries work.
- **Employer / ATS** — receives applications through existing workflows; controls form fields, access rules, submission controls.

**Out of beta scope:** Native mobile, job-site credential storage, automatic final submission, access-control bypass, blanket custom-form support, billing, daily digests.

---

## 2. Architecture

### 2.1 Architecture Style

**Modular monolith behind an API Gateway**, with asynchronous workers for long-running work.

- One deployable backend codebase and one PostgreSQL database for the beta.
- Seven domain modules as vertical slices inside `apps/api/src/modules/<domain>/`.
- Shared platform plumbing in `apps/api/src/core/` and shared infrastructure packages (`packages/database`, `packages/ai`, `packages/documents`).
- Strict module boundaries: modules never call each other's database tables directly; they communicate via internal interfaces (`facade.py` / `contracts.py`) and domain events (`outbox_events`).
- Designed so high-load modules can later be extracted into independent services without changing public contracts.

### 2.2 System Components

```
┌─────────────────────────────────┐
│         Web Browser             │
│  (Next.js 16 + Clerk session)   │
└──────────────┬──────────────────┘
               │ HTTPS
┌──────────────▼──────────────────┐
│       API Gateway               │
│  (Express 5, port 4000)         │
│  auth · validation · rate limit │
│  routing · audit · internal JWT │
└──────────────┬──────────────────┘
               │ internal JWT
┌──────────────▼──────────────────┐
│      Core API (FastAPI)         │
│  (port 4001, modular monolith)  │
│  modules/user · jobs · matching │
│  resumes · applications · ...   │
└───────────┬───────────┬─────────┘
            │           │
   ┌────────▼─────┐ ┌───▼─────────┐
   │ PostgreSQL   │ │  Redis +    │
   │ (primary DB) │ │  Celery     │
   └──────────────┘ │  workers    │
                    │  (6 pools)  │
                    └──────┬──────┘
                           │
              ┌────────────▼────────────┐
              │  Playwright / Browser   │
              │  automation engine      │
              └─────────────────────────┘
```

### 2.3 The Seven Domain Modules

| Module | Purpose | Owns | Provides | Does Not Own |
|--------|---------|------|----------|--------------|
| **1. Job Sources** | Integrate career pages & approved providers | Source config, access policy, credentials, rate limits, health state, fetch schedule, raw fetch records | `SourceAdapter` contracts (list jobs, fetch detail, health, normalize errors); emits `source.fetch.completed/failed` | Standardized jobs, candidate matching, application state |
| **2. Job Ingestion** | Turn raw source output into standardized postings | Normalization, canonical URLs, dedup, content hashes, snapshots, expiration/removal detection, standardized job records | Searchable job postings (source URL, confidence, discovery time, company, location, type, salary, JD snapshot); emits `job.created/changed/expired` | Provider access config, user-specific ranking |
| **3. Candidate** | Structured, user-editable career identity & preferences | Profile, contact, work history, education, skills, certifications, work authorization, notice period, salary expectations, desired roles/locations/mode/type, target companies | Validated candidate profile; fact ledger (user-confirmed / resume-extracted / missing); emits `candidate.profile.updated` | Resume files, generated versions, job records, applications |
| **4. Resumes** | Resume docs + truthful, user-approved job-specific versions | Upload, extraction, parsing, metadata, versions, change sets, tailored docs, cover notes, generation jobs, exports, approval state | Immutable approved application package (resume version + cover note + provenance + export); emits `resume.parsed`, `resume.version.approved`, `application.package.ready` | Candidate preferences, job ranking, browser actions, application tracking |
| **5. Matching** | Decide which jobs are relevant & explain why | Eligibility rules, rule-filter results, semantic match score, skill overlap, skill-gap insights, ranking, saved/dismissed feedback, explanation metadata | User-specific ranked job feed with source confidence, match reasons, actionable states; consumes `job.created/changed`, `candidate.profile.updated`; emits `match.created/updated` | Job ingestion, generated resume content, form filling |
| **6. Application Assistant** | Chrome extension prepares supported forms from approved package | Extension session, platform adapters, form extraction, field identification, candidate-data mapping, fill plan, extension-run diagnostics, unsupported-form state, completion signal | Browser-side prepared application; maps only approved facts/package to supported fields; stops before final submit, CAPTCHA, identity verification, ambiguous high-impact questions; emits `application.prepared`, `application.needs.attention`, `application.assistant.failed` | Job-site credentials, job discovery, document approval, final application status |
| **7. Applications** | Track application lifecycle & immutable record of what was sent | Application records, activity timeline, status transitions, submission confirmations, follow-up reminders, notes, outcome statuses | Application tracker, history, reporting, notification triggers; consumes package/assistant events; marks `applied` only after user confirmation or supported success page | Job parsing, resume generation, form filling |

### 2.4 Module Dependency Order

```
API Gateway → Authentication

Job Sources → Job Ingestion
Candidate → Resumes
Job Ingestion + Candidate → Matching
Candidate + Resumes + Job Ingestion → Application Assistant
Job Ingestion + Resumes + Application Assistant → Applications
```

Delivery order: Job Sources → Job Ingestion → Candidate → Resumes → Matching → Application Assistant → Applications.

### 2.5 Platform Services

- **API Gateway (`apps/api-gateway`)**: Only public backend entry point. Versioned REST under `/api/v1`. Request IDs, structured logs, consistent error envelope, validation, pagination. Clerk session verification → mints short-lived Ed25519 internal JWT. Per-user/per-IP/per-endpoint rate limits. Idempotency keys. Feature flags. Audit events.
- **Authentication**: Clerk-based signup/sign-in, email verification, session/token lifecycle, consent capture. Ownership-first authorization.
- **PostgreSQL (`packages/database`)**: Transactional source of truth. Module-owned schemas/tables. Alembic migrations.
- **Object Storage**: Private encrypted S3-compatible (Neon Object Storage / Cloudflare R2). DB stores object keys, never public URLs.
- **Queue & Workers (`apps/workers`)**: Celery + Redis/Valkey. 6 logical pools: ingestion, intelligence, workflow, document, browser, operations.
- **AI Adapter (`packages/ai`)**: Provider-agnostic LiteLLM client. Tiered routing (fast/standard/strong), structured outputs, bounded validation retries, cost caps, redacted logs, untrusted-text wrapping.
- **Notification Adapter**: Email + web-push delivery with preferences and retry handling.
- **Observability**: Error tracking, uptime checks, queue-depth alerts, correlation IDs, founder-facing failure queue.

### 2.6 Layering Inside `apps/api`

```
router.py  →  service.py  →  repository.py  →  ORM Models (packages/database)
                    │
                    ├──▶ pure helpers (normalizer, scoring, validators)
                    └──▶ external ports (contracts.py Protocols / packages/*)
```

- **router.py**: Thin HTTP endpoints. Zero SQL, zero S3, zero business logic.
- **service.py**: Business rules, transaction orchestration.
- **repository.py**: SQLAlchemy queries on owned tables only.
- **schemas.py**: Pydantic v2 DTOs.

---

## 3. Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| **Frontend** | Next.js 16 (App Router) + React 19.2.8 | Web application and candidate dashboard |
| **Styling** | Tailwind CSS v4 + shadcn/ui base | UI components and design system |
| **Auth** | Clerk (`@clerk/nextjs`, `@clerk/express`) | Authentication and user management |
| **State** | Zustand + TanStack Query | Client state and server-data sync |
| **API Gateway** | Express 5 (TypeScript) | Reverse proxy, Clerk verification, Ed25519 JWT, rate limiting |
| **Core Backend** | FastAPI (Python 3.12) + uvicorn | Async REST API |
| **Task Queue** | Celery 5.4+ + Redis 7 | Distributed background task processing (6 pools) |
| **Browser Automation** | Playwright | Headless browser for form filling |
| **Scheduling** | Celery Beat / APScheduler | Cron-like job scheduling |
| **Database** | PostgreSQL 16 (Neon-compatible) | Primary data store |
| **ORM** | SQLAlchemy 2 (async) + Alembic | DB models and migrations |
| **Cache/Broker** | Redis 7 | Caching, Celery broker, results backend |
| **AI** | OpenAI GPT-4o / Google Gemini / Groq via LiteLLM | Resume tailoring, job matching, chat |
| **Document Parsing** | Docling 2.15+ + pypdf | PDF/DOCX text extraction (worker-only) |
| **Storage** | S3-compatible (Cloudflare R2 / Neon Object Storage) | Resume files and attachments |
| **Email** | Resend | Transactional emails and digests |
| **Observability** | Sentry + OpenTelemetry | Error tracking and distributed tracing |
| **Build** | Turborepo 2.11.13 + uv | Monorepo orchestration + Python workspace |
| **Testing** | Vitest + Supertest (TS), Pytest (Python) | Unit, integration, E2E |
| **CI/CD** | GitHub Actions | Lint, test, build, deploy pipelines |
| **IaC** | Terraform + Docker | Infrastructure provisioning and containerisation |

---

## 4. Repository Structure

```
HiristAI/
├── apps/
│   ├── api/                        # FastAPI modular monolith (port 4001)
│   │   └── src/
│   │       ├── main.py             # FastAPI app, lifespan, JWKS/DB setup, /health, /ready
│   │       ├── core/               # Platform plumbing (scaffold; auth/config live in modules/user)
│   │       ├── middlewares/        # Empty scaffold
│   │       └── modules/            # 16 domain modules (see section 6)
│   ├── api-gateway/                # Express 5 reverse proxy & Clerk auth boundary (port 4000)
│   │   └── src/
│   │       ├── auth/               # Internal JWT signer (Ed25519), JWKS, key rotation
│   │       ├── config/             # Zod startup env validation
│   │       ├── errors/             # Typed error codes + envelope
│   │       ├── middleware/         # Request context, security, rate limiting, method policy
│   │       ├── observability/      # Logging, tracing
│   │       ├── proxy/              # Proxy registry, header policy, webhook forwarder
│   │       ├── routes/             # Health, JWKS, Clerk webhook, service routes
│   │       └── services/           # Service clients
│   ├── web/                        # Next.js candidate app (landing, auth, profile, dashboard, jobs)
│   └── workers/                    # Celery workers + Beat (hirest_workers, 6 queue pools)
│
├── packages/
│   ├── ai/                         # hirest_ai — LiteLLM gateway, prompts, cost/PII policies
│   ├── auth/                       # @hiristai/auth — Clerk Account Portal link builder
│   ├── browser-automation/         # hirest_browser — Playwright engine (AIHawk port)
│   ├── database/                   # hiristai_database — ORM models, Alembic migrations, S3 storage
│   ├── documents/                  # hirest_documents — Docling PDF/DOCX parsing (worker-only)
│   ├── eslint-config/              # Shared ESLint presets
│   ├── mcp-tools/                  # hirest_mcp — Authorized MCP tools (clerk_id tenant-scoped)
│   ├── resume-renderer/            # Reactive Resume PDF/DOCX renderer
│   ├── typescript-config/          # Shared TSConfig presets
│   └── ui/                         # @repo/ui — Shared React UI primitives
│
├── shared/                         # Legacy empty TS placeholders (analytics, auth, database, notification, observability, payment, schedulers)
├── infrastructure/                 # Docker Compose (dev, jobspy-smoke, jobspy-staging), Dockerfile.python
├── docs/                           # Architecture, standards, API, PRD, dev plan, hardening, job-search, project-context
├── tests/                          # Cross-cutting E2E and integration tests
├── AGENTS.md                       # Engineering instructions (Turborepo + HiristAI rules)
├── package.json                    # Root npm workspace + Turborepo scripts
├── turbo.json                      # Turborepo task graph
└── README.md                       # Project overview
```

### 4.1 Implemented API Modules (in `apps/api/src/modules/`)

| Module | Directory | Status | Description |
|--------|-----------|--------|-------------|
| user | `modules/user/` | Implemented | Profile, preferences, Clerk sync, resume upload intake |
| jobs / job_search | `modules/jobs/`, `modules/job_search/` | Implemented | Job discovery, adapters, normalization, search, verification |
| matching | `modules/matching/` | Implemented | Candidate context, evidence ledger, scoring, recommendations, feedback |
| resumes | `modules/resumes/` | Implemented | Resume import, tailoring, suggestions, assessment, export, cover letters |
| applications | `modules/applications/` | Implemented | Application drafts, prepare, answers, approve, submit, cancel, answer bank |
| analytics | `modules/analytics/` | Implemented | Overview, funnel, activity, response stats, source/role/employer/resume/skill insights, career insights, export |
| tracking | `modules/tracking/` | Implemented | Application tracking records |
| notifications | `modules/notifications/` | Implemented | Notifications, unread count, SSE stream, read/archive, preferences |
| job_alerts | `modules/job_alerts/` | Implemented | Job alerts, preview, pause/resume, matches |
| followups | `modules/followups/` | Implemented | Follow-up drafts, copy, snooze, dismiss, complete |
| scheduling | `modules/scheduling/` | Implemented | Reminders |
| integrations | `modules/integrations/` | Implemented | Email integrations (Gmail, Outlook) |
| interviews | `modules/interviews/` | Implemented | Interviews, assessments |
| calendar | `modules/calendar/` | Implemented | Calendar events, .ics export, sync |
| response_intelligence | `modules/response_intelligence/` | Implemented | Email response classification, correlation |

### 4.2 Legacy Placeholder Folders (Not Implemented)

The `shared/` directory contains empty placeholder directories (`analytics/`, `authentication/`, `database/`, `notification/`, `observability/`, `payment/`, `schedulers/`) — each with only a `.gitkeep`. These are legacy and should not be used; shared code lives in `packages/`.

---

## 5. Development Process & Lifecycle

### 5.1 Delivery Strategy (Module-First)

HiristAI is built **module by module, in strict dependency order**. A module is complete only when its API contract, owned data, worker behavior, tests, operational events, and user-facing error states are complete. The next module is not started merely because screens exist.

**Build sequence:** API Gateway → Authentication → Seven Core Modules.

### 5.2 Foundation Steps

| Step | Objective | Key Deliverables | Completion Gate |
|------|-----------|-----------------|-----------------|
| **Step 0** | Repository & delivery foundation | Backend app, worker app, Chrome extension workspace, shared contracts, DB migrations, env/secret mgmt, CI checks, logging, correlation IDs, error tracking, API conventions | Deployable empty backend + worker + extension build; failing background job and HTTP error visible via monitoring |
| **Step 1** | API Gateway | Versioned routing, validation, error envelope, request IDs, rate limiting, feature flags, idempotency, audit hooks | Health endpoint, authenticated-route placeholder, validation failure, rate-limit response, correlation ID, generated API contract — all test-covered |
| **Step 2** | Authentication & Authorization | Signup/sign-in, email verification, sign-out, password recovery, token refresh, session revocation, consent capture, ownership checks, role policies, account deletion skeleton | User can create/end session; no cross-user record access; consent auditable; test account queued for deletion |

### 5.3 Module Build Sequence

| Module | Milestone | Objective | Completion Gate |
|--------|-----------|-----------|-----------------|
| **1. Job Sources** | A | Safe, replaceable provider layer for career pages | Permitted career source checked on schedule, respects policy, records raw results, alerts after repeated failures |
| **2. Job Ingestion** | A | Reliable internal representation of every job | No duplicates from repeated scans; material changes create new snapshots; expired jobs leave traceable history |
| **3. Candidate** | B | Trusted candidate fact base | Create/edit/delete all profile facts; provenance on every answer; ownership-protected |
| **4. Resumes** | B | Truthful, versioned, user-approved materials | Upload, correct parsed facts, review AI changes, approve package, export, delete; zero unsupported claims |
| **5. Matching** | B | Ranked, explainable job feed | Every match explainable; unchanged jobs don't trigger AI work; filter/save/dismiss; cost measured per user |
| **6. Application Assistant** | C | Prepare supported browser applications, user controls submit | Greenhouse/Lever/Workday to final user-controlled submit; unsupported forms fail visibly |
| **7. Applications** | D | Accurate, durable application record | Link to job snapshot + approved package; tracker, timeline, outcome updates; end-to-end account deletion |

### 5.4 Integration Milestones

| Milestone | Modules Complete | Demonstration |
|-----------|-----------------|---------------|
| **A — Trusted job catalog** | Gateway, Auth, Job Sources, Job Ingestion | Scheduled source scan → normalized, deduplicated job records |
| **B — Personalized job intelligence** | Candidate, Resumes, Matching | Signed-in user corrects fact → explainable match → grounded change set → approved package |
| **C — User-controlled application preparation** | Application Assistant | Chrome extension fills supported form, stops for final Submit |
| **D — Closed-loop beta** | Applications | Submit, confirm, track, update outcomes; founder diagnoses failures |

### 5.5 Cross-Module Acceptance Requirements (per module)

- Public API contract, validation, authorization, error states documented and tested.
- Database migrations reversible where practical, module-owned.
- Unit + integration tests: success, invalid input, ownership violations, retries, expected failures.
- Background work: idempotency, bounded retries, correlation IDs, dead-letter/review handling.
- Sensitive values excluded from logs; minimum telemetry for support.
- User-facing empty, loading, unsupported, failure states designed and implemented.
- Feature flags protect unfinished providers, adapters, high-cost AI paths.

### 5.6 Coding Standards (Mandatory)

- **Module blueprint:** `router.py` → `service.py` → `repository.py` + optional `facade.py` / `contracts.py`.
- **No cross-module internal imports:** Modules depend inward on `core/` and `packages/*`, never sideways.
- **Sync cross-module calls:** Via `facade.py` + `contracts.py` (typed DTOs, re-exported via `__init__.py`).
- **Async cross-module workflows:** Via `OutboxEvent` + Celery workers (transactional outbox pattern).
- **No `sys.path` manipulation:** Share code via `uv` workspace editable dependencies.
- **SOLID:** Single responsibility, open/closed (registries/Protocols), Liskov substitution, interface segregation, dependency inversion.
- **Error envelope:** `{"error": {"code": "...", "message": "...", "requestId": "..."}}`.
- **SSRF protection:** All outbound URLs validated via `validate_outbound_url` / `safe_http_get`.
- **AI grounding:** Wrap untrusted text via `wrap_untrusted_text()`; never fabricate facts.

---

## 6. Features with Stages

The table below maps each feature area to its implementation stage: **Plan** (specified but not built), **Pending** (designed, not started), **Development** (in progress), **Implemented** (code complete, tested).

| Feature Area | Stage | Details |
|-------------|-------|---------|
| **API Gateway** | ✅ Implemented | Express 5 proxy, Clerk verification, Ed25519 JWT + JWKS, Svix webhook forwarding, Zod env validation, rate limiting, health/ready endpoints |
| **Authentication (Clerk)** | ✅ Implemented | Signup/sign-in, session lifecycle, internal JWT minting, webhook sync |
| **Core API — user module** | ✅ Implemented | Profile GET/POST, resume upload (PDF/DOCX, 5MiB limit, SHA-256, write claims), Clerk webhook, cleanup |
| **Core API — jobs / job_search** | ✅ Implemented | `JobProvider` protocol, Greenhouse/Lever/Ashby/JobSpy adapters, SSRF-safe HTTP, HTML sanitization, normalization, dedup, ghost-risk signals, circuit breakers, outbox events, admin source routes, search/detail |
| **Core API — matching** | ✅ Implemented | Candidate context/evidence ledger, ESCO-aligned RapidFuzz taxonomy, 35/25/20/10/10 scoring, hybrid retrieval (keyword + Gemini embedding + RRF), bounded AI evaluation, personalized feed, feedback, skill gaps |
| **Core API — resumes** | ✅ Implemented (TASK-07) | Master Resume import, version history, cover letters, tailoring, suggestions, ATS assessment, PDF/DOCX export, artifact download |
| **Core API — applications** | ✅ Implemented (TASK-08) | Application drafts, prepare (Playwright form inspection), answers, approve (approval hash), submit (dry-run/live), cancel, answer bank, events timeline |
| **Core API — analytics** | ✅ Implemented (TASK-09D) | Overview, funnel, activity, response statistics, source/role/employer/resume/skill insights, career insights, CSV export (formula-injection escaped) |
| **Core API — tracking** | ✅ Implemented (TASK-09B) | ApplicationTrackingRecord, lifecycle states (APPLIED → ... → CLOSED) |
| **Core API — interviews** | ✅ Implemented (TASK-09B) | Interview rounds, assessments |
| **Core API — calendar** | ✅ Implemented (TASK-09B) | Calendar events, .ics export/parse (icalendar), Google/Outlook adapters |
| **Core API — notifications** | ✅ Implemented (TASK-09C) | Notifications, SSE stream, unread count, read/archive, preferences |
| **Core API — job_alerts** | ✅ Implemented (TASK-09C) | Job alerts, preview, pause/resume, matches |
| **Core API — followups** | ✅ Implemented (TASK-09C) | Follow-up drafts, copy, snooze, dismiss, complete |
| **Core API — scheduling** | ✅ Implemented (TASK-09C) | Reminders, durable scheduling with SELECT FOR UPDATE SKIP LOCKED |
| **Core API — integrations** | ✅ Implemented (TASK-09A) | Gmail/Outlook OAuth, Fernet token encryption, incremental sync (history_id/delta_link) |
| **Core API — response_intelligence** | ✅ Implemented (TASK-09A) | Email classification, recruitment message ingestion, response/application link correlation |
| **Core API — mcp-tools** | ✅ Implemented (TASK-09D) | Authorized MCP tools (clerk_id tenant-scoped): get_career_overview, get_application_analytics, etc. |
| **Workers (Celery)** | ✅ Implemented | 6 worker pools, resume parsing dispatch, jobs discovery/verification/outbox, matching refresh/embedding, Beat schedules, resume_health probe |
| **AI package (packages/ai)** | ✅ Implemented | LiteLLM AIGateway, structured output retries, embed (gemini-embedding-001, 3072d), versioned prompts, PII/untrusted-text guards |
| **Documents package (packages/documents)** | ✅ Implemented | Docling DocumentParsingService (PDF/DOCX), worker-only runtime |
| **Browser automation (packages/browser-automation)** | ✅ Implemented (TASK-08A) | Playwright engine, AIHawk port, read-only inspection, 7 browser tools (no browser_evaluate), approval & field-bound authorization |
| **Web frontend (apps/web)** | ⚠️ Initial Beta Built | Landing page, design tokens, Clerk auth routes, profile-setup, dashboard (feed, evidence review, match drawer), jobs page |
| **Resume renderer (packages/resume-renderer)** | ✅ Implemented (TASK-07) | Reactive Resume schema, PDF/DOCX rendering |
| **Module 3: Full Candidate Fact Ledger** | 🔴 Pending | Experience, education, skills, certifications, provenance, target-company recommendations |
| **Module 7: Applications Tracker (full)** | 🔴 Pending | Full lifecycle UI, timeline, submission confirmation, follow-up reminders |
| **Platform: Redis rate limiter (multi-instance)** | 🔴 Pending | Currently in-memory; needs Redis before multi-gateway deployment |
| **Platform: Notifications (email/push)** | 🔴 Pending | Email delivery adapter exists; push not built |
| **Platform: Sentry + OpenTelemetry** | 🔴 Pending | Not yet integrated |
| **Platform: CI/CD (GitHub Actions)** | 🔴 Pending | Not yet configured |
| **Platform: Docker/IaC (Terraform)** | 🔴 Pending | Docker Compose dev files exist; Terraform/K8s not yet implemented |
| **Chrome Extension workspace** | 🔴 Pending | Not yet created in repo |

**Stage Legend:**
- ✅ **Implemented** — Code written, tests pass, ready for production (subject to hardening).
- ⚠️ **Initial Beta Built** — Core screens exist but needs polish, E2E testing, production hardening.
- 🔴 **Pending** — Specified in PRD/architecture, not yet implemented.

---

## 7. Module Boundaries & Dependencies

### 7.1 Dependency Graph

```
API Gateway → Authentication

Job Sources → Job Ingestion
Candidate → Resumes
Job Ingestion + Candidate → Matching
Candidate + Resumes + Job Ingestion → Application Assistant
Job Ingestion + Resumes + Application Assistant → Applications
```

### 7.2 Inter-Module Communication Rules

1. **No cross-module internal imports** — Module A must never import Module B's `repository.py`, `service.py`, `router.py`, or internal helpers.
2. **Synchronous cross-module calls** → `facade.py` + `contracts.py` (typed DTOs, Protocols).
3. **Asynchronous cross-module workflows** → `OutboxEvent` (transactional outbox) + Celery workers.
4. **Database table ownership** — ORM models in `packages/database`; never write INSERT/UPDATE/DELETE against tables owned by another module.
5. **Single adapter boundaries** — Only `hirest_ai/litellm_adapter.py` may import `litellm`; only `hirest_documents/docling_adapter.py` may import `docling` (worker-only).

---

## 8. Request & Data Flows

### 8.1 HTTP Request Flow

```
Client (Next.js)
  → HTTPS /api/v1/<service>/<path>
  → API Gateway (Express 5)
    1. Verify Clerk session
    2. Mint short-lived Ed25519 internal JWT
    3. Replace client Authorization with internal Bearer token
    4. Strip /api/v1/<service> prefix, forward to Core API
  → Core API (FastAPI)
    1. Verify internal JWT against Gateway JWKS
    2. Route to module router
    3. router → service → repository → PostgreSQL
    4. Write OutboxEvent (transactional) for cross-module events
    5. Return consistent error envelope
  → Celery Workers (via Redis)
    1. Pick up outbox/events
    2. Execute: resume parsing, job discovery, matching, AI generation
    3. Write results back to PostgreSQL
```

### 8.2 Key Data Flows

**Job Discovery Flow:**
1. Admin registers a job source (SSRF-validated URL).
2. Celery Beat triggers scheduled discovery (2×/weekday, 1×/weekend).
3. Worker calls provider adapter via `safe_http_get` (SSRF-protected).
4. Raw jobs normalized, deduplicated by fingerprint/canonical URL.
5. New jobs → `job.created` event; changes → `job.changed`; expirations → `job.expired`.
6. Ghost-risk signals computed for stale/suspicious postings.

**Candidate Matching Flow:**
1. Candidate completes profile + preferences.
2. Resume uploaded → Docling parsing → CandidateEvidence ledger (provenance: user-confirmed / resume-extracted / missing).
3. Matching applies deterministic eligibility filters first, then semantic scoring (RapidFuzz + Gemini embedding + RRF).
4. Ranked feed returned with match reasons, skill gaps, source confidence.
5. Candidate saves/dismisses/starts preparation.

**Application Flow:**
1. Candidate approves a tailored resume package (immutable version + cover note + approval hash).
2. Extension session starts; form fields extracted and mapped to approved facts.
3. Extension fills supported fields, stops before final Submit.
4. Candidate makes final Submit click.
5. Application marked `applied` only on user confirmation or supported success-page evidence.
6. Timeline recorded: saved → preparing → ready → submitted → outcome states.

### 8.3 Domain Events

| Event | Emitted By | Consumed By |
|-------|-----------|-------------|
| `source.fetch.completed` / `source.fetch.failed` | Job Sources | Job Ingestion |
| `job.created` / `job.changed` / `job.expired` | Job Ingestion | Matching |
| `candidate.profile.updated` | Candidate | Matching |
| `resume.parsed` | Resumes | (downstream) |
| `resume.version.approved` | Resumes | Application Assistant |
| `application.package.ready` | Resumes | Applications |
| `application.prepared` / `application.needs.attention` / `application.assistant.failed` | Application Assistant | Applications |
| `notification.created` / `notification.read` | Notifications | (frontend) |
| `job_alert.created` / `job_alert.match_detected` | Job Alerts | Notifications |
| `followup.draft_created` / `followup.completed` | Follow-ups | Notifications |
| `reminder.delivered` | Scheduling | Notifications |
| `digest.generated` | Notifications | (email) |

---

## 9. Security Model

### 9.1 Authentication & Authorization

- **Clerk** handles user authentication (signup, sign-in, email verification, session refresh, sign-out, revocation).
- **Gateway** verifies Clerk session, mints short-lived Ed25519-signed internal JWT, replaces client Authorization header.
- **Core API** verifies internal JWT against Gateway JWKS (`/.well-known/hiristai-internal-jwks.json`); validates algorithm, issuer, audience, expiry, claims, scope.
- **Ownership-first:** Users access only their own profile, documents, matches, packages, history. Founder/operator role can view operational diagnostics but not document contents by default.
- **Admin routes** require `admin`/`operator` role or `admin:jobs` scope (currently no gateway signer path issues these claims — see audit finding).

### 9.2 Data Protection

- Resume files and generated documents: private, encrypted S3/R2 storage; DB stores object keys, never public URLs.
- Short-lived, user-scoped authorization for document access.
- Logs and error reports exclude resumes, passwords, tokens, unnecessary personal data.
- AI may rewrite truthful user facts but may not invent qualifications, employers, titles, dates, skills, or application answers.
- External job text and resume text wrapped via `wrap_untrusted_text()` before LLM calls.

### 9.3 Network Security

- **SSRF protection:** All outbound URLs validated via `validate_outbound_url` / `safe_http_get` (blocks private/loopback/metadata IPs, embedded credentials, unsafe redirects).
- **Browser automation:** Only 7 read/write tools exposed (no `browser_evaluate`); `browser_fill`/`browser_select` bound to approved field keys; `browser_upload` accepts only pre-approved local paths; `browser_click` blocks direct final submit; destination URLs validated.
- **No CAPTCHA/OTP/login bypass.** Browser automation is read-only inspection + form preparation; user makes final submit.

### 9.4 Known Security Findings (from audit)

See `docs/HIRISTAI_AUDIT_REPORT.md` and `docs/hardening/issue-register.md` for details. Key findings:

| Severity | Finding | Location | Status |
|----------|---------|----------|--------|
| High | DNS rebinding can bypass outbound URL checks | `job_search/security.py`, `browser-automation/execution_policy.py` | OPEN |
| Medium | Untrusted application URLs not rejected before display | `job_search/discovery/ingestion.py`, web components | OPEN |
| Medium | New jobs labeled "verified" without availability check | `job_search/discovery/ingestion.py` | OPEN |
| Medium | Submission success from generic page text | `browser-automation/agent/result_verifier.py` | OPEN |
| Medium | Job-search query cost/offset unbounded | `job_search/catalog/queries.py`, `candidate_routes.py` | OPEN |
| Medium | No token path for job-admin routes | `internal-jwt-signer.ts`, `admin_routes.py` | OPEN |
| Medium | Per-source rate limit not enforced | `job_search/discovery/ingestion.py` | OPEN |

---

## 10. Database Schema

Managed by **Alembic migrations** in `packages/database/src/hiristai_database/migrations/versions/` (0001–0018):

| Migration | Tables Created |
|-----------|---------------|
| 0001 | `candidate_profiles`, `candidate_uploads` |
| 0002 | `resume_parses` |
| 0003 | `write_token`, `write_expires_at` (upload write claim) |
| 0004 | `companies`, `job_sources`, `jobs`, `job_source_mappings`, `discovery_runs`, `job_verification_logs`, `outbox_events` |
| 0005 | `candidate_preferences`, `candidate_evidence`, `candidate_context_versions`, `candidate_embeddings`, `job_embeddings`, `skill_taxonomy_entries`, `matching_runs`, `match_evaluations`, `recommendations`, `recommendation_feedback` |
| 0006 | `pgvector` extension, `vector(3072)` columns, HNSW halfvec cosine index |
| 0007 | `resume_templates`, `resumes`, `resume_versions`, `tailoring_runs`, `resume_suggestions`, `resume_assessments`, `cover_letters`, `cover_letter_versions`, `document_artifacts` |
| 0008 | `applications`, `application_versions`, `application_questions`, `application_answers`, `candidate_answer_bank`, `application_approvals`, `application_documents`, `application_runs`, `application_events`, `submission_receipts` |
| 0009–0018 | Integrations, responses, tracking, calendar, notifications, alerts, follow-ups, company directory, source registry, execution, listing lifecycle, JobSpy offline pilot/verify/India boards |

**Key ORM model files:**
- `application_models.py`, `integration_models.py`, `job_models.py`, `jobspy_models.py`, `matching_models.py`, `models.py`, `notification_models.py`, `resume_models.py`, `resume_jobs.py`, `tracking_models.py`

**Known schema issue:** `alembic check` detects drift between ORM models and migrations (missing indexes, nullable diffs on `outbox_events`, `recommendations`, `recruitment_messages`, `response_classifications`) — tracked as **DB-001**.

---

## 11. Known Limitations & Production Gaps

### 11.1 Structural Debt (Refactoring Needed Before Scaling)

1. Move `auth.py`, `config.py` out of `modules/user/` and `security.py` out of `modules/jobs/` into `apps/api/src/core/`.
2. Split `user/routes.py` and `jobs/routes.py` into clean `router.py` → `service.py` → `repository.py` layers.
3. Push jobs search filtering/sorting/pagination to SQL instead of in-memory `.all()`.
4. Remove empty placeholder dirs (`apps/api/src/{config,core,middlewares}`, `apps/api/src/modules/user/{controllers,routes,services}`).
5. Eliminate `sys.path.insert` hack in `apps/workers/src/hirest_workers/tasks/jobs.py`.
6. Add `import-linter` boundary rules.

### 11.2 Production Readiness Gaps (TASK-10 Hardening Backlog)

| Area | Gap | Priority |
|------|-----|----------|
| **Live ATS verification** | Browser automation verified only on local controlled fixtures; live Greenhouse/Lever/Ashby/Workday not tested | P0 |
| **Groq TPM limits** | RateLimitError on multi-turn tool loops; needs higher-TPM tier or Gemini Flash/Pro | P0 |
| **Dependency advisories** | `filelock 4.2.4`, `setuptools 78.1.0` in WSL2 workers queued for container hardening | P1 |
| **Cross-step pre-approval** | Preparation pauses on autosave `Next`/`Continue` forms (cannot transmit PII) | P1 |
| **Playwright binary pinning** | `launch_chromium()` falls back to cached builds; needs exact version pinning | P2 |
| **Calendar OAuth** | Gmail/Outlook Mail verified; Calendar OAuth awaiting manual user consent | P1 (blocked) |
| **Live Resend delivery** | `RESEND_API_KEY` + `NOTIFICATION_FROM_EMAIL` unconfigured; LocalCapture adapter used locally | P2 (blocked) |
| **SSE browser QA** | Authenticated SSE delivery not yet browser-tested | P1 |
| **Scheduler concurrency** | Multi-worker restart recovery not yet live-tested | P1 |
| **Analytics cache invalidation** | Not all mutation hooks wired | P2 |
| **CI/CD pipelines** | GitHub Actions quality gates not yet established | P1 |
| **Observability** | Sentry + OpenTelemetry not yet integrated | P1 |
| **Security penetration** | Cross-tenant IDOR, prompt injection, SSRF pen test not yet done | P0 |
| **Data retention/GDPR** | Deletion cascade, backup/restore runbook not formalized | P1 |
| **Load testing** | ~10,000 registered users capacity not yet tested | P1 |
| **Alembic schema drift** | `alembic check` detects model/migration drift (DB-001) | P1 |

### 11.3 Modules Pending Implementation

| Module | Status |
|--------|--------|
| Module 3: Full Candidate Fact Ledger | Pending |
| Module 7: Applications Tracker (full UI) | Pending |
| Chrome Extension workspace | Pending |
| Platform: Redis rate limiter, notifications, Sentry, CI/CD, Docker/IaC | Pending |

---

## 12. References

| Document | Location | Purpose |
|----------|----------|---------|
| Product Requirements | `docs/prd.md` | Private beta requirements & acceptance criteria |
| Architecture | `docs/architecture.md` | System overview, module boundaries, dependencies |
| Code Standards | `docs/code-standards.md` | Mandatory rules, directory structure, SOLID |
| Project Context | `docs/context.md` | Current state, completion status, pending roadmap |
| API Contract | `docs/api.md` | Gateway contract, implemented Core API routes |
| Development Plan | `docs/development-plan.md` | Module-first build sequence, completion gates |
| Job Search Spec | `docs/job-search/SPEC.md` | Job discovery functional requirements |
| Hardening Issue Register | `docs/hardening/issue-register.md` | Consolidated bugs & production gaps |
| Execution Plan | `docs/hardening/execution-plan.md` | TASK-10 hardening plan |
| Audit Report | `docs/HIRISTAI_AUDIT_REPORT.md` | Security audit findings |
| Project Context docs | `docs/project-context/` | API workflows, architecture context, audit, component guide, dependency map |
| Start Guide | `docs/START_GUIDE.md` | Complete local startup procedure |
| Design System | `docs/design-system.md` | Frontend color/typography tokens |
| OSS Feasibility Audit | `docs/oss-feasibility-audit-task05.md` | Job discovery OSS/ATS API decisions |

---

## Interview Talking Points

**Q: What is HiristAI?**
A: An India-first private beta autonomous job-hunting platform that helps candidates discover openings, verify career facts, approve tailored resume packages, prepare supported application forms via Chrome extension, and track outcomes — with the candidate always making the final Submit click.

**Q: What's the architecture?**
A: Modular monolith behind an API Gateway. Seven domain modules (Job Sources, Job Ingestion, Candidate, Resumes, Matching, Application Assistant, Applications) share one PostgreSQL database. Celery workers handle async work. Modules communicate via facades (sync) and outbox events (async).

**Q: What's the tech stack?**
A: Next.js 16 + React 19 (frontend), Express 5 (gateway), FastAPI + Python 3.12 (core API), Celery + Redis (workers), Playwright (browser automation), PostgreSQL 16 + SQLAlchemy 2 + Alembic (DB), LiteLLM + OpenAI/Gemini/Groq (AI), Docling (document parsing), S3/R2 (storage), Resend (email), Turborepo + uv (monorepo), Clerk (auth).

**Q: What's the delivery process?**
A: Module-first, strict dependency order. Gateway → Auth → 7 modules. Each module complete only when API contract, data, workers, tests, events, and error states are done. Four milestones: A (trusted catalog), B (personalized intelligence), C (user-controlled prep), D (closed-loop beta).

**Q: What needs to be fixed before production?**
A: Live ATS verification, SSRF/DNS rebinding hardening, rate limiting migration to Redis, Alembic schema drift, CI/CD setup, observability, security penetration testing, load testing, and pending modules (Candidate Fact Ledger, Applications Tracker UI, Chrome Extension).
