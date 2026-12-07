# HiristAI Dependency Map

This map captures observed imports and calls. Arrows represent runtime calls/dependency direction, not ownership endorsement. See [ARCHITECTURE_CONTEXT.md](ARCHITECTURE_CONTEXT.md) for component summaries and [COMPONENT_GUIDE.md](COMPONENT_GUIDE.md) for each package's files.

## Runtime communication

```mermaid
flowchart TD
  Web[apps/web] -->|HTTPS JSON / SSE| GW[apps/api-gateway]
  Web -->|Clerk session token| Clerk[Clerk]
  GW -->|session verification| Clerk
  GW -->|internal EdDSA JWT + forwarded request| Core[apps/api FastAPI]
  Clerk -->|Svix signed webhook| GW
  GW -->|verified body + service JWT| Core
  Web -->|Google/Microsoft OAuth browser redirect| Provider[Google / Microsoft]
  Provider -->|callback| GW
  GW -->|service JWT callback proxy| Core
  Core -->|OAuth/token/mail/calendar API| Provider
  Core --> DB[(PostgreSQL)]
  Core --> S3[(Private object storage)]
  Core -->|enqueue Celery tasks| Redis[(Redis)]
  Beat[Celery Beat] --> Redis
  Redis --> Workers[apps/workers]
  Workers --> DB
  Workers --> S3
  Workers --> AI[packages/ai / external model APIs]
  Workers --> Documents[packages/documents / Docling]
  Workers --> Integrations[packages/integrations]
  Core --> Browser[packages/browser-automation]
  MCP[packages/mcp-tools] --> DB
  MCP --> CoreServices[apps/api/src/modules service functions]
```

## Gateway route resolution

```mermaid
sequenceDiagram
  participant B as Browser
  participant G as API Gateway
  participant C as Clerk
  participant P as ProxyRegistry
  participant A as FastAPI Core
  participant D as PostgreSQL
  B->>G: /api/v1/{service}/path + Clerk bearer
  G->>C: verify session (Clerk middleware)
  C-->>G: userId, sessionId
  G->>G: sign short-lived JWT (user:request)
  G->>P: resolve configured service
  P->>A: /path + internal JWT + request ID
  A->>A: verify JWKS/issuer/audience/scope
  A->>D: profile ownership query + transaction
  D-->>A: rows
  A-->>B: JSON / normalized errors
```

`/api/v1/:serviceName` is an Express mount. The path segment `serviceName` is consumed as the routing key; the remaining suffix becomes upstream path. Thus `/api/v1/users/profile` is sent to Core as `/profile` if `users` is in `CORE_SERVICE_NAMES`, while `/api/v1/calendar/calendar/events` is sent as `/calendar/events` if `calendar` is configured. Alias names are environment supplied; this checkout has no runtime env values to confirm the complete mapping.

## Code dependency graph

```mermaid
flowchart LR
  subgraph Clients
    Web[apps/web]
    Gateway[apps/api-gateway]
  end
  Web --> AuthPkg[packages/auth]
  Web --> UI[packages/ui]
  Gateway --> Clerk[Clerk Express]
  Gateway --> Jose[jose / internal JWT]
  Gateway --> Core
  subgraph CoreLayer[apps/api]
    Router[routers + schemas]
    Services[application services]
    Domain[domain policies]
    Repos[infrastructure repositories]
    Router --> Services
    Services --> Domain
    Services --> Repos
  end
  Core --> DBPkg[packages/database]
  Core --> AIPkg[packages/ai]
  Core --> DocPkg[packages/documents]
  Core --> IntPkg[packages/integrations]
  Core --> BrowserPkg[packages/browser-automation]
  Workers[apps/workers] --> DBPkg
  Workers --> CoreLayer
  Workers --> AIPkg
  Workers --> DocPkg
  Workers --> IntPkg
  BrowserPkg --> AIPkg
  MCP[packages/mcp-tools] --> CoreLayer
  MCP --> DBPkg
  Renderer[packages/resume-renderer] --> Vendor[vendored Reactive Resume packages]
```

### Shared-package usage summary

| Consumer | Shared dependency | Observed use |
|---|---|---|
| Web | `@hiristai/auth`, `@repo/ui`, `@repo/eslint-config`, `@repo/typescript-config` | Hosted portal links, shared primitives and build/lint config. |
| Gateway | root dependencies: Express, Clerk, jose, Zod, proxy middleware, Redis/rate limiter, Helmet, CORS, Pino | Public edge, JWT, proxy and operational middlewares. |
| Core | `hiristai_database` | All DB, storage, migrations, models, readiness. |
| Core | `hirest_ai` | Optional AI operations in matching/resume/followups/applications. |
| Core | `hirest_integrations` | Provider OAuth, email/calendar clients and sanitization/crypto. |
| Core | `hirest_browser` | Application form preparation and approved submission adapter. |
| Core | `hirest_documents` | Document parsing and artifact checks where invoked. |
| Workers | `hiristai_database`, `hirest_ai`, `hirest_documents`, `hirest_integrations`, `apps/api` internals | Task persistence, AI/Docling/provider operations, shared application services. |
| MCP | `hiristai_database`, `apps/api` internals | Direct service invocation with user id argument. |
| API renderer adapter | Python document/toolchain; `packages/resume-renderer` is not shown as a direct Python dependency | Static review could not prove TS renderer is called by API. |

## Asynchronous paths

```mermaid
flowchart LR
  Upload[POST /profile/resume] --> DB[(Upload + ResumeParse durable row)]
  Beat[Beat dispatch_pending_resumes every 15s] -->|reserve dispatch lease| DB
  Beat --> Redis
  Redis --> Parse[parse_resume_artifact]
  Parse --> S3[(Read private object)]
  Parse --> Docling[DocumentParsingService / Docling]
  Parse --> DB
  Parse --> Matching[refresh_candidate_matching]
  Matching --> DB
```

```mermaid
flowchart LR
  Beat[scheduled.run_discovery] --> Jobs[discover_all_sources]
  Jobs --> Sources[provider registry / outbound HTTP]
  Jobs --> DB[(jobs + mappings + outbox)]
  Beat2[scheduled.run_maintenance] --> Reconcile[reconcile_outbox]
  Reconcile --> DB
  Reconcile --> Consumer[notification event consumer]
  Consumer --> DB
  Beat3[scheduled.dispatch_notifications] --> Notif[dispatch_due_work]
  Notif --> Email[configured email channel]
```

`Celery` has logical queues `discovery`, `verification`, `enrichment`, `ai`, `matching`, `application`, `tracking`, `resume`, `browser`, `notifications`, `analytics`, `maintenance`. `TASK_ROUTES` routes selected task patterns; unlisted tasks use the default `maintenance` queue. Six pools are documented in `queues.py`, but compose commands and local worker docs do not subscribe to all queues simultaneously. Operators need appropriate consumers and Beat as separate processes. `scheduled.sync_tracking` and `scheduled.aggregate_analytics` are currently placeholders; the existence of their queues does not create the functionality.

## Data ownership and coupling

- One SQLAlchemy `Base` and schema package is imported by Core and workers. All model families (`candidate_profiles`, jobs, context/matching, resumes/artifacts, applications, integrations/messages, tracking/interviews/calendar, notifications/alerts/followups/reminders) coexist and cross-reference with FKs.
- Current service methods often query other feature tables directly. `apps/api` service modules import shared models and several other module service functions; `apps/workers` reaches into Core source modules using path injection; MCP imports Core service functions. These choices simplify a beta deployment but are tighter than the intended facade/contracts/event-only architecture in `docs/architecture.md`.
- Outbox patterns exist for important work; notification consumer tracks receipt IDs and maps known event types. Coverage is incomplete or unverified from static inspection. Some event names and payloads are produced by services and consumed by worker-specific code, so payload evolution is a compatibility contract.
- Application module may directly depend on browser automation package while Celery contains application tasks; production worker image installation must include every imported extra.

## Architectural boundary notes

1. Gateway owns external authentication and Core JWT verification; Core still validates every token independently and keeps user ownership checks local.
2. Core routers mostly return direct feature schemas rather than a versioned `data` envelope; errors use `{error:{...}}`.
3. Domain-module URL is inferred from service alias env plus router prefix, not always identical to feature URL. Web API clients repeat gateway URL construction locally.
4. AI vendor boundary is strong inside `hirest_ai`, but prompt safety and privacy depend on every call site passing untrusted wrappers and keeping returned content bounded.
5. Browser and MCP are not standalone top-level apps in this tree. Their inclusion as packages should not be interpreted as an independently deployed service.
