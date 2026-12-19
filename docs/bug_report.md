# HiristAI — Bug Report: Flows, Bugs & Vulnerabilities

> **Purpose:** Consolidated list of flows, bugs, and vulnerabilities that must be fixed before production release.
> **Scope:** Entire monorepo (apps, packages, infrastructure, docs).
> **Baseline:** Current working tree as of 2026-12-15.
> **Severity Taxonomy:** P0 = Critical (security/data loss/production blocker), P1 = High (reliability/compliance), P2 = Medium (scalability/polish), P3 = Low (enhancement).
> **Status Taxonomy:** OPEN | INVESTIGATING | REPRODUCED | FIX_IN_PROGRESS | FIXED | VERIFIED | BLOCKED | DEFERRED | NOT_APPLICABLE.

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Critical Security Vulnerabilities (P0)](#2-critical-security-vulnerabilities-p0)
3. [High-Priority Bugs (P1)](#3-high-priority-bugs-p1)
4. [Medium-Priority Bugs (P2)](#4-medium-priority-bugs-p2)
5. [Low-Priority / Polish (P3)](#5-low-priority--polish-p3)
6. [Deferred / Intentional Design Decisions](#6-deferred--intentional-design-decisions)
7. [Cross-Cutting Flows Requiring Verification](#7-cross-cutting-flows-requiring-verification)
8. [Recommended Fix Order](#8-recommended-fix-order)
9. [Appendix: Source References](#9-appendix-source-references)

---

## 1. Executive Summary

HiristAI is a modular-monolith autonomous job-hunting platform with ~16 implemented API modules, Celery workers, a Next.js frontend, an Express API Gateway, and shared Python/TypeScript packages. The codebase is functionally complete for the beta core (job discovery, matching, resumes, application preparation) but has **7 P0 security/reliability findings** and **multiple P1/P2 production gaps** that must be remediated before production deployment.

**Summary counts:**
- P0 (Critical): 7 findings
- P1 (High): 14 findings
- P2 (Medium): 20 findings
- P3 (Low): 5 findings
- Deferred: 2 findings

**Top 3 blockers to production:**
1. No live ATS/employer portal verification (browser automation tested only on local fixtures)
2. SSRF / DNS rebinding bypass in outbound URL validation
3. Alembic schema drift between ORM models and migrations

---

## 2. Critical Security Vulnerabilities (P0)

These must be fixed before any production deployment. Exploitation could lead to data exposure, unauthorized access, or system compromise.

### 2.1 DNS Rebinding Bypasses Outbound URL Checks

| Field | Value |
|-------|-------|
| **Issue ID** | SEC-001 |
| **Severity** | P0 / Critical |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/job_search/security.py:91-97`; `packages/browser-automation/src/hirest_browser/execution_policy.py:48-62` |
| **Affected Flow** | Job source discovery, browser automation navigation to ATS destinations |
| **Description** | The code resolves and validates a hostname, then passes the original hostname to HTTPX or Chromium, which performs a *separate* DNS lookup at connection time. The checked address is not pinned to the connection. An attacker-controlled domain can resolve to a public IP during validation and a private/metadata IP (e.g., `169.254.169.254`) during the actual request. |
| **Impact** | Potential exposure of internal HTTP services, cloud metadata endpoints, or internal network resources from the API or browser worker. Exploitation depends on control of a rebinding domain and resolver/network behavior. |
| **Root Cause** | TOCTOU between DNS validation and DNS-based connection; no address pinning. |
| **Recommended Fix** | Resolve once, reject every non-public result, and bind the outbound connection to the checked address while preserving TLS hostname verification and the HTTP Host header. Apply equivalent egress restrictions at the network/container layer (egress proxy, security groups, network policies). |
| **References** | `docs/HIRISTAI_AUDIT_REPORT.md` (High finding #1); `docs/hardening/issue-register.md` (PLAT-005) |

---

### 2.2 No Token Path for Job-Administration Routes

| Field | Value |
|-------|-------|
| **Issue ID** | SEC-002 |
| **Severity** | P0 / Critical |
| **Status** | OPEN |
| **Location** | `apps/api-gateway/src/auth/internal-jwt-signer.ts:42-50`; `apps/api/src/modules/job_search/api/admin_routes.py:24-28` |
| **Affected Flow** | Source management, discovery trigger, job verification (admin-only endpoints) |
| **Description** | The gateway's user-token signer emits only the `user:request` scope. The admin dependency requires an `admin`/`operator` role or `admin:jobs` scope, but no route or signer path in the repository issues either claim. |
| **Impact** | All mounted source-management, discovery, and verification endpoints reject every token the gateway can currently mint. Administrative APIs are unreachable through the implemented gateway flow, creating a broken admin experience and potential for insecure workarounds (direct core API calls bypassing the gateway). |
| **Root Cause** | Missing admin identity/scope issuance flow in the JWT signer. |
| **Recommended Fix** | Add a separate, explicitly authorized admin identity/scope issuance flow, restrict it to trusted administrators, and add end-to-end authorization tests for allowed and denied callers. |
| **References** | `docs/HIRISTAI_AUDIT_REPORT.md` (Medium finding: "Provide a token path for job-administration routes") |

---

### 2.3 Browser Automation: Submission Success from Generic Page Text

| Field | Value |
|-------|-------|
| **Issue ID** | SEC-003 |
| **Severity** | P0 / Critical |
| **Status** | OPEN |
| **Location** | `packages/browser-automation/src/hirest_browser/agent/result_verifier.py:199,216` |
| **Affected Flow** | Application submission verification (TASK-08) |
| **Description** | The result verifier treats generic phrases such as "thank you" or "confirmation" anywhere in the page body as success evidence. It can accept unchanged page text and returns success when no LLM verifier is configured. |
| **Impact** | A form that did not actually submit can be recorded as submitted, creating false receipts and misleading application status. Candidates may believe they applied when they did not. |
| **Root Cause** | Heuristic keyword matching without pre/post-click content comparison or receipt-identifier binding. |
| **Recommended Fix** | Require new, post-click evidence tied to the form submission (changed confirmation state, receipt identifier, URL change), compare against pre-click content, and retain an uncertain result (`SUBMISSION_UNCERTAIN`) when evidence is ambiguous. Never auto-retry uncertain submissions. |
| **References** | `docs/HIRISTAI_AUDIT_REPORT.md` (Medium finding); `docs/api.md#L181` |

---

### 2.4 Field-Bound Approval Authorization Not Verified Before Submit

| Field | Value |
|-------|-------|
| **Issue ID** | SEC-004 |
| **Severity** | P0 / Critical |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/applications/` |
| **Affected Flow** | Application approval → submission (TASK-08) |
| **Description** | `approval_hash` verification before submit and document integrity verification (approved `resume_version_id` hash match) are specified but not yet verified with negative security tests. |
| **Impact** | Tampered form values, answers, or document hashes could be submitted without detection, breaking the immutability guarantee of approved application packages. |
| **Root Cause** | Security-critical authorization checks specified in design but negative test coverage not yet implemented. |
| **Recommended Fix** | Add negative security tests: tampered form/answers reject submission; hash mismatch blocks submit; verify `approval_hash` covers profile, job, destination, form schema, field values, answers, and document hashes. |
| **References** | `docs/hardening/issue-register.md` (AUTO-004, AUTO-005) |

---

### 2.5 Duplicate Submission Prevention Not Verified

| Field | Value |
|-------|-------|
| **Issue ID** | SEC-005 |
| **Severity** | P0 / Critical |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/applications/` |
| **Affected Flow** | Application submit endpoint |
| **Description** | `idempotency_key` + `uq_app_profile_job` unique constraint exist but concurrent submit calls have not been tested for double-submission prevention. |
| **Impact** | Concurrent submit requests could create duplicate application records or double-submit to employer portals, corrupting application history and potentially causing duplicate employer receipts. |
| **Root Cause** | Idempotency mechanism designed but concurrency tests not yet written. |
| **Recommended Fix** | Add concurrency test: simultaneous submit calls for the same profile+job must produce exactly one `SUBMITTED` record. Verify `idempotency_key` enforcement at the gateway and service layers. |
| **References** | `docs/hardening/issue-register.md` (AUTO-008) |

---

### 2.6 Browser Automation: SSRF on ATS Destination URLs

| Field | Value |
|-------|-------|
| **Issue ID** | SEC-006 |
| **Severity** | P0 / Critical |
| **Status** | OPEN |
| **Location** | `packages/browser-automation/src/hirest_browser/execution_policy.py`; Playwright request interception |
| **Affected Flow** | Browser automation navigation to employer/ATS application URLs |
| **Description** | Playwright navigates to provider-supplied `apply_url` values. It is unclear whether `validate_outbound_url` is applied to Playwright navigation requests or whether request interception blocks private/loopback/metadata IPs. |
| **Impact** | A malicious or compromised job listing could direct the browser worker to internal services, metadata endpoints, or private network resources. |
| **Recommended Fix** | Audit `validate_outbound_url` + Playwright request interception. Add negative SSRF test: navigation to `http://169.254.169.254`, `http://localhost`, `http://10.x.x.x`, etc. must be blocked. |
| **References** | `docs/hardening/issue-register.md` (AUTO-007); `docs/HIRISTAI_AUDIT_REPORT.md` |

---

### 2.7 Cross-Tenant IDOR & MCP Tenant Isolation Not Audited

| Field | Value |
|-------|-------|
| **Issue ID** | SEC-007 |
| **Severity** | P0 / Critical |
| **Status** | OPEN |
| **Location** | `packages/mcp-tools/src/hirest_mcp/`; all tenant-scoped API endpoints |
| **Affected Flow** | MCP tool calls, analytics, notifications, job alerts, follow-ups |
| **Description** | MCP tools and API endpoints claim strict `clerk_id` tenant scoping, but no comprehensive cross-tenant IDOR (Insecure Direct Object Reference) audit has been performed across all 30+ MCP tools and all endpoints. |
| **Impact** | Candidate A could access Candidate B's data (applications, resumes, notifications, analytics) by manipulating resource IDs. |
| **Recommended Fix** | Comprehensive security suite: negative tests for every tenant-scoped endpoint and MCP tool. Verify `clerk_id` derived strictly from authenticated JWT, never from request parameters. |
| **References** | `docs/hardening/issue-register.md` (INTEG-012, PLAT-005) |

---

## 3. High-Priority Bugs (P1)

These affect reliability, compliance, or core functionality and should be fixed before production.

### 3.1 Alembic Schema Drift (ORM vs Migrations)

| Field | Value |
|-------|-------|
| **Issue ID** | DB-001 |
| **Severity** | P1 |
| **Status** | REPRODUCED |
| **Location** | `packages/database/src/hiristai_database/migrations/versions/0001-0018`; `packages/database/src/hiristai_database/*.py` |
| **Affected Flow** | Database schema consistency, migrations, deployments |
| **Description** | `alembic check` (`AutogenerateDiffsDetected`) detects schema drift between ORM models and migrations `0001..0010`. Missing indexes and `nullable` diffs on `outbox_events`, `recommendations`, `recruitment_messages`, `response_classifications`. |
| **Impact** | Production deployments may fail or produce inconsistent schemas. Autogenerated migrations will not match the actual model state. |
| **Recommended Fix** | Generate/apply a clean reconciliation migration after verifying the Neon schema. Ensure `test_packaged_history_preserves_existing_revision` passes. |
| **References** | `docs/hardening/issue-register.md` (DB-001); `task-3518` |

---

### 3.2 Per-Source Rate Limit Not Enforced

| Field | Value |
|-------|-------|
| **Issue ID** | JOBS-002 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/job_search/discovery/ingestion.py:237-272`; `packages/database/src/hiristai_database/job_models.py:54` |
| **Affected Flow** | Scheduled job source discovery |
| **Description** | `run_source_discovery` calls the provider directly and never reads `source.rate_limit_rpm`. The field is accepted and stored but has no enforcement in the ingestion path. |
| **Impact** | Repeated source runs can exceed operator-configured rates, causing provider throttling, blocked source accounts, and unstable ingestion. |
| **Recommended Fix** | Enforce a shared per-source limiter across worker and API processes. Make it atomic/distributed so replicas cannot exceed the configured rate collectively. |
| **References** | `docs/HIRISTAI_AUDIT_REPORT.md` (Medium finding); `docs/hardening/issue-register.md` (JOBS-002) |

---

### 3.3 New Jobs Labeled "Verified" Without Availability Check

| Field | Value |
|-------|-------|
| **Issue ID** | JOBS-003 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/job_search/discovery/ingestion.py:196-197` |
| **Affected Flow** | Job ingestion, candidate job detail view |
| **Description** | New jobs are written with `verification_status="verified"` and `last_verified_at=now`, but this path only validates URL format/DNS — it does not request the posting or confirm it is live. |
| **Impact** | Candidates see false verification claims; stale or unavailable listings appear trustworthy. |
| **Recommended Fix** | Create records as unverified with no verification timestamp. Mark verified only after a successful availability check. |
| **References** | `docs/HIRISTAI_AUDIT_REPORT.md` (Medium finding) |

---

### 3.4 Untrusted Application URLs Not Rejected Before Display

| Field | Value |
|-------|-------|
| **Issue ID** | JOBS-004 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/job_search/discovery/ingestion.py:83-85`; `apps/web/components/job-discovery.tsx:90-91,128` |
| **Affected Flow** | Job detail page, candidate clicking apply links |
| **Description** | The posting URL is validated, but the provider-supplied `apply_url` is only canonicalized and persisted. The candidate UI uses that value as an external link without scheme/destination validation. |
| **Impact** | Compromised or malicious listing data can send candidates to arbitrary schemes (javascript:, data:) or deceptive destinations. |
| **Recommended Fix** | Accept only absolute HTTP(S) application URLs without embedded credentials. Reject malformed values and display a safe fallback. Consider showing destination hostname before navigation. |
| **References** | `docs/HIRISTAI_AUDIT_REPORT.md` (Medium finding) |

---

### 3.5 Job-Search Query Cost and Result Offsets Unbounded

| Field | Value |
|-------|-------|
| **Issue ID** | JOBS-005 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/job_search/catalog/queries.py:33,52-57,76,94`; `apps/api/src/modules/job_search/api/candidate_routes.py:66-67` |
| **Affected Flow** | Job search API, candidate feed |
| **Description** | Search runs `ILIKE` contains-style filters (including against full descriptions) and counts the full filtered result set. The result query loads full `Job` ORM rows even though the response uses only summary fields. `page` has no upper bound, enabling deep-offset scans. |
| **Impact** | Authenticated callers can trigger repeated full-catalog scans, expensive counts, and deep-offset scans, driving database latency and resource usage as the catalog grows. |
| **Recommended Fix** | Escape wildcard characters; use indexed full-text/trigram search; select only summary columns; cap or replace offsets with keyset pagination; add database statement timeouts and per-user limits. |
| **References** | `docs/HIRISTAI_AUDIT_REPORT.md` (Medium finding) |

---

### 3.6 Job Alert Engine N+1 Query Problem

| Field | Value |
|-------|-------|
| **Issue ID** | NOTIF-001 |
| **Severity** | P1 |
| **Status** | REPRODUCED |
| **Location** | `apps/api/src/modules/job_alerts/` |
| **Affected Flow** | Job alert evaluation, notification generation |
| **Description** | Benchmark: 50 jobs × 10 rules = 250 matches, but **764 SQL queries, 60.53s** (0 LLM calls). N+1 per-rule/per-job queries and unbatched commits/lookups. |
| **Impact** | Job alert evaluation is extremely slow (60s for 250 matches). At scale, this will time out and overwhelm the database. |
| **Recommended Fix** | Batch queries and pre-load `MatchEvaluation`/rules. Target: <2s for equivalent workload. |
| **References** | `docs/hardening/issue-register.md` (NOTIF-001) |

---

### 3.7 In-Memory Rate Limiter (Not Multi-Instance Safe)

| Field | Value |
|-------|-------|
| **Issue ID** | INFRA-008 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | `apps/api-gateway/` (`rate-limiter-flexible`) |
| **Affected Flow** | API Gateway rate limiting |
| **Description** | Gateway uses an in-memory rate limiter. With more than one gateway process, each instance tracks limits independently, allowing clients to bypass limits by hitting different instances. |
| **Impact** | Rate limiting ineffective in multi-instance production deployments. |
| **Recommended Fix** | Move the limiter to Redis before running more than one gateway process. Verify fail-safe behavior under Redis outage. |
| **References** | `docs/api.md` (Decisions & assumptions #7); `docs/hardening/issue-register.md` (INFRA-008) |

---

### 3.8 Live ATS Verification Missing

| Field | Value |
|-------|-------|
| **Issue ID** | AUTO-001 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | `packages/browser-automation/` |
| **Affected Flow** | Application submission (Chrome extension) |
| **Description** | Controlled local fixtures verified all 16 scenarios, but live external employer portals (Greenhouse, Lever, Ashby, Workday) vary in DOM structure, shadow DOM, and anti-bot controls and were not submitted to in automated tests. |
| **Impact** | Extension may fail on real ATS portals, producing poor candidate experience and unreliable application preparation. |
| **Recommended Fix** | Expand controlled fixture coverage; add safe dry-run checks against real portals (with authorization). |
| **References** | `docs/development-plan.md#L252`; `docs/hardening/issue-register.md` (AUTO-001) |

---

### 3.9 Groq TPM Rate Limits

| Field | Value |
|-------|-------|
| **Issue ID** | INFRA-005 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | `packages/ai/` |
| **Affected Flow** | AI follow-up generation, career insights, matching evaluation |
| **Description** | Groq `on_demand` tier (7,000–8,000 TPM) triggers `RateLimitError` on multi-turn tool loops. |
| **Impact** | AI-generated follow-ups and career insights fail under load. |
| **Recommended Fix** | Configure higher-TPM tiers (or Gemini Flash/Pro with verified tool calling). Monitor `tokens_used`. Add deterministic + secondary provider fallback tests. |
| **References** | `docs/development-plan.md#L253`; `docs/hardening/issue-register.md` (INFRA-005) |

---

### 3.10 Worker Dependency Conflicts (Docling vs LiteLLM)

| Field | Value |
|-------|-------|
| **Issue ID** | INFRA-013 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | `apps/workers/`, `packages/documents/`, `packages/ai/` |
| **Affected Flow** | Resume parsing (Docling), AI generation (LiteLLM) |
| **Description** | WSL2 worker transitive peer conflict: `transformers` requires `huggingface-hub>=2.4.0,<3.0` while `litellm==1.108.25` declares `huggingface-hub<2.0,>=0.34.0`. Docling PDF parsing failed on `huggingface-hub==1.33.0`; upgrading to `2.4.0` fixed Docling (12/12 pass) with pip peer warning. |
| **Impact** | Docling and LiteLLM cannot coexist cleanly in the same worker environment. |
| **Recommended Fix** | Isolate `documents` vs `ai` worker pools or align `docling`/`litellm` versions in TASK-10B/E. |
| **References** | `docs/hardening/issue-register.md` (INFRA-013) |

---

### 3.11 Playwright Browser Binary Pinning

| Field | Value |
|-------|-------|
| **Issue ID** | AUTO-010 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | `packages/browser-automation/` |
| **Affected Flow** | Browser automation worker |
| **Description** | `launch_chromium()` falls back to locally cached `ms-playwright` builds when exact minor revisions differ. Container builds should pin exact Playwright + browser image versions. |
| **Impact** | Inconsistent browser behavior across environments; potential crashes or missing features in production containers. |
| **Recommended Fix** | Pin exact Playwright + browser image versions. Document container build process. |
| **References** | `docs/development-plan.md#L256`; `docs/hardening/issue-register.md` (AUTO-010) |

---

### 3.12 Calendar OAuth Pending User Consent

| Field | Value |
|-------|-------|
| **Issue ID** | INTEG-001 / INTEG-002 |
| **Severity** | P1 |
| **Status** | BLOCKED |
| **Location** | `packages/integrations/`, `apps/api/src/modules/calendar/` |
| **Affected Flow** | Google Calendar / Microsoft Calendar sync |
| **Description** | Gmail and Outlook Mail OAuth, sync, and token refresh are verified live. Google/Microsoft Calendar OAuth routes are wired but awaiting manual user consent on `/settings/integrations`. |
| **Impact** | Calendar integration (interview scheduling, .ics export sync) cannot be end-to-end tested until user grants consent. |
| **Recommended Fix** | Obtain user OAuth consent and verify end-to-end in TASK-10C. |
| **References** | `docs/development-plan.md#L257`; `docs/hardening/issue-register.md` (INTEG-001, INTEG-002, CAL-001, CAL-002) |

---

### 3.13 Live Resend Email Delivery Unconfigured

| Field | Value |
|-------|-------|
| **Issue ID** | NOTIF-007 |
| **Severity** | P1 |
| **Status** | BLOCKED |
| **Location** | `packages/ai/` (email delivery adapter) |
| **Affected Flow** | Notification email delivery |
| **Description** | `LocalCaptureEmailAdapter` and `ResendEmailAdapter` (mocked) are verified. Live Resend delivery requires `RESEND_API_KEY` + `NOTIFICATION_FROM_EMAIL`, which are unconfigured. |
| **Impact** | No live email delivery in production until credentials are provided. |
| **Recommended Fix** | Configure `RESEND_API_KEY` + `NOTIFICATION_FROM_EMAIL` or document staging gate. |
| **References** | `docs/development-plan.md#L258`; `docs/hardening/issue-register.md` (NOTIF-007) |

---

### 3.14 SSE Browser QA Not Yet Run

| Field | Value |
|-------|-------|
| **Issue ID** | NOTIF-003 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/notifications/`, `apps/web/` |
| **Affected Flow** | Real-time notification delivery (`GET /notifications/stream`) |
| **Description** | Authenticated SSE delivery (`Authorization: Bearer`, `X-Accel-Buffering: no`) with 25s polling fallback is implemented but not yet tested in a real browser (multi-tab sync, reconnection, session expiry). |
| **Impact** | Notifications may not arrive reliably in the frontend. |
| **Recommended Fix** | Test real browser SSE, token refresh, and reconnection in TASK-10C/D. |
| **References** | `docs/hardening/issue-register.md` (NOTIF-003) |

---

### 3.15 Scheduler Concurrency / Restart Recovery Not Live-Tested

| Field | Value |
|-------|-------|
| **Issue ID** | NOTIF-004 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/scheduling/`, `apps/workers/` |
| **Affected Flow** | Durable reminders, Celery Beat scheduling |
| **Description** | Scheduler concurrency (`SELECT ... FOR UPDATE SKIP LOCKED`) and worker restart recovery with overdue catch-up are unit-tested but not live-tested with multiple workers. |
| **Impact** | Missed or duplicate reminder delivery after worker restarts. |
| **Recommended Fix** | Run concurrent worker + restart test in TASK-10C/E. |
| **References** | `docs/hardening/issue-register.md` (NOTIF-004) |

---

### 3.16 Analytics Cache Invalidation Incomplete

| Field | Value |
|-------|-------|
| **Issue ID** | ANA-003 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/analytics/` |
| **Affected Flow** | Analytics data freshness |
| **Description** | `invalidate_profile_cache` exists but not all mutation hooks (new application, outcome transition, response link) call it. |
| **Impact** | Stale analytics data shown to users after mutations. |
| **Recommended Fix** | Audit callers of `invalidate_profile_cache` and wire missing hooks. |
| **References** | `docs/hardening/issue-register.md` (ANA-003) |

---

### 3.17 CI/CD Pipelines Not Yet Established

| Field | Value |
|-------|-------|
| **Issue ID** | PLAT-008 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | `.github/workflows/` |
| **Affected Flow** | Pull request validation, deployment |
| **Description** | CI/CD quality gates (Python lint/pytest, Gateway Vitest/tsc, Web lint/tsc/build, dependency audits) not yet configured in GitHub Actions. |
| **Impact** | No automated gating on PRs; unreliability risk in production deployments. |
| **Recommended Fix** | Establish/verify CI checks in TASK-10F. |
| **References** | `docs/hardening/issue-register.md` (PLAT-008) |

---

### 3.18 Observability Not Integrated

| Field | Value |
|-------|-------|
| **Issue ID** | PLAT-007 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | `apps/api/`, `api-gateway/`, `workers/` |
| **Affected Flow** | Request tracing, error tracking, monitoring |
| **Description** | Partial `x-request-id` correlation IDs exist but Sentry + OpenTelemetry integration, structured metrics, and end-to-end request tracing are not yet standardized. |
| **Impact** | Cannot diagnose production failures across service boundaries. |
| **Recommended Fix** | Standardize telemetry and health checks. Verify end-to-end request tracing. |
| **References** | `docs/hardening/issue-register.md` (PLAT-007) |

---

### 3.19 Data Retention / GDPR Deletion Not Formalized

| Field | Value |
|-------|-------|
| **Issue ID** | PLAT-006 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | `apps/api/`, `packages/database/` |
| **Affected Flow** | Account deletion, data retention |
| **Description** | Deletion cascade, backup, and restoration runbook not yet formalized. |
| **Impact** | Cannot guarantee complete user data deletion or reliable backup/restore. |
| **Recommended Fix** | Audit cascades and Neon backup/restore. Document and test retention/deletion rules. |
| **References** | `docs/hardening/issue-register.md` (PLAT-006) |

---

### 3.20 Load Testing Not Performed

| Field | Value |
|-------|-------|
| **Issue ID** | PLAT-009 |
| **Severity** | P1 |
| **Status** | OPEN |
| **Location** | Whole platform |
| **Affected Flow** | Production capacity |
| **Description** | Target is ~10,000 registered users (~1,000 DAU, ~150 peak concurrent HTTP/SSE users). Load and queue saturation testing not yet performed. |
| **Impact** | Unknown production capacity; potential SLA violations under load. |
| **Recommended Fix** | Load & queue saturation testing in TASK-10E. Verify P95 SLAs and DB pool headroom. |
| **References** | `docs/hardening/issue-register.md` (PLAT-009) |

---

## 4. Medium-Priority Bugs (P2)

These affect scalability, polish, or edge cases and should be addressed in the first post-beta release cycle.

### 4.1 Structural Debt — Module Layering Not Enforced

| Field | Value |
|-------|-------|
| **Issue ID** | TECH-001 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/user/`, `apps/api/src/modules/jobs/`, `apps/api/src/core/` |
| **Description** | `auth.py`, `config.py` live inside `modules/user/`; `security.py` lives inside `modules/jobs/`. Empty placeholder dirs exist at `apps/api/src/{config,core,middlewares}` and `apps/api/src/modules/user/{controllers,routes,services}`. `routes.py` contains inline orchestration/SQL queries. |
| **Impact** | Violates the mandatory module blueprint (`router.py` → `service.py` → `repository.py`). Makes future module extraction harder. |
| **Recommended Fix** | Move platform code to `apps/api/src/core/`. Split routes into clean layers. Remove empty folders. |
| **References** | `docs/code-standards.md` (Section 9); `docs/context.md` (Section 9) |

---

### 4.2 `sys.path` Hack in Workers

| Field | Value |
|-------|-------|
| **Issue ID** | TECH-002 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/workers/src/hirest_workers/tasks/jobs.py` |
| **Description** | Uses `sys.path.insert` to import `apps/api/src/modules/jobs/ingestion.py`. |
| **Impact** | Fragile imports; breaks with `uv` workspace editable dependencies; not portable across environments. |
| **Recommended Fix** | Replace with editable `uv` workspace dependency. |
| **References** | `docs/code-standards.md` (Section 4.1); `docs/context.md` (Section 9) |

---

### 4.3 Environment Parity Between Windows and WSL2

| Field | Value |
|-------|-------|
| **Issue ID** | INFRA-002 |
| **Severity** | P2 |
| **Status** | INVESTIGATING |
| **Location** | `apps/api/.venv`, `WSL2 /root/.venvs/hirist-workers` |
| **Description** | Environment parity and editable package consistency between Windows `apps/api/.venv` and WSL2 worker venv not verified. |
| **Impact** | Inconsistent behavior across developer environments; "works on my machine" issues. |
| **Recommended Fix** | Document reproducible setup; verify matching editable package versions without `sys.path` hacks. |
| **References** | `docs/hardening/issue-register.md` (INFRA-002) |

---

### 4.4 Neon PostgreSQL DNS/SSL/TLS Pooling

| Field | Value |
|-------|-------|
| **Issue ID** | INFRA-007 |
| **Severity** | P2 |
| **Status** | INVESTIGATING |
| **Location** | `packages/database/src/hiristai_database/engine.py` |
| **Description** | Windows & WSL2 Neon PostgreSQL DNS resolution, SSL/TLS pooling, and transient timeout recovery not audited. |
| **Impact** | Connection failures under network instability; no bounded retries or explicit timeouts. |
| **Recommended Fix** | Inspect pool config, `connect_args`, timeouts, and `psycopg` driver consistency. Add bounded retries + explicit connect/statement timeouts. |
| **References** | `docs/hardening/issue-register.md` (INFRA-007) |

---

### 4.5 Windows Pytest Hangs

| Field | Value |
|-------|-------|
| **Issue ID** | INFRA-010 |
| **Severity** | P2 |
| **Status** | REPRODUCED |
| **Location** | `apps/api/tests/` |
| **Description** | Pytest `TestClient` + `anyio` hangs inside Windows sandbox; unclosed resources. |
| **Impact** | Tests unreliable on Windows; CI may hang. |
| **Recommended Fix** | Add bounded pytest timeout and clean fixture teardown. Document Windows execution requirements. |
| **References** | `docs/hardening/issue-register.md` (INFRA-010) |

---

### 4.6 Job Freshness / Expiration Not Audited

| Field | Value |
|-------|-------|
| **Issue ID** | JOBS-003 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/job_search/` |
| **Description** | Job freshness, expiration marking, and stale listing suppression not audited. `Job.status` / `last_seen_at` logic not verified. |
| **Impact** | Expired jobs may remain visible; stale listings not suppressed. |
| **Recommended Fix** | Audit expiration task and query filters in TASK-10B. |
| **References** | `docs/hardening/issue-register.md` (JOBS-003) |

---

### 4.7 Concurrent Job Ingestion Deduplication Not Verified

| Field | Value |
|-------|-------|
| **Issue ID** | JOBS-004 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/job_search/` |
| **Description** | `Job.fingerprint` / `canonical_url` dedup under parallel discovery workers not audited. Upsert race handling not verified. |
| **Impact** | Duplicate job records under concurrent ingestion. |
| **Recommended Fix** | Verify idempotency and `IntegrityError` recovery in TASK-10B. |
| **References** | `docs/hardening/issue-register.md` (JOBS-004) |

---

### 4.8 Ghost-Risk Classification Accuracy Not Verified

| Field | Value |
|-------|-------|
| **Issue ID** | JOBS-005 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/job_search/` |
| **Description** | `Job.ghost_risk_score` heuristic signals and verification schedule not audited. |
| **Impact** | Inaccurate ghost-risk signals may mislead candidates about job legitimacy. |
| **Recommended Fix** | Verify heuristic signals and verification schedule in TASK-10B. |
| **References** | `docs/hardening/issue-register.md` (JOBS-005) |

---

### 4.9 Matching Quality Benchmark Missing

| Field | Value |
|-------|-------|
| **Issue ID** | MATCH-001 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/matching/` |
| **Description** | Candidate matching quality tested only on small synthetic dataset. No labeled benchmark fixtures. |
| **Impact** | Matching precision/ranking quality unknown at production scale. |
| **Recommended Fix** | Expand labeled benchmark fixtures in TASK-10B. Run precision/ranking benchmark. |
| **References** | `docs/hardening/issue-register.md` (MATCH-001) |

---

### 4.10 pgvector Latency at Scale Not Benchmarked

| Field | Value |
|-------|-------|
| **Issue ID** | MATCH-002 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `packages/database/`, `apps/api/src/modules/matching/` |
| **Description** | `pgvector` and hybrid retrieval latency at ~10k user / 50k job scale not benchmarked. |
| **Impact** | Semantic search may be slow at scale. |
| **Recommended Fix** | Benchmark `EXPLAIN ANALYZE` on Neon/Postgres in TASK-10E. Verify HNSW/IVFFlat index usage. |
| **References** | `docs/hardening/issue-register.md` (MATCH-002) |

---

### 4.11 Document Length/Section Discrepancy

| Field | Value |
|-------|-------|
| **Issue ID** | DOCS-001 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `packages/documents/`, `packages/resume-renderer/` |
| **Description** | Historical discrepancy between original parsed resume length and exported artifact length. |
| **Impact** | Exported resumes may differ from parsed originals, losing content. |
| **Recommended Fix** | Compare input/parsed/exported token & section counts. Add regression test. |
| **References** | `docs/hardening/issue-register.md` (DOCS-001) |

---

### 4.12 Resume Export Completeness Not Verified

| Field | Value |
|-------|-------|
| **Issue ID** | DOCS-002 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `packages/resume-renderer/` |
| **Description** | Approved content completeness in PDF and DOCX exports not verified. |
| **Impact** | Exported documents may be missing sections or bullets. |
| **Recommended Fix** | Verify all approved sections/bullets render in PDF & DOCX outputs. |
| **References** | `docs/hardening/issue-register.md` (DOCS-002) |

---

### 4.13 S3/R2 Read Error Retry Missing

| Field | Value |
|-------|-------|
| **Issue ID** | DOCS-003 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/core/storage.py` |
| **Description** | Transient S3/R2 read errors during document download/render not handled with retries. |
| **Impact** | Document download failures under transient storage issues. |
| **Recommended Fix** | Add bounded retries on boto3 reads. |
| **References** | `docs/hardening/issue-register.md` (DOCS-003) |

---

### 4.14 Local Artifact Fallback Not Shared Across Processes

| Field | Value |
|-------|-------|
| **Issue ID** | DOCS-004 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `.gitignore#L40`; `apps/api/`, `apps/workers/` |
| **Description** | Local `.local_artifacts/` fallback behavior is not shared across separate API and WSL2 worker processes/containers. |
| **Impact** | Documents written by API may not be readable by workers (and vice versa) in distributed deployments. |
| **Recommended Fix** | Ensure S3/R2 is primary storage with clear warning when local fallback is used. |
| **References** | `docs/hardening/issue-register.md` (DOCS-004) |

---

### 4.15 Artifact Ownership / IDOR Not Verified

| Field | Value |
|-------|-------|
| **Issue ID** | DOCS-005 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/resumes/` |
| **Description** | Artifact ownership, pre-signed/authenticated download isolation, and integrity checksums not verified. Cross-tenant access may not return 404/403. |
| **Impact** | Candidate A could download Candidate B's resume artifacts. |
| **Recommended Fix** | Regression test: cross-tenant access returns 404/403. |
| **References** | `docs/hardening/issue-register.md` (DOCS-005) |

---

### 4.16 Artifact Deletion / Retention Not Verified

| Field | Value |
|-------|-------|
| **Issue ID** | DOCS-006 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/resumes/` |
| **Description** | S3 object + DB cleanup on resume delete not verified. |
| **Impact** | Orphaned storage objects; incomplete data deletion. |
| **Recommended Fix** | Verify S3 object + DB cleanup on resume delete. |
| **References** | `docs/hardening/issue-register.md` (DOCS-006) |

---

### 4.17 Resume Template Rendering Not Verified

| Field | Value |
|-------|-------|
| **Issue ID** | DOCS-007 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `packages/resume-renderer/` |
| **Description** | Template rendering correctness across all supported templates (`onyx`, etc.) not verified with edge-case characters/long CVs. |
| **Impact** | Broken or malformed PDF/DOCX output for certain templates/content. |
| **Recommended Fix** | Render all templates with edge-case fixtures. |
| **References** | `docs/hardening/issue-register.md` (DOCS-007) |

---

### 4.18 Resume Editor Autosave / Versioning UX Not Tested

| Field | Value |
|-------|-------|
| **Issue ID** | DOCS-008 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/web/`, `apps/api/src/modules/resumes/` |
| **Description** | Edit → autosave → restore version flow not tested in browser. |
| **Impact** | Data loss or poor UX in resume editor. |
| **Recommended Fix** | Test in browser (TASK-10B/D). |
| **References** | `docs/hardening/issue-register.md` (DOCS-008) |

---

### 4.19 Docling Parsing Accuracy on Complex Layouts

| Field | Value |
|-------|-------|
| **Issue ID** | DOCS-009 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `packages/documents/` |
| **Description** | Docling parsing accuracy across multi-column, table, and scanned/complex PDF layouts not benchmarked. |
| **Impact** | Poor resume parsing for complex layouts, affecting matching and tailoring quality. |
| **Recommended Fix** | Test representative layout fixtures in TASK-10B. |
| **References** | `docs/hardening/issue-register.md` (DOCS-009) |

---

### 4.20 Browser Worker Concurrency / Memory Limits

| Field | Value |
|-------|-------|
| **Issue ID** | AUTO-002 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/workers/` (browser queue) |
| **Description** | Browser worker concurrency, memory/CPU limits, and Chromium process cleanup not audited. |
| **Impact** | Browser process leaks, OOM crashes under concurrent application preparation. |
| **Recommended Fix** | Bounded concurrency + guaranteed `browser.close()`. |
| **References** | `docs/hardening/issue-register.md` (AUTO-002) |

---

### 4.21 AIHawk Token Efficiency

| Field | Value |
|-------|-------|
| **Issue ID** | AUTO-003 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `packages/browser-automation/` |
| **Description** | Earlier live run used ~22,691 tokens in ~80.2s. Prompt/DOM snapshot bloat in multi-step runs. |
| **Impact** | High AI cost and latency for application preparation. |
| **Recommended Fix** | Prune DOM context; tighten `AgentBudget`. |
| **References** | `docs/hardening/issue-register.md` (AUTO-003) |

---

### 4.22 Multi-Step Form Inspection Limitations

| Field | Value |
|-------|-------|
| **Issue ID** | AUTO-006 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `packages/browser-automation/` |
| **Description** | Preparation pauses at `MANUAL_ACTION_REQUIRED` when discovering later steps requires transmitting candidate data (Next/Continue autosave forms). |
| **Impact** | Some multi-step forms cannot be fully prepared automatically. |
| **Recommended Fix** | Verify safe escalation state and clear user messaging. |
| **References** | `docs/development-plan.md#L255`; `docs/hardening/issue-register.md` (AUTO-006) |

---

### 4.23 Post-Crash Recovery / SUBMISSION_UNCERTAIN

| Field | Value |
|-------|-------|
| **Issue ID** | AUTO-009 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `packages/browser-automation/`, `apps/api/src/modules/applications/` |
| **Description** | Simulate crash right after submit click. `SUBMISSION_UNCERTAIN` handling (never auto-retried) not verified with manual reconciliation UI. |
| **Impact** | Uncertain submission states may not be recoverable by candidates. |
| **Recommended Fix** | Verify `SUBMISSION_UNCERTAIN` state and manual reconciliation UI. |
| **References** | `docs/api.md#L181`; `docs/hardening/issue-register.md` (AUTO-009) |

---

### 4.24 Gmail/Outlook Sync Reliability Edge Cases

| Field | Value |
|-------|-------|
| **Issue ID** | INTEG-003 / INTEG-004 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `packages/integrations/`, `apps/workers/` |
| **Description** | Gmail `history_id` expiry fallback and Outlook `delta_link` expired cursor handling need live regression testing. |
| **Impact** | Incremental email sync may miss messages or duplicate them after cursor expiry. |
| **Recommended Fix** | Regression + live check in TASK-10C. |
| **References** | `docs/hardening/issue-register.md` (INTEG-003, INTEG-004) |

---

### 4.25 Refresh-Token Persistence / Rotation / Fernet Key Hygiene

| Field | Value |
|-------|-------|
| **Issue ID** | INTEG-005 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `packages/integrations/` |
| **Description** | Token encryption/rotation and Fernet `v1` key fallback not audited. |
| **Impact** | Token leakage or key rotation failures could compromise email integration credentials. |
| **Recommended Fix** | Verify in TASK-10C/F. |
| **References** | `docs/hardening/issue-register.md` (INTEG-005) |

---

### 4.26 Cursor Expiry / Full Resync Deduplication

| Field | Value |
|-------|-------|
| **Issue ID** | INTEG-006 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `packages/integrations/` |
| **Description** | Full-window resynchronization may produce duplicate messages without dedup (`uq_recruit_msg_dedup`). |
| **Impact** | Duplicate recruitment messages in the inbox. |
| **Recommended Fix** | Verify idempotency on full resync in TASK-10C. |
| **References** | `docs/hardening/issue-register.md` (INTEG-006) |

---

### 4.27 Disconnect / Reauthorization Flow

| Field | Value |
|-------|-------|
| **Issue ID** | INTEG-007 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `packages/integrations/` |
| **Description** | Disconnect → provider token revocation → clean reauthorization flow not tested. |
| **Impact** | Users may not be able to cleanly disconnect and reconnect email accounts. |
| **Recommended Fix** | Test disconnect → reconnect in TASK-10C/D. |
| **References** | `docs/hardening/issue-register.md` (INTEG-007) |

---

### 4.28 Email Classification Accuracy Benchmark

| Field | Value |
|-------|-------|
| **Issue ID** | INTEG-008 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/response_intelligence/` |
| **Description** | `macro_f1` passes on current benchmark but edge-case threads not covered. |
| **Impact** | Misclassification of recruitment emails. |
| **Recommended Fix** | Expand benchmark set and review queue in TASK-10C. |
| **References** | `docs/hardening/issue-register.md` (INTEG-008) |

---

### 4.29 Application Correlation Manual Correction

| Field | Value |
|-------|-------|
| **Issue ID** | INTEG-009 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/response_intelligence/` |
| **Description** | Manual relink/unreview flow for response→application correlation not tested. |
| **Impact** | Incorrectly correlated emails cannot be corrected by users. |
| **Recommended Fix** | Test manual relink/unreview in TASK-10C/D. |
| **References** | `docs/hardening/issue-register.md` (INTEG-009) |

---

### 4.30 Google Workspace API Data-Use Compliance

| Field | Value |
|-------|-------|
| **Issue ID** | INTEG-010 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `packages/integrations/`, `docs/` |
| **Description** | Google Workspace API data-use compliance & Limited Use audit (no unrelated mail AI training/leakage) not formally completed. |
| **Impact** | Potential compliance violation with Google Workspace API terms. |
| **Recommended Fix** | Formal compliance audit in TASK-10C/F. |
| **References** | `docs/hardening/issue-register.md` (INTEG-010) |

---

### 4.31 External AI Data-Processing Review

| Field | Value |
|-------|-------|
| **Issue ID** | INTEG-011 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `packages/ai/`, `packages/integrations/` |
| **Description** | Unrelated private mailbox content may be sent to LLMs. Need to audit all `AIGateway` callers for data minimization and `wrap_untrusted_text`. |
| **Impact** | Private email content leaked to external AI providers. |
| **Recommended Fix** | Audit and add guardrails in TASK-10C/F. |
| **References** | `docs/hardening/issue-register.md` (INTEG-011) |

---

### 4.32 Calendar Secondary Calendar Creation / Conflict Handling

| Field | Value |
|-------|-------|
| **Issue ID** | CAL-003 / CAL-004 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/calendar/` |
| **Description** | Managed HiristAI secondary calendar creation and external event ID tracking not verified against live calendars. Duplicate event prevention and conflict handling untested. |
| **Impact** | Duplicate calendar events or sync conflicts. |
| **Recommended Fix** | Verify against live Google/Outlook sandbox calendars in TASK-10C. |
| **References** | `docs/hardening/issue-register.md` (CAL-003, CAL-004) |

---

### 4.33 Timezone / DST / Reschedule Propagation

| Field | Value |
|-------|-------|
| **Issue ID** | CAL-005 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/calendar/`, `apps/api/src/modules/interviews/` |
| **Description** | Timezone conversion, DST boundaries, rescheduling, and cancellation propagation not tested. |
| **Impact** | Interview times may be wrong across DST boundaries; reschedules not propagated. |
| **Recommended Fix** | Test DST edge cases and reschedule → reminder update. |
| **References** | `docs/hardening/issue-register.md` (CAL-005) |

---

### 4.34 .ICS Export Without OAuth

| Field | Value |
|-------|-------|
| **Issue ID** | CAL-006 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/calendar/` |
| **Description** | Internal calendar and `.ics` export/parse verified in mocks but not in browser UI flow without OAuth. |
| **Impact** | Calendar export may not work in frontend without connected OAuth. |
| **Recommended Fix** | Verify browser UI flow without OAuth in TASK-10C/D. |
| **References** | `docs/hardening/issue-register.md` (CAL-006) |

---

### 4.35 External Calendar Write Gate

| Field | Value |
|-------|-------|
| **Issue ID** | CAL-007 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/calendar/`, `packages/mcp-tools/` |
| **Description** | Candidate-approved external calendar write gate (`sync_policy="manual"`) not verified across API and MCP. |
| **Impact** | Calendar could be auto-mutated without user approval. |
| **Recommended Fix** | Verify approval gate across API and MCP in TASK-10C. |
| **References** | `docs/hardening/issue-register.md` (CAL-007) |

---

### 4.36 Email Response → Outcome Stage Transitions

| Field | Value |
|-------|-------|
| **Issue ID** | TRACK-001 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/tracking/`, `apps/api/src/modules/response_intelligence/` |
| **Description** | Full live pipeline from email response to recruitment outcome stage transitions and interview/assessment auto-creation not verified. |
| **Impact** | Application tracking may not auto-update from email responses. |
| **Recommended Fix** | Verify full live pipeline in TASK-10C. |
| **References** | `docs/hardening/issue-register.md` (TRACK-001) |

---

### 4.37 Remaining SQL Query Overhead

| Field | Value |
|-------|-------|
| **Issue ID** | NOTIF-002 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/notifications/` |
| **Description** | N+1 queries across notification feed, unread count, and outbox consumer not fully profiled. |
| **Impact** | Slow notification listing under load. |
| **Recommended Fix** | Profile query counts and indexes in TASK-10C/E. |
| **References** | `docs/hardening/issue-register.md` (NOTIF-002) |

---

### 4.38 Digest Delivery / Preference Correctness

| Field | Value |
|-------|-------|
| **Issue ID** | NOTIF-005 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/notifications/`, `apps/workers/` |
| **Description** | Daily/weekly digest delivery and preference correctness (quiet hours, category toggles) not verified live. |
| **Impact** | Digests may be sent at wrong times or to wrong categories. |
| **Recommended Fix** | Verify live Beat digest + preference matrix in TASK-10C. |
| **References** | `docs/hardening/issue-register.md` (NOTIF-005) |

---

### 4.39 Web Browser QA for Notifications/Alerts/Follow-ups

| Field | Value |
|-------|-------|
| **Issue ID** | NOTIF-008 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/web/` |
| **Description** | Authenticated browser QA across Notification Center, Job Alerts, and Follow-ups pages not run in Playwright. |
| **Impact** | Frontend defects in notification-related pages undetected. |
| **Recommended Fix** | Full browser QA in TASK-10D. |
| **References** | `docs/hardening/issue-register.md` (NOTIF-008) |

---

### 4.40 Analytics Cache Warming Not Live-Observed

| Field | Value |
|-------|-------|
| **Issue ID** | ANA-002 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/workers/` (analytics queue) |
| **Description** | Live Celery Beat execution of `refresh_active_analytics` and cache warming not yet observed in running worker. |
| **Impact** | Analytics cache may not refresh on schedule in production. |
| **Recommended Fix** | Trigger/observe live task in WSL2 worker in TASK-10C. |
| **References** | `docs/hardening/issue-register.md` (ANA-002) |

---

### 4.41 Analytics Query Latency at Scale

| Field | Value |
|-------|-------|
| **Issue ID** | ANA-005 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/api/src/modules/analytics/`, `packages/database/` |
| **Description** | PostgreSQL analytical query latency and index coverage at ~10k user scale not verified (only SQLite benchmarked at <250ms). |
| **Impact** | Slow analytics dashboards at scale. |
| **Recommended Fix** | Run `EXPLAIN ANALYZE` on Postgres in TASK-10E. Verify indexes and P95 <300ms. |
| **References** | `docs/hardening/issue-register.md` (ANA-005) |

---

### 4.42 Analytics Browser QA

| Field | Value |
|-------|-------|
| **Issue ID** | ANA-006 |
| **Severity** | P2 |
| **Status** | OPEN |
| **Location** | `apps/web/` (`/analytics`, `/dashboard`) |
| **Description** | Authenticated browser verification of ECharts rendering, responsive layouts, and 16-route grouped `CandidateNav` not run. |
| **Impact** | Frontend defects in analytics/dashboard pages undetected. |
| **Recommended Fix** | Full browser QA in TASK-10D. |
| **References** | `docs/hardening/issue-register.md` (ANA-006) |

---

## 5. Low-Priority / Polish (P3)

### 5.1 Tracked `.pyc` Files and `dump.rdb`

| Field | Value |
|-------|-------|
| **Issue ID** | INFRA-011 |
| **Severity** | P3 |
| **Status** | VERIFIED |
| **Description** | Tracked `.pyc` files in `__pycache__/` and untracked `dump.rdb` found in `git status`. |
| **Fix** | Added `dump.rdb` to `.gitignore`; committed test fix. |
| **References** | `docs/hardening/issue-register.md` (INFRA-011) |

---

### 5.2 Reproducible Dependency Installation

| Field | Value |
|-------|-------|
| **Issue ID** | INFRA-012 |
| **Severity** | P3 |
| **Status** | OPEN |
| **Description** | Reproducible dependency installation across npm workspaces and Python uv/pip venvs not documented. |
| **Fix** | Audit lockfiles and editable package declarations. Document deterministic install steps. |
| **References** | `docs/hardening/issue-register.md` (INFRA-012) |

---

### 5.3 DuckDB Deferred

| Field | Value |
|-------|-------|
| **Issue ID** | ANA-DEFER-01 |
| **Severity** | N/A |
| **Status** | DEFERRED |
| **Description** | DuckDB embedded OLAP deferred in favor of indexed PostgreSQL + Redis TTL cache. |
| **Notes** | Intentional architectural decision, not a defect. Revisit only if P95 > 300ms at >100k rows/candidate. |
| **References** | `docs/hardening/issue-register.md` (ANA-DEFER-01) |

---

### 5.4 Novu/Apprise Excluded

| Field | Value |
|-------|-------|
| **Issue ID** | NOTIF-DEFER-01 |
| **Severity** | N/A |
| **Status** | DEFERRED |
| **Description** | Novu and Apprise excluded in favor of modular domain tables + `EmailDeliveryAdapter`. |
| **Notes** | Intentional architectural decision, not a defect. Do not re-introduce MongoDB/BullMQ. |
| **References** | `docs/hardening/issue-register.md` (NOTIF-DEFER-01) |

---

## 6. Deferred / Intentional Design Decisions

| Decision | Rationale | Revisit Condition |
|----------|-----------|-------------------|
| DuckDB deferred (PostgreSQL + Redis used instead) | Per-candidate workloads (tens to hundreds of apps) execute in sub-10ms against indexed PostgreSQL | P95 > 300ms at >100k rows/candidate |
| Novu/Apprise excluded | Avoid 80+ unused plugins and MongoDB/BullMQ dependency | N/A (do not re-introduce) |
| In-memory rate limiter (gateway) | Sufficient for 100-user beta single instance | Before multi-gateway deployment |
| Local artifact fallback | Development convenience | S3/R2 must be primary in production |
| Chrome Extension workspace not yet created | Beta focuses on web + API first | Before Module 6 production rollout |

---

## 7. Cross-Cutting Flows Requiring Verification

These are end-to-end flows that span multiple modules and must be verified before production:

| Flow | Modules Involved | Key Risks | Verification Status |
|------|-----------------|-----------|---------------------|
| **Job Discovery → Ingestion → Matching** | Job Sources → Job Ingestion → Matching | Dedup races, rate limit bypass, false "verified" status | Partial (unit tested, not end-to-end) |
| **Candidate Profile → Resume Upload → Tailoring → Approval** | Candidate → Resumes | Parsing accuracy, unsupported claims, export integrity | Partial (unit tested) |
| **Application Draft → Prepare → Approve → Submit → Track** | Applications → Browser Automation → Tracking | Duplicate submit, approval hash bypass, false success | Not verified (security gaps) |
| **Email Sync → Classification → Correlation → Tracking Update** | Integrations → Response Intelligence → Tracking | Duplicate messages, misclassification, missed correlations | Not verified |
| **Calendar Sync → Interview → Reminder → Notification** | Calendar → Interviews → Scheduling → Notifications | DST errors, duplicate events, missed reminders | Not verified |
| **Account Deletion Cascade** | All modules (user data) | Orphaned storage objects, incomplete deletion | Not verified |
| **Analytics → Dashboard → CSV Export → MCP** | Analytics → Web → MCP Tools | Stale cache, formula injection, cross-tenant data | Partially verified (CSV escaping done) |

---

## 8. Recommended Fix Order

### Phase 1: Security Blockers (P0) — Must fix before production

1. **SEC-001:** DNS rebinding / SSRF outbound URL validation
2. **SEC-002:** Admin token path for job-admin routes
3. **SEC-003:** Submission success verification (generic page text)
4. **SEC-004:** Field-bound approval authorization before submit
5. **SEC-005:** Duplicate submission prevention (idempotency)
6. **SEC-006:** Browser SSRF on ATS destination URLs
7. **SEC-007:** Cross-tenant IDOR and MCP tenant isolation audit

### Phase 2: Reliability & Data Integrity (P1) — Fix before beta launch

8. **DB-001:** Alembic schema drift reconciliation migration
9. **JOBS-002:** Per-source rate limit enforcement
10. **JOBS-003:** Job "verified" status without availability check
11. **JOBS-004:** Untrusted `apply_url` rejection
12. **JOBS-005:** Job-search query cost/offset bounding
13. **NOTIF-001:** Job alert N+1 query problem
14. **INFRA-008:** Redis rate limiter (multi-instance)
15. **AUTO-001:** Live ATS verification (controlled fixtures + dry-run)
16. **INFRA-005:** Groq TPM fallback / provider redundancy
17. **INFRA-013:** Docling vs LiteLLM dependency conflict
18. **AUTO-010:** Playwright binary pinning
19. **PLAT-008:** CI/CD pipelines
20. **PLAT-007:** Observability (Sentry + OpenTelemetry)

### Phase 3: Scalability & Polish (P2) — Fix in first post-beta release

21. TECH-001: Module layering refactoring
22. TECH-002: `sys.path` hack removal
23. INFRA-002: Windows/WSL2 environment parity
24. All remaining P2 issues from Section 4

### Phase 4: Low Priority (P3) — Nice to have

25. INFRA-012: Reproducible dependency installation documentation

---

## 9. Appendix: Source References

| Source | Location | Content |
|--------|----------|---------|
| Security Audit Report | `docs/HIRISTAI_AUDIT_REPORT.md` | High/Medium security findings |
| Issue Register | `docs/hardening/issue-register.md` | Consolidated issue tracker (INFRA, JOBS, MATCH, DOCS, AUTO, INTEG, TRACK, CAL, NOTIF, ANA, PLAT) |
| Execution Plan | `docs/hardening/execution-plan.md` | TASK-10 hardening plan |
| Architecture | `docs/architecture.md` | System design, module boundaries |
| Code Standards | `docs/code-standards.md` | Mandatory coding rules |
| Project Context | `docs/context.md` | Completion status, pending roadmap |
| API Contract | `docs/api.md` | Gateway contract, implemented routes |
| PRD | `docs/prd.md` | Product requirements, acceptance criteria |
| Development Plan | `docs/development-plan.md` | Module-first build sequence |
| Project Understanding | `docs/PROJECT_UNDERSTANDING.md` | Full project overview (this document's companion) |
