# HiristAI Module-First Development Plan

**Status:** Active beta implementation (Steps 0–2 & initial Modules 1–2 / User intake built; see [context.md](context.md) for live progress)  
**Build sequence:** API Gateway → Authentication → Seven Core Modules  
**Standards:** All modules must follow the directory layout, layering, and boundary rules in [code-standards.md](code-standards.md)  
**Target:** India-first private beta for up to 100 active users

## 1. Delivery strategy

HiristAI will be built module by module, in a strict dependency order. A module is complete only when its API contract, owned data, worker behavior, tests, operational events, and user-facing error states are complete. We do not start the next module merely because screens exist.

The initial architecture is a modular monolith: one backend codebase and database, with clearly separated module folders (`apps/api/src/modules/<domain>/`), shared platform plumbing (`apps/api/src/core/`), shared infrastructure packages (`packages/database`, `packages/ai`, `packages/documents`), module-owned tables, contracts, and events. See [code-standards.md](code-standards.md) for the exact folder blueprint and boundary rules. This is simpler for a founder to operate than seven separately deployed microservices, while retaining the seven service boundaries required for future extraction.

## 2. Foundation sequence

### Step 0 — Repository and delivery foundation

**Objective:** Make the codebase safe to extend before product behavior is built.

- Establish the backend application, worker application, Chrome extension workspace, shared contracts package, and database migration workflow.
- Configure development, staging, and production environment variables and secret management.
- Add CI checks for formatting, linting, type checks, unit tests, migrations, and extension build.
- Add structured logging, request/correlation IDs, error tracking, uptime checks, and queue/task-failure alerts.
- Create API conventions: `/api/v1`, pagination, cursor format, error envelope, idempotency header, and OpenAPI generation.

**Completion gate:** A deployable empty backend, worker, and extension build exists; a failing background job and HTTP error are visible to the founder through monitoring.

### Step 1 — API Gateway

**Objective:** Create the single protected entry point for all web and extension requests.

- Implement versioned routing, request validation, response/error envelope, request IDs, rate limiting, and feature flags.
- Implement module routing boundaries; route handlers delegate to modules and do not contain domain logic.
- Add API documentation generation from shared contracts.
- Add idempotency support for write endpoints.
- Add audit-event hooks for sensitive actions.

**Initial route groups**

```text
/api/v1/auth/*
/api/v1/sources/*
/api/v1/jobs/*
/api/v1/candidate/*
/api/v1/resumes/*
/api/v1/matches/*
/api/v1/assistant/*
/api/v1/applications/*
```

**Completion gate:** A versioned health endpoint, authenticated-route placeholder, validation failure, rate-limit response, correlation ID, and generated API contract are test-covered and observable.

### Step 2 — Authentication and authorization

**Objective:** Establish reliable identity, ownership, consent, and secure sessions before any candidate data is stored.

- Implement signup/sign-in, email verification, sign-out, password recovery or selected identity provider, token/session refresh, and device/session revocation.
- Capture terms, privacy, AI-processing, and notification consent with timestamps and policy versions.
- Implement user ownership checks and role policies for standard user and limited founder/operator support access.
- Add account deletion request and deletion-job skeleton.
- Protect the web app, gateway routes, background jobs, object storage access, and extension session exchange.

**Completion gate:** A user can create and end a session; one user cannot read another user's record; consent is auditable; and a test account can be queued for deletion.

## 3. The seven core modules

### Module 1 — Job Sources

**Objective:** Connect external job sources through a safe, replaceable provider layer.

**Build**

- Define the `SourceAdapter` interface for career pages and approved platforms.
- Create provider/source configuration, source-health state, allowed schedule, rate-limit policy, and source registry.
- Implement a first direct-company-careers adapter and its test fixtures.
- Add source authentication only where a provider explicitly permits it; do not store user job-site passwords.
- Run scheduled source checks twice each weekday and once each weekend day.

**API surface**

- Manage allowed sources and target-company career URLs.
- Return source health and last successful scan to operator tools.

**Completion gate:** A permitted career source is checked on schedule, respects its policy, records raw results safely, and raises an alert after repeated failures.

### Module 2 — Job Ingestion

**Objective:** Create one reliable internal representation of every job, regardless of source.

**Build**

- Normalize provider output into title, company, URL, location, work mode, employment type, salary, description, posted date, and source metadata.
- Build canonical URL handling, hash-based change detection, duplicate detection, source confidence, and job snapshots.
- Mark jobs expired or removed without destroying historical application references.
- Emit `job.created`, `job.changed`, and `job.expired` events.

**API surface**

- Query standardized jobs with source, discovery date, confidence, and original URL.
- Allow internal operator review of malformed or duplicate records.

**Completion gate:** Repeated scans do not create duplicates; material changes create a new snapshot; expired jobs leave a traceable history; and failed records are visible for review.

### Module 3 — Candidate

**Objective:** Build the trusted candidate fact base used by all personalized features.

**Build**

- Create the candidate profile, including contact details, experience, education, skills, certifications, work authorization, notice period, salary expectation, and career preferences.
- Implement saved filters for role, location, experience, salary, work mode, job type, and skills.
- Implement user target-company list and AI-recommended companies with a visible recommendation rationale.
- Track fact provenance as user-confirmed, resume-extracted, or missing.
- Provide edit history and profile-completeness guidance.

**API surface**

- Read/update current candidate profile and preferences.
- Add/remove target companies and retrieve recommendations.

**Completion gate:** A user can create, edit, and delete all profile facts; every user-facing answer includes provenance; and all records are ownership-protected.

### Module 4 — Resumes

**Objective:** Turn source resumes into truthful, versioned, user-approved application materials.

**Build**

- Implement private resume upload, file validation, malware scanning, text extraction, and structured parsing.
- Let users review and correct parsed information before it becomes candidate facts.
- Add resume version management, document preview, export, and immutable approved versions.
- Generate job-specific change sets and cover notes from the job snapshot and user-approved facts.
- Enforce grounding checks that block fabricated claims and require user input for unknown answers.
- Store generation metadata, model version, prompt/template version, and source provenance.

**API surface**

- Upload/list/retrieve resume metadata; create draft; review/approve/reject a tailored version; retrieve approved package through short-lived access.

**Completion gate:** A user can upload a resume, correct extracted facts, review every AI change, approve a package, export it, and delete it. Evaluation tests show no unsupported factual claims.

### Module 5 — Matching

**Objective:** Give each candidate a ranked, explainable job feed.

**Build**

- Apply deterministic eligibility filters before semantic matching.
- Build skills and keyword overlap, semantic fit score, skill-gap analysis, ranking, and explanations.
- Recalculate only when a job changes or relevant candidate facts change.
- Capture user feedback through save, dismiss, and prepare-application actions.
- Notify users of high-confidence matches according to their preferences.

**API surface**

- Return paginated, ranked matches with explanations, source confidence, job snapshots, and save/dismiss state.
- Return match diagnostics for internal quality review.

**Completion gate:** Every match is explainable; unchanged jobs do not trigger unnecessary AI work; users can filter/save/dismiss results; and matching cost is measured per active user.

### Module 6 — Application Assistant

**Objective:** Prepare supported browser applications while preserving user control over submission.

**Build**

- Create the Chrome extension authentication exchange, side-panel/popup, consent screen, and minimal site permissions.
- Build a common form-adapter interface and implementation sequence: Greenhouse, Lever, Workday, then explicitly tested custom company forms.
- Extract form fields, map them to approved candidate facts/package content, attach approved files, and handle multi-step forms.
- Add a review state for unknown or ambiguous questions and a safe `unsupported` state for unknown forms.
- Record non-sensitive run diagnostics, progress, completion, and failure reason.
- Stop before the final Submit button. Never bypass CAPTCHA, OTP, identity verification, assessments, or employer restrictions.

**API surface**

- Start/resume a short-lived extension preparation session; retrieve approved fill plan; post non-sensitive completion/attention events.

**Completion gate:** Test accounts complete supported Greenhouse, Lever, and Workday applications to the final user-controlled submit step. Unsupported forms fail visibly without incorrect input or submission.

### Module 7 — Applications

**Objective:** Give the user an accurate, durable record of every application and its outcome.

**Build**

- Create application records from an approved package and selected job snapshot.
- Record the timeline: saved, package drafted, package approved, form prepared, user-submitted, and outcome changes.
- Support statuses: saved, preparing, ready to submit, applied, shortlisted, interview, offer, rejected, withdrawn, and needs attention.
- Add manual status updates, notes, reminders, and optional notifications.
- Mark `applied` only from a user confirmation or supported success-page detection.
- Preserve historical document/job snapshots even if an opening later expires.

**API surface**

- List/filter applications, retrieve timeline, update status/notes, confirm submission, and manage reminders.

**Completion gate:** A user can see the exact job and approved resume package attached to every application, update the lifecycle, and delete their account data end-to-end.

## 4. Cross-module acceptance requirements

Every module must meet these requirements before the next module is marked production-ready:

- Public API contract, validation, authorization, and error states are documented and tested.
- Database migrations are reversible where practical and owned by the module.
- Unit and integration tests cover success, invalid input, ownership violations, retries, and expected failures.
- Background work has idempotency, bounded retries, correlation IDs, and dead-letter/review handling.
- Sensitive values are excluded from logs; telemetry has the minimum information needed for support.
- User-facing empty, loading, unsupported, and failure states are designed and implemented.
- Feature flags protect unfinished providers, adapters, and high-cost AI paths.

## 5. Integration milestones

### Milestone A — Trusted job catalog

API Gateway, Authentication, Job Sources, and Job Ingestion are complete. The team can demonstrate a scheduled source scan producing normalized, deduplicated job records.

### Milestone B — Personalized job intelligence

Candidate, Resumes, and Matching are complete. A signed-in user can create a verified profile, upload a resume, receive explainable matching jobs, and approve a tailored package.

### Milestone C — User-controlled application preparation

Application Assistant is complete. The Chrome extension fills a supported form and stops for the user's final Submit click.

### Milestone D — Closed-loop beta

Applications is complete. The user can submit, confirm, track, and update applications; the founder can monitor source, worker, AI, and extension failures.

## 6. Operating constraints

- Target up to 100 active beta users.
- Source checks run twice on weekdays and once per weekend day.
- Cheap change detection runs before AI matching or generation.
- Resumes, generated documents, and history stay securely stored until user deletion.
- Direct browser login is the beta default; a credential vault is a post-beta security decision.
- The beta is monitored best-effort, with next-business-day recovery for failures.
- Native mobile, autonomous final submission, unsupported-form promises, and policy-bypassing data collection are out of scope.

## 7. Decision log

1. Build a modular monolith first; retain service boundaries instead of deploying seven microservices prematurely.
2. API Gateway is the first product foundation; Authentication is second.
3. Build the seven modules in this order: Job Sources, Job Ingestion, Candidate, Resumes, Matching, Application Assistant, Applications.
4. Company career pages are the trusted primary source. Supplemental sources require an explicit access and confidence policy.
5. The user approves tailored materials and always makes the final Submit click.
6. AI is grounded in user-approved facts and runs only after deterministic filters and change detection.
7. Chrome-extension support begins with Greenhouse, Lever, and Workday; unsupported forms are surfaced safely.


## 8. TASK-10 Production Limitations & Hardening Backlog

1. **Live Employer ATS Verification:** Controlled local fixtures verified all 16 scenarios (including live Groq tool calling), but live external employer portals (Greenhouse, Lever, Ashby, Workday) vary in DOM structure, shadow DOM, and anti-bot controls and were not submitted to in automated tests.
2. **Groq On-Demand TPM Limits:** Groq `on_demand` tier (`7,000–8,000` TPM) triggers `RateLimitError` on multi-turn tool loops; production deployments should configure higher-TPM tiers (or Gemini Flash/Pro with verified tool calling) and monitor `tokens_used`.
3. **LiteLLM Dependency Vulnerability Remediation (`pip-audit`):** Upgraded `litellm` from `1.63.14` (31 advisories) to `1.108.25` (0 advisories in `litellm`; `1.112.2` blocked on Windows AppLocker due to native `_native.pyd`). Remaining WSL2 worker non-LiteLLM advisories (`filelock 4.2.4`, `setuptools 78.1.0`) are queued for TASK-10 container hardening.
4. **Cross-Step Pre-Approval Discovery:** Preparation pauses at `MANUAL_ACTION_REQUIRED` whenever discovering later steps requires transmitting candidate data (`Next`/`Continue` autosave forms).
5. **Playwright Browser Binary Pinning:** `launch_chromium()` falls back to locally cached `ms-playwright` builds when exact minor revisions differ; container builds in TASK-10 should pin exact Playwright + browser image versions.
6. **TASK-09A/09B Live Integration Status:** Gmail and Outlook Mail OAuth, bounded/incremental sync, and token refresh are verified live; Google/Microsoft Calendar OAuth routes are wired and awaiting manual user consent on `/settings/integrations`.
7. **TASK-09C External Email & LLM Follow-up Status:** `LocalCaptureEmailAdapter` and `ResendEmailAdapter` (mocked) are verified; live Resend delivery requires `RESEND_API_KEY` + `NOTIFICATION_FROM_EMAIL`. Live Groq & Gemini AI Gateway calls (`followup_draft:v1`, `career_insight:v1`, tool calling, `gemini-embedding-001` 3072d) are restored in TASK-10A via `AIGateway.from_env()` fallback to `packages/ai/.env`.
8. **TASK-10A Test Infrastructure Status:** Resolved `job_search` (`8/8` pass via `apps/api/conftest.py` + package `__init__.py`), resolved `user` setup (`18/19` pass against `pgvector/pgvector:pg17` after moving `/health` & `/ready` before `resumes_router` in `main.py`; 1 remaining `alembic check` schema-drift failure tracked as `DB-001`), and documented all remaining issues in `docs/hardening/issue-register.md`.
9. **TASK-09D Consolidated Hardening Notes (Deferred to TASK-10):**
   - **Analytics Scale & Materialization:** Current indexed PostgreSQL + Redis TTL cache handles per-candidate workloads comfortably; load-test and evaluate materialized views or DuckDB only when multi-tenant cohort volume warrants it.
   - **Live Career Insights LLM:** `career_insight:v1` uses `AIGateway` with automatic deterministic fallback; live LLM synthesis depends on replacing the invalid `GROQ_API_KEY` in `.env` during TASK-10 environment hardening.
   - **Notification & Alert N+1 Scaling:** Batching/indexing of job alert fan-out evaluations and live Resend email delivery remain queued in TASK-10 alongside live Calendar OAuth consent verification.
