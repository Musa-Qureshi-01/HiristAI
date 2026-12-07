# API Gateway Contract

## Authentication implementation status

The gateway uses Clerk session authentication on versioned service routes and issues a short-lived Ed25519-signed internal JWT. The verified Clerk user ID is the JWT subject and the Core user key. The gateway replaces the client Authorization header with the internal bearer token. The Core backend must independently verify the signature, allowed algorithm, issuer, audience, expiry, required claims and appropriate scope before authorizing each action.

The gateway exposes public signing keys at `/.well-known/hiristai-internal-jwks.json`. Publish a new public key before switching the active signing key, and retain the old public key until previously issued tokens and verifier caches have expired. Configure private keys through deployment secrets, never in source control. Treat the configured JWKS endpoint and transport as trust anchors; the Core must not accept a client-supplied key URL.

The public `POST /webhooks/clerk` verifies Clerk's signature over the raw body. It forwards supported events to the private FastAPI receiver with a scoped service token bound to the delivery ID. Core commits each user's identity update before acknowledging delivery. It preserves job preferences, ignores older updates and retains a deletion marker to prevent delayed events from restoring a user. A candidate may save preferences while the initial Clerk webhook is in transit. Gateway rate limiting is in memory.

The FastAPI user management module owns candidate records, profile setup and résumé replacement. See the [candidate setup and verification guide](../apps/api/src/modules/user/README.md) for configuration, endpoints, local startup and live acceptance checks.

The API Gateway is the only public backend entry point for HiristAI. It is an Express reverse proxy located in `apps/api-gateway`. It forwards requests to internal HTTP services without exposing their addresses to clients.

## Implementation structure

The gateway follows a layered SOLID design inside the existing `apps/api-gateway/src` folder:

```text
server → app → routes → proxy
             └→ middleware
config → all layers
errors → middleware, routes, proxy
```

- `config` validates server-side configuration once at startup.
- `errors` defines stable error codes and the public error envelope.
- `middleware` owns request context, security, method policy, and rate limiting.
- `proxy` owns service resolution, cached proxy handlers, header policies, and upstream failure mapping.
- `routes` registers health/readiness and versioned service routes only.
- `app.ts` composes the HTTP application; `server.ts` owns startup and graceful shutdown.

Proxy middleware is created once per configured service and reused for subsequent requests. On `SIGTERM` or `SIGINT`, the gateway stops accepting new connections, drains existing connections for up to ten seconds, then closes remaining sockets.

## Temporary development plan

1. Validate all gateway configuration at startup.
2. Build the Express middleware pipeline for request IDs, logging, security headers, CORS, and IP rate limits.
3. Expose the gateway liveness endpoint and token-protected core-readiness endpoint.
4. Resolve `/api/v1/<service-name>/*` dynamically from configuration.
5. Route configured core-module names to the core API and configured AI names to their respective AI upstreams.
6. Strip the public service prefix while streaming the suffix path, query string, request body, and safe headers unchanged.
7. Convert gateway-owned unknown-route, method, rate-limit, unavailable-service, and timeout conditions to one error format.
8. Test proxy behavior against temporary local core and AI upstreams.
9. Authenticate public requests in the gateway. Keep database access and feature logic in Core.

## Decisions and assumptions

- The gateway is an Express application in the existing `apps/api-gateway` folder; it is not a new service repository or a new directory structure.
- The gateway is an HTTP proxy even though HiristAI is a modular monolith. This keeps public clients separate from private core and AI addresses.
- Module names are configured through `CORE_SERVICE_NAMES`, so future modules can be added without changing routing source code.
- AI names are declared separately through `AI_SERVICE_NAMES`. A declared name with no `AI_SERVICE_URLS` entry returns `503 AI_SERVICE_UNAVAILABLE` rather than falling through to the core API.
- Request body parsers are intentionally not mounted before proxy routes, so request bodies remain streamable to upstream services.
- The gateway is designed for the existing 100-user private-beta target and uses an in-memory limiter initially. Move the limiter to Redis before running more than one gateway process.
- The gateway uses layered SOLID modules rather than a single server file. Each layer has one responsibility and depends only on explicit inputs.

## Public routes

```text
GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS /api/v1/<service-name>/*
POST /webhooks/clerk
GET /.well-known/hiristai-internal-jwks.json
GET /health
GET /ready
```

`<service-name>` is configuration-driven. Names in `CORE_SERVICE_NAMES` proxy to `CORE_API_URL` (`users,job-sources,job-ingestion,candidate,resumes,matching,application-assistant,applications`). Names in `AI_SERVICE_NAMES` proxy to the matching entry in `AI_SERVICE_URLS`.

The gateway removes `/api/v1/<service-name>` while forwarding. For example:

```text
Public:   /api/v1/users/profile
Upstream: /profile

Public:   /api/v1/job-ingestion/jobs?q=python
Upstream: /jobs?q=python

Public:   /api/v1/job-sources/sources
Upstream: /sources
```

Request bodies and query parameters are streamed unchanged. The gateway verifies the client's Clerk session, mints a short-lived Ed25519 internal JWT (`Authorization: Bearer <internal-jwt>`), and forwards only `Accept`, `Content-Type`, `User-Agent`, the generated `X-Request-Id`, and safe custom `X-*` headers. It strips client `Authorization`, host, content-length, forwarding, readiness-token, `X-Internal-*`, and hop-by-hop headers.

### Implemented Core API routes (`apps/api`, behind gateway)

| Gateway Path | Upstream Path | Auth | Purpose |
|---|---|---|---|
| `GET /api/v1/users/profile` | `GET /profile` | Candidate JWT | Read preferences, active resume & parsing status |
| `POST /api/v1/users/profile` | `POST /profile` | Candidate JWT | Save or update candidate preferences |
| `POST /api/v1/users/profile/resume` | `POST /profile/resume` | Candidate JWT | Upload PDF/DOCX resume to private storage |
| `POST /webhooks/clerk` | `POST /internal/webhooks/clerk` | Svix → Service JWT | Sync `user.created`, `user.updated`, `user.deleted` |
| `GET /api/v1/job-ingestion/jobs` | `GET /jobs` | Candidate JWT | Search standardized jobs with filters & pagination |
| `GET /api/v1/job-ingestion/jobs/{job_id}` | `GET /jobs/{job_id}` | Candidate JWT | Job detail, ghost-risk signals, and source provenance |
| `POST /api/v1/job-ingestion/jobs/{job_id}/verify` | `POST /jobs/{job_id}/verify` | Admin JWT | Verify canonical job URL availability |
| `GET /api/v1/job-sources/sources` | `GET /sources` | Admin JWT | List job sources and circuit-breaker health |
| `POST /api/v1/job-sources/sources` | `POST /sources` | Admin JWT | Register SSRF-validated job source |
| `POST /api/v1/job-sources/sources/{source_id}/discover` | `POST /sources/{source_id}/discover` | Admin JWT | Trigger synchronous source discovery run |
| `GET /api/v1/candidate/context` | `GET /context` | Candidate JWT | Read versioned candidate context, preferences, and evidence ledger |
| `PATCH /api/v1/candidate/preferences` | `PATCH /preferences` | Candidate JWT | Update structured candidate preferences and mark stale recommendations |
| `PATCH /api/v1/candidate/evidence/{evidence_id}` | `PATCH /evidence/{evidence_id}` | Candidate JWT | Confirm, edit, or remove extracted candidate evidence |
| `POST /api/v1/candidate/context/refresh` | `POST /context/refresh` | Candidate JWT | Enqueue background matching refresh via outbox/Celery |
| `GET /api/v1/matching/recommendations` | `GET /recommendations` | Candidate JWT | Paginated personalized job feed with buckets (`recommended`, `best_match`, `recent`, `remote`) |
| `GET /api/v1/matching/recommendations/{job_id}` | `GET /recommendations/{job_id}` | Candidate JWT | Detailed eligibility, 5-dimension deterministic breakdown, and grounded evidence |
| `POST /api/v1/matching/recommendations/{job_id}/evaluate` | `POST /recommendations/{job_id}/evaluate` | Candidate JWT | On-demand bounded AI match evaluation (`packages/ai`) |
| `POST /api/v1/matching/refresh` | `POST /refresh` | Candidate JWT | Synchronous personalized matching run |
| `GET /api/v1/matching/runs/{run_id}` | `GET /runs/{run_id}` | Candidate JWT | Inspect matching run status and metrics |
| `POST /api/v1/matching/feedback` | `POST /feedback` | Candidate JWT | Save, dismiss, unsave, or rate a recommended job |
| `GET /api/v1/matching/skill-gaps` | `GET /skill-gaps` | Candidate JWT | Aggregated skill gaps across active matched jobs |
| `GET /api/v1/resumes` | `GET /` | Candidate JWT | List candidate resumes |
| `POST /api/v1/resumes/import` | `POST /import` | Candidate JWT | Import structured Master Resume from Docling & CandidateEvidence |
| `GET/PATCH/DELETE /api/v1/resumes/{id}` | `GET/PATCH/DELETE /{id}` | Candidate JWT | Read, update (optimistic concurrency), or soft-delete resume |
| `POST /api/v1/resumes/{id}/tailor` | `POST /{id}/tailor` | Candidate JWT | Run grounded AI tailoring against target job |
| `PATCH /api/v1/resumes/suggestions/{id}` | `PATCH /suggestions/{id}` | Candidate JWT | Accept, reject, or edit a tailoring suggestion |
| `POST /api/v1/resumes/tailoring-runs/{id}/apply` | `POST /tailoring-runs/{id}/apply` | Candidate JWT | Apply accepted suggestions to a new immutable version |
| `POST /api/v1/resumes/{id}/assess` | `POST /{id}/assess` | Candidate JWT | Run deterministic ATS alignment & readability assessment |
| `POST /api/v1/resumes/{id}/export` | `POST /{id}/export` | Candidate JWT | Export PDF or DOCX via `@hiristai/resume-renderer` |
| `GET /api/v1/resumes/artifacts/{id}/download` | `GET /artifacts/{id}/download` | Candidate JWT | Download private generated PDF/DOCX artifact |
| `POST/GET/PATCH /api/v1/resumes/cover-letters` | `POST/GET/PATCH /cover-letters` | Candidate JWT | Generate, edit, approve, and export grounded cover letters |
| `POST/GET /api/v1/applications/applications` | `POST/GET /applications` | Candidate JWT | Create application draft or list candidate applications |
| `GET /api/v1/applications/applications/{id}` | `GET /applications/{id}` | Candidate JWT | Read application state, fields, documents, and approval |
| `POST /api/v1/applications/applications/{id}/prepare` | `POST /applications/{id}/prepare` | Candidate JWT | Read-only Playwright form inspection & answer drafting |
| `PATCH /api/v1/applications/applications/{id}/answers` | `PATCH /applications/{id}/answers` | Candidate JWT | Confirm/edit screening answers (revokes prior approval) |
| `POST /api/v1/applications/applications/{id}/approve` | `POST /applications/{id}/approve` | Candidate JWT | Bind immutable approval hash & declarations |
| `POST /api/v1/applications/applications/{id}/submit` | `POST /applications/{id}/submit` | Candidate JWT | Execute dry-run or approved isolated Playwright submission |
| `POST /api/v1/applications/applications/{id}/cancel` | `POST /applications/{id}/cancel` | Candidate JWT | Cancel application draft or pending run |
| `GET/PATCH /api/v1/applications/answer-bank` | `GET/PATCH /answer-bank` | Candidate JWT | Manage reusable candidate screening answers |
| `GET /health` | `GET /health` | Internal | Core liveness check |
| `GET /ready` | `GET /ready` | Internal | Core DB + Alembic migration readiness check |

## Configuration

Copy `apps/api-gateway/.env.example` into the environment used to run the gateway. Configuration is validated during startup.

- `CORE_API_URL` is required and remains private.
- `CORE_SERVICE_NAMES` is a comma-separated list of names routed to the core API. Add a new modular-monolith service name here without changing gateway source.
- `AI_SERVICE_NAMES` declares public AI service names. A declared name with no URL is intentionally unavailable.
- `AI_SERVICE_URLS` is a JSON map, for example `{"resume-ai":"http://localhost:4010"}`.
- `CORS_ALLOWED_ORIGINS` is mandatory outside development. Development allows all origins.
- `READINESS_TOKEN` protects `/ready` through the `X-Readiness-Token` request header.

## Responses owned by the gateway

Gateway failures use one JSON envelope:

```json
{
  "error": {
    "code": "ROUTE_NOT_FOUND",
    "message": "The requested route does not exist.",
    "requestId": "f3e6a2e3-..."
  }
}
```

- `404 ROUTE_NOT_FOUND`: an unknown route or service name.
- `405 METHOD_NOT_ALLOWED`: a method other than `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD`, or `OPTIONS`; includes `Allow`.
- `429 RATE_LIMITED`: more than 50 requests per minute from one IP, except `/health`.
- `502 UPSTREAM_UNAVAILABLE`: a configured upstream cannot be reached.
- `503 AI_SERVICE_UNAVAILABLE`: a declared AI service does not have a configured URL.
- `503 CORE_API_UNAVAILABLE`: the core API failed the protected readiness probe.
- `504 UPSTREAM_TIMEOUT`: the core API exceeds 30 seconds or an AI API exceeds 60 seconds.

`/health` checks only the gateway process. `/ready` requires the readiness token and checks the configured core service's `/health` endpoint.

## Local commands

```bash
if (!(Test-Path apps/api-gateway/.env)) { Copy-Item apps/api-gateway/.env.example apps/api-gateway/.env }
npm run gateway:dev
npm run gateway:test
npm run gateway:check-types
```


## Applications & Intelligent Execution Events (TASK-08 / TASK-08A)

- `POST /api/v1/applications`: Create a `DRAFT` application bound to `job_id`, `destination_url` (SSRF-validated), and approved resume/cover-letter artifact hashes.
- `POST /api/v1/applications/{id}/prepare`: Enqueue read-only `prepare_application_task` to discover form fields (including `[role="combobox"]` and complexity markers) and draft screening answers without transmitting PII.
- `PATCH /api/v1/applications/{id}/answers`: Confirm candidate screening answers (invalidates prior approvals and increments `version_lock`).
- `POST /api/v1/applications/{id}/approve`: Issue time-bounded `ApplicationApproval` (`approval_hash` over profile, job, destination, form schema, field values, answers, and document hashes).
- `POST /api/v1/applications/{id}/submit`: Enqueue `submit_application_task` (`dry_run` or live approved execution). Uses hybrid deterministic + AIHawk LiteLLM execution and transitions to `SUBMITTED`, `SUBMISSION_UNCERTAIN` (never auto-retried), `MANUAL_ACTION_REQUIRED`, or `FAILED`.
- `GET /api/v1/applications/{id}/events`: Returns immutable `ApplicationEvent` timeline; `SUBMITTED` events record `execution_mode`, `agent_steps`, and `tokens_used`.


## TASK-09B & TASK-09C Endpoints & Event Catalog

- **Tracker, Interviews & Calendar (`CORE_SERVICE_NAMES`: `tracker`, `interviews`, `calendar`):**
  - `GET/POST /api/v1/tracker/tracker/applications`, `GET/PATCH /applications/{id}`, `POST /applications/{id}/transition`, `POST /applications/{id}/notes`
  - `GET/POST /api/v1/interviews/interviews`, `PATCH /interviews/{id}`, `GET/POST /interviews/assessments`, `PATCH /interviews/assessments/{id}`
  - `GET/POST /api/v1/calendar/calendar/events`, `PATCH /events/{id}`, `POST /events/{id}/cancel`, `POST /events/{id}/sync`, `GET /events/{id}/export.ics`
- **Notifications, Alerts, Follow-ups & Reminders (`CORE_SERVICE_NAMES`: `notifications`, `job-alerts`, `followups`, `reminders`):**
  - `GET /api/v1/notifications/notifications` (`unread_only`, `category`, `q`), `GET /unread-count`, `GET /stream` (SSE), `PATCH /{id}/read`, `PATCH /{id}/unread`, `POST /read-all`, `POST /{id}/archive`, `GET/PATCH /preferences`
  - `GET/POST /api/v1/job-alerts/job-alerts`, `POST /preview`, `GET/PATCH/DELETE /{id}`, `POST /{id}/pause`, `POST /{id}/resume`, `GET /{id}/matches`
  - `GET /api/v1/followups/followups` (`bucket`), `GET /{id}`, `POST/PATCH /{id}/draft`, `POST /{id}/copy`, `POST /{id}/snooze`, `POST /{id}/dismiss`, `POST /{id}/complete`
  - `GET/POST /api/v1/reminders/reminders`, `PATCH/DELETE /{id}`
- **Downstream Events Emitted (for TASK-09D):** `notification.created`, `notification.read`, `job_alert.created`, `job_alert.match_detected`, `followup.draft_created`, `followup.completed`, `reminder.delivered`, `digest.generated`.

## TASK-09D Career Analytics, Unified Dashboard & MCP Endpoints

- **Career Analytics (`CORE_SERVICE_NAMES`: `analytics`, `dashboard`):**
  - `GET /api/v1/analytics/analytics/overview?window=7d|30d|90d|all|custom&source=&employer=&role=&outcome_stage=`
  - `GET /api/v1/analytics/analytics/application-funnel?window=30d`
  - `GET /api/v1/analytics/analytics/application-activity?window=30d`
  - `GET /api/v1/analytics/analytics/response-statistics?window=30d`
  - `GET /api/v1/analytics/analytics/source-performance?window=30d`
  - `GET /api/v1/analytics/analytics/role-performance?window=30d`
  - `GET /api/v1/analytics/analytics/employer-performance?window=30d`
  - `GET /api/v1/analytics/analytics/resume-performance?window=all`
  - `GET /api/v1/analytics/analytics/skill-insights`
  - `GET /api/v1/analytics/analytics/career-insights?window=30d` & `POST /api/v1/analytics/analytics/career-insights/refresh?window=30d`
  - `GET /api/v1/analytics/analytics/export?export_type=applications|sources|resumes&window=30d` (CSV formula-injection escaped with leading `'`)
  - `GET /api/v1/dashboard/dashboard/overview` (Unified command center summary: approvals, unread notifications, upcoming interviews, pending assessments, due follow-ups, job alerts, recommendations, integration health, and 30d career summary)
- **Authorized MCP Tools (`packages/mcp-tools`, strict `clerk_id` tenant scoping):**
  - `get_career_overview`, `get_application_analytics`, `get_application_funnel`, `get_response_statistics`, `get_source_performance`, `get_resume_version_insights`, `get_skill_gap_summary`, `get_career_activity`, `get_career_insights`.
