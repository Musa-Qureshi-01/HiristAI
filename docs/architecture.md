# HiristAI Architecture

**Status:** Module-first beta architecture  
**Market:** India-first private beta  
**Capacity:** Up to 100 active users  
**Architecture style:** Modular monolith behind an API Gateway, with asynchronous workers for long-running work

## 1. Architecture intent

HiristAI is built as a set of seven independently owned domain modules. The modules share one deployable backend for the beta, one database, and a small set of shared platform services. This keeps founder operations simple while preserving strict module boundaries so a high-load module can later become an independent service without changing its public contract.

The API Gateway is the only public backend entry point. It authenticates and authorizes requests, applies rate limits, validates request shape, routes each request to a module, and returns a consistent API response. Modules must not call another module's database tables directly; they communicate through internal interfaces (`facade.py` / `contracts.py`) and domain events (`outbox_events`).

For exact directory layout, module folder blueprints, layer dependencies, and boundary enforcement rules, see [code-standards.md](code-standards.md).

## 2. System overview

```text
                         ┌──────────────────────────────┐
                         │          Web app             │
                         │ profile, jobs, review,       │
                         │ applications, tracker        │
                         └──────────────┬───────────────┘
                                        │ HTTPS
                         ┌──────────────▼───────────────┐
                         │          API Gateway         │
                         │ auth context · validation ·  │
                         │ rate limits · routing · audit│
                         └───────┬──────────────────────┘
                                 │
 ┌───────────────────────────────▼────────────────────────────────┐
 │                     HiristAI modular backend                    │
 │                                                                  │
 │  1 Job Sources       2 Job Ingestion       3 Candidate          │
 │  4 Resumes           5 Matching            6 Application Assist │
 │  7 Applications                                                 │
 └───────────┬──────────────────────────────────────┬─────────────┘
             │                                      │
      ┌──────▼────────┐                     ┌───────▼─────────┐
      │ Managed Postgres│                    │ Queue + workers │
      │ module-owned    │                    │ scans, parsing, │
      │ schemas/tables  │                    │ matching, AI    │
      └──────┬──────────┘                    └───────┬─────────┘
             │                                       │
      ┌──────▼──────────┐                   ┌────────▼─────────┐
      │ Private object   │                   │ Chrome extension │
      │ storage: resumes │                   │ supported-form    │
      │ and exports      │                   │ auto-fill only    │
      └──────────────────┘                   └──────────────────┘
```

## 3. Platform layer

### 3.1 API Gateway

The gateway is developed before all domain modules. It owns:

- Versioned REST endpoints under `/api/v1`.
- Request IDs, structured logs, consistent error responses, validation, and pagination conventions.
- Authentication-token verification and propagation of user identity/roles to modules.
- Per-user, per-IP, and per-endpoint rate limits.
- Idempotency keys for operations that must not run twice, including document generation and application creation.
- Feature flags for staged module and provider rollouts.
- Audit events for sensitive actions.

The gateway does not implement job parsing, matching, resume tailoring, or browser automation logic. It only orchestrates authenticated requests to the owning module.

### 3.2 Authentication and authorization

Authentication is developed immediately after the gateway. It provides signup/sign-in, email verification, password recovery or supported identity-provider login, session/token lifecycle, and consent capture.

Authorization is ownership-first: users can access only their own candidate profile, documents, matches, application packages, and application history. A founder/operator role can view operational diagnostics but not document contents or credentials by default. Every module uses the same authenticated principal and policy helpers.

### 3.3 Shared services

- **Postgres (`packages/database`):** transactional source of truth (`hiristai_database`). Models and Alembic migrations live in the shared database package so `apps/api` and `apps/workers` share schema contracts, while each domain module owns its own tables and queries.
- **Object storage (`packages/database`):** private encrypted S3-compatible storage (Neon Object Storage / Cloudflare R2) for source resumes and generated files. Database records store object keys, never public URLs.
- **Queue and worker (`apps/workers`):** Celery + Redis/Valkey (`hirest_workers`) with 6 logical pools (`ingestion`, `intelligence`, `workflow`, `document`, `browser`, `operations`). Long-running parsing (Docling via `packages/documents`), source scans, matching, and AI generation never run in HTTP request handlers.
- **AI adapter (`packages/ai`):** a shared, provider-agnostic LiteLLM client (`hirest_ai`) with tiered routing (`fast`, `standard`, `strong`), structured outputs, bounded validation retries, cost caps, redacted logs, and untrusted-text wrapping. It is a technical dependency, not an eighth domain module.
- **Notification adapter:** email and web-push delivery with user preferences and retry handling.
- **Observability:** error tracking, uptime checks, queue-depth alerts, correlation IDs, and a founder-facing failure queue.

### 3.4 Internal modular monolith layering (`apps/api`)

Inside `apps/api/src/`, platform plumbing lives in `core/` (config, internal JWT verification, DB sessions, global exception envelope, outbound SSRF/HTTP security, storage wiring) and domain logic lives in vertical slices under `modules/<domain>/` (`router.py` → `service.py` → `repository.py`). Note that in the initial beta codebase, Modules 1 & 2 (`Job Sources` + `Job Ingestion`) are co-located under `modules/jobs/` (with `providers/` isolated behind the `JobProvider` protocol) and candidate account/profile intake lives under `modules/user/` while keeping strict internal boundaries for future separation. See [code-standards.md](code-standards.md) for the enforced blueprint.

## 4. Module boundaries

### Module 1 — Job Sources

**Purpose:** Integrate company career pages and approved third-party job providers through a standard adapter interface.

**Owns:** Source/provider configuration, access policy, provider credentials where legally permitted, rate-limit rules, health state, fetch schedule, and raw source-fetch records.

**Provides:** `SourceAdapter` contracts for listing jobs, fetching a job detail, reporting source health, and normalizing provider errors. It emits `source.fetch.completed` and `source.fetch.failed` events.

**Does not own:** Standardized job records, candidate matching, or application state.

### Module 2 — Job Ingestion

**Purpose:** Turn raw source output into reliable, standardized job postings.

**Owns:** Normalization, canonical URLs, deduplication, content hashes, job snapshots, expiration/removal detection, and standardized job records.

**Provides:** Searchable job postings with source URL, source-confidence label, discovery time, company, location, employment type, salary where present, and job-description snapshot. It emits `job.created`, `job.changed`, and `job.expired` events.

**Does not own:** Provider access configuration or user-specific ranking.

### Module 3 — Candidate

**Purpose:** Maintain the candidate's structured, user-editable career identity and job preferences.

**Owns:** Profile, contact details, work history, education, skills, certifications, work authorization, notice period, salary expectations, desired roles, locations, work mode, job type, and target-company list.

**Provides:** A validated candidate profile for other modules and a fact ledger that identifies whether an answer is user-confirmed, resume-extracted, or missing. It emits `candidate.profile.updated`.

**Does not own:** Resume files, generated resume versions, job records, or applications.

### Module 4 — Resumes

**Purpose:** Manage resume documents and create truthful, user-approved job-specific versions.

**Owns:** Resume upload, text extraction, parsing, source document metadata, versions, change sets, tailored documents, cover notes, generation jobs, exports, and approval state.

**Provides:** An immutable approved application package containing a specific resume version, cover note, provenance, and supported export format. It emits `resume.parsed`, `resume.version.approved`, and `application.package.ready`.

**Does not own:** Candidate preferences, job ranking, browser actions, or application tracking.

### Module 5 — Matching

**Purpose:** Decide which standardized jobs are relevant to which candidates and explain why.

**Owns:** Eligibility rules, rule-filter results, semantic match score, skill/keyword overlap, skill-gap insights, ranking, saved/dismissed feedback, and explanation metadata.

**Provides:** A user-specific ranked job feed with source confidence, match reasons, and actionable states. It consumes `job.created`, `job.changed`, and `candidate.profile.updated` events; it emits `match.created` and `match.updated`.

**Does not own:** Job ingestion, generated resume content, or application-form filling.

### Module 6 — Application Assistant

**Purpose:** Use the Chrome extension to prepare supported application forms from an approved application package.

**Owns:** Extension session, supported-platform adapters, form extraction, field identification, candidate-data mapping, fill plan, extension-run diagnostics, unsupported-form state, and completion signal.

**Provides:** A browser-side prepared application. It maps only approved candidate facts and approved package content to supported fields. It stops before final submission, CAPTCHA, assessment, identity verification, or ambiguous high-impact questions. It emits `application.prepared`, `application.needs.attention`, and `application.assistant.failed`.

**Does not own:** Third-party job-site credentials, job discovery, document approval, or final application status.

### Module 7 — Applications

**Purpose:** Track the user's application lifecycle and immutable record of what was sent.

**Owns:** Application records, activity timeline, status transitions, submission confirmations, follow-up reminders, notes, and outcome statuses such as applied, shortlisted, interview, offer, rejected, and withdrawn.

**Provides:** The application tracker, history, reporting, and notification triggers. It consumes package and assistant events but marks a job `applied` only after the user confirms submission or a supported success page is detected.

**Does not own:** Job parsing, resume generation, or form filling.

## 5. Module dependencies

```text
API Gateway → Authentication

Job Sources → Job Ingestion
Candidate → Resumes
Job Ingestion + Candidate → Matching
Candidate + Resumes + Job Ingestion → Application Assistant
Job Ingestion + Resumes + Application Assistant → Applications
```

The modules are delivered in the following order: Job Sources, Job Ingestion, Candidate, Resumes, Matching, Application Assistant, then Applications. This keeps external-provider work and the standardized job catalog stable before user-facing intelligence is layered on top.

## 6. Security and data rules

- The Chrome extension uses the user's existing browser login. Job-site credentials are not stored in the beta.
- The user approves tailored material and makes the final Submit click.
- Resume files and generated documents are private, encrypted, and accessible only with short-lived, user-scoped authorization.
- AI may rewrite truthful user facts but may not invent qualifications, employers, titles, dates, skills, or application answers.
- Source adapters must comply with provider access rules; no CAPTCHA bypass, login bypass, or unapproved scraping is allowed.
- Logs and error reports exclude resumes, passwords, tokens, and unnecessary personal data.
- Account deletion removes profile data, generated documents, and application history according to the retention policy.

## 7. Scaling path

For the beta, the backend is a modular monolith with separate worker processes. When operational evidence justifies it, extract in this order:

1. Job Sources and Job Ingestion, because provider traffic and source failures scale independently.
2. Matching and AI generation workloads, because they are compute- and cost-sensitive.
3. Application Assistant coordination, if extension activity becomes high-volume.

Public API contracts and domain events must remain stable through any extraction.


## 8. TASK-08A: Hybrid AIHawk Intelligent Application Engine (HLD & LLD)

- **Upstream Attribution:** Reuses and adapts `src/aihawk/apply.py`, `src/aihawk/plugins.py`, and `src/aihawk/plugins/*.md` from `https://github.com/feder-cr/Jobs_Applier_AI_Agent` at commit `2e7599c35bde81936ceb70ee4c2a1a18675d2006` (see `packages/browser-automation/src/hirest_browser/upstream/aihawk/NOTICE`). OrcaRouter, DuckDB, CLI, and TUI remain excluded.
- **LLM Gateway (`packages/ai`):** Replaces OrcaRouter with `AIGateway.run_tools_turn()` / `arun_tools_turn()`, `ToolCall`, `RateLimitError` (`retry-after-ms`/`retry-after` extraction), and `LiteLLMAdapter` deterministic fallback routing.
- **Restricted Playwright Tool Surface (`packages/browser-automation/src/hirest_browser/tools/`):** Exposes only `browser_snapshot`, `browser_read_text`, `browser_click`, `browser_fill`, `browser_select`, `browser_upload`, `browser_scroll`, and `browser_take_screenshot`. Unrestricted `browser_evaluate` is not exposed to the model.
- **Agent Loop (`packages/browser-automation/src/hirest_browser/agent/`):** Ports `fill_form()`, `run_on_page()`, `patiently_call()`, `_Watch` (`LoopGuard`), `_trim_readings()` / `_keep_latest_picture()` / `_Traced` (`context_manager.py`), and `submit_and_verify()` (`_not_one()`, `_invalid_fields()`, `_settled()`, `VERIFY_SCHEMA`).
- **Approval & Field-Bound Authorization:** `browser_fill` and `browser_select` bind values to the matching approved field key/label (`approved_field_map`), preventing cross-field value swapping or fabrication. `browser_upload` accepts only pre-approved local artifact paths (`resume` / `cover_letter`). `browser_click` blocks direct final submit clicks; final submission is executed deterministically after `FINISH_TOOL` + unique-selector validation.

### Supported Capability Matrix

| Capability | Deterministic Fast-Path | Intelligent Mode (AIHawk + LiteLLM) | Notes |
| :--- | :--- | :--- | :--- |
| Standard `<input>` / `<select>` / `<textarea>` | Supported | Supported | Deterministic preferred when no complex widgets exist |
| Dynamic ARIA `role="combobox"` | Not supported | Supported (controlled fixture) | Handled via `browser_select` + `browser_snapshot` |
| Hidden `<input type="file">` (`aria-labelledby` chooser) | Not supported | Supported (controlled fixture) | Handled via `browser_upload` file-chooser fallback |
| Conditional & repeating sections / multi-step `Next` | Not supported | Supported (controlled fixture) | Bounded by `AgentBudget` (`max_steps`, `max_tokens`, `max_duration_s`) |
| `:invalid` validation recovery | Escalates | Supported (1 bounded retry) | Feeds `INVALID_FIELDS_JS` diagnostics back into `fill_form` |
| Duplicate submit selectors (`_not_one`) | Unique check | Unique check + retry | Rejects ambiguous selectors matching != 1 element |
| CAPTCHA / MFA / OAuth login / post-approval new fields | `MANUAL_ACTION_REQUIRED` | `MANUAL_ACTION_REQUIRED` | Never bypassed or fabricated |


## 9. TASK-09A / TASK-09B / TASK-09C: Post-Application Career Platform

- **TASK-09A (Integration Hub & Response Intelligence):** PKCE OAuth2 + Fernet (`v1`) token encryption for `google_gmail` and `microsoft_outlook`, bounded 30-day initial sync and `history_id` / `delta_link` incremental sync, XSS-sanitized `RecruitmentMessage` ingestion, deterministic `ResponseClassification` + `ResponseApplicationLink` correlation, and review queue (`/email-intelligence`, `/responses`, `/settings/integrations`). Live Gmail and Outlook mail OAuth, sync, deduplication, and forced-expiry refresh verified; live Calendar OAuth consent remains pending user consent.
- **TASK-09B (Application Tracker, Interviews & Career Calendar):** Independent recruitment lifecycle (`APPLIED`, `UNDER_REVIEW`, `SHORTLISTED`, `ASSESSMENT`, `INTERVIEW`, `OFFER`, `ACCEPTED`, `DECLINED`, `REJECTED`, `WITHDRAWN`, `CLOSED`) separated from TASK-08 execution states (`SUBMISSION_UNCERTAIN` surfaced explicitly). Includes `ApplicationTrackingRecord`, `InterviewRound`, `Assessment`, `CareerEvent`, RFC 5545 `.ics` export/parse (`icalendar`), `GoogleCalendarAdapter` / `MicrosoftCalendarAdapter`, and `/tracker`, `/interviews`, `/calendar` workspaces.
- **TASK-09C (Notification Engine, Scheduling, Job Alerts & Follow-ups):**
  - **Open-Source Audit:** Inspected `novuhq/novu` (`21808f3`, MIT non-enterprise; `EE-PACKAGES-LICENSE` excluded — reused inbox pagination/read/archive/digest-window patterns only, no MongoDB/BullMQ), `caronc/apprise` (`ac6e276`, BSD-2-Clause — excluded to avoid 80+ unused plugins), `resend/resend-python` (`fce9062`, MIT — wrapped behind `EmailDeliveryAdapter` with `LocalCaptureEmailAdapter` fallback when `RESEND_API_KEY` is unset), and `resend/react-email` (MIT — Python `html.escape`-safe branded HTML templates).
  - **Event-Driven Outbox & Durable Scheduling:** `reconcile_outbox` routes domain `OutboxEvent`s into idempotent `consume_outbox_event` (`notification_consumer_receipts`). `notification_schedules` persists due reminders in PostgreSQL with `SELECT ... FOR UPDATE SKIP LOCKED` claiming (`dispatch_due_work` / Celery Beat) and automatic cancellation/re-versioning on interview reschedule/cancel.
  - **Staged Job Alerts & Follow-up Intelligence:** `evaluate_jobs_for_alerts` runs deterministic SQL/attribute filtering and reuses cached `MatchEvaluation` scores before generating fingerprint-deduplicated notifications (`0` LLM calls). Follow-ups suppress rejected/withdrawn/uncertain applications, surface stale mailbox sync notices, and generate grounded drafts via `AIGateway` (`followup_draft:v1`) with deterministic fallback and manual-copy-only semantics.
  - **Real-Time Delivery:** `GET /notifications/stream` provides authenticated SSE (`Authorization: Bearer`, `X-Accel-Buffering: no`) with 25s polling fallback; no credentials in query parameters.

## 10. TASK-09D: Career Analytics, Career Insights & Complete Product Integration

- **Metric Integrity & Versioning (`METRIC_DEFINITION_VERSION = "v1"`, `MIN_SAMPLE_SIZE = 3`):**
  - All KPIs count distinct `ApplicationTrackingRecord.id` rows (`DRAFT`, `CANCELLED`, `PREPARING`, `READY_FOR_REVIEW`, `APPROVED`, and `is_uncertain_submission=True` are excluded from verified submission counts and surfaced transparently).
  - Employer response rates separate automated acknowledgements (`application_confirmation`) from substantive replies (`interview_invite`, `assessment_invite`, `offer`, `rejection`, `under_review`, `recruiter_outreach`), deduplicated per application so multi-email threads do not inflate conversion rates.
  - Resume effectiveness attributes outcomes strictly to the submission-time `resume_version_id` recorded on `ApplicationTrackingRecord` alongside the latest `ResumeAssessment` ATS alignment and parseability scores.
  - Skill demand deduplicates active canonical jobs by `Job.fingerprint` before comparing against confirmed `CandidateEvidence.canonical_key` records and `MatchEvaluation.skill_gaps`.
- **Storage & Query Engine Decision (PostgreSQL + Redis vs. DuckDB):**
  - Evaluated DuckDB (`duckdb/duckdb`) for embedded OLAP; deferred for TASK-09D because per-candidate workloads (tens to hundreds of applications) execute in sub-10ms directly against indexed PostgreSQL tables without introducing an embedded analytics sync pipeline. Re-evaluation criterion: revisit DuckDB or PostgreSQL materialized views only if multi-tenant cross-cohort P95 latency exceeds 300ms at >100k rows/candidate.
  - Tenant-isolated Redis caching (`analytics:{profile_id}:{metric}:{hash}:{version}`, 120s TTL) with graceful fallback when Redis is unavailable and periodic cache warming via Celery (`hirest_workers.tasks.analytics.refresh_active_analytics`).
- **Frontend Visualization & Product Navigation:**
  - **Apache ECharts (`apache/echarts`, `echarts@^6`, Apache-2.0):** Modular tree-shaken `echarts/core` wrapper (`EChartBox`) using `LineChart`, `BarChart`, `FunnelChart`, `CanvasRenderer`, `ResizeObserver`, and toggleable accessible HTML data tables.
  - **Unified Command Center (`/dashboard`) & Grouped Navigation:** Embeds `UnifiedDashboard` above preferences and personalized job recommendations, and organizes all 16 product destinations into `Workspace`, `Career Management`, `Intelligence`, and `Account` groups in `CandidateNav`.
  - **Grounded Career Insights (`career_insight:v1`):** Synthesizes evidence-backed insight cards via `AIGateway` with automatic deterministic fallback when LLM credentials are unavailable, reporting `provider_status` honestly without fabricated metrics.
