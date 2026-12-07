# HiristAI Architecture Context

> Static repository analysis, 2026-12-08. This file describes code present in this checkout, distinguishes documented intent from observed behavior, and is intended as context for future IDE agent sessions. No tests, installs, service calls, or source modifications were performed for this audit.

## Executive map

HiristAI is currently a polyglot monorepo. The web application is Next.js/React, the public backend boundary is an Express API Gateway, the domain backend is one FastAPI process, and Celery workers share the PostgreSQL model package with Core. The architecture is therefore a modular monolith behind a gateway, plus asynchronous workers, rather than a set of independently deployed domain services.

```mermaid
flowchart LR
  Browser[Browser / Next.js web] -->|Clerk session bearer| Gateway[Express API Gateway]
  Gateway -->|short-lived Ed25519 internal JWT| Core[FastAPI Core]
  Gateway -->|Clerk Svix verified event + service JWT| Core
  Gateway -->|service-selected proxy| AI[Optional configured AI services]
  Core --> DB[(PostgreSQL / SQLAlchemy)]
  Core --> S3[(Private S3-compatible object storage)]
  Core -->|Celery tasks| Redis[(Redis broker / result backend)]
  Beat[Celery Beat] --> Redis
  Redis --> Workers[Celery workers]
  Workers --> DB
  Workers --> S3
  Workers --> AIpkg[packages/ai · LiteLLM]
  Workers --> Docs[packages/documents · Docling]
  Core --> Integrations[Google / Microsoft adapters]
  Workers -. only if a task is dispatched .-> BrowserPkg[packages/browser-automation]
  MCP[packages/mcp-tools] -. standalone server, no app wiring found .-> Core
```

The repository's architecture document is an intended target in places. Its claims about seven domain modules, module-owned persistence, a unified six-pool deployment, async isolation, and scheduled scans must not be read as proof of current runtime behavior. Current code has one FastAPI app mounting many routers, one shared `Base` and broad model set, and several database-backed services that execute synchronously in request handlers.

## Runtime components

| Component | Purpose and implementation | Entrypoint / important files | Observed boundary |
|---|---|---|---|
| `apps/web` | Candidate UI, landing page and dashboard. Next.js App Router, client feature workspaces, Clerk session SDK, direct fetches to Gateway. | `app/`, `components/`, `features/*/{api,components}`, `lib/profile.ts`, `lib/jobs.ts`, `proxy.ts`, `package.json` | Uses `NEXT_PUBLIC_GATEWAY_URL` (falls back to localhost in many clients) and sends `Authorization: Bearer` from Clerk. Landing README explicitly says early access form is client-only and product previews are illustrative. |
| `apps/api-gateway` | Public Express gateway: request ID, Helmet/CORS/Pino, rate limit, Clerk middleware, internal token minting, configured proxy selection, webhooks and readiness. | `src/server.ts` → `src/app.ts`; `config/gateway-config.ts`; `middleware/*`; `auth/internal-jwt-signer.ts`; `proxy/*`; `routes/*` | `/api/v1/:serviceName/*` routes to a configured Core or AI target. The `serviceName` segment is stripped by the mounted Express route. Core user identity is reissued as an internal JWT. |
| `apps/api` | FastAPI Core domain application. Routers are mounted directly on one app. Sync SQLAlchemy sessions are opened per request; async handlers use threadpool for selected blocking work. | `src/main.py`; `src/modules/*` | Owns authentication verification, profile/uploads, catalog, matching, applications, documents, integrations, tracking, notifications, calendar, alerts, followups and reminders. |
| `apps/workers` | Celery task app and Beat scheduler for resume parsing, job discovery/verification, matching, notifications, outbox work, integrations and workflows. | `src/hirest_workers/celery_app.py`, `queues.py`, `tasks/*` | Redis/Kombu task envelope; tasks share DB models and often import Core application services by adding `apps/api` to `sys.path`. That is operational code reuse, but an architectural coupling. |
| `packages/database` | SQLAlchemy models, engine/session configuration, migration helpers, readiness, resume dispatch claims and S3 client. Alembic migrations 0001–0011. | `src/hiristai_database/*`, `migrations/versions/*`, `alembic.ini` | Shared by API and workers; one database schema and metadata graph, not physically isolated module schemas. |

## Shared packages and auxiliary workspaces

| Package | Role | Main implementation |
|---|---|---|
| `packages/ai` (`hirest_ai`) | Provider-neutral LiteLLM gateway, tier selection, prompt registry, structured output contracts, cost/privacy policies and fallback adapter. | `src/hirest_ai/{gateway,litellm_adapter,policies,contracts,config}.py`, versioned YAML prompts. |
| `packages/documents` (`hirest_documents`) | Byte-based document parsing and normalized parse result via Docling adapter; consumed by resume worker. | `service.py`, `docling_adapter.py`, `contracts.py`. |
| `packages/integrations` (`hirest_integrations`) | Google/Microsoft OAuth, mail/calendar provider adapters, credential encryption helper and HTML/text sanitization. | `*_adapter.py`, `calendar/*`, `crypto.py`, `sanitizer.py`, `contracts.py`. |
| `packages/browser-automation` (`hirest_browser`) | Playwright form inspection, approved submission execution and AIHawk-derived agent/tool helpers. It is imported by application domain service, but worker task dispatch and production runtime wiring are not demonstrated by inspected code. | `submission_executor.py`, `form_inspector.py`, `execution_policy.py`, `agent/*`, `tools/*`, `upstream/aihawk/*`. |
| `packages/mcp-tools` (`hirest_mcp`) | MCP server exposing a set of candidate/job/tracker/calendar/follow-up/notification tool operations; accesses Core services directly. | `server.py`, `tools.py`. No launch/integration from API or worker found. |
| `packages/resume-renderer` | TypeScript package facade and CLI for JSON resume schema, PDF/DOCX generation; largely re-exports vendored Reactive Resume workspaces. | `src/index.ts`, `src/cli.ts`, `vendor/{schema,resume,pdf,docx,utils,fonts}`. API has a Python renderer adapter; integration of this TS package with that path was not established. |
| `packages/auth` (`@hiristai/auth`) | Builds Clerk hosted portal sign-in/sign-up URLs from configured origins. | `src/index.ts`. Frontend also uses Clerk SDK directly. |
| `packages/ui` (`@repo/ui`) | Small React component set shared by web, including button/card/code. | `src/*.tsx`. Web contains a separate local UI component set too. |
| `packages/eslint-config`, `packages/typescript-config` | Shared lint and TS settings for workspaces. | root config files and package manifests. |
| `infrastructure` | Python image and local Redis/API/worker compose deployment. | `Dockerfile.python`, `docker-compose.dev.yml`. It does not define a production stack. |

`packages/resume-renderer/vendor` is a substantial vendored implementation. It is a dependency implementation boundary, not evidence that HiristAI maintains every vendored algorithm. `apps/browser-automation` and `apps/scheduler` shown in the root README's old tree do not exist as top-level app directories in this checkout; browser code is a shared package and Beat is part of workers.

## Module responsibilities in Core

FastAPI registers routers in `apps/api/src/main.py` (lines 69–83). Router paths and workflow details are catalogued in [API_WORKFLOWS.md](API_WORKFLOWS.md); component internals are in [COMPONENT_GUIDE.md](COMPONENT_GUIDE.md).

- `user`: verifies gateway-minted JWT claims, candidate profile/preferences, durable upload reservation, S3 resume upload, Clerk webhook projection and account cleanup.
- `job_search`: provider registry and discovery, URL safety, normalization/enrichment, availability verification, job catalog queries and admin endpoints. `jobs/` is a parallel older/duplicate implementation; its router is not mounted in the current `main.py`.
- `matching`: candidate preferences/evidence/context, deterministic scoring/eligibility, optional AI evaluation, recommendation feed/feedback/skill gaps.
- `resumes`: resume studio, versioning, evidence guardrails, tailoring/assessment, cover letters and export artifacts; delegates to domain/application/repository/renderer adapter.
- `applications`: draft/prepare/answer/approve/submit lifecycle, immutable approval hash/expiry, answer bank and event history. Browser adapter is imported here.
- `integrations`: OAuth state/callback, encrypted provider credentials, sync runs and Google/Microsoft adapters.
- `response_intelligence`: email messages and classified response correction/linking, with database correlation and downstream tracking events.
- `tracking`: user-managed application records, outcome transitions, notes, timeline, and response-event consumption.
- `interviews`: interviews and assessments attached to career outcomes.
- `calendar`: career events, ICS safe parsing/export, optional calendar sync.
- `notifications`: inbox/preferences/stream/read state and an outbox consumer/email channel.
- `job_alerts`: alert rule CRUD, match preview and scheduled match creation.
- `followups`: derives follow-ups from application outcome; user-edited AI drafts and explicit copy/dismiss/snooze/complete actions.
- `scheduling`: reminder CRUD, due dispatch and lease/reclaim behavior.

## Request and worker execution

### Candidate request

1. Browser uses Clerk SDK `getToken()` or server `auth().getToken()` and sends a bearer token to `NEXT_PUBLIC_GATEWAY_URL`.
2. Gateway request context assigns/validates `X-Request-Id`; Helmet/CORS/Pino and IP-keyed in-memory rate limit run.
3. Clerk Express middleware populates auth state; `/api/v1/:serviceName/*` requires authenticated session except `OPTIONS`.
4. `InternalJwtSigner.signUserToken` creates an EdDSA JWT with issuer/audience, `sub=userId`, `sid`, `scope=[user:request]`, `iat`, `exp`, `jti`, and configured key ID.
5. Proxy registry chooses configured Core or AI target, strips/rewrites hop headers, replaces authorization, sets request ID and forwards.
6. FastAPI `claims` loads the gateway JWKS and validates issuer/audience, EdDSA, required time and ID claims. `current_user` requires the user scope, a `user_` subject and session id.
7. Router/service resolves profile by Clerk ID and checks ownership; opens `sessions.begin()`; SQLAlchemy transaction commits on normal exit and rolls back on exception. Response is `Cache-Control: private, no-store`; API errors are normalized to `{error:{code,message,requestId}}` for registered exception types.

### Resume upload / parsing

The API streams the body with a 5 MiB cap, validates filename and PDF/DOCX structure, hashes bytes, reserves an upload and writer token in PostgreSQL before storage access, uploads and HeadObjects S3, then atomically publishes profile resume and `ResumeParse` row. Beat dispatches ready rows to Redis; worker claims row, downloads bounded bytes, parses with Docling (`enable_ocr=False`), stores structured parse, writes outbox event and queues matching refresh. Failure codes/retryability are persisted. Existing behavior and maintenance expectations are noted in `packages/database/README.md` and `apps/workers/README.md`.

### OAuth and email/calendar

1. Authenticated `POST /integrations/{provider}/connect` stores one-time state/PKCE and returns provider authorization URL.
2. Gateway's public callback route forwards provider/query to Core with a narrowly scoped service JWT; Core callback exchanges code, validates state, saves encrypted credentials and redirects to web return URL.
3. `POST /integrations/{connectionId}/sync` returns/starts a run; Celery integration task uses adapters to fetch mail/calendar, sanitize message content, persist messages and classifications/events. Exact scheduler/task coverage varies by workflow; a task being defined does not prove every route dispatches it.

## Data architecture and security boundaries

- PostgreSQL is authoritative; SQLAlchemy ORM and Alembic are centralized in `packages/database`. Alembic files 0001–0011 create profile/uploads/parses, discovery, matching/pgvector, resume studio, applications, integrations/responses, tracking/calendar, alerts/followups/notifications/reminders.
- `candidate_profiles.clerk_id` is the external identity key (Clerk webhook projection); candidate rows are soft-deleted, email/preferences nulled, and resume pointer removed on `user.deleted`.
- S3-compatible private object storage holds upload/artifact bytes; DB rows hold object keys. Resume route validates content and upload state; worker reads only configured bucket.
- Domain events/outbox events couple job/resume/application/etc. changes to notification and other consumers. Workers use claim/lease/retry/idempotency patterns in several flows, but some scheduled flows are placeholders.
- User-level authorization is largely ownership-by-profile lookup in each service. It is not a gateway-level role system. Admin source endpoints check JWT `role` or `admin:jobs`, whereas gateway-minted user tokens only set `user:request` (audit finding).
- AI prompt content, resume text, job listing descriptions and mail bodies are external/untrusted inputs. AI library wraps some input and validates structured outputs; inspect each call site for actual use. AI outputs are proposals and should remain subject to user review.
- Application submission is meant to be approval-gated: answer edits revoke approval; approval binds a hash to version/declarations and expires; submit rechecks. User's final-submit policy is documented, but full safe production execution needs the browser worker and manual review contract to be live and proven.

## Supported decisions versus inferred intent

**Supported by implementation/docs:** one Core app and one database package; shared Celery/Redis; Clerk is hosted identity provider; Ed25519 internal token boundary; private object storage; explicit schema and migrations; versioned prompt YAML; manual approval state in application service; response cache disabled.

**Documented target or inference, not a guarantee:** deployable independent domain modules, service-per-module isolation, broad event-driven-only interactions, durable delivery for every domain event, six distinct worker pools, production external service config, operator least privilege, provider quota enforcement and 100-user capacity. Current source must be inspected before using these as facts.

## Static-analysis limitations

No runtime configuration (`.env`), deployed topology, cloud IAM, database grants/current migration revision, live Clerk/OAuth app setup, provider terms/quotas, log sink, DNS behavior, queue backlog, secrets manager, or production feature flags were verified. No code was executed and no tests were run. A credential-pattern scan found only empty/example variables and test placeholders in the searched tracked source; this is not a history, binary, dependency, or external secret scan.
