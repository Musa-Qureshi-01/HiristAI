# TASK-10 Consolidated Hardening Execution Plan

> **Workload & Scale Target:** ~10,000 registered candidates (~1,000 DAU, ~50–150 peak concurrent requests/min, ~20–50 concurrent Celery tasks).  
> **Architecture:** Modular monolith (`apps/api` + `apps/api-gateway` + `apps/web` + `apps/workers` + `packages/*`), single Neon PostgreSQL (+ `pgvector`), Redis broker/cache, S3/R2 private storage.

---

## Phase Overview & Sequencing

| Phase | Name | Scope & Primary Focus | Authorization Status |
| :--- | :--- | :--- | :--- |
| **TASK-10.0** | Master Audit & Issue Registry | Inspect monorepo, Git/stash state, lockfiles, migrations; establish `issue-register.md` & `execution-plan.md`. | **AUTHORIZED (Active)** |
| **TASK-10A** | Runtime, Credentials, Dependency Security & Regression Foundation | Baseline running services/ports/envs, diagnose & test AI Gateway (Groq/Gemini), run `pip-audit`/`npm audit`/secret scan, audit Neon DNS/TLS/pools & WSL2 workers, fix `job_search` (4) + `user` (15) test setup errors, run full repo regression baseline. | **AUTHORIZED (Active)** |
| **TASK-10B** | Core Intelligence, Documents & Application Automation | `JOBS-002..005`, `MATCH-001..004`, `DOCS-001..009`, `AUTO-001..010` (discovery, Docling/renderer completeness, AIHawk token optimization, approval hash & SSRF/crash safety). | *Pending (Do not start automatically)* |
| **TASK-10C** | Integrations, Email, Calendar, Tracking, Notifications & Analytics | `INTEG-001..012`, `CAL-001..007`, `TRACK-001`, `NOTIF-001..007` (fix 764-query alert N+1!), `ANA-001..004` (live Celery warming, cache invalidation, metric parity). | *Pending* |
| **TASK-10D** | Complete UI/UX & Authenticated Browser Audit | `PLAT-003`, `ANA-006`, `NOTIF-008`, `DOCS-008` (Playwright authenticated audit across all 16+ candidate routes, responsive ECharts, SSE multi-tab, accessibility). | *Pending* |
| **TASK-10E** | Performance, Scalability & Distributed Reliability | `PLAT-009`, `MATCH-002`, `ANA-005`, `AUTO-002`, `NOTIF-004` (10k-user workload modeling, Postgres `EXPLAIN ANALYZE`, pool tuning, Celery concurrency/recovery). | *Pending* |
| **TASK-10F** | Security, Observability, CI/CD & Production Readiness | `PLAT-004..008`, `INTEG-010..012` (penetration/IDOR/SSRF suite, Workspace API compliance, retention/backup runbook, observability, CI/CD gates). | *Pending* |

---

## Two-Developer Coordination Model

- **Developer 1 (Runtime, AI, Dependencies, DB/Workers):**
  - Service baseline & runtime parity (Windows API vs WSL2 workers).
  - AI Gateway credential precedence, live smoke tests (text, structured, tool-calling, fallback, embeddings), cost accounting.
  - `pip-audit`, `npm audit`, secret scan, Neon DNS/TLS/pool/timeout hardening.
- **Developer 2 (Git, Shared Test Infra, Legacy Tests, Gateway, Frontend, Docs):**
  - Git/stash hygiene, `.gitignore` & `.pyc`/`dump.rdb` cleanup.
  - Repair `apps/api/src/modules/job_search/tests/test_jobs_engine.py` (4 errors) and `apps/api/src/modules/user/tests/` (15 errors) using isolated test DB config.
  - Full regression suite execution, Gateway Vitest/tsc, Frontend `check-types`/`lint`/`build`, and `issue-register.md` updates.

---

## Mandatory Remediation Protocol (Per Issue)

1. Identify affected component & reproduce problem with actual evidence.
2. Determine root cause (no superficial patches).
3. Implement minimal, clean fix + regression test.
4. Re-run affected suite + neighboring services.
5. Update `docs/hardening/issue-register.md` status (`VERIFIED` only with fresh post-edit evidence; `BLOCKED` if awaiting user credentials/OAuth).
6. Commit in focused conventional commits (never commit `.env`, `dump.rdb`, tokens, or private artifacts).
