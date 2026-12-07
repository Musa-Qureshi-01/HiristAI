# HiristAI — Project Context & Living Reference

> **Last updated:** 2026-12-06  
> **Purpose:** Single source of truth for every AI agent, contributor, or founder touching this codebase. Read this file together with [code-standards.md](code-standards.md) before writing any code.

---

## Table of Contents

- [1. Project Overview](#1-project-overview)
- [2. Documentation Map](#2-documentation-map)
- [3. Architecture & Request Flow](#3-architecture--request-flow)
- [4. Tech Stack](#4-tech-stack)
- [5. Repository Structure](#5-repository-structure)
- [6. Development Completion Status](#6-development-completion-status)
- [7. Implemented Modules & Packages Reference](#7-implemented-modules--packages-reference)
- [8. Coding Rules, Module Structure & SOLID Standards](#8-coding-rules-module-structure--solid-standards)
- [9. Pending Tasks — Prioritized Roadmap](#9-pending-tasks--prioritized-roadmap)
- [10. Security & Data Rules](#10-security--data-rules)

---

## 1. Project Overview

**HiristAI** is a SaaS platform that acts as an **autonomous job-hunting assistant** for candidates (India-first private beta, targeting up to **100 active users**). It automates job discovery, resume parsing & tailoring, explainable matching, supported-form application preparation, and lifecycle tracking while keeping the user in control of final submission and factual claims.

| Attribute | Value |
|---|---|
| **Architecture style** | Modular monolith (`apps/api`) behind an API Gateway (`apps/api-gateway`), with Celery workers (`apps/workers`) |
| **Monorepo tooling** | Turborepo + npm workspaces (TS/JS) and `uv` workspaces (Python 3.12) |
| **Primary Database** | PostgreSQL (Neon-compatible, SQLAlchemy 2 + Alembic in `packages/database`) |
| **Object Storage** | Private S3-compatible bucket (Neon Object Storage / Cloudflare R2) |
| **Auth Boundary** | Clerk (`@clerk/nextjs` + `@clerk/express`) → Gateway-minted Ed25519 Internal JWTs → FastAPI JWKS verification |

---

## 2. Documentation Map

| Document | Role |
|---|---|
| [context.md](context.md) | **This file** — current repository state, implemented modules, completion status, and pending roadmap |
| [code-standards.md](code-standards.md) | **Mandatory rules** — target directory structure, modular monolith blueprint (`core/` + `modules/`), boundary rules, SOLID, naming, and error/testing standards |
| [architecture.md](architecture.md) | System overview, 7 domain module boundaries, dependencies, and extraction path |
| [api.md](api.md) | Public API Gateway contract and implemented Core API endpoints |
| [development-plan.md](development-plan.md) | Module-first build sequence, completion gates, and integration milestones |
| [prd.md](prd.md) | Private beta product requirements and acceptance criteria |
| [design-system.md](design-system.md) | Frontend color/typography token architecture (`apps/web/styles/`) |
| [oss-feasibility-audit-task05.md](oss-feasibility-audit-task05.md) | Job discovery OSS / ATS API decisions (Greenhouse, Lever, Ashby, JobSpy, RapidFuzz, pgvector) |

---

## 3. Architecture & Request Flow

```text
User Browser
  → Next.js 16 (apps/web, port 3000) — Clerk session
    → API Gateway (apps/api-gateway, Express 5, port 4000)
        ├─ Verifies Clerk session / Svix webhooks
        ├─ Applies Helmet, CORS, per-IP rate limits (50 req/min), request IDs
        ├─ Mints short-lived Ed25519 internal JWT (JWKS at /.well-known/hiristai-internal-jwks.json)
        └─ Strips /api/v1/<service-name> prefix and proxies to Core API
          → Core API (apps/api, FastAPI modular monolith, port 4001)
              ├─ Verifies internal JWT against Gateway JWKS
              ├─ `modules/user/` — Profile, preferences, Clerk sync, private S3 resume intake
              ├─ `modules/jobs/` — ATS/job-board adapters, normalization, dedup, ghost signals, search
              └─ Writes durable jobs & `outbox_events` to PostgreSQL
                → Celery Workers + Beat (apps/workers) + Redis
                    ├─ `resume` queue: Docling parsing (`packages/documents`)
                    ├─ `discovery` / `verification` / `maintenance`: job scans & outbox reconciliation
                    └─ `enrichment` / `ai`: LiteLLM structured calls (`packages/ai`)
```

---

## 4. Tech Stack

| Layer | Technology | Notes |
|---|---|---|
| **Web Frontend** | Next.js `16.3.8` + React `19.2.8` | App Router, Tailwind CSS v4, `@clerk/nextjs`, `@hiristai/auth`, `lucide-react`, Radix primitives |
| **API Gateway** | Express `5.3.0` (TypeScript) | `@clerk/express`, `jose` (Ed25519 JWT), `zod`, `helmet`, `cors`, `pino`, `http-proxy-middleware`, `rate-limiter-flexible` |
| **Core Backend** | FastAPI (`>=0.115`) on Python `3.12` | `uvicorn`, `pyjwt[crypto]`, `pydantic`, `httpx`, `defusedxml`, `pypdf`, `rapidfuzz`, `python-jobspy` |
| **Database & Storage** | SQLAlchemy `2.0+` + Alembic + `psycopg` + `boto3` | Shared package `packages/database` (`hiristai_database`) |
| **Task Queue** | Celery `5.4+` + Redis | 6 worker pools in `apps/workers` (`hirest_workers`) |
| **AI Gateway** | LiteLLM `1.63.14` | Isolated in `packages/ai` (`hirest_ai`), tiered routing (`fast`/`standard`/`strong`) |
| **Document Parsing** | Docling `2.15+` + `pypdf` | Isolated in `packages/documents` (`hirest_documents`), worker-only execution |
| **Testing** | Vitest + Supertest (TS), Pytest + `moto` + Docker Postgres (Python) | Monorepo managed by Turborepo `2.11.13` + `uv` |

---

## 5. Repository Structure

```text
HiristAI/
├── apps/
│   ├── api/                        # ✅ FastAPI modular monolith (`hiristai-core`, port 4001)
│   │   └── src/
│   │       ├── main.py             # FastAPI app, lifespan, JWKS/DB setup, /health, /ready
│   │       ├── config/, core/, middlewares/  # Empty scaffolds (ready for core/ extraction)
│   │       └── modules/
│   │           ├── user/           # Profile, preferences, resume upload, Clerk webhook, cleanup
│   │           └── jobs/           # Providers (Greenhouse, Lever, Ashby, JobSpy), ingestion, search
│   ├── api-gateway/                # ✅ Express 5 reverse proxy & Clerk auth boundary (port 4000)
│   ├── web/                        # ✅ Next.js candidate app (landing, auth, profile-setup, dashboard, jobs)
│   └── workers/                    # ✅ Celery worker pools & Beat (`hirest_workers`)
│
├── packages/
│   ├── ai/                         # ✅ `hirest_ai` — LiteLLM gateway, prompts, cost/PII policies
│   ├── auth/                       # ✅ `@hiristai/auth` — Clerk Account Portal link builder
│   ├── database/                   # ✅ `hiristai_database` — ORM models, Alembic migrations 0001–0004, S3 storage
│   ├── documents/                  # ✅ `hirest_documents` — Docling PDF/DOCX parsing service
│   ├── eslint-config/              # ✅ Shared ESLint presets
│   ├── typescript-config/          # ✅ Shared TSConfig presets
│   └── ui/                         # ⚠️ Shared UI primitives (`button`, `card`, `code`)
│
├── docs/                           # Project architecture, standards, API contracts, PRD, design system
├── database/                       # Legacy empty placeholder (active package is `packages/database`)
└── shared/                         # Legacy empty TS placeholders (`analytics`, `notification`, etc.)
```

---

## 6. Development Completion Status

### Built & Working

| Component | Status | Key Details |
|---|---|---|
| **API Gateway (`apps/api-gateway`)** | ✅ Complete | Layered SOLID Express 5 proxy, Clerk verification, Ed25519 JWT signing + JWKS, Svix webhook forwarding, Zod env validation, Vitest + Supertest suite |
| **Shared Auth (`packages/auth`)** | ✅ Complete | Clerk Account Portal URL builder (`@hiristai/auth`) with tests |
| **Database & Storage (`packages/database`)** | ✅ Complete | SQLAlchemy models (`Profile`, `Upload`, `ResumeParse`, `Company`, `JobSource`, `Job`, `JobSourceMapping`, `DiscoveryRun`, `JobVerificationLog`, `OutboxEvent`, plus `CandidatePreferences`, `CandidateEvidence`, `CandidateContextVersion`, `CandidateEmbedding`, `JobEmbedding`, `SkillTaxonomyEntry`, `MatchingRun`, `MatchEvaluation`, `Recommendation`, `RecommendationFeedback`), Alembic migrations `0001`–`0005`, S3/R2 storage client, Neon usage reporter |
| **Core API — `user` module (`apps/api`)** | ✅ Complete | Internal JWT/JWKS verification, `GET/POST /profile`, atomic `POST /profile/resume` (PDF/DOCX structural validation, SHA-256, 5-min write claims, S3 length verification), `POST /internal/webhooks/clerk` idempotent sync, hourly `cleanup.py` |
| **Core API — `jobs` module (`apps/api`)** | ✅ Complete | `JobProvider` protocol + adapters (`greenhouse`, `lever`, `ashby`, `jobspy`), SSRF-safe HTTP client & HTML sanitizer, deterministic normalization & skill/experience extraction, cross-source deduplication, explainable ghost-risk signals, circuit breakers, outbox events (`job.discovered`), admin source/discovery/verification routes, search & detail routes |
| **Core API — `matching` module (`apps/api`)** | ✅ Complete | Candidate context & evidence ledger (`/candidate/context`, `/candidate/preferences`, `/candidate/evidence/{id}`), ESCO-aligned RapidFuzz skill taxonomy, deterministic eligibility & 35/25/20/10/10 scoring, hybrid retrieval (keyword + `gemini-embedding-001` cosine + RRF), bounded Career Ops-style AI evaluation (`packages/ai`), personalized feed, feedback, and skill gaps (`/matching/*`) |
| **AI & Document Packages (`packages/ai`, `packages/documents`)** | ✅ Complete | LiteLLM `AIGateway` with structured output retries, `embed()` / `aembed()` (`gemini/gemini-embedding-001`), versioned Career Ops prompts (`evidence_extract.v1`, `match_evaluate.v1`), and PII/untrusted-text guards; Docling `DocumentParsingService` |
| **Workers (`apps/workers`)** | ✅ Complete | Celery app, 6 worker pool queue mappings, durable `resume` parsing dispatch/execution, `jobs` discovery/verification/outbox tasks, `matching` refresh/embedding tasks, Beat schedules, `resume_health.py` probe |
| **Web Frontend (`apps/web`)** | ✅ Initial Beta Built | Landing page + design-system tokens, Clerk auth routes (`/auth/[action]`), `(candidate)/profile-setup`, `(candidate)/dashboard` (with personalized feed, evidence review, and match breakdown drawer), `(candidate)/jobs` |

### Structural Debt (Refactoring Needed Before Scaling Modules)

See [code-standards.md — Section 9](code-standards.md#9-known-legacy-exceptions-queued-for-alignment):
- Move `auth.py`, `config.py` out of `modules/user/` and `security.py` out of `modules/jobs/` into `apps/api/src/core/`.
- Split `user/routes.py` and `jobs/routes.py` into clean `router.py` → `service.py` → `repository.py` layers (push `jobs` search filtering/sorting/pagination to SQL instead of in-memory `.all()`).
- Remove empty placeholder dirs (`apps/api/src/{config,core,middlewares}`, `apps/api/src/modules/user/{controllers,routes,services}`) and eliminate the `sys.path.insert` hack in `apps/workers/src/hirest_workers/tasks/jobs.py`.

### Pending (Not Started)

| Area | Status | Notes |
|---|---|---|
| **Module 3: Full Candidate Fact Ledger** | 🔴 Pending | Experience, education, skills, certifications, provenance (`user-confirmed` vs `resume-extracted`), target-company recommendations |
| **Module 4: Resumes (Tailoring & Approval)** | ✅ Implemented (TASK-07) | Reactive Resume schema/PDF/DOCX (`packages/resume-renderer`), Resume-Matcher ATS & Career Ops grounding (`apps/api/src/modules/resumes/`), Master Resume import, version history, cover letters, `/resumes` Studio UI |
| **Module 5: Matching** | ✅ Implemented (TASK-06) | Deterministic eligibility filters + hybrid retrieval (RRF) + 35/25/20/10/10 scoring + bounded AI evaluation + match explanations + save/dismiss + personalized dashboard |
| **Module 6: Application Assistant** | ✅ Implemented (TASK-08) | AIHawk ATS playbooks + Playwright (`packages/browser-automation`), read-only inspection, 5-tier answer bank, immutable approvals, `/applications` workspace |
| **Module 7: Applications Tracker** | 🔴 Pending | Application lifecycle states, timeline, submission confirmation, follow-up reminders |
| **Platform Services** | 🔴 Pending | Redis-backed gateway rate limiter (multi-instance), `shared/` notifications (email/push), Sentry + OpenTelemetry, CI/CD (GitHub Actions), Docker/IaC |

---

## 7. Implemented Modules & Packages Reference

- **Gateway Service Routing (`apps/api-gateway/.env.example`):**
  - `CORE_SERVICE_NAMES=users,job-sources,job-ingestion,candidate,resumes,matching,application-assistant,applications`
  - `AI_SERVICE_NAMES=resume-ai`
  - Gateway strips `/api/v1/<service-name>` before forwarding to `CORE_API_URL` (`http://localhost:4001`).
- **Database Migrations (`packages/database/src/hiristai_database/migrations/versions/`):**
  - `0001_profiles.py` — `candidate_profiles`, `candidate_uploads`
  - `0002_resume_parses.py` — `resume_parses` durable parse queue
  - `0003_upload_write_claim.py` — `write_token` / `write_expires_at` atomic claim columns
  - `0004_jobs_discovery_intelligence.py` — `companies`, `job_sources`, `jobs`, `job_source_mappings`, `discovery_runs`, `job_verification_logs`, `outbox_events`
  - `0005_candidate_intelligence_matching.py` — `candidate_preferences`, `candidate_evidence`, `candidate_context_versions`, `candidate_embeddings`, `job_embeddings`, `skill_taxonomy_entries`, `matching_runs`, `match_evaluations`, `recommendations`, `recommendation_feedback`
  - `0006_pgvector_embeddings.py` — `pgvector` extension, `vector(3072)` columns, HNSW halfvec cosine index
  - `0007_resume_studio_intelligence.py` — `resume_templates`, `resumes`, `resume_versions`, `tailoring_runs`, `resume_suggestions`, `resume_assessments`, `cover_letters`, `cover_letter_versions`, `document_artifacts`
  - `0008_application_automation.py` — `applications`, `application_versions`, `application_questions`, `application_answers`, `candidate_answer_bank`, `application_approvals`, `application_documents`, `application_runs`, `application_events`, `submission_receipts`

---

## 8. Coding Rules, Module Structure & SOLID Standards

**All directory layouts, module boundaries, layer responsibilities, SOLID rules, naming conventions, and testing rules are defined in [code-standards.md](code-standards.md).**

Key non-negotiables for every agent:
1. **Follow the module blueprint** (`router.py` → `service.py` → `repository.py` + optional `facade.py` / `contracts.py`).
2. **Never cross-import another module's internals**—use `core/` for platform code, `facade.py`/`contracts.py` for sync module calls, and `outbox_events` for async workflows.
3. **Never write duplicate utilities**—reuse `core/http_security.py` (currently `jobs/security.py`), `core/auth.py` (currently `user/auth.py`), `packages/ai`, and `packages/database`.
4. **Keep `packages/documents` (Docling) out of `apps/api`**—it belongs strictly in `apps/workers`.

---

## 9. Pending Tasks — Prioritized Roadmap

1. **Immediate Alignment:** Refactor `apps/api` into `core/` + uniform `modules/{user,jobs}/` layers; wire `apps/workers` cleanly via `uv` workspace instead of `sys.path`; add `import-linter` boundary rules.
2. **Candidate & Resume Intelligence (Milestone B):** Expand `user` → full `candidate` fact ledger; add `resumes` module (review parsed Docling JSON, approve facts, tailored generation via `packages/ai` with strict grounding).
3. **Matching Engine (Milestone B):** Add `matching` module + `pgvector` embeddings + deterministic pre-filters + ranked feed UI.
4. **Application Assistant & Tracker (Milestones C & D):** Build Chrome extension + `assistant` & `applications` modules + notifications + CI/CD & observability.

---

## 10. Security & Data Rules

1. **User controls final Submit:** Chrome extension prepares forms only; never auto-submits or bypasses CAPTCHA/OTP/login gates.
2. **No stored job-site passwords** in the beta.
3. **Private encrypted resume storage:** Files in S3/R2 are private; database stores object keys (`profiles/{profile_id}/{upload_id}`), never public URLs.
4. **AI grounding:** Wrap external job text and resumes via `wrap_untrusted_text()`; never invent facts, skills, employers, or dates.
5. **SSRF & XSS safety:** Validate all outbound URLs with `validate_outbound_url` / `safe_http_get` and strip HTML with `sanitize_external_html`.
6. **Token isolation:** Gateway strips client Clerk tokens and injects short-lived internal Ed25519 JWTs; upstream services verify via Gateway JWKS (`/.well-known/hiristai-internal-jwks.json`).
7. **Analytics & Export safety:** Career analytics enforce tenant isolation (`profile_id` derived strictly from authenticated `clerk_id`), exclude uncertain/draft submissions from verified KPIs, separate automated acknowledgements from substantive responses, and escape CSV cells (`=`, `+`, `-`, `@`, `\t`, `\r`) to prevent spreadsheet formula injection.
