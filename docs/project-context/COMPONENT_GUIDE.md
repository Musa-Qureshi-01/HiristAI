# HiristAI Component Guide

This guide follows the implementation present in the repository. Read [ARCHITECTURE_CONTEXT.md](ARCHITECTURE_CONTEXT.md) for the end-to-end map and [API_WORKFLOWS.md](API_WORKFLOWS.md) for route contracts. File references are repository-relative; line anchors are included for primary entry points and notable findings.

## Applications

### `apps/web` — Next.js candidate experience

**Purpose.** Landing, candidate shell and feature screens. App Router pages under `app/(candidate)` select page-level views; reusable feature workspaces under `features/` own API URL builders, client state, forms and rendering. Shared page composition/navigation lives in `components/candidate-page.tsx`, `candidate-nav.tsx`, `jobs-board.tsx` and `job-discovery.tsx`.

**Important areas.** `app/page.tsx`, `app/layout.tsx`, `app/(candidate)/*/page.tsx`, `features/{applications,application-tracker,calendar,email-intelligence,followups,integrations,interviews,job-alerts,notifications,personalization,resume-studio,responses}/*`, `lib/profile.ts`, `lib/jobs.ts`, `proxy.ts`, `styles/*`, `components/ui/*`.

**Flow.** Server pages use Clerk `auth()` and redirect unauthenticated candidates; client components use `useAuth().getToken()`, construct gateway URLs and call `fetch` with bearer token and `cache: no-store`. API response handling is per-workspace, not one typed shared client. Landing early-access is a local syntax check only per `apps/web/README.md`, and product preview data is illustrative.

**Dependencies.** Clerk Next SDK, React 19, Next 16, Tailwind 4, Radix, local/shared UI and `@hiristai/auth`. It does not talk directly to PostgreSQL or provider services.

### `apps/api-gateway` — Express API edge

**Entrypoint.** `src/server.ts:startGateway` initializes signer, HTTP server, graceful socket drain (10s), listens on configured port. `src/app.ts:createGatewayApp` wires request context → security middleware → health/JWKS → rate limit → webhook/OAuth callback → Clerk middleware on `/api/v1` → proxy route → method fallback → normalized error handler.

**Key pieces.** `config/gateway-config.ts` Zod-validates env; `auth/internal-jwt-signer.ts` creates user/service JWT and public JWKS; `middleware/authentication/clerk-authentication.ts` checks Clerk session; `proxy/proxy-registry.ts` resolves service names and creates cached proxy handlers; `header-policy.ts` strips caller Authorization and sensitive/internal forwarding headers, rewrites host/request ID, then injects internal token; `routes/*` implement health, OAuth, JWKS and Svix webhook forwarding.

**Error/lifecycle.** Upstream timeout maps to 504, unavailable to 502, unknown service to 404, missing configured AI URL to 503. CORS allows reflected origins with credentials in dev/test and configured origins outside; rate limit is process-local `RateLimiterMemory` keyed by `request.ip`. `/ready` requires constant-time readiness token comparison and probes Core `/ready`; `/health` is liveness. Logs serialize request id/method/path and response status, not bodies or headers by default.

**Dependencies.** Express 5, Clerk Express, jose, Zod, http-proxy-middleware, Helmet, CORS, Pino and rate-limiter-flexible. It is the only public API boundary by intent; Core itself still exposes health and internal webhook paths if network policy exposes it.

### `apps/api` — FastAPI Core

**Entrypoint and common request scope.** `src/main.py` lifespan (line 40) loads env, creates JWKS verifier, Core issuer/audience, DB engine/session factory, readiness probe and thread executor; lines 69–83 mount 15 router instances. `/health` is liveness, `/ready` checks DB/schema revision with 4s wait. HTTP, request-validation, SQLAlchemy and Boto errors map to a private no-store JSON envelope (`main.py:86–133`). Routes mostly use synchronous `with request.app.state.sessions.begin() as db` even though FastAPI is async-capable.

**Authentication.** `modules/user/auth.py:claims` verifies JWT using gateway JWKS with `EdDSA`, issuer, audience and mandatory `iss/aud/sub/iat/exp/jti`; `current_user` requires scope exactly `user:request`, nonempty `sid`, and subject prefix `user_`. The resulting immutable `Identity` is passed as `User`. Service-level profile lookups are the ownership boundary. Webhook route uses `claims` separately and checks exact service scope/event ID.

**Modules and internals.** See the next table. In general each router validates Pydantic request/response schemas and delegates to a service; domain functions implement transitions/policies, repositories issue SQLAlchemy queries, and shared database models define persistence. The modules are not separate deployments and many directly import other modules' services/models.

| Module | Important code and responsibility | Interfaces/data |
|---|---|---|
| `user` | `routes.py`, `auth.py`, `resumes.py`, `cleanup.py`, `schemas.py`; profile, Clerk webhook, 5 MiB PDF/DOCX upload, SHA-256, write claim and storage. | `Profile`, `Upload`, `ResumeParse`; upload streams bytes then DB/S3 transaction stages. |
| `job_search` | `api/{candidate_routes,admin_routes}.py`, `catalog/queries.py`, `discovery/{ingestion,normalization,enrichment}.py`, `providers/*`, `verification/*`, `security.py`, `seed_and_run.py`. | Job catalog/source/provenance/verification/outbox models; provider registry currently exposes board APIs. Candidate API applies filters/paging; admin source operations. |
| `jobs` | Parallel legacy implementation with `routes.py`, `ingestion.py`, providers and duplicated security/seed logic. | Not mounted in `main.py`; keep distinct from active `job_search` unless wiring is confirmed. |
| `matching` | `router.py`, `service.py`, `repository.py`, `domain/{taxonomy,scoring,eligibility}.py`, `infrastructure/ai_evaluator.py`. | Context, preferences/evidence, deterministic eligibility/ranking, pgvector embeddings, optional AI detail, refreshes and feedback. |
| `resumes` | `router.py`, `facade.py`, `application/resume_service.py`, `domain/{document,assessment,evidence_validator}.py`, `infrastructure/{repository,renderer_adapter}.py`. | Resumes/versions/suggestions/tailoring runs/cover letters/artifacts. AI-backed tailoring is optional; artifacts are saved in private storage and can be inspected by worker. |
| `applications` | `router.py`, `application/application_service.py`, `domain/{state_machine,approval_policy,answer_validation}.py`, `infrastructure/repository.py`. | Draft → prepare → answer correction → approve → submit/cancel. Approval carries hash/version/declarations/expiry and is revoked on material edits. Browser adapter imported at service boundary. |
| `integrations` | `router.py`, `application/integration_service.py`, schemas and tests. | OAuth state/PKCE; connection, credentials and sync records. Dispatch adapters from `hirest_integrations`; routes include connect/callback/sync/disconnect. |
| `response_intelligence` | `router.py`, `application/response_service.py`, domain correlator and schemas. | Recruitment messages and response classification; user correction/link/unlink; can create tracker/correlation events. Two routers: email intelligence and responses. |
| `tracking` | `router.py`, `application/tracking_service.py`, `domain/transition_policy.py`. | Manual tracking rows, status transition checks, timeline, notes; consumes classified response events in worker. |
| `interviews` | `router.py`, `application/interview_service.py`, schemas. | Interview and assessment CRUD/status; related to tracker and calendar. |
| `calendar` | `router.py`, `application/calendar_service.py`, `infrastructure/ics_exporter.py`. | Career events, timezone checks, ICS import/export, provider sync state. |
| `notifications` | `router.py`, `application/{notification_service,event_consumer,digest_service}.py`, `infrastructure/channels/email.py`, domain policy/templates. | In-app notifications, preferences, SSE stream, receipts, event-to-notification mapping and email channel. |
| `job_alerts` | `router.py`, `application/alert_service.py`, `domain/matching_policy.py`. | Alert rule CRUD/pause/resume/preview/matches and scheduled match creation. |
| `followups` | `router.py`, `application/followup_service.py`, `domain/followup_policy.py`. | Derives outcome followups, drafts AI copy, user edits and explicit actions. Draft is not sent automatically. |
| `scheduling` | `router.py`, `application/reminder_service.py`, schemas. | Reminder CRUD and due-time lease/dispatch/reclaim. |

## Workers and infrastructure

### `apps/workers`

`celery_app.py:create_celery_app` lists included task modules, configures JSON-only serialization, UTC, late ack/reject-on-worker-lost, prefetch 1 and soft/hard timeouts. `queues.py` defines 12 named queues grouped into six intended worker pools. Beat schedules resume dispatch every 15s, discovery 20m, verification 6h, matching 15m, tracking 4h, notification dispatch 60s, analytics hourly and maintenance 10m. Actual worker process queues are determined by deployment command; local docs example subscribes to `maintenance,resume`, while Compose subscribes to only seven named queues, so deployment must run consumers for other queues.

Task families: `resume.py` claims/downloads/parses uploads and queues matching; `jobs.py` distributed lock, discovery, stale verification and outbox reconciliation; `matching.py` embeds jobs/candidates and refreshes users; `ai.py` structured evidence extraction/job enrichment; `applications.py` invokes Core service in task context; `integrations.py`, `calendar_sync.py`, `tracking.py` process sync/response events; `notifications.py` dispatches due work and digests; `resumes.py` verifies exported artifacts; `scheduled.py` is Beat orchestration. `scheduled.sync_tracking` and `aggregate_analytics` currently return placeholder `TaskResult` values, not actual sync/aggregation.

Tasks importing `src.modules.*` modify `sys.path` to locate `apps/api`. This causes workers to reuse service-layer implementation but couples deploy/package boundaries and makes task runtime depend on Core's source layout. Some operations share scheduling/outbox directly; not every task definition is proven to be dispatched by an API route.

`infrastructure/docker-compose.dev.yml` starts local Redis, Core port 4001 (with socat bridge to host 4000) and worker. `Dockerfile.python` copies database/AI/documents/API/workers and installs them; it omits integrations and browser-automation while worker app includes tasks that import integrations and Core application service imports `hirest_browser`. This is a deployment dependency gap unless a different build context/runtime provides those packages.

## Shared libraries

### Database package

`engine.py` creates SQLAlchemy engines/session factories; `config.py` parses required runtime/migration URLs; `base.py` owns one declarative Base and common JSON compatibility; `models.py` plus focused `*_models.py` define all data tables. `migrations/versions/0001`–`0011` evolve the schema; `migration.py` and `migrations/env.py` wire Alembic; `readiness.py` probes required revision; `resume_jobs.py` uses durable claim/lease transitions; `storage.py` constructs S3-compatible clients; `usage.py` reports storage/DB usage.

### AI package

`AIGateway` is the domain-facing interface; `litellm_adapter.py` is the only provider import boundary. Prompt YAML templates are versioned and loaded by registry. Policy code declares untrusted text wrapping, model tier mapping, redaction and budgets. Output is Pydantic validated with configured bounded revisions. Workers call it for resume evidence and job enrichment; API services also have optional use for match, resume, follow-up/application drafting. There is no evidence all prompt templates have a production callsite.

### Documents package

`DocumentParsingService.parse_bytes` maps bytes + safe filename into contracts (`plain_text`, format, parser, page count) through Docling adapter; OCR disabled in resume task. API upload performs its own light structural checks before storing, then asynchronous worker parsing is authoritative extraction.

### Integrations package

`contracts.py` defines provider protocols/data, `google_adapter.py` and `microsoft_adapter.py` implement mail, `calendar/*` implement calendar event APIs. `crypto.py` wraps authenticated encryption with configured key; it must be paired with key rotation/version management operationally. `sanitizer.py` cleans/extracts external email HTML. Application code, not adapters, owns DB writes and sync status.

### Browser automation package

`form_inspector.py` extracts form fields and answer evidence using Playwright; `execution_policy.py` applies URL/action policy; `submission_executor.py:execute_approved_submission` fills and submits only after server-side approval state; `agent/*` contains bounded tool loop, context, result verification and loop guard; `tools/*` implement browser inspection/interaction/attachments. `upstream/aihawk` carries upstream-derived code with notices/attribution. Package presence and import do not prove operational queue/worker deployment.

### MCP and TypeScript utility packages

`hirest_mcp.server` exposes a standalone stdio MCP server and `tools.py` invokes Core services directly with a session factory and supplied Clerk id. The caller-identity establishment path is not provided in those methods; do not expose it as a multi-user server without a trusted auth wrapper. `@hiristai/resume-renderer` reexports vendored schema/default/template/PDF/DOCX API and CLI. `@hiristai/auth` only builds hosted portal links. `@repo/ui`, eslint and TS config are development/UI foundations, not runtime domain services.

## Known implementation gaps / important caveats

1. Active ingestion assigns `verification_status="verified"` on creation before later network availability verification (`job_search/discovery/ingestion.py:196`); UI labels values as verified. See audit finding F-01.
2. Admin route expects role/admin scope; gateway user token has only `user:request` (`admin_routes.py:24`, `internal-jwt-signer.ts:49`).
3. Beat tracking and analytics handlers are placeholders (`tasks/scheduled.py:49,69`).
4. The separate `jobs` module duplicates `job_search`; active router mounts `job_search`, leaving old code drift-prone.
5. Root README's service tree and stack table describe planned architecture and misstate current apps (e.g. top-level browser-automation/scheduler, WebSocket, async DB); use this source map instead.
6. No static test execution, dependency resolution, or deploy configuration validation was done. See [AUDIT_REPORT.md](AUDIT_REPORT.md) for severity-ranked issues and confidence.
