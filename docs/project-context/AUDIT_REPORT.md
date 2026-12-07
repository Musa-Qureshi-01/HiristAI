# HiristAI Critical Audit Report

**Scope:** static analysis of repository source and project docs on 2026-12-08. No tests, builds, installs, live endpoints, cloud accounts, runtime env, or database were accessed. Findings describe code-level risks, not confirmed production incidents. Severity reflects likely impact if the relevant path is deployed; confidence reflects evidence strength.

## Executive assessment

The repository has substantial domain coverage and several sound foundations: gateway-issued short-lived internal identity tokens, per-user profile lookups, upload size/type checks and durable upload claims, approval hashing, selected outbox/receipt patterns, URL checks and structured AI outputs. It is not yet possible to conclude production readiness from this checkout. Highest priority issues are the application submission race, inaccurate job verification state, unreachable admin authorization design, browser automation/runtime packaging and deployment/config uncertainty.

## Findings

| ID | Priority | Finding | Confidence |
|---|---|---|---|
| F-01 | High | Newly ingested jobs are persisted as verified before an availability probe. | High |
| F-02 | High | Gateway-minted user token cannot satisfy Core admin source-route policy. | High |
| F-03 | Critical | Application submission has a check-then-act race around the external side effect. | High |
| F-04 | High | Browser automation blocks API transactions and task dispatch is not wired into routes. | High |
| F-05 | Medium | Beat tasks for tracking and analytics report success without doing the named work. | High |
| F-06 | Medium | Duplicate job implementations and model ownership are drift risks. | High |
| F-07 | Medium | Outbound URL validation resolves DNS before HTTP, but the client later resolves hostname again. | Medium |
| F-08 | Medium | Gateway IP rate limiting is per-process and depends on one-hop proxy trust. | High |
| F-09 | Medium | `trust proxy = 1` is unsafe if deployed behind a different proxy chain or if direct access is allowed. | Medium |
| F-10 | Medium | User email/content and AI prompt data traverse third parties; current protection is call-site dependent. | Medium |
| F-11 | Medium | MCP operations accept a caller-supplied Clerk ID at service boundary; server auth binding is not evident. | High |
| F-12 | Medium | Runtime environment/deployment contracts are incomplete or inconsistent across docs and images. | High |
| F-13 | Low | User-facing job UI labels every result as a “verified opening” regardless of verification state. | High |
| F-14 | Low | Gateway OAuth callback relays upstream `Location` without validating redirect origin. | Medium |
| F-15 | Low | Unmounted legacy job route uses in-memory filtering and pagination. | High |
| F-16 | Medium | Declared Python container lacks the Node runtime required for DOCX resume export. | High |

### F-01 — High: unverified listings are marked verified

**Evidence:** `apps/api/src/modules/job_search/discovery/ingestion.py:196` writes `verification_status="verified"` in the creation path. Separate availability verification exists under `modules/job_search/verification/availability.py:19–52` and is scheduled later. The candidate route surfaces the stored state; `apps/web/components/job-discovery.tsx` labels rows using it.

**Impact:** candidates can see stale, closed, inaccessible or malformed listings represented as checked. This undermines product trust and may send users to dead/unsafe job URLs. The field `last_verified_at` is initialized in the same creation flow, which can falsely suggest a probe occurred.

**Recommendation:** create as `unverified`/`pending`, only set `verified` after a successful bounded verification; distinguish provider/API-origin validation from live listing availability. Add transition constraints and route/UI wording that matches state.

### F-02 — High: admin source endpoints cannot be reached using gateway user sessions

**Evidence:** `apps/api-gateway/src/auth/internal-jwt-signer.ts:45–50` emits user scope only `user:request` and does not forward Clerk role/metadata. `apps/api/src/modules/job_search/api/admin_routes.py:24–30` requires `token.role` admin/operator or `admin:jobs` scope. Core's current user token verification has no role mapping path.

**Impact:** source list/create/discover/verify routes return 403 for all normal gateway-authenticated users. If operators are expected to use them, the service is operationally inaccessible; bypassing gateway to inject untrusted role claims would be unsafe.

**Recommendation:** implement a trusted, explicitly scoped operator identity mapping at Gateway/Core (including who may mint and how it is audited), or move these operations to a separate authenticated control plane. Do not accept client-supplied role headers.

### F-03 — Critical: submission has a check-then-act race around the external side effect

**Evidence:** `submit_application` (`apps/api/src/modules/applications/application/application_service.py:549–619`) rejects only when its observed status is already submitted/submitting/uncertain; it checks approval, assigns `SUBMITTING`, flushes, then calls `execute_approved_submission`. It does not lock the application row or commit the `SUBMITTING` claim before the browser action. `apps/api/src/modules/applications/router.py:101–107` wraps the function in `sessions.begin()`. Two concurrent requests can both read the prior `APPROVED` status and valid approval, then both submit before either transaction commits.

**Impact:** an application may be submitted twice to an employer, an irreversible action that can harm the candidate. Approval hashing protects payload integrity but does not serialize concurrent executions.

**Recommendation:** atomically claim submission using a row lock or compare-and-swap and persisted idempotency/run token before browser work; commit the claim, execute outside the DB transaction, then reconcile outcome. Retries should return the same run/receipt; uncertain outcomes should require reconciliation instead of blind resubmission.

### F-04 — High: browser automation blocks API transaction and task dispatch is not wired

**Evidence:** `prepare_application` calls `inspect_application_form` (`application_service.py:291–309`) and `submit_application` calls `execute_approved_submission` (`:549–619`); router methods invoke these services directly inside `sessions.begin()` (`router.py:78–107`). Celery equivalents exist in `apps/workers/src/hirest_workers/tasks/applications.py:19–53`, but no route-to-task call was found. Core pyproject declares local `hirest-browser` and `hirest-integrations` dependencies; `infrastructure/Dockerfile.python:7–20` copies and installs database, AI and documents only, so those local dependency paths are absent in that image as written.

**Impact:** slow browser/network operations hold DB connections and transactions, reducing API capacity; request timeout leaves client outcome ambiguous. Image dependency installation or application import can fail at startup.

**Recommendation:** include all local runtime dependencies in the deployment image, route long actions through durable tasks, commit state before execution, enforce idempotency, and return run IDs for polling. Recheck approval immediately before the action.

### F-15 — Low: dormant legacy route has unbounded in-memory pagination

**Evidence:** `apps/api/src/modules/jobs/routes.py` loads all matching rows, then filters, sorts and slices in Python. That router is not mounted in `apps/api/src/main.py`; active `job_search/catalog/queries.py` applies SQL filters, count, offset and limit.

**Impact:** dormant code may be accidentally reactivated or copied into the active catalog and cause cost to grow with all matching rows. This is not an observed defect in the mounted route.

**Recommendation:** deprecate/remove the duplicate implementation and preserve SQL-side pagination in the active catalog. Measure query plans before adding indexes.

### F-16 — Medium: DOCX resume export cannot use its renderer in the declared Python image

**Evidence:** `apps/api/src/modules/resumes/infrastructure/renderer_adapter.py:87–120` invokes `npx tsx` for PDF/DOCX; PDF has a pure-Python fallback but DOCX raises when the CLI fails. `infrastructure/Dockerfile.python:1–20` starts from `python:3.12-slim`, installs `socat` and `uv`, and does not install Node/npm or copy `packages/resume-renderer`/the root npm workspace. In that image, the DOCX renderer command cannot resolve its runtime/dependencies.

**Impact:** DOCX resume export will fail in deployments using this image. `npx` may also fetch packages dynamically in environments where it exists but `tsx` is absent, making rendering non-hermetic.

**Recommendation:** choose one explicit rendering deployment: install a pinned Node runtime and workspace dependencies in the image, or move rendering behind a dedicated renderer service/image. Keep runtime dependency resolution offline and deterministic; retain explicit fallback/error reporting.

### F-05 — Medium: some scheduled jobs silently succeed as placeholders

**Evidence:** `apps/workers/src/hirest_workers/tasks/scheduled.py:48–51` returns a “Tracking sync ready” TaskResult; `:68–72` returns “Analytics aggregation ready.” Beat schedules both in `celery_app.py:87–97`.

**Impact:** operational dashboards/queues can report successful scheduled work while no tracking synchronization or analytics aggregation happens. A scheduled entry can give false confidence about feature coverage.

**Recommendation:** implement the routines with bounded batches, idempotent checkpoints and useful metrics; until then mark skipped/not_implemented or remove the schedule and document feature status.

### F-06 — Medium: parallel job modules and shared schema weaken module ownership

**Evidence:** both `apps/api/src/modules/jobs` and `job_search` contain routes, ingestion, providers, security, seed and tests; only `job_search` routers are mounted by `apps/api/src/main.py:70`. `packages/database/src/hiristai_database/base.py` has one shared Base and cross-domain tables; Core services and workers import across modules.

**Impact:** fixes/security patches can land in dormant copy while active behavior remains unchanged; model/API changes couple multiple features; documented boundaries are less strict than source reality.

**Recommendation:** declare canonical module and deprecation path, remove or archive dead implementation when safe, add import/boundary checks, and separate domain service contracts from cross-module DB reads.

### F-07 — Medium: DNS rebinding/time-of-check-to-time-of-use risk in outbound requests

**Evidence:** `apps/api/src/modules/job_search/security.py:48–78` resolves and rejects blocked addresses in `validate_outbound_url`; `safe_get` then passes the hostname URL to httpx (`:88–101`), allowing a later DNS resolution. DNS cache is an LRU value cache, not socket/IP pinning. Redirects are revalidated, which is good, but does not pin the checked address to the connection.

**Impact:** a dynamically controlled job-source hostname may resolve public at validation and private at connection time, risking requests to internal services/metadata from source discovery or verification. Severity depends on who can configure sources and deployment network egress.

**Recommendation:** pin validated DNS answers in the transport/connector, revalidate the actual connected peer, restrict egress at network layer, and make source creation operator-only with immutable allowlist where feasible. Test DNS rebinding and redirects in isolated security tests (not run in this audit).

### F-08 / F-09 — Medium: rate-limit identity depends on local process and proxy topology

**Evidence:** Gateway uses `RateLimiterMemory` (`apps/api-gateway/src/middleware/rate-limit.ts:2–8`) keyed by `request.ip`; `apps/api-gateway/src/middleware/security.ts:15` sets Express `trust proxy` to one hop. Health/readiness are exempt.

**Impact:** limits reset on restart and multiply across replicas; users behind shared NAT can throttle one another. If the deployed proxy chain differs or Gateway can be called directly, an attacker may control forwarded client IP values or cause incorrect attribution.

**Recommendation:** use shared Redis-backed limiter keyed by validated user/session plus network fallback, define trusted proxy CIDRs/chain per deployment, and restrict direct Gateway ingress. Set separate limits for expensive endpoints (AI, upload, OAuth, discovery).

### F-10 — Medium: sensitive candidate data crosses model/email providers

**Evidence:** workers send resume text in `apps/workers/src/hirest_workers/tasks/ai.py:31–50`; AI prompt templates exist under `packages/ai/src/hirest_ai/prompts/templates/`, and integration adapters sync recruitment email content. AI policy helpers exist, but protections are call-site dependent. Credential encryption in `packages/integrations/src/hirest_integrations/crypto.py:31–35` does not establish DB key rotation or provider retention policy.

**Impact:** résumé PII, inferred skills, employer correspondence and OAuth data are sensitive. Redacted logs do not prevent provider storage/retention; prompt injection from job/email text can influence generated drafts or tool proposals.

**Recommendation:** enforce per-feature data minimization/consent, provider and retention policy, no-training/zero-retention configuration where available, encryption key version/rotation, strict separation of instructions from untrusted content, output schema/grounding checks, human approval for consequential actions, and log review for content/credential exposure.

### F-11 — Medium: MCP trust boundary is not bound to authenticated identity

**Evidence:** `packages/mcp-tools/src/hirest_mcp/tools.py:35+` methods accept `clerk_id` as a normal input and directly call Core domain services with it. No gateway JWT verification or MCP auth middleware was found in `packages/mcp-tools/src/hirest_mcp/server.py`.

**Impact:** if exposed to an untrusted/multi-user MCP client, caller may select another candidate's ID and access or mutate that user's data. Standalone trusted-local usage may reduce exposure, but deployment model is not established.

**Recommendation:** keep stdio process local and bind authenticated principal from trusted server context rather than tool arguments; enforce ownership in every operation. If HTTP transport is added, authenticate it and do not expose raw Clerk IDs as authority.

### F-12 — Medium: deployment and runtime contracts are inconsistent/unverified

**Evidence:** `infrastructure/Dockerfile.python:7–20` omits integrations/browser packages while Core imports them; `infrastructure/docker-compose.dev.yml` worker queue list omits configured queues `application`, `tracking`, `browser`, `notifications`, `analytics`; root README lists nonexistent top-level apps and planned technologies; runtime env files and production manifests were not included in audit scope. Gateway alias variables are required for routing, but deployed values are unavailable.

**Impact:** startup/import failures, unconsumed Celery queues, mistaken operational assumptions, and security configuration omissions. In particular actual egress, public Core exposure, CORS origins, Clerk audience/authorized parties, and secret rotation cannot be inferred.

**Recommendation:** provide a single service/deployment contract and production manifests; encode package extras in images; validate queue consumer coverage; update root README; add non-secret config schema checks and production readiness gates. Preserve env values redacted.

### F-13 — Low: job UI makes an unsupported “verified” claim

**Evidence:** `apps/web/components/job-discovery.tsx:121–123` displays `data.total` as “verified opening(s)” even though the API response contains statuses and some ingestion rows are prematurely marked verified.

**Impact:** user-visible trust claim exceeds actual verification semantics.

**Recommendation:** say “openings” and display verified only when verification probe state is truly successful, with last-check time/source.

### F-14 — Low: callback trusts upstream redirect target

**Evidence:** `apps/api-gateway/src/routes/oauth-callback-route.ts:32–41` forwards provider callback to Core and relays any returned `Location` using `response.redirect` without allowlist/relative-path validation.

**Impact:** an upstream compromise or bug can turn the gateway callback into an open redirect phishing hop. Core is a trusted configured service, so exploitability is constrained.

**Recommendation:** allow only known provider authorization origins on the outbound flow and known application return origins on redirect; reject scheme-relative/external/unexpected destinations.

## Additional risks to track

- `apps/api/src/modules/jobs` duplicate ingestion assigns verified status too; do not patch only the dormant copy.
- Sync SQLAlchemy and provider calls appear in many FastAPI route service calls. A slow query or outbound service blocks a worker thread; size pools/timeouts and queue long jobs.
- `README.md` includes old example setup and architecture material that contradicts current scripts (`npm`, Node >=24, Next 16, npm workspaces). It is a developer reliability risk.
- Unclear global idempotency/rate limits for writes and AI generation; body size limits are explicitly implemented for resume upload but not audited across every request.
- OAuth credentials use authenticated encryption, but key management, rotation, scope minimization, token revocation and breach response need operational verification.
- Internal JWKS endpoint is public by design and cached; confirm signing-key rotation procedure and that old keys remain until max token TTL has expired.
- In-memory per-process readiness and logger behavior are not substitutes for distributed tracing/metrics. Sentry/OTel mentioned in old README are not evident in current code.
- No tests, build, static analyzer, dependency audit, image build, route schema generation or deployment smoke test were run due explicit request constraints.

## Secret/data exposure check

A targeted regex search over current non-vendored app/package source found no apparent live credential assignment or private-key PEM; hits were an empty `CLERK_SECRET_KEY` in `apps/web/.env.example` and clearly named test placeholders. Values are not repeated here. This check does **not** include Git history, ignored `.env`, external secret stores, build outputs, logs, dependency trees, binary data or cloud environments. Repo status showed no pre-existing tracked edits at analysis start.

## Prioritized remediation sequence

1. Correct job verification lifecycle and UI semantics.
2. Define trusted operator identity and make admin operations intentionally reachable.
3. Ensure browser and integrations packages ship; move sensitive browser execution to durable worker workflow with idempotent state and approval recheck.
4. Preserve active SQL-side job pagination and remove the unmounted in-memory duplicate; measure query plans.
5. Implement or disable tracking/analytics placeholder schedules and verify Celery queue consumers.
6. Harden outbound URL socket binding and gateway proxy/rate-limit topology.
7. Bind MCP identity and review AI/email/resume data governance.
8. Consolidate duplicate job implementation and update docs/deployment config, then perform separate authorized runtime verification.
