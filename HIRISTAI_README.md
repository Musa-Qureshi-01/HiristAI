<div align="center">
  <h1>HiristAI</h1>
  <p><strong>Proactive Career Intelligence, Grounded Resume Studio &amp; Approval-Gated Application Platform</strong></p>
  <p>
    <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square" alt="Python 3.12" />
    <img src="https://img.shields.io/badge/FastAPI-0.165-009688?style=flat-square" alt="FastAPI 0.165" />
    <img src="https://img.shields.io/badge/Next.js-16.5-000000?style=flat-square" alt="Next.js 16.5" />
    <img src="https://img.shields.io/badge/Express-5.3-404D59?style=flat-square" alt="Express 5.3" />
    <img src="https://img.shields.io/badge/PostgreSQL-Neon%20%2B%20pgvector-336791?style=flat-square" alt="PostgreSQL + pgvector" />
    <img src="https://img.shields.io/badge/Celery-5.7%20%2B%20Redis%208.2-37814A?style=flat-square" alt="Celery 5.7 + Redis 8.2" />
    <img src="https://img.shields.io/badge/Release_Status-Hardening_Phase_(TASK--10A)-B45309?style=flat-square" alt="Release Status: Hardening Phase" />
  </p>
</div>

---

<p><big><strong>HiristAI</strong> is an event-driven career intelligence and application automation platform. It unifies multi-source job discovery, deterministic + <code>pgvector</code> candidate matching, fact-grounded resume tailoring, approval-gated Playwright/AIHawk form execution, PKCE OAuth2 inbox &amp; calendar intelligence, durable reminders, and cohort career analytics into one modular monolith behind an Express 5 API Gateway.</big></p>

---

## Why I Built HiristAI

**The opportunities exist. The signal and continuity don't.**

Candidates waste hours juggling disconnected job boards, manually tailoring resumes without knowing what skills actually pass ATS screening, re-typing identical multi-page ATS forms, and losing track of recruiter replies buried across Gmail, Outlook, and calendars. Generic AI wrappers make this worse by hallucinating resume claims or blindly firing spam applications.

<table>
  <tr>
    <td width="50%" valign="top">
      <strong><big>0 LLM Waste</big></strong>: Deterministic eligibility &amp; skill-gap filters run <em>before</em> <code>pgvector</code> (3,072-d) and LLM scoring, cutting AI spend on ineligible jobs to zero.
    </td>
    <td width="50%" valign="top">
      <strong><big>100% Grounded</big></strong>: Resumes and follow-up drafts bind strictly to candidate-confirmed evidence (<code>CandidateEvidence</code>) — never invented titles, dates, or skills.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong><big>Field-Bound Safety</big></strong>: Browser automation validates an immutable <code>approval_hash</code> over profile, answers, and resume version before filling, and never auto-submits past CAPTCHA/MFA.
    </td>
    <td width="50%" valign="top">
      <strong><big>End-to-End Continuity</big></strong>: Inbox replies, interview rounds, <code>.ics</code> calendars, <code>SKIP LOCKED</code> reminders, and ECharts funnel analytics share one transactional PostgreSQL truth.
    </td>
  </tr>
</table>

*The goal is not more applications. It's higher-signal applications with zero manual busywork.*

---

## Engineering Highlights

| Metric | Verified Result | Scope &amp; Evidence |
| :--- | :--- | :--- |
| **Normalized Job Catalog** | **5,000 – 6,000+ jobs** *(target catalog capacity)* | Multi-source ingestion (Greenhouse, Lever, Ashby, career boards), deduplicated by `fingerprint` &amp; `content_hash` |
| **Analytics &amp; Dashboard Latency** | **P50 &lt; 250 ms, P95 &lt; 500 ms** *(SQLite bench)*; **&lt; 10 ms** per-candidate SQL | Indexed PostgreSQL queries + tenant-isolated Redis TTL cache (`analytics:{profile_id}:*`, `120s`), [Architecture](docs/architecture.md) |
| **AI Gateway Live Performance** | **437 tok** (`career_insight:v1`), **515 tok** (`followup_draft:v1`), **3,072-d** embeddings | Live Groq (`openai/gpt-oss-20b`) + Gemini (`gemini-embedding-001`), fail-safe `8,192`-token unknown-cost cap (`10/10` pass) |
| **Hybrid Browser Automation** | **16 / 16 controlled ATS fixtures PASS** (`22,691 tok / ~80.2s` live multi-step) | Deterministic fast-path + AIHawk/Playwright (`8` restricted tools, SSRF guard, `SUBMISSION_UNCERTAIN` recovery) |
| **Staged Job Alert Engine** | **50 jobs &times; 10 rules &rarr; 250 matches, 0 LLM calls** (`60.53s / 764 SQL`) | Deterministic SQL + cached `MatchEvaluation` reuse; N+1 batching queued in TASK-10C (`&lt; 2s` target) |
| **MCP &amp; API Surface** | **34 `@mcp.tool()` endpoints**, **17 FastAPI routers**, **20 Next.js routes** | Strict `clerk_id` tenant isolation across Email, Tracker, Calendar, Notifications, Alerts, Follow-ups &amp; Analytics |
| **Dependency &amp; Secret Audit** | **0 CVEs** (`pip-audit` Win + WSL2), **0** `npm audit` vulns, **0** leaked secrets | Remediated `35` WSL2 advisories (`filelock 4.3.3`, `setuptools &ge;84.1.0`), CSV formula-injection &amp; SSRF guards verified |
| **Regression Baseline (TASK-10A)** | **47/47** Core API, **18/19** Postgres/pgvector, **12/12** Docling/Worker, **19/19** Gateway | `next check-types`, `eslint --max-warnings 0`, `next build`, and `ruff check` all **PASS** (`DB-001` drift tracked) |

---

## Architecture &amp; Core Pipelines

```text
Next.js 16 (apps/web :3000, Apache ECharts, Clerk Auth)
   │ HTTPS
   ▼
Express 5 API Gateway (apps/api-gateway :4000, 50 req/min Redis rate limit, Ed25519 JWKS)
   │ Short-lived Internal Ed25519 JWT (300s TTL, service-prefix stripping)
   ▼
FastAPI Core API (apps/api :4001, 17 domain routers, SSE /notifications/stream)
   ├──► Neon PostgreSQL + pgvector (packages/database, pool_size=3, TLS require+, outbox_events)
   ├──► S3 / Cloudflare R2 Private Storage (encrypted resume & export object keys)
   ├──► LiteLLM AI Gateway (packages/ai, tiered routing, prompt-injection & budget guards)
   └──► Celery 5.7 + Beat + Redis 8.2 (apps/workers, 12 queues / 6 pools, SKIP LOCKED)
           ├── Docling PDF/DOCX Parser (packages/documents)
           ├── Hybrid AIHawk + Playwright Engine (packages/browser-automation)
           ├── Gmail (history_id) & Outlook (delta_link) + Calendar Sync (packages/integrations)
           └── Authorized MCP Server (packages/mcp-tools, 34 tenant-scoped tools)
```

1. **Discovery &rarr; Hybrid Matching:** Canonicalizes multi-board postings (`fingerprint`), scores `ghost_risk_score`, and runs deterministic eligibility before `Vector(3072)` semantic ranking.
2. **Document Intelligence &rarr; Resume Studio:** Worker-isolated **Docling** extracts structured evidence; tailored PDF/DOCX versions track `overall_alignment` and `parseability_score`.
3. **Approval-Gated Automation:** Standard forms use a deterministic fast-path; dynamic ARIA/multi-step forms invoke AIHawk with `approval_hash` verification, `idempotency_key` deduplication, and human Submit control.
4. **Post-Apply Intelligence &amp; Analytics:** Correlates OAuth2 mailbox replies to `ApplicationTrackingRecord` stages, schedules durable `SKIP LOCKED` reminders + `.ics`/external calendars, streams SSE notifications, and renders distinct-cohort ECharts analytics (`/analytics`, `/dashboard`).

---

## Open-Source Reuse &amp; Attribution

| Component / Library | License | Role in HiristAI &amp; Integration Scope |
| :--- | :--- | :--- |
| **AIHawk (`feder-cr/Jobs_Applier_AI_Agent`, `2e7599c3`)** | MIT | Adapted browser agent loop (`apply.py`, `plugins.py`) &amp; Playwright tools (`NOTICE` preserved); excluded OrcaRouter, DuckDB, CLI, TUI. |
| **Apache ECharts (`apache/echarts`)** | Apache-2.0 | Modular tree-shaken `echarts/core` (`LineChart`, `BarChart`, `FunnelChart`, `CanvasRenderer`) with toggleable accessible HTML tables. |
| **Docling (`DS4SD/docling`) &amp; LiteLLM (`1.108.25`)** | MIT | Worker-isolated PDF/DOCX parsing (`packages/documents`) and unified Groq/Gemini LLM &amp; embedding routing (`packages/ai`). |
| **Resend (`resend/resend-python`) &amp; React Email patterns** | MIT | Provider-agnostic `EmailDeliveryAdapter` with `LocalCaptureEmailAdapter` fallback and `html.escape`-safe branded HTML templates. |
| **Celery 5.7, Redis 8.2, FastAPI, Next.js 16, Express 5, Playwright, `icalendar`, TanStack Table, MCP Python SDK** | MIT / Apache-2.0 / BSD | Core async orchestration, SSE signaling, RFC 5545 `.ics`, and 34-tool MCP server *(excluded `novuhq/novu` MongoDB/BullMQ, `caronc/apprise`, and deferred `duckdb`)*. |

---

## Quick Start &amp; Verification

```bash
# 1. Start Redis (WSL2) and install workspace dependencies
npm install
cd apps/api && uv sync --all-extras

# 2. Run Core API, Gateway, and Frontend verification
apps/api/.venv/Scripts/python.exe -m pytest -v apps/api/src/modules/analytics/tests apps/api/src/modules/notifications/tests
npm run gateway:test && npm run gateway:check-types
npm --workspace=web run check-types && npm --workspace=web run lint && npm --workspace=web run build
```

---

## Technical Documentation Index

| Area | Primary Documents |
| :--- | :--- |
| **Architecture &amp; Contracts** | [Architecture](docs/architecture.md) &middot; [API Reference](docs/api.md) &middot; [Code Standards](docs/code-standards.md) &middot; [Project Context](docs/context.md) |
| **Hardening &amp; Backlog** | [Issue Register](docs/hardening/issue-register.md) &middot; [TASK-10 Execution Plan](docs/hardening/execution-plan.md) &middot; [Development Plan](docs/development-plan.md) |

---

## Project Maturity &amp; Release Status

- **Current Status:** **Feature-Complete Beta / Hardening Phase — TASK-10A PASS (No-Go for Public Production until TASK-10B–10F close)** ([Execution Plan](docs/hardening/execution-plan.md)).
- **Implemented &amp; Locally Verified:** Express Gateway + Clerk Ed25519 JWKS, all 17 FastAPI modules, 34 MCP tools, AI Gateway live Groq/Gemini routing, Docling parsing, 16-fixture AIHawk automation, Gmail/Outlook mail sync, durable reminders, SSE inbox, and ECharts analytics.
- **Pending Hardening Gates (TASK-10B–10F):** `DB-001` Alembic schema reconciliation, `60.53s` job-alert N+1 batching (`NOTIF-001`), live Calendar OAuth consent (`INTEG-001/002`), live Resend verification (`NOTIF-007`), authenticated Playwright browser QA (`PLAT-003`), 10k-user load soak (`PLAT-009`), and CI/CD quality gates (`PLAT-008`).

---

## Creator

**Musa Qureshi** — *Creator &amp; Lead Engineer, HiristAI*
