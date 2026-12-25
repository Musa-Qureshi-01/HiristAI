# HiristAI

HiristAI is an end-to-end career intelligence and job application platform. Instead of treating job search as isolated spreadsheets, resume editors, and browser tabs, it connects job discovery, candidate evidence matching, resume tailoring, approval-gated form automation, inbox/calendar tracking, proactive alerts, and cohort analytics into a single modular monolith.

---

## Platform-Wide Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | Next.js 16.5 (App Router), React, TypeScript, Tailwind CSS, Apache ECharts, TanStack Table, Clerk, Vitest |
| **API Gateway** | Node.js 26, Express 5.3, `@clerk/express`, `jose` (Ed25519 JWT/JWKS), `rate-limiter-flexible`, `http-proxy-middleware`, Pino, Vitest |
| **Core Backend** | Python 3.12, FastAPI 0.165, Pydantic v2, SQLAlchemy 2, Alembic (21 migrations), PyJWT, `httpx`, `defusedxml` |
| **Workers & Queue** | Celery 5.7 + Beat (`12` logical queues, `6` worker pools), Redis 8.2 |
| **Database & Storage** | Neon PostgreSQL + `pgvector` (`Vector(3072)`), S3 / Cloudflare R2 private object storage (`boto3`) |
| **AI & MCP** | LiteLLM (`1.108.25`), Groq (`openai/gpt-oss-20b`, `qwen3.8-27b`), Google Gemini (`gemini-embedding-001`), `modelcontextprotocol/python-sdk` |
| **Document & Browser** | Docling (`packages/documents`), Playwright + adapted AIHawk (`packages/browser-automation`), `icalendar` |

---

## Features, Architecture & Per-Service Tech Stack

### 1. API Gateway & Authentication (`apps/api-gateway`)
Every external request enters through the Express 5 gateway. It verifies Clerk sessions, enforces per-user/IP Redis rate limits (`50 req/min`), strips client tokens, and mints short-lived (`300s`) Ed25519 internal JWTs verified by FastAPI via JWKS.
- **Stack:** Express 5.3, `@clerk/express`, `jose`, `rate-limiter-flexible`, `ioredis`, `helmet`, `cors`, `zod`, Pino.

### 2. Job Discovery, Company Directory, JobSpy & Remote Feeds (`apps/api/src/modules/job_search`, `jobs`, `apps/workers/tasks/{jobs,remote_feeds}.py`)
Ingests openings from company career pages (Greenhouse, Lever, Ashby, generic career sites), `python-jobspy` boards, and remote feeds. Postings are normalized, deduplicated by canonical `fingerprint` and `content_hash`, screened for ghost-job risk (`ghost_risk_score`), and protected by SSRF outbound URL validation and HTML sanitization. Includes an admin Company Directory for managing verified career sources.
- **Stack:** FastAPI, SQLAlchemy (`Job`, `JobSource`, `JobSourceMapping`, `jobspy_models`, `remote_feed_models`), `python-jobspy`, `httpx`, `rapidfuzz`, Celery Beat, PostgreSQL.
- **Catalog Scale:** Built for **5,000 – 6,000+ normalized jobs** *(target catalog capacity)* with circuit breakers and verification schedules.

### 3. Candidate Intelligence & Hybrid Matching (`apps/api/src/modules/matching`)
Maintains a versioned candidate profile (`CandidateContextVersion`) and verified fact ledger (`CandidateEvidence`) so matching never relies on unverified assumptions. Evaluates jobs in stages: deterministic eligibility and skill-gap filtering run first (zero LLM calls on ineligible roles), followed by `pgvector` semantic similarity and optional AI explanations.
- **Stack:** FastAPI, `pgvector` (`Vector(3072)` via `gemini-embedding-001`), `packages/ai` (`AIGateway`), PostgreSQL, Celery (`matching` queue).

### 4. Document Intelligence & Resume Studio (`packages/documents`, `packages/resume-renderer`, `apps/api/src/modules/resumes`)
Parses uploaded PDF and DOCX resumes in isolated background workers without blocking HTTP handlers. Candidates review extracted evidence, tailor resume versions for specific roles with strict grounding against confirmed facts, inspect ATS alignment and parseability scores (`ResumeAssessment`), and export formatted PDF/DOCX artifacts stored under private S3/R2 keys.
- **Stack:** Docling (`DS4SD/docling`), `pypdf`, `packages/resume-renderer`, `boto3` (S3/R2 private keys), LiteLLM (`packages/ai`), Celery (`document` & `resume` queues).

### 5. Approval-Gated Application Automation (`packages/browser-automation`, `apps/api/src/modules/applications`)
Automates repetitive ATS form filling while keeping the candidate in control of final submission. Standard forms take a deterministic fast-path; dynamic ARIA comboboxes, hidden file inputs, and multi-step forms use an adapted AIHawk Playwright agent bounded by `AgentBudget` (`max_steps`, `max_tokens`, `max_duration_s`). Every submission validates an immutable `approval_hash` over profile, answers, and resume version, enforces `idempotency_key` deduplication, blocks unsafe URLs, and stops safely at CAPTCHA/MFA (`MANUAL_ACTION_REQUIRED`) or post-click uncertainty (`SUBMISSION_UNCERTAIN`).
- **Stack:** Playwright, adapted AIHawk (`feder-cr/Jobs_Applier_AI_Agent`, commit `2e7599c3`, 8 restricted tools), `AIGateway.run_tools_turn()`, Celery (`browser` queue).

### 6. Integration Hub & Response Intelligence (`packages/integrations`, `apps/api/src/modules/{integrations,response_intelligence}`)
Connects Gmail and Outlook via PKCE OAuth2 with Fernet-encrypted token storage. Runs bounded 30-day initial syncs and incremental cursor syncs (`history_id` / `delta_link`), sanitizes HTML (`defusedxml` / bleach-style stripping), classifies recruitment emails (`application_confirmation`, `interview_invite`, `assessment_invite`, `offer`, `rejection`), and links replies back to tracked applications with a candidate review queue.
- **Stack:** `httpx`, `cryptography` (Fernet), Google Gmail & Microsoft Graph REST APIs, FastAPI, PostgreSQL (`IntegrationConnection`, `RecruitmentMessage`, `ResponseClassification`, `ResponseApplicationLink`).

### 7. Application Tracker, Interviews & Career Calendar (`apps/api/src/modules/{tracking,interviews,calendar}`)
Tracks the recruitment lifecycle (`APPLIED` through `OFFER`/`ACCEPTED`/`REJECTED`) independently from browser execution states. Automatically surfaces interview rounds and assessment deadlines from correlated responses, supports RFC 5545 `.ics` export/import, and provides approval-gated Google/Microsoft Calendar sync adapters.
- **Stack:** FastAPI, `icalendar`, Google Calendar & Microsoft Graph adapters, TanStack Table, PostgreSQL (`ApplicationTrackingRecord`, `InterviewRound`, `Assessment`, `CareerEvent`).

### 8. Notification Engine, Job Alerts, Scheduling & Follow-ups (`apps/api/src/modules/{notifications,job_alerts,followups,scheduling}`)
Event-driven pipeline backed by a transactional `outbox_events` table and idempotent `notification_consumer_receipts`. Delivers real-time in-app updates over authenticated SSE (`/notifications/stream`) with polling fallback, evaluates configurable job alerts via deterministic SQL pre-filtering + cached match scores, runs durable PostgreSQL reminders (`SELECT ... FOR UPDATE SKIP LOCKED`), suppresses unnecessary follow-ups after rejections/withdrawals, and generates grounded follow-up drafts (manual copy only) plus daily/weekly email digests.
- **Stack:** FastAPI SSE, Celery Beat, PostgreSQL (`SKIP LOCKED`), Redis Pub/Sub, Resend (`resend/resend-python`) + React Email-style `html.escape` templates (`LocalCaptureEmailAdapter` fallback), LiteLLM (`followup_draft:v1`).

### 9. Career Analytics & Unified Dashboard (`apps/api/src/modules/analytics`, `apps/web/features/{analytics,dashboard}`)
Computes distinct-application conversion funnels, separates automated acknowledgements from substantive employer responses, attributes outcomes to submission-time `resume_version_id`, deduplicates skill demand by `Job.fingerprint`, exports formula-injection-safe CSVs, and synthesizes grounded career insights (`career_insight:v1`) with deterministic fallback. The `/dashboard` command center brings urgent approvals, unread alerts, due follow-ups, interviews, and 30-day metrics into one view.
- **Stack:** FastAPI, PostgreSQL, Redis TTL cache (`120s`), Celery hourly warming (`refresh_active_analytics`), Apache ECharts (`echarts/core`), LiteLLM.

### 10. Authorized MCP Server (`packages/mcp-tools`)
Exposes **34 `@mcp.tool()` endpoints** across Email/Response Intelligence, Tracker/Interviews/Calendar, Notifications/Alerts/Follow-ups/Reminders, and Career Analytics, each strictly scoped by `clerk_id` and delegating directly to the underlying domain services.
- **Stack:** `modelcontextprotocol/python-sdk`, FastAPI domain services, Pydantic.

---

## System Architecture

```text
Next.js 16 (apps/web :3000)
   |
   v  HTTPS + Clerk Session
Express 5 API Gateway (apps/api-gateway :4000, Redis rate limit, Ed25519 JWKS)
   |
   v  Internal Ed25519 JWT (300s TTL, service-prefix routing)
FastAPI Core API (apps/api :4001, 17 routers, SSE /notifications/stream)
   |-- Neon PostgreSQL + pgvector (21 Alembic migrations, pool_size=3, TLS require+)
   |-- S3 / Cloudflare R2 Private Object Storage
   |-- LiteLLM AI Gateway (packages/ai, unknown-pricing 8,192-token cap)
   |-- Authorized MCP Server (packages/mcp-tools, 34 tenant-scoped tools)
   '-- Celery 5.7 + Beat + Redis 8.2 (12 queues, 6 pools, SKIP LOCKED)
```

---

## Open-Source Libraries & Attributions

| Project | License | Usage in HiristAI |
| :--- | :--- | :--- |
| **AIHawk (`feder-cr/Jobs_Applier_AI_Agent`, `2e7599c3`)** | MIT | Adapted Playwright agent loop (`apply.py`, `plugins.py`) and restricted browser tools; excluded OrcaRouter, DuckDB, CLI, and TUI. |
| **Apache ECharts (`apache/echarts`)** | Apache-2.0 | Modular `echarts/core` charts (`LineChart`, `BarChart`, `FunnelChart`) with toggleable accessible HTML tables. |
| **Docling (`DS4SD/docling`)** | MIT | Worker-isolated PDF and DOCX layout extraction. |
| **LiteLLM (`BerriAI/litellm`)** | MIT | Provider-agnostic LLM and embedding routing (`packages/ai`). |
| **Resend (`resend/resend-python`) & React Email patterns** | MIT | `EmailDeliveryAdapter` with `LocalCaptureEmailAdapter` fallback and `html.escape`-safe HTML templates. |
| **Celery, Redis, FastAPI, SQLAlchemy, Alembic, Next.js, Express, Playwright, `icalendar`, TanStack Table, MCP Python SDK, `python-jobspy`** | MIT / Apache-2.0 / BSD | Core async queues, web/API runtime, database/migrations, calendar `.ics`, job board ingestion, and MCP server. *(Evaluated and excluded: `novuhq/novu` MongoDB/BullMQ stack, `caronc/apprise`, and deferred `duckdb`.)* |

---

## Built by Musa Qureshi
