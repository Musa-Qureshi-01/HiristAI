# HiristAI API Contracts and Workflows

Static contract index for current routes. Router source and Pydantic schema files are the precise request/response contract; this guide gives method/path, intent and lifecycle without duplicating every field definition. Core endpoints are reachable through the gateway as `/api/v1/{serviceName}/{Core path}` where the service alias is set by `CORE_SERVICE_NAMES`. The gateway consumes the service segment. Error envelope: `{ "error": { "code", "message", "requestId" } }`. User identity is carried as an internal JWT, never trusted from a client-supplied identity header.

## Authentication and middleware flow

1. Browser signs in through Clerk hosted account portal (`@hiristai/auth` creates URLs; web Clerk SDK handles active session) and obtains a session bearer.
2. Gateway Clerk middleware validates session, authorized parties and session status. `OPTIONS` passes the explicit auth middleware path.
3. Gateway signs a short-lived Ed25519 JWT: issuer/audience from env, subject Clerk user ID, session id, scope `["user:request"]`, `iat/exp/jti`, active `kid`.
4. Proxy drops inbound Authorization and forwarding/internal headers, sets `host`, request id, and internal bearer. Core fetches JWKS from gateway and verifies EdDSA, issuer, audience, mandatory claims, then exact user scope + `user_` subject + nonempty session.
5. Router receives `User`; service resolves candidate profile by Clerk ID and scopes DB access to it. Mutations normally run inside SQLAlchemy transaction. `user.deleted` webhook uses a separately scoped service JWT tied to Svix delivery ID, soft-deletes candidate and clears identifying/profile fields.
6. CORS, Helmet, request id, Pino and process-local IP rate limiting run at Gateway; Core adds private no-store response header. `/ready` at Gateway is separately protected with `X-Readiness-Token`; Core readiness checks DB/migration.

## Endpoint catalog

### Identity and profile — Core router `modules/user/routes.py`

| Core method/path | Contract and behavior |
|---|---|
| `GET /profile` | `User` auth; returns preferences, selected resume metadata/parse status, completion flag. |
| `POST /profile` | Body `Preferences`; stores candidate preferences and returns profile view. |
| `POST /profile/resume` | Raw bytes; headers `X-Upload-Id` UUID, `X-File-Name`, optional `X-Previous-Resume`; PDF/DOCX only, ≤5 MiB; upload reservation + S3 + durable parse state. |
| `POST /internal/webhooks/clerk` | Service JWT `webhooks:clerk:deliver`, header `X-Clerk-Svix-Id` matching JWT `event_id`; only gateway-verified Clerk event types reach it. |

### Job discovery/catalog — service alias commonly `job-ingestion`; Core `job_search/api/*`

| Core method/path | Contract and behavior |
|---|---|
| `GET /jobs` | Authenticated paged `JobSearchResponse`; role (repeatable), q, region, remote_type, seniority, employment_type, skill, status, sort (`newest`, `posted_at`, `match`, `ghost_risk_asc`), page/page_size. |
| `GET /jobs/titles` | Authenticated title suggestions; `q`. |
| `GET /jobs/{job_id}` | Job detail + provenance and verification/risk metadata. |
| `GET /sources` | Admin-only source list and circuit state. |
| `POST /sources` | Admin-only `JobSourceCreate`, outbound URL validation where source is URL. |
| `POST /sources/{source_id}/discover` | Admin-only source discovery; returns run counters/status. Currently synchronous route code. |
| `POST /jobs/{job_id}/verify` | Admin-only immediate availability check. |

The active router is `modules/job_search/api` and is mounted as `jobs_router` in `main.py`. `modules/jobs/routes.py` is a duplicate/older set and is not mounted by that entrypoint. Discovery and verification use provider registry, URL safety, normalization, persistence and outbox; availability verification is also periodic.

### Matching — alias `matching`; Core `modules/matching/router.py`

| Core method/path | Contract and behavior |
|---|---|
| `GET /context` | Candidate context/evidence view. |
| `PATCH /preferences` | `CandidatePreferencesPatch`. |
| `PATCH /evidence/{evidence_id}` | `CandidateEvidencePatch`. |
| `POST /context/refresh` | Enqueue context refresh; 202 + run view. |
| `GET /recommendations` | Paged feed; bucket/status/q/page/page_size. |
| `GET /recommendations/{job_id}` | Detailed deterministic match. |
| `POST /recommendations/{job_id}/evaluate` | Force AI evaluation. |
| `POST /refresh?use_ai=` | Synchronous per-user matching run in current router code. |
| `GET /runs/{run_id}` | Owned run status/counters. |
| `POST /feedback` | `FeedbackCreate`; records candidate action. |
| `GET /skill-gaps` | Candidate skill gap list. |

### Resume studio — alias `resumes`; Core `modules/resumes/router.py`

| Core method/path | Contract and behavior |
|---|---|
| `GET /templates`, `GET /` | List template catalog / owned resumes. |
| `POST /`, `POST /import` | Create blank or import master resume (`ResumeView`, 201). |
| `GET /{resume_id}`, `PATCH /{resume_id}`, `DELETE /{resume_id}` | Read/update/delete owned resume. |
| `GET /{resume_id}/versions` | Version history. |
| `POST /{resume_id}/versions/{version_id}/restore` | Restore version. |
| `POST /{resume_id}/versions/{version_id}/approve` | Mark version reviewed/approved. |
| `POST /{resume_id}/tailor?use_ai=` | Create tailoring run (AI optional). |
| `GET /tailoring-runs/{run_id}`, `POST /tailoring-runs/{run_id}/apply` | Read run and apply proposed changes. |
| `PATCH /suggestions/{suggestion_id}` | Accept/reject/edit suggestion. |
| `POST /{resume_id}/assess` | ATS/evidence assessment. |
| `POST /{resume_id}/export` | Create private export artifact. |
| `GET /artifacts/{artifact_id}/download` | Authenticated artifact download. |
| `POST /cover-letters`, `GET/PATCH /cover-letters/{cl_id}`, `POST /cover-letters/{cl_id}/export` | Cover letter CRUD/export. |

Body and response schemas live in `modules/resumes/schemas.py`; service is `application/resume_service.py`; evidence constraints in `domain/evidence_validator.py`.

### Applications — alias `applications`; Core `modules/applications/router.py`

| Core method/path | Contract and lifecycle |
|---|---|
| `GET /applications`, `POST /applications` | List owned applications; create a draft from `ApplicationCreate` (201). |
| `GET /answer-bank`, `PATCH /answer-bank` | List/upsert candidate-approved reusable answers. |
| `GET /application-runs/{run_id}` | Read owned run. |
| `GET /applications/{app_id}` | Owned application/questions/answers/documents/approval. |
| `POST /applications/{app_id}/prepare` | Inspect target and propose questions/answers; returns `{application, run}`. |
| `PATCH /applications/{app_id}/answers` | User edits answers; material edits revoke approvals. |
| `POST /applications/{app_id}/approve` | `ApproveRequest`; explicit declarations and approval hash/version. |
| `POST /applications/{app_id}/submit` | `SubmitRequest` (includes dry_run); state and approval rechecked; returns `{application, run}`. |
| `POST /applications/{app_id}/cancel` | Cancel owned application. |
| `GET /applications/{app_id}/events` | Event history. |

State and schema details: `schemas.py`, `domain/state_machine.py`, `domain/approval_policy.py`, `domain/answer_validation.py`, `application/application_service.py`. Intended path is draft → prepare → resolve missing answers → user approves current immutable version → submit attempt → submitted, uncertain, blocked, or failed. Code also defines Celery application tasks; route code itself calls service functions in-process, so HTTP/worker separation must be confirmed at release time.

### Integrations and response intelligence

| Alias | Core method/path | Contract |
|---|---|---|
| `integrations` | `GET /integrations` | Provider connection overview. |
|  | `POST /integrations/{provider}/connect` | Begin OAuth; returns authorization URL/state response. |
|  | `GET /integrations/{provider}/callback` | OAuth code/state callback; gateway has dedicated callback forwarder. |
|  | `GET /integrations/{connection_id}` | Connection details. |
|  | `POST /integrations/{connection_id}/sync` | Start/request sync; returns sync run. |
|  | `DELETE /integrations/{connection_id}` | Revoke/disconnect. |
| `email-intelligence` | `GET /email-intelligence/messages` | Filter messages by connection/category/query/limit (1–100). |
|  | `GET /email-intelligence/messages/{message_id}` | Owned message detail. |
| `responses` | `GET /responses` | Filter classifications by category/review/application/limit. |
|  | `POST /responses/{classification_id}/correct` | User correction. |
|  | `POST /responses/{classification_id}/link` | Link classification to owned application. |
|  | `POST /responses/{classification_id}/unlink` | Remove link. |

Schemas: `modules/integrations/schemas.py`, `modules/response_intelligence/schemas.py`. Flow: OAuth state + PKCE → external authorization → gateway callback → Core credential exchange/state validation/encryption → provider sync → sanitized message persistence/classification → candidate correction/link → tracking event/task.

### Tracker, interviews, calendar

| Alias | Core methods and paths | Contract |
|---|---|---|
| `tracker` | `GET/POST /tracker/applications`; `GET/PATCH /tracker/applications/{tracking_id}`; `POST .../{tracking_id}/transition`; `GET .../{tracking_id}/timeline`; `GET/POST .../{tracking_id}/notes` | List/create/update, guarded status transitions and owned history/notes. See `tracking/schemas.py`, `domain/transition_policy.py`. |
| `interviews` | `GET/POST /interviews`; `GET/POST /interviews/assessments`; `PATCH /interviews/assessments/{assessment_id}`; `PATCH /interviews/{interview_id}` | Interview and assessment list/create/update. See `interviews/schemas.py`. |
| `calendar` | `GET/POST /calendar/events`; `GET /calendar/connections`; `GET/PATCH /calendar/events/{event_id}`; `POST .../{event_id}/cancel`; `POST .../{event_id}/sync`; `GET .../{event_id}/export.ics` | CRUD/cancel/sync and ICS download. ICS import parser has size cap/safe parsing. See `calendar/schemas.py`. |

### Notifications, alerts, followups, reminders

| Alias | Core paths | Contract |
|---|---|---|
| `notifications` | `GET /notifications`, `/unread-count`, `/stream`, `/preferences`; `PATCH /preferences`; `POST /read-all`; `GET /{id}`; `PATCH /{id}/read`, `/unread`; `POST /{id}/archive` | Paged inbox, count, server-sent event stream, preference and read/archive changes. |
| `job-alerts` | `GET/POST /job-alerts`; `POST /job-alerts/preview`; `GET/PATCH/DELETE /job-alerts/{id}`; `POST .../{id}/pause`, `/resume`; `GET .../{id}/matches` | Rule CRUD, preview, pause/resume and owned match list. |
| `followups` | `GET /followups`; `GET /followups/{id}`; `POST/PATCH .../{id}/draft`; `POST .../{id}/copy`, `/snooze`, `/dismiss`, `/complete` | Generated/editable unsent draft and explicit user actions. No automatic email send is implied by `copy`. |
| `reminders` | `GET/POST /reminders`; `PATCH/DELETE /reminders/{id}` | Reminder CRUD; due delivery via background worker. |

## Error behavior and data writes

FastAPI maps `HTTPException` to status-specific code plus request ID; validation failures hide field detail behind a generic 422; SQLAlchemy/Boto failures become generic 503. Gateway maps unknown route 404, method 405, auth failure 401, rate limit 429, upstream unavailable 502, timeout 504 and configured AI missing 503. Error propagation generally preserves upstream status/body through proxy unless proxy fails. No global retry for arbitrary user writes is evident; idempotency is implemented per domain where present, not a universal gateway feature.

DB writes normally happen inside `sessions.begin`, giving commit-on-success and rollback-on-exception. External side effects (S3 upload, OAuth token exchange, model calls, email/provider network) cross transaction boundaries and need explicit idempotency/reconciliation. Resume upload uses durable writer claims before S3 and verifies object length. Outbox workers use leases/receipts in selected flows.

## Request lifecycle examples

### Search jobs

`apps/web/app/(candidate)/jobs/page.tsx` (server-rendered initial load via `lib/jobs.ts`) and `job-discovery.tsx` (client search) build `NEXT_PUBLIC_GATEWAY_URL/api/v1/job-ingestion/jobs`, send Clerk bearer → Gateway routes alias → Core `/jobs` → `candidate_routes.search_jobs` validates query → catalog `queries.search_jobs` applies SQL-side filters/count/page and candidate-specific matching → response `JobSearchResponse`. Detail uses `GET .../jobs/{id}` and returns description, apply/canonical URL, provenance and risk evidence.

### Create and approve an application

`POST /applications` creates owned draft from target job → `POST /applications/{id}/prepare` inspects and creates application version/questions/answer proposals → `PATCH .../answers` stores corrections and invalidates old approval → `POST .../approve` verifies declarations and computes approval hash with expiry → `POST .../submit` revalidates ownership/current version/hash/expiry and delegates to browser executor → state records submitted/uncertain/blocked/failed, run/event records are persisted. User sees run status via `GET /application-runs/{run_id}`. This path is a sensitive side effect and must be proven against deployed browser worker and execution policy before representing it as available.

### Classify an employer response

Integration task syncs provider messages → adapter maps/sanitizes content → message/classification rows persist, with relation to profile/connection → email-intelligence UI displays rows → response UI lets candidate correct/link/unlink → tracking consumer may create/update tracker, interview, assessment and event/outbox → notification worker consumes supported event types. Not every sync trigger/task delivery was confirmed by static call graph.

## Unverified API facts

Environment supplies Core service aliases, AI service URLs, origins, timeouts, readiness token, Clerk keys, signing key and provider credentials; this audit did not read `.env` or probe live services. Therefore the actual deployed service alias set, enabled OAuth scopes, concrete response redirects, database revision, upload bucket permissions, and active routes at any deployment are unknown. No OpenAPI schema was generated or live request executed, as requested by the static-only constraint.
