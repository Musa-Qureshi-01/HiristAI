# HiristAI Consolidated Issue Register (TASK-10.0)

> **Baseline Commit:** `2d0c116` (`main` / `origin/main`)  
> **Scale Target:** ~10,000 registered candidates (~1,000 DAU, ~50–150 peak concurrent HTTP/SSE users, ~20–50 concurrent background tasks).  
> **Status Taxonomy:** `OPEN` | `INVESTIGATING` | `REPRODUCED` | `FIX_IN_PROGRESS` | `FIXED` | `VERIFIED` | `BLOCKED` | `DEFERRED` | `NOT_APPLICABLE`

---

## 1. Shared Infrastructure & AI (`INFRA` / `AI`)

| Issue ID | Affected Service | Milestone | Problem Description | Priority | Evidence | Reproduction / Root Cause | Status | Dependencies | Remediation / Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **INFRA-001** | `packages/ai`, `apps/api`, `apps/workers` | TASK-09C/D | Invalid `GROQ_API_KEY` (`GroqException - Invalid API Key`) blocks live LLM follow-up & Career Insights synthesis. | P0 | `packages/ai/.env` has valid key; CWD `.env` lookup missed it | Root cause: `AIGateway.from_env()` only loaded CWD `.env`. Fixed fallback to `packages/ai/.env`. | `VERIFIED` | None | Verified live: `test_gateway_live.py` (10/10), `career_insight:v1` (437 tok), `followup_draft:v1` (515 tok), `embed` (3072d). |
| **INFRA-002** | `apps/api`, `apps/workers` | TASK-05..09D | Environment parity & editable package consistency between Windows `apps/api/.venv` and WSL2 `/root/.venvs/hirist-workers`. | P1 | `task-3104` uses `/root/.venvs/hirist-workers` + manual `load_dotenv` | Compare `pip list`, editable paths, and `.env` precedence across both runtimes. | `INVESTIGATING` | None | Document reproducible setup & verify matching editable package versions without `sys.path` hacks. |
| **INFRA-003** | `apps/workers` (WSL2) | TASK-08/09C | Worker dependency advisories (`filelock 4.2.4`, `setuptools 78.1.0`, etc.) reported in earlier audit. | P1 | `docs/development-plan.md#L254` | Upgraded `filelock>=4.3.0` (`4.3.3`) and `setuptools>=84.1.0` in WSL2 worker venv. | `VERIFIED` | None | `pip-audit` reports 0 known vulnerabilities in both Windows API & WSL2 worker venvs. |
| **INFRA-004** | `packages/ai` | TASK-08/09A | LiteLLM version provenance and advisory status (`1.108.25` vs `1.112.2` AppLocker block on Windows). | P1 | `docs/development-plan.md#L254` | Audited `litellm==1.108.25` via `pip-audit`. | `VERIFIED` | None | 0 CVEs in `pip-audit`; `1.108.25` remains pinned safely on Windows & WSL2. |
| **INFRA-005** | `packages/ai` | TASK-06/08 | Provider fallback and rate-limit (`RateLimitError` on Groq 7k–8k TPM) handling under multi-turn loops. | P1 | `docs/development-plan.md#L253` | Verify fallback chain (`groq` -> secondary provider) and bounded retry/backoff. | `OPEN` | INFRA-001 | Add/verify deterministic + secondary provider fallback tests without silent hangs. |
| **INFRA-006** | `packages/ai` | TASK-08 | Unknown model pricing treated as zero cost or unguarded budget enforcement. | P1 | `test_unknown_cost_reports_none_and_enforces_failsafe_budget` | Verified fail-safe `unknown_cost_token_cap=8192` + `cost_usd=None` (never silent `$0`). | `VERIFIED` | None | Confirmed in `packages/ai/tests/test_tool_calling.py` and live Groq smoke output. |
| **INFRA-007** | `packages/database`, `apps/api`, `apps/workers` | TASK-05/09A | Windows & WSL2 Neon PostgreSQL DNS resolution, SSL/TLS pooling, and transient timeout recovery. | P1 | Previous Neon DNS/TLS notes | Inspect `engine.py` pool config, `connect_args`, timeouts, and `psycopg` driver consistency. | `INVESTIGATING` | None | Bounded retries + explicit connect/statement timeouts; no hardcoded IPs or disabled TLS. |
| **INFRA-008** | `apps/api-gateway` | TASK-02/10 | Distributed rate limiting (`rate-limiter-flexible` + Redis) fallback & error handling under Redis outage. | P1 | `apps/api-gateway/package.json` | Inspect gateway Redis rate-limiter wiring and Vitest suite. | `OPEN` | None | Verify fail-safe behavior and automated gateway test coverage. |
| **INFRA-009** | `apps/workers` | TASK-05/09C | Worker process startup, Windows vs WSL2 Celery pool reliability, and `sys.path` import hygiene. | P1 | `docs/context.md#L190` | Inspect `apps/workers/pyproject.toml` and startup scripts. | `INVESTIGATING` | INFRA-002 | Clean editable installs in worker venv without global `sys.path` hacks. |
| **INFRA-010** | `apps/api` tests | TASK-09B/C | Pytest `TestClient` + `anyio` hangs inside Windows sandbox (`BypassSandbox: false`) & unclosed resources. | P1 | `task-2963`, `task-3252` | Profile pytest fixtures, timeouts, and lifespan shutdown cleanup. | `REPRODUCED` | None | Add bounded pytest timeout / clean fixture teardown; document Windows execution requirements. |
| **INFRA-011** | Root / Git | TASK-10.0 | Tracked `.pyc` files in `packages/browser-automation/.../__pycache__/`, untracked `dump.rdb`, and uncommitted fix in `test_notifications_alerts_followups.py`. | P1 | `git status -s` (`2d0c116`) | Added `dump.rdb` to `.gitignore`, untracked `.pyc` files, committed test fix. | `VERIFIED` | None | Clean `git status` after TASK-10A commits. |
| **INFRA-012** | Root / Packages | TASK-10A | Reproducible dependency installation across npm workspaces and Python uv/pip venvs. | P2 | Multiple `pyproject.toml` + `package-lock.json` | Audit lockfiles and editable package declarations. | `OPEN` | INFRA-002 | Document deterministic install steps and verify clean `npm audit` + `pip-audit`. |
| **INFRA-013** | `apps/workers`, `packages/documents`, `packages/ai` | TASK-10A | WSL2 worker transitive peer conflict: `transformers` requires `huggingface-hub>=2.4.0,<3.0` while `litellm==1.108.25` declares `huggingface-hub<2.0,>=0.34.0`. | P1 | `task-3545`, `task-3557` | Docling PDF parsing failed on `huggingface-hub==1.33.0`; upgrading to `2.4.0` fixed Docling (12/12 pass) with pip peer warning. | `OPEN` | None | Isolate `documents` vs `ai` worker pools or align `docling`/`litellm` versions in TASK-10B/E. |

---

## 2. Job Discovery & Candidate Intelligence (`JOBS` / `MATCH`)

| Issue ID | Affected Service | Milestone | Problem Description | Priority | Evidence | Reproduction / Root Cause | Status | Dependencies | Remediation / Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **JOBS-001** | `apps/api/src/modules/job_search/tests` | TASK-03/09C | 4 legacy `test_jobs_engine.py` setup errors (`JSONB` compilation / duplicate module layout). | P1 | `task-3486`, `task-3534` | Added shared `apps/api/conftest.py` (`@compiles(JSONB, "sqlite")`) + `__init__.py` package markers. | `VERIFIED` | None | All 8/8 `job_search` tests pass both standalone and in full Core API suite (47/47). |
| **JOBS-002** | `apps/api/src/modules/jobs` | TASK-04 | Discovery source availability, circuit-breaker recovery, and failure handling. | P2 | `JobSource.health_status` / `circuit_open_until` | Audit adapter error handling & circuit reset behavior. | `OPEN` | None | Verify in TASK-10B with simulated provider failures. |
| **JOBS-003** | `apps/api/src/modules/jobs` | TASK-04 | Job freshness, expiration marking, and stale listing suppression. | P2 | `Job.status` / `last_seen_at` | Audit expiration task & query filters. | `OPEN` | None | Verify in TASK-10B. |
| **JOBS-004** | `apps/api/src/modules/jobs` | TASK-04 | Concurrent job ingestion deduplication (`Job.fingerprint` / `canonical_url`). | P2 | `Job` unique constraints | Audit upsert race handling under parallel discovery workers. | `OPEN` | None | Verify idempotency & IntegrityError recovery in TASK-10B. |
| **JOBS-005** | `apps/api/src/modules/jobs` | TASK-04 | Job verification & ghost-risk classification accuracy. | P2 | `Job.ghost_risk_score` | Audit heuristic signals & verification schedule. | `OPEN` | None | Verify in TASK-10B. |
| **MATCH-001** | `apps/api/src/modules/matching` | TASK-06 | Candidate matching quality on larger labeled job/profile datasets. | P2 | Small synthetic test set only | Expand labeled benchmark fixtures in TASK-10B. | `OPEN` | None | Precision/ranking benchmark in TASK-10B. |
| **MATCH-002** | `packages/database`, `matching` | TASK-06 | `pgvector` and hybrid retrieval latency at ~10k user / 50k job scale. | P2 | Index & query audit pending | Benchmark `EXPLAIN ANALYZE` on Neon/Postgres in TASK-10E. | `OPEN` | None | Verify HNSW/IVFFlat index usage in TASK-10E. |
| **MATCH-003** | `packages/ai`, `matching` | TASK-06 | Embedding model version & dimension compatibility (`Vector(3072)`). | P1 | `task-3570` | Verified live `gw.embed` with `gemini-embedding-001` returns `3072` dimensions matching `Vector(3072)`. | `VERIFIED` | None | Dimension parity verified live. |
| **MATCH-004** | `apps/api/src/modules/matching` | TASK-06 | Candidate context invalidation (`CandidateContextVersion`) when profile/evidence updates. | P2 | `CandidateContextVersion.content_hash` | Audit cache/recommendation invalidation triggers. | `OPEN` | None | Verify in TASK-10B. |

---

## 3. Document Intelligence & Resume Studio (`DOCS` / `RESUMES`)

| Issue ID | Affected Service | Milestone | Problem Description | Priority | Evidence | Reproduction / Root Cause | Status | Dependencies | Remediation / Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **DOCS-001** | `packages/documents`, `resumes` | TASK-05/07 | Historical discrepancy between original parsed resume length and exported artifact length. | P1 | Earlier audit report | Compare input/parsed/exported token & section counts. | `OPEN` | None | Audit and add length/section completeness regression test in TASK-10B. |
| **DOCS-002** | `packages/resume-renderer` | TASK-07 | Approved content completeness in PDF and DOCX exports. | P1 | Earlier audit report | Verify all approved sections/bullets render in PDF & DOCX outputs. | `OPEN` | None | Regression check in TASK-10B. |
| **DOCS-003** | `packages/database` (S3/R2) | TASK-05/07 | Transient S3/R2 read errors during document download/render. | P2 | `apps/api/src/core/storage.py` | Audit retry/timeout handling on boto3 reads. | `OPEN` | None | Bounded retries in TASK-10B. |
| **DOCS-004** | `apps/api`, `apps/workers` | TASK-05/07 | Local `.local_artifacts/` fallback behavior across separate API & WSL2 worker processes. | P1 | `.gitignore#L40` | Local disk fallback is not shared across separate containers/hosts. | `OPEN` | None | Ensure S3/R2 primary + clear warning when local fallback is used (TASK-10B). |
| **DOCS-005** | `apps/api/src/modules/resumes` | TASK-07 | Artifact ownership, pre-signed/authenticated download isolation, and integrity checksums. | P1 | IDOR & storage audit | Verify cross-tenant access returns `404`/`403`. | `OPEN` | None | Regression test in TASK-10B/F. |
| **DOCS-006** | `apps/api/src/modules/resumes` | TASK-07 | Artifact deletion & retention policy cleanup. | P2 | Retention audit | Verify S3 object + DB cleanup on resume delete. | `OPEN` | None | Verify in TASK-10B/F. |
| **DOCS-007** | `packages/resume-renderer` | TASK-07 | Template rendering correctness across all supported templates (`onyx`, etc.). | P2 | Renderer audit | Render all templates with edge-case characters/long CVs. | `OPEN` | None | Verify in TASK-10B. |
| **DOCS-008** | `apps/web`, `resumes` | TASK-07 | Resume editor autosave, versioning (`ResumeVersion`), and restoration UX. | P2 | Frontend/backend sync audit | Test edit -> autosave -> restore version in browser. | `OPEN` | None | Verify in TASK-10B/D. |
| **DOCS-009** | `packages/documents` | TASK-05 | Docling parsing accuracy across multi-column, table, and scanned/complex PDF layouts. | P2 | Parsing audit | Test representative layout fixtures in TASK-10B. | `OPEN` | None | Benchmark & edge-case tests in TASK-10B. |

---

## 4. Application Automation (`AUTO`)

| Issue ID | Affected Service | Milestone | Problem Description | Priority | Evidence | Reproduction / Root Cause | Status | Dependencies | Remediation / Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **AUTO-001** | `packages/browser-automation` | TASK-08 | Real-world ATS compatibility (Greenhouse, Lever, Ashby, Workday) verified only on local controlled fixtures. | P1 | `docs/development-plan.md#L252` | External portals not tested live without authorization. | `OPEN` | None | Expand controlled fixture coverage & safe dry-run checks in TASK-10B. |
| **AUTO-002** | `apps/workers` (`browser` queue) | TASK-08 | Browser worker concurrency, memory/CPU limits, and Chromium process cleanup. | P1 | Celery `browser` pool | Audit Playwright browser lifecycle & leaks. | `OPEN` | None | Bounded concurrency + guaranteed `browser.close()` in TASK-10B/E. |
| **AUTO-003** | `packages/browser-automation` | TASK-08 | AIHawk context & token efficiency (`22,691` tokens, `~80.2s` in earlier live run). | P1 | Historical TASK-08 report | Prompt/DOM snapshot bloat in multi-step runs. | `OPEN` | INFRA-001 | Prune DOM context & tighten `AgentBudget` in TASK-10B. |
| **AUTO-004** | `apps/api/src/modules/applications` | TASK-08 | Field-bound approval authorization (`approval_hash` verification before submit). | P0 | Security-critical | Verify tampered form/answers reject submission. | `OPEN` | None | Negative security test in TASK-10B. |
| **AUTO-005** | `apps/api/src/modules/applications` | TASK-08 | Document integrity verification before submission (approved `resume_version_id` hash match). | P1 | Approval flow | Verify hash mismatch blocks submit. | `OPEN` | None | Negative test in TASK-10B. |
| **AUTO-006** | `packages/browser-automation` | TASK-08 | Multi-step form inspection limitations (`MANUAL_ACTION_REQUIRED` on autosave `Next` buttons). | P2 | `docs/development-plan.md#L255` | Pre-approval preparation cannot transmit PII. | `OPEN` | None | Verify safe escalation state & clear user messaging in TASK-10B/D. |
| **AUTO-007** | `packages/browser-automation` | TASK-08 | Browser network restrictions & SSRF protection on ATS destination URLs. | P0 | Security-critical | Audit `validate_outbound_url` + Playwright request interception. | `OPEN` | None | Negative SSRF test in TASK-10B/F. |
| **AUTO-008** | `apps/api/src/modules/applications` | TASK-08 | Duplicate submission prevention (`idempotency_key` + `uq_app_profile_job`). | P0 | Data integrity | Verify concurrent submit calls cannot double-submit. | `OPEN` | None | Concurrency test in TASK-10B. |
| **AUTO-009** | `packages/browser-automation` | TASK-08 | Post-click crash recovery & `SUBMISSION_UNCERTAIN` handling (never auto-retried). | P0 | `docs/api.md#L181` | Simulate crash right after submit click. | `OPEN` | None | Verify `SUBMISSION_UNCERTAIN` state & manual reconciliation UI in TASK-10B/D. |
| **AUTO-010** | `packages/browser-automation` | TASK-08 | Playwright & Chromium version pinning (`launch_chromium()` fallback to cached builds). | P2 | `docs/development-plan.md#L256` | Audit Playwright dependency & fallback behavior. | `OPEN` | None | Pin versions & document container build in TASK-10B/F. |

---

## 5. Integration Hub & Response Intelligence (`INTEG`)

| Issue ID | Affected Service | Milestone | Problem Description | Priority | Evidence | Reproduction / Root Cause | Status | Dependencies | Remediation / Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **INTEG-001** | `packages/integrations`, `integrations` | TASK-09A | Google OAuth live authorization & Calendar scope verification. | P1 | `docs/development-plan.md#L257` | Gmail verified; Calendar OAuth awaiting manual consent. | `BLOCKED` | User OAuth consent | Verify end-to-end in TASK-10C with user consent. |
| **INTEG-002** | `packages/integrations`, `integrations` | TASK-09A | Microsoft OAuth live authorization & Calendar scope verification. | P1 | `docs/development-plan.md#L257` | Outlook Mail verified; Calendar OAuth awaiting manual consent. | `BLOCKED` | User OAuth consent | Verify end-to-end in TASK-10C with user consent. |
| **INTEG-003** | `integrations`, `workers` | TASK-09A | Gmail initial & incremental (`history_id`) sync reliability & edge cases. | P2 | Verified once in 09A | Audit history-ID expiry fallback & rate-limit backoff in TASK-10C. | `OPEN` | None | Regression + live check in TASK-10C. |
| **INTEG-004** | `integrations`, `workers` | TASK-09A | Outlook initial & incremental (`delta_link`) sync reliability & expired cursor handling. | P2 | `test_outlook_delta_sync_and_expired_cursor` passes | Verify live resync & error handling in TASK-10C. | `OPEN` | None | Verify in TASK-10C. |
| **INTEG-005** | `integrations` | TASK-09A | Refresh-token persistence, rotation, and Fernet (`v1`) key hygiene. | P1 | Security-critical | Audit token encryption/rotation & key fallback. | `OPEN` | None | Verify in TASK-10C/F. |
| **INTEG-006** | `integrations` | TASK-09A | Cursor expiry & full-window resynchronization without duplicate messages. | P2 | `uq_recruit_msg_dedup` | Verify idempotency on full resync in TASK-10C. | `OPEN` | None | Verify in TASK-10C. |
| **INTEG-007** | `integrations` | TASK-09A | Disconnect, provider token revocation, and clean reauthorization flow. | P1 | User lifecycle | Test disconnect -> reconnect in TASK-10C/D. | `OPEN` | None | Verify in TASK-10C. |
| **INTEG-008** | `response_intelligence` | TASK-09A | Recruitment email classification accuracy (`macro_f1`) & edge-case threads. | P2 | `test_classifier_benchmark_precision_recall_macro_f1` passes | Expand benchmark set & review queue in TASK-10C. | `OPEN` | None | Verify in TASK-10C. |
| **INTEG-009** | `response_intelligence` | TASK-09A | Application correlation & manual candidate correction flow. | P2 | Correlation linking | Test manual relink/unreview in TASK-10C/D. | `OPEN` | None | Verify in TASK-10C. |
| **INTEG-010** | `integrations`, `docs` | TASK-09A | Google Workspace API data-use compliance & Limited Use audit (no unrelated mail AI training/leakage). | P0 | Compliance | Audit scopes, data retention, and prompt sanitization. | `OPEN` | None | Formal compliance audit in TASK-10C/F. |
| **INTEG-011** | `packages/ai`, `integrations` | TASK-09A/C | External AI-provider data-processing review (ensure unrelated private mailbox content is never sent to LLMs). | P0 | Privacy/Security | Audit all `AIGateway` callers for data minimization & `wrap_untrusted_text`. | `OPEN` | None | Audit & add guardrails in TASK-10C/F. |
| **INTEG-012** | `packages/mcp-tools` | TASK-09A..D | MCP authentication, transport security, and strict `clerk_id` tenant isolation across all 30+ tools. | P0 | Security-critical | Audit `server.py` & `tools.py` for missing tenant checks. | `OPEN` | None | Full MCP IDOR & auth audit in TASK-10C/F. |

---

## 6. Application Tracker, Interviews & Calendar (`TRACK` / `CAL`)

| Issue ID | Affected Service | Milestone | Problem Description | Priority | Evidence | Reproduction / Root Cause | Status | Dependencies | Remediation / Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **CAL-001** | `calendar`, `integrations` | TASK-09B | Google Calendar incremental authorization & live event sync. | P1 | Pending user OAuth consent | Cannot test live external calendar until user grants consent. | `BLOCKED` | INTEG-001 | Verify in TASK-10C. |
| **CAL-002** | `calendar`, `integrations` | TASK-09B | Outlook Calendar incremental authorization & live event sync. | P1 | Pending user OAuth consent | Cannot test live external calendar until user grants consent. | `BLOCKED` | INTEG-002 | Verify in TASK-10C. |
| **CAL-003** | `calendar` | TASK-09B | Managed HiristAI secondary calendar creation & external event ID tracking. | P2 | Mocked adapter tests only | Verify against live Google/Outlook sandbox calendars in TASK-10C. | `OPEN` | CAL-001/002 | Verify in TASK-10C. |
| **CAL-004** | `calendar` | TASK-09B | External event synchronization, duplicate event prevention, and conflict handling. | P2 | `test_calendar_adapters_sync_token_delta_and_approval_gate` passes | Verify concurrent sync & conflict resolution in TASK-10C. | `OPEN` | None | Verify in TASK-10C. |
| **CAL-005** | `calendar`, `interviews` | TASK-09B | Timezone conversion, DST boundaries, rescheduling, and cancellation propagation. | P1 | `original_timezone` + UTC storage | Test DST edge cases & reschedule -> reminder update in TASK-10C. | `OPEN` | None | Verify in TASK-10C. |
| **CAL-006** | `calendar`, `interviews` | TASK-09B | Internal calendar & `.ics` export functionality without OAuth connected. | P2 | `test_interviews_assessments_calendar_and_ics_roundtrip` passes | Verify browser UI flow without OAuth in TASK-10C/D. | `OPEN` | None | Verify in TASK-10C/D. |
| **CAL-007** | `calendar` | TASK-09B | Candidate-approved external calendar write gate (never auto-mutates external calendar silently). | P1 | `sync_policy="manual"` | Verify approval gate across API & MCP in TASK-10C. | `OPEN` | None | Verify in TASK-10C. |
| **TRACK-001** | `tracking`, `response_intelligence` | TASK-09B | Email response -> recruitment outcome stage transitions & interview/assessment auto-creation. | P1 | `test_response_intelligence_consume_linked_response_idempotent` passes | Verify full live pipeline in TASK-10C. | `OPEN` | None | Verify in TASK-10C. |

---

## 7. Notifications, Job Alerts & Follow-ups (`NOTIF`)

| Issue ID | Affected Service | Milestone | Problem Description | Priority | Evidence | Reproduction / Root Cause | Status | Dependencies | Remediation / Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **NOTIF-001** | `job_alerts` | TASK-09C | Job Alert Engine benchmark: 50 jobs × 10 rules = 250 matches, **764 SQL queries, 60.53s** (`0` LLM calls). | P0 | TASK-09C verification output | N+1 per-rule/per-job queries & unbatched commits/lookups. | `REPRODUCED` | None | Batch queries & pre-load `MatchEvaluation`/rules in TASK-10C/E (<2s target). |
| **NOTIF-002** | `notifications` | TASK-09C | Remaining SQL query overhead across notification feed, unread count, and outbox consumer. | P2 | Performance audit | Profile query counts & indexes in TASK-10C/E. | `OPEN` | None | Eliminate N+1 queries in TASK-10C/E. |
| **NOTIF-003** | `notifications`, `web` | TASK-09C | Live authenticated SSE delivery (`/notifications/stream`), multi-tab sync, reconnection & session expiry. | P1 | Browser QA pending | Test real browser SSE, token refresh, and reconnect in TASK-10C/D. | `OPEN` | None | Verify in TASK-10C/D. |
| **NOTIF-004** | `scheduling`, `workers` | TASK-09C | Scheduler concurrency (`SKIP LOCKED`), worker restart recovery, and overdue catch-up. | P1 | Unit tests pass; live multi-worker test needed | Run concurrent worker + restart test in TASK-10C/E. | `OPEN` | None | Verify in TASK-10C/E. |
| **NOTIF-005** | `notifications`, `workers` | TASK-09C | Daily/weekly digest delivery & preference correctness (quiet hours, category toggles). | P2 | Unit tests pass | Verify live Beat digest + preference matrix in TASK-10C. | `OPEN` | None | Verify in TASK-10C. |
| **NOTIF-006** | `followups`, `packages/ai` | TASK-09C | Live AI follow-up generation (`followup_draft:v1`) blocked by invalid Groq key. | P1 | `task-3570` / live synthetic smoke | Fixed via `INFRA-001` `AIGateway.from_env()` fallback; live `followup_draft:v1` generated 324 chars / 515 tokens. | `VERIFIED` | None | Verified live with synthetic context. |
| **NOTIF-007** | `notifications` | TASK-09C | Live Resend email delivery verification (`RESEND_API_KEY` + `NOTIFICATION_FROM_EMAIL` unconfigured). | P2 | `docs/development-plan.md#L258` | `LocalCaptureEmailAdapter` active locally. | `BLOCKED` | User Resend key | Verify live delivery if Resend credentials provided, else document staging gate. |
| **NOTIF-008** | `web` (`notifications`, `alerts`, `follow-ups`) | TASK-09C | Authenticated browser QA across Notification Center, Job Alerts, and Follow-ups pages. | P2 | Not yet run in Playwright browser | Full browser QA in TASK-10D. | `OPEN` | None | Verify in TASK-10D. |

---

## 8. Career Analytics (`ANA`)

| Issue ID | Affected Service | Milestone | Problem Description | Priority | Evidence | Reproduction / Root Cause | Status | Dependencies | Remediation / Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **ANA-001** | `analytics`, `packages/ai` | TASK-09D | Live Career Insights (`career_insight:v1`) blocked by invalid Groq key. | P1 | Live synthetic smoke | Fixed via `INFRA-001` `AIGateway.from_env()` fallback; live `career_insight:v1` generated 4 insights / 437 tokens. | `VERIFIED` | None | Verified live with synthetic metrics. |
| **ANA-002** | `apps/workers` (`analytics`) | TASK-09D | Live Celery Beat execution of `refresh_active_analytics` & cache warming not yet observed in live worker. | P1 | Added in `2ba4c35`; Beat cadence hourly | Trigger/observe live task in running WSL2 worker in TASK-10C. | `OPEN` | INFRA-002 | Verify live task execution in TASK-10C. |
| **ANA-003** | `analytics` | TASK-09D | Analytics cache invalidation on new application, outcome transition, or response link. | P2 | `invalidate_profile_cache` exists; verify all mutation hooks | Audit callers of `invalidate_profile_cache` in TASK-10C. | `OPEN` | None | Wire invalidation hooks where missing in TASK-10C. |
| **ANA-004** | `analytics` | TASK-09D | Historical data inclusion, metric accuracy, and Dashboard/Analytics/CSV/MCP consistency on larger datasets. | P2 | Verified on synthetic 5-app bundle | Test larger multi-month dataset parity across endpoints, CSV, and MCP in TASK-10C. | `OPEN` | None | Parity test in TASK-10C. |
| **ANA-005** | `analytics`, `packages/database` | TASK-09D | PostgreSQL analytical query latency & index coverage at ~10k user scale. | P2 | SQLite benchmark only (`<250ms`) | Run `EXPLAIN ANALYZE` on Postgres in TASK-10E. | `OPEN` | None | Verify indexes & P95 <300ms in TASK-10E. |
| **ANA-006** | `web` (`/analytics`, `/dashboard`) | TASK-09D | Authenticated browser verification of ECharts rendering, responsive layouts, and 16-route grouped `CandidateNav`. | P1 | `next build` passed; live browser QA pending | Run Playwright authenticated browser audit in TASK-10D. | `OPEN` | None | Full browser QA in TASK-10D. |
| **ANA-DEFER-01** | `analytics` | TASK-09D | DuckDB embedded OLAP deferred in favor of indexed PostgreSQL + Redis TTL cache. | N/A | `docs/architecture.md` | Intentional architectural decision (not a defect). | `DEFERRED` | None | Revisit only if P95 > 300ms at >100k rows/candidate. |
| **NOTIF-DEFER-01** | `notifications` | TASK-09C | Novu (`novuhq/novu`) & Apprise excluded in favor of modular domain tables + `EmailDeliveryAdapter`. | N/A | `docs/architecture.md` | Intentional architectural decision (not a defect). | `DEFERRED` | None | Do not re-introduce MongoDB/BullMQ. |

---

## 9. Platform-Wide Testing, Security & Production Readiness (`PLAT`)

| Issue ID | Affected Service | Milestone | Problem Description | Priority | Evidence | Reproduction / Root Cause | Status | Dependencies | Remediation / Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **PLAT-001** | `apps/api/src/modules/user/tests` | TASK-01/02 | 15 `user` module test setup errors + `/health` & `/ready` 401 bug. | P0 | `task-3518` | Fixed `conftest.py` (`pgvector/pgvector:pg17`), `test_migrations.py` (`search_path`), and moved `/health` & `/ready` before `resumes_router` in `main.py`. | `FIX_IN_PROGRESS` | None | 18/19 `user` tests now pass; 1 remaining failure split to `DB-001` (`AutogenerateDiffsDetected`). |
| **DB-001** | `packages/database` (Alembic) | TASK-10A | `alembic check` (`AutogenerateDiffsDetected`) detects schema drift between ORM models and migrations `0001..0010` (missing indexes / `nullable` diffs on `outbox_events`, `recommendations`, `recruitment_messages`, `response_classifications`). | P1 | `task-3518` (`test_migrations.py`) | `test_packaged_history_preserves_existing_revision` failed on `command.check(config)`. | `REPRODUCED` | None | Generate/apply clean reconciliation migration in TASK-10B/E after verifying Neon schema. |
| **PLAT-002** | Whole repo | TASK-10A | Complete repository regression baseline across all modules, gateway, packages, and browser fixtures. | P0 | `task-3534`, `task-3496`, `task-3537`, `task-3557`, `task-3556` | Executed full baseline across all suites. | `VERIFIED` | None | Recorded exact counts in TASK-10A report. |
| **PLAT-003** | `apps/web` | TASK-10D | Authenticated browser testing across all 16+ candidate routes & end-to-end candidate journey. | P1 | Not yet run post-TASK-09D | Playwright/browser E2E audit in TASK-10D. | `OPEN` | None | Zero console/500/layout defects across desktop & mobile. |
| **PLAT-004** | Whole repo | TASK-10A/F | Dependency security (`pip-audit` + `npm audit`) & secret exposure audit across Git history/files. | P0 | `task-3428`, `task-3571`, `npm audit` | 0 CVEs in `pip-audit` (Windows & WSL2), 0 vulns in `npm audit`, 0 leaked secrets in tracked files. | `VERIFIED` | None | Re-verify in CI/CD during TASK-10F. |
| **PLAT-005** | `apps/api`, `packages/mcp-tools` | TASK-10F | Cross-tenant IDOR, prompt injection, and SSRF penetration verification. | P0 | Partial per-module checks | Comprehensive security suite in TASK-10F. | `OPEN` | None | Negative tests for every tenant-scoped endpoint & MCP tool. |
| **PLAT-006** | `apps/api`, `packages/database` | TASK-10F | Data retention, GDPR/user deletion cascade, backup & restoration runbook. | P1 | Not yet formalized | Audit cascades & Neon backup/restore in TASK-10F. | `OPEN` | None | Documented & tested retention/deletion rules. |
| **PLAT-007** | `apps/api`, `api-gateway`, `workers` | TASK-10F | Structured observability (correlation IDs, metrics, error tracking, readiness probes). | P1 | Partial `x-request-id` | Standardize telemetry & health checks in TASK-10F. | `OPEN` | None | End-to-end request tracing verified. |
| **PLAT-008** | `.github/workflows` | TASK-10F | CI/CD quality gates (Python lint/pytest, Gateway Vitest/tsc, Web lint/tsc/build, dependency audits). | P1 | Inspect existing workflows | Establish/verify CI checks in TASK-10F. | `OPEN` | PLAT-002 | Automated PR/main gates passing. |
| **PLAT-009** | Whole platform | TASK-10E | Production capacity testing for ~10,000 registered users (~1,000 DAU, ~150 peak concurrent requests/min). | P1 | Pending load test | Load & queue saturation testing in TASK-10E. | `OPEN` | None | Verified P95 SLAs & DB pool headroom. |
