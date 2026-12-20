# HiristAI cleanup audit

**Status:** Ready for UI work (section 15); cleanup checkpoint complete, not all milestones closed. CA-001/CA-029 implemented; full diagnostic API 337 collected, 317 passed, 20 skipped. M0 open pending fresh locked MCP install; CA-003/004/007/020 and CA-024 diagnostics implemented, frontend tests/lint/typecheck/build and mocked browser smoke pass. M1 remains partial: CA-002 packaging (dependent on CA-015), real-auth smoke, and unverified asset/operational cleanup remain open. CA-024 performance deferred. Worker clean-cwd offline suite passes; unrelated browser-package benchmark path failure tracked as CA-030.

**Baseline:** commit `0deec47dd7d0953c028031645a6a0a58390ff757`, 892 tracked paths. Initial `git status --porcelain=v1 --untracked-files=all` returned no entries (clean).

**Method:** repository-wide static inventory and dependency tracing, not a production benchmark. All performance impacts below are **inferred** unless explicitly identified as structural counts. Risk is the implementation risk, not defect severity.

## 1. Coverage and architecture

Consulted root and web AGENTS instructions, README, context, architecture, code standards, five project-context documents and Job Search SPEC/progress. Current source takes precedence over older reports. Git inventory included framework-discovered files, tests, manifests, migrations, scripts, task names, Docker/Compose/Vercel wiring and transitive references. Python AST comparison checked exact duplicate function bodies; size/reference scans covered first-party Python/TS/JS, followed by targeted source review. This is broad static triage, not a manual review of every branch of roughly 47k first-party executable lines. No runtime, network, install, build, migration or queue operations performed. Vendor internals, dependency caches and generated build output are excluded from refactoring; preserve attribution and licenses.

| Area (tracked paths) | Ownership and review coverage |
|---|---|
| apps/api (199) | main.py mounts user, canonical job_search, matching, applications, integrations, response intelligence, tracking, interviews, calendar, notifications, job alerts, followups, scheduling, analytics/dashboard and resumes. Reviewed module/service boundaries, legacy jobs, catalog/providers, tests and startup manifests. |
| apps/api-gateway (30) | server.ts → app.ts → Clerk, JWT signer, request context, proxy registry/header policy, webhook, health and OAuth callback; tests for config, auth, headers and server. Gateway remains edge, not domain service. |
| apps/web (114) | App Router pages/layouts, proxy/auth route, metadata assets, feature workspaces and API clients; jobs, dashboard, personalization, analytics, notifications and asset references. Clerk bearer goes only to gateway. |
| apps/workers (41) | Celery registration, config flags, 12 queues, Beat, resume/resumes, jobs, remote feeds, AI, matching, applications, calendar sync, integrations, tracking, notifications, analytics, scheduled tasks, health and tests. |
| packages/database (57) | Sync SQLAlchemy engine, shared models, repository/storage/lease helpers, Alembic versions 0001–0021, readiness and usage CLI. Maintain shared schema and revision history. |
| packages/ai (24) | Gateway, LiteLLM adapter, policy/contracts, YAML registry and tests. Retain provider isolation and bounded schema validation. |
| packages/documents (9) | Docling adapter, parser service/contract, worker callers and tests. Keep parsing out of synchronous HTTP. |
| packages/integrations (15) | Google/Microsoft mail/calendar adapters, OAuth/crypto/sanitizer and Core sync services. |
| packages/browser-automation (37) | Form inspection, execution policy, approval-gated submission, bounded tools and AIHawk attribution. No browser actions executed. |
| packages/mcp-tools (4) | Server factory, direct service wrappers, test imports. External launch not established. |
| packages/auth (5), ui (6), eslint-config (5), typescript-config (4) | Hosted portal links, UI scaffold, tooling configs, framework usage. |
| packages/resume-renderer (297, primarily vendor) | CLI/index, exports, vendor workspace deps, Core computed path. Preserve templates/fonts and notices. |
| infrastructure (4), shared (6), root | Python Dockerfile, three Compose variants, local Redis compose, Vercel, npm/Turbo, Python manifests/locks; shared .gitkeep placeholders. No root Makefile. |

### Representative flows

- General job discovery: Beat → workers/tasks/scheduled.py:10-19 → tasks/jobs.py:162-188 → canonical job_search.run_source_discovery → providers/registry.py:53-64 → provider fetch → discovery/ingestion.py:276-390 → Company/Job/JobSourceMapping/DiscoveryRun/outbox. Verification follows tasks/jobs.py:257-291; outbox fans out to matching and notifications. Legacy jobs router is not mounted.
- Company career: separate safe-off dispatch/collection flags → tasks/jobs.py:191-254 → CompanyExecution reserve/publish/fenced execute → ATS/generic provider → company_presence snapshot/canonical upsert; preserve permissions, 24-hour cadence, configuration versions, partial vs complete snapshots, default three authoritative absences, stable IDs and verification.
- JobSpy/remote feeds: distinct observation/check/release paths, board schedules and flags; publication gates in candidate catalog. Never merge staged observations into canonical jobs or bypass verification. Fixture smoke paths are not automatically dead.
- Browsing: apps/web/app/(candidate)/jobs/page.tsx:8-46 initial fetch → components/job-discovery.tsx:97-158 client search/detail/draft → gateway alias → job_search/api/candidate_routes.py:116-160 → catalog/queries.py or JobSpy/remote queries; SQL-side pagination; metadata-only restricted view/apply. Matching joins Recommendation; applications/tracking retain stable IDs and source capability constraints.
- Other flows: profile upload → durable resume parse → Beat → S3/Docling → matching; approved resume version → renderer → private artifact; OAuth callback → integration sync → response classification → tracking/notifications. Workers/MCP invoke Core services. No new service/ORM needed.
- Prior career-ops comparison in docs/job-search/PROGRESS.md:73,99,107 describes name dedup, career URL recognition, declarative XHR/DOM patterns. Current HiristAI uses attested domains, bounded network, registry and fenced persistence; reuse concepts only. No local career-ops checkout located in inspected repository/immediate project parent, so no fresh direct comparison.
- Docs drift: canonical ingestion now creates unverified (ingestion.py:235-236), candidate_visible checks verified (queries.py:12-29). Gateway signer now has admin:jobs scope (internal-jwt-signer.ts:71); old claim all admin access is impossible is stale. Docker now installs browser/integrations. Analytics Beat calls real refresh (scheduled.py:68-73). README old Make examples remain misleading. No claims about existing production rows/config.

## 2. Verified findings

Each proposal requires milestone approval. All line references are repository-relative to the baseline; no schema changes authorized. Checks listed are proposed, not executed.

### CA-001 — API test discovery excludes current modules | Debuggability | Low

**Implementation status:** discovery fixed; 324 tests collected successfully in the diagnostic environment. M0 validation tracked separately in section 7.
- Location: `apps/api/pyproject.toml:27-29`; `packages/database/package.json:8-9`.
- Evidence/impact: default pytest testpaths selects user and legacy jobs only; canonical job_search, matching, resumes, applications, etc. have tests outside those paths. Database integration script uses default API pytest. Green default tests are misleading.
- Change: collect all module tests with importlib mode (duplicate basenames); declare test extras including MCP as needed, separate opt-in live checks.
- Preserve: existing tests, isolated DB and no live external access by default.
- Check: pytest --collect-only compare tracked test files; run offline and explicit isolated PostgreSQL suites. Low tooling-only risk.

### CA-002 — Generated egg-info tracked | Dead artifacts | Low
**Implementation status:** open (section 14). All three clean wheel builds regenerated the tracked metadata and browser package data is present; dependency-complete installs and isolated imports are blocked, and the Core wheel namespace defect (CA-015) was reproduced. Preserve the metadata and defer the ignore rule/removal until verification passes.
- Location: `apps/api/src/hiristai_core.egg-info/SOURCES.txt:1-22`; `packages/browser-automation/src/hirest_browser.egg-info/SOURCES.txt:1-12`; `packages/integrations/src/hirest_integrations.egg-info/SOURCES.txt:1-12`; `.dockerignore:8-8`.
- Evidence/impact: 15 generated metadata files across three directories tracked; SOURCES lists itself and stale legacy module paths; Docker already excludes egg-info. No first-party source reference outside generated metadata.
- Change: untrack these generated directories and ignore; regenerate by normal install, not manual edits.
- Preserve: package identities, editable/wheel metadata, pyproject and package-data declarations.
- Check: clean wheel/editable install in temp; import tests and worker wheel tests; git remains clean. Low because regenerated.

### CA-003 — Unreferenced alternate JobsBoard | Unused code | Low
**Implementation status:** orphan component removed after caller/convention recheck and baseline lint/typecheck; post-removal checks in section 11.
- Location: `apps/web/components/jobs-board.tsx:1-116` (also remaining panel/render); `apps/web/app/(candidate)/jobs/page.tsx:1-46`; `apps/web/app/(candidate)/dashboard/page.tsx:1-9`.
- Evidence/impact: repo grep JobsBoard only definition; outside route conventions. Current pages use JobDiscovery and CandidatePage. Old search/filter/read pathway confuses maintainers.
- Change: remove orphan after checking dynamic/external references. Recheck its imports independently (do not remove active ProfileEditor/PersonalizedFeed).
- Preserve: dashboard, search, detail, profile, routes/filter behavior.
- Check: web lint/typecheck/build; authenticated dashboard/jobs smoke against same API contracts. Low non-route component.

### CA-004 — Outdated setup instructions | Maintainability | Low
**Implementation status:** README corrected against current tracked scripts, Compose and start guide; section 11.
- Location: `README.md:44-92,125-180`; current reference `docs/START_GUIDE.md`.
- Evidence/impact: README says sketches historical but advertises nonexistent Makefile/targets and old service tree; current source includes gateway, worker Beat and package browser automation.
- Change: remove stale commands; document actual owner scripts and implemented vs planned; reconcile prior report inaccuracies listed above.
- Preserve: intended beta architecture and actual startup/environment contracts.
- Check: compare every command to manifests/scripts. Low documentation-only.

### CA-005 — Duplicate tenant/profile validation | Duplicate logic | Medium
- Locations (AST-identical first group): `apps/api/src/modules/analytics/application/analytics_service.py:74-78`, `apps/api/src/modules/calendar/application/calendar_service.py:22-26`, `apps/api/src/modules/followups/application/followup_service.py:29-33`, `apps/api/src/modules/integrations/application/integration_service.py:63-67`, `apps/api/src/modules/interviews/application/interview_service.py:35-39`, `apps/api/src/modules/job_alerts/application/alert_service.py:31-35`, `apps/api/src/modules/notifications/application/notification_service.py:38-42`, `apps/api/src/modules/response_intelligence/application/response_service.py:32-36`, `apps/api/src/modules/scheduling/application/reminder_service.py:20-24`, `apps/api/src/modules/tracking/application/tracking_service.py:51-55`. Second group: `apps/api/src/modules/applications/application/application_service.py:83-87`, `apps/api/src/modules/resumes/application/resume_service.py:94-98`.
- Evidence/impact: 12 copies in two identical groups; authorization fixes need many edits. Matching creates missing profile differently (matching/service.py:57-65).
- Change: narrow user/profile facade for existing active lookup; explicitly represent current differences in status/message. No generic repository or auto-provisioning in ordinary lookup.
- Preserve: ownership/deleted/missing behavior, statuses, transaction scope, worker/MCP helpers.
- Check: parameterized missing/deleted/other-tenant/router tests, webhook and matching provisioning tests. Medium auth boundary.

### CA-006 — Repeated gateway URL and fetch handling | Duplicate logic | Medium
- Location: `apps/web/lib/profile.ts:29-32`, `apps/web/lib/jobs.ts:82-99`, `apps/web/features/application-tracker/api/client.ts:1-4`, `apps/web/features/applications/api/client.ts:1-4`, `apps/web/features/personalization/api/client.ts:1-4`, `apps/web/features/analytics/api/client.ts:194-194`, `apps/web/components/admin/company-directory.tsx:67-67`.
- Evidence/impact: repeated NEXT_PUBLIC_GATEWAY_URL construction; profile requires env while jobs and most clients default localhost. Duplicated headers, status and JSON handling obscures errors.
- Change: one simple URL builder and typed error/JSON helper accepting token/AbortSignal; keep feature-specific clients. Decide explicit missing-env policy. No server-only imports in client or generic SSE/download JSON handling.
- Preserve: aliases, encoded paths, auth, caching, upload, file/ICS, OAuth, SSE and requestId.
- Check: URL table, missing/malformed env and HTTP/abort tests, gateway route smoke. Medium cross-feature contract.

### CA-007 — Silent rejected job postings | Debuggability | Low
**Implementation status:** implemented and verified using mixed local postings; section 12.
- Location: `apps/api/src/modules/job_search/discovery/ingestion.py:289-327,374-390`.
- Evidence/impact: missing title/URL and UnsafeUrlError/ValueError cause continue; fetched count includes skipped rows, completed run does not explain difference.
- Change: bounded sanitized reason counts with run/source IDs; no URLs, payloads, descriptions or secrets in logs.
- Preserve: fail-closed checks, existing status/counters, no persistence/verification of rejected rows.
- Check: mixed malformed/unsafe/metadata-only/valid fixtures; assert safe log reasons. Low if logs only; schema/API fields require separate approval.

### CA-008 — Whole catalog loaded per general provider result | Scalability | Medium (inferred)
- Location: `apps/api/src/modules/job_search/discovery/ingestion.py:276-319,374-382`; compare `apps/api/src/modules/job_search/discovery/company_presence.py:103-125`.
- Evidence/impact: select all Company and Job rows (including inactive), all source mappings, build three dictionaries. Work grows with catalog × source count independent of batch size.
- Change: derive IDs/normalized keys/URLs/fingerprints from accepted batch, query bounded matching chunks, update dictionaries within batch. Preserve general cross-company matching (do not blindly copy company-scoped lookup).
- Preserve: canonical URL priority, active fingerprint fallback, stable IDs/provenance, content hashes, outbox, metadata rules and rollback. No schema change initially.
- Check: same-batch/cross-source duplicates, closed job, concurrent inserts, canonical/legacy tests. Measure rows/query counts and peak memory on isolated 1k/10k/100k catalog with fixed batch. Medium dedup correctness.

### CA-009 — General sweeps hold one transaction across all sources | Scalability | Medium (inferred)
- Location: `apps/workers/src/hirest_workers/tasks/jobs.py:162-188`; `apps/api/src/modules/job_search/discovery/ingestion.py:374-390`.
- Evidence/impact: all enabled general sources processed, including provider fetch, inside one session begin. Slow source extends transaction; later DB failure may roll back previous source writes.
- Change: enumerate bounded source IDs, isolate per-source transaction and failure state; evaluate fetch outside DB transaction with source snapshot/version or claim.
- Preserve: general schedule, circuit breaker, per-source outbox atomicity, permissions, separate fenced company path.
- Check: second source timeout/DB failure, prior commit, retry idempotency, compare transaction durations. Medium atomicity decision; depends CA-008.

### CA-010 — Fail-open Redis overlap lock and non-atomic release | Reliability | High
- Location: `apps/workers/src/hirest_workers/tasks/jobs.py:127-150,166-168,261-263`.
- Evidence/impact: Redis errors set acquired=True; GET then DELETE may delete newer owner's lock after expiry; fixed 600s sweep lease can expire.
- Change: atomic compare-and-delete; bounded renewal or durable fence; explicitly decide skip/fail vs degraded fail-open mode; safe lock metrics.
- Preserve: tasks, retry/idempotency and lifecycle safety; no redundant lock over fenced company flow.
- Check: Redis outage, expiration/reacquisition race, concurrent workers/crashes/long runs. High distributed semantics; coordinate CA-009.

### CA-011 — Background batch selection can starve later rows | Scalability | Medium (inferred)
- Location: `apps/workers/src/hirest_workers/tasks/matching.py:91-144,147-167`; `apps/workers/src/hirest_workers/tasks/scheduled.py:36-45`.
- Evidence/impact: embed selects unordered first 2*batch_size jobs then filters already-current embeddings, meaning subsequent missing rows can starve. Candidate refresh selects first limit profiles without ordering/checkpoint.
- Change: select stale/missing embeddings in SQL with join/hash/model policy, deterministic bounded batches; design fair resumable candidate selection using existing timestamps/checkpoint if adequate.
- Preserve: metadata exclusion, embedding version policy, tenant ownership, ranking and task names/payloads; no new schema without approval.
- Check: >2*batch jobs where first rows current, changed hash, metadata-only exclusion, >limit profiles over multiple sweeps, interrupted retry; count SQL/AI calls. Medium async freshness.

### CA-012 — Outbox marks complete after consumer import fails | Debuggability/reliability | High
- Location: `apps/workers/src/hirest_workers/tasks/jobs.py:294-365`.
- Evidence/impact: pending selection lacks visible claim lock in this path; nested ImportError in notification consumer ignored then completed. Broker publish during DB txn can duplicate work on crash/overlap.
- Change: required consumer failures retryable with safe exception type; use durable claim/lease/fence and idempotent receipts; separate publication from lock if justified.
- Preserve: event types/payload/idempotency keys, matching/notification effects, retry limits, tenant isolation. Verify existing claim fields before schema proposal.
- Check: import/consumer failure, broker before/after send, overlapping reconciliation, expired claims, duplicate delivery. High delivery semantics; coordinate CA-015.

### CA-013 — Scheduled tasks claim success when not doing work | Debuggability | Medium
- Location: `apps/workers/src/hirest_workers/tasks/scheduled.py:10-45,48-65,76-87`; `apps/workers/src/hirest_workers/celery_app.py:96-136`.
- Evidence/impact: tracking sync placeholder reports ok; missing DB env also returns ok in several sweeps. Analytics now executes real refresh, not placeholder.
- Change: explicit disabled/not-implemented/misconfigured statuses; remove tracking schedule only after product/operator approval or implement in separate feature. Retain task registration until callers/queued messages confirmed.
- Preserve: safe flags, working schedules, task result compatibility.
- Check: schedule registry, env absent/present fixture tests, status truthfulness. Medium operational meaning.

### CA-014 — Dev Compose queue coverage differs from scheduled routing | Deployment | Medium
- Location: `infrastructure/docker-compose.dev.yml:26-42`; `apps/workers/src/hirest_workers/queues.py:12-72`; `apps/workers/src/hirest_workers/celery_app.py:96-136`.
- Evidence/impact: worker listens to seven queues; tracking/notifications/analytics schedule targets other queues. Compose does not define Beat; docs start separately. Production topology unknown.
- Change: explicit consumer matrix and single Beat in documented topology; route actually used task families; do not start optional integrations by default.
- Preserve: queue/task names, safe flags, storage validation and isolated JobSpy/remote pilots.
- Check: redacted compose config, isolated Redis queue smoke/registered queues vs Beat routes. Medium runtime changes; coordinate CA-013/015.

### CA-015 — Repeated path injection despite package dependency | Architecture | Medium
**Verification update:** section 14 reproduced the noneditable Core wheel namespace defect: `main.py` and `modules/` are present but `src/` is absent, and an isolated wheel-only `import src.modules.analytics.infrastructure.cache` fails. No fix authorized in M0/M1; coordinate before closing CA-002.
- Location: `apps/workers/src/hirest_workers/tasks/jobs.py:19-22`, `apps/workers/src/hirest_workers/tasks/applications.py:13-16`, `apps/workers/src/hirest_workers/tasks/calendar_sync.py:13-16`, `apps/workers/src/hirest_workers/tasks/integrations.py:13-16`, `apps/workers/src/hirest_workers/tasks/matching.py:15-18`, `apps/workers/src/hirest_workers/tasks/resumes.py:16-19`, `apps/workers/src/hirest_workers/tasks/tracking.py:13-16`, `apps/workers/src/hirest_workers/tasks/resume.py:161-161`; `apps/workers/pyproject.toml:11-40`.
- Evidence/impact: workers insert computed repo path into sys.path even though hiristai-core declared; editable vs wheel import differences, potential namespace shadowing. Standards prohibit path injection.
- Change: validate noneditable wheel exposes stable Core namespace; migrate to importable public facade one task family at a time; do not centralize a path hack as target.
- Preserve: task names, queues, Core/worker startup, current deployment, modular monolith.
- Check: worker wheel/task imports from arbitrary cwd, API import/startup smoke and isolated queue fixtures. Medium cross-runtime; precedes legacy retirement.

### CA-016 — Legacy jobs duplicate canonical Job Search, but not dead | Duplicate code | High
- Location: `apps/api/src/modules/jobs/normalizer.py:108-130`, `apps/api/src/modules/job_search/discovery/normalization.py:108-130`, `apps/api/src/modules/matching/service.py:25-28`, `apps/api/src/modules/jobs/routes.py:106-139`, `apps/api/src/main.py:28-28,93-109`, `apps/api/src/modules/jobs/seed_and_run.py:22-22`, `apps/api/src/modules/job_search/tests/test_bounded_transport.py:6-6`, `apps/api/src/modules/job_search/tests/test_company_registry.py:19-19`, `apps/api/src/modules/job_search/tests/test_company_execution.py:329-329`, `apps/workers/tests/test_job_search_task_imports.py:43-43,81-81`.
- Evidence/impact: router not mounted; matching still imports legacy skills/experience helpers, seed/tests use old providers/security/ingestion. Duplicate logic drifts; legacy in-memory browse is not active route bottleneck.
- Change: compare helper behavior; expose supported normalization facade, migrate matching and test ownership, compare seed/manual/scripts and legacy routes before deprecation. Do not delete compatibility export job_search/ingestion.py:1-5 until external callers verified.
- Preserve: skill/experience/fingerprint output, provider registry, IDs, permission and event/API contracts; no data migration for removal.
- Check: helper parity, legacy and canonical provider fixtures, matching ranking/evidence, imports/scripts, isolated fresh wheel. High cross-domain; depends CA-001/015.

### CA-017 — Catalog filtering/count may grow expensive | Scalability | Medium (inferred)
- Location: `apps/api/src/modules/job_search/catalog/queries.py:12-29,48-114`; `apps/api/src/modules/job_search/api/candidate_routes.py:116-139`.
- Evidence/impact: SQL pagination is already applied. Wildcard ILIKE over text, JSON skills expansion, correlated metadata visibility, exact count plus offset; role list bounded per item but no explicit number cap. No measured plans.
- Change: EXPLAIN on representative isolated PostgreSQL; consider text indexes only if warranted; cap role count and add cursor paging only via approved compatibility decision.
- Preserve: role membership/order, wildcard semantics, exact total/page, SQLite behavior, tenant score join, verification and metadata permissions.
- Check: filter/visibility fixtures, total/tie-break/page parity, realistic deep-page concurrent queries; migration/downgrade only if measured need. Medium contracts/indexes.

### CA-018 — Response list per-row queries | Scalability | Medium (inferred)
- Location: `apps/api/src/modules/response_intelligence/application/response_service.py:153-165,194-223`.
- Evidence/impact: list reads classification+message then calls mapper per row that loads link/application/job title. ORM identity map may reduce repeats, not different linked rows.
- Change: bulk load or outer join relationships for selected page; mapper consumes loaded values.
- Preserve: tenant filter, unresolved link/title fallbacks, ordering/limits/fields.
- Check: query counter for 1 vs 40 distinct linked messages, null relationships and cross-tenant tests. Medium join cardinality/security.

### CA-019 — Alert fanout grows across all active rules | Scalability | Medium (inferred)
- Location: `apps/api/src/modules/job_alerts/application/alert_service.py:290-340`.
- Evidence/impact: jobs default bounded but optional IDs override limit; all active rules loaded and nested rule/job checks plus per-profile maps grow with rules × jobs.
- Change: stable bounded rule batches, bounded explicit job IDs, safe SQL prefilter and bounded per-profile cache. Confirm trigger (NV-006).
- Preserve: unknown compensation/age semantics, frequency, reasons, existing pairs and notification dedup; no ingestion dependency on alerts.
- Check: 100/1000 rules, same match/reason/notification counts, resume and retry; SQL/memory count. Medium dispatcher contract.

### CA-020 — Empty job state and failed mutations hide errors | Debuggability | Low
**Implementation status:** implemented; HTTP and server-rendered state fixtures, lint/typecheck/build passed (section 12). Mock-authenticated Chromium interaction smoke passed (section 14); real Clerk/Gateway/Core authenticated smoke remains open.
- Location: `apps/web/app/(candidate)/jobs/page.tsx:12-25`; `apps/web/features/personalization/components/personalized-feed.tsx:44-70,97-111,132-146`.
- Evidence/impact: initial browse returns empty on error; personalization ignores non-OK list/context and mutation responses before reload. Users cannot distinguish no data from failure.
- Change: explicit initial error separate from empty, check response.ok and safe gateway requestId, actionable retry.
- Preserve: paths, no-store, authenticated feedback/evidence behavior; no sensitive data logs.
- Check: 401/403/422/429/503/network/zero-row/success cases; no success on failed mutation. Low focused UI error state.

### CA-021 — Stale detail/recommendation responses | Frontend state | Medium (inferred)
- Location: `apps/web/components/job-discovery.tsx:97-135`; `apps/web/features/personalization/components/personalized-feed.tsx:44-77,114-129`.
- Evidence/impact: uncancelled detail/read, later click can be overwritten by earlier slow response; source switch can resurrect earlier detail. Context fetched on every bucket/query change.
- Change: request generation/abort guard, separate context from filter-dependent feed, refresh context on actual mutations.
- Preserve: search submit, filters, pagination, selection, auth, existing mutation behavior.
- Check: reversed deferred promises, source switch vs detail, unmount, query/bucket request counts. Medium async UI; CA-006 optional helper.

### CA-022 — Ten analytics fetches and chart reinitialization | Scalability | Medium (inferred)
- Location: `apps/web/features/analytics/components/analytics-workspace.tsx:105-184`; `apps/web/features/analytics/charts/echart-box.tsx:46-63`.
- Evidence/impact: structural count ten parallel fetches per filter change including independent skills; secondary failure becomes null. Option identity change disposes/recreates chart/observer; no measured render cost.
- Change: split stable vs filter queries, cancel stale batches, per-panel errors, initialize chart once then setOption; API bulk endpoint only if measured/approved.
- Preserve: filters, chart/table accessible alternative, resize/dispose and export/insight refresh.
- Check: browser network/React profile; reversed responses, all endpoint/error parity, resize and table toggle. Medium UI state.

### CA-023 — SSE parser assumes frame == network chunk | Debuggability | Medium
- Location: `apps/web/features/notifications/components/notification-bell.tsx:31-102`.
- Evidence/impact: regex on each decoded chunk misses split/multiple frames; parse failure falls to polling; 25s timer runs alongside SSE. Per-tab traffic growth inferred.
- Change: buffer complete frames, handle UTF-8/multiline, reconnect/backoff, polling as fallback after approval.
- Preserve: unread count, auth, cleanup and eventual delivery when stream fails.
- Check: split/multiple frames, disconnect/token refresh/unmount; compare requests. Medium fallback behavior.

### CA-024 — Cache silently fails and materializes invalidation keys | Debuggability / scalability | Medium (inferred)
**Implementation status:** diagnostics implemented and verified with offline mocked Redis and both cached analytics endpoints (section 13). Performance work (batched invalidation, client lifecycle and measurement) remains deferred to M6; no cache behavior changes in this pass.
- Location: `apps/api/src/modules/analytics/infrastructure/cache.py:12-59`.
- Evidence/impact: broad catches treat unavailable/corrupt cache as ordinary miss/no-op. SCAN materialized into one list; repeated client construction. No cache hit/latency measurement.
- Change: sanitized reason counters and narrower expected errors first (Low); batch invalidation/client lifecycle after measurement.
- Preserve: tenant key prefixes, TTL, disabled and fail-open read behavior; no Redis URL/value exposure.
- Check: unavailable/corrupt cache, many keys and unaffected other tenant, fallback correctness. Medium lifecycle risk.

### CA-025 — Renderer is active but Python image lacks Node/renderer | Deployment | High
- Location: `apps/api/src/modules/resumes/infrastructure/renderer_adapter.py:16-18,21-84,87-120`; `apps/api/src/modules/resumes/application/resume_service.py:731-745`; `infrastructure/Dockerfile.python:1-23`; `packages/resume-renderer/src/cli.ts:1-40`.
- Evidence/impact: npx tsx invoked from computed source path; Python image lacks Node/npm and renderer copy; DOCX raises on failure. PDF fallback limits 45 lines/95 ASCII chars, subset sections, can lose approved content. Per-process overhead inferred.
- Change: explicit pinned offline-capable renderer deployment and dependency preflight; decide clearly identified failure/degraded artifact rather than pretending complete output. Consider transaction isolation separately.
- Preserve: exact approved version/content, private artifacts, formats/templates/licenses and API schemas.
- Check: fresh isolated image PDF/DOCX long Unicode fixtures, section parity, missing runtime/timeout fallback. High deployment/fidelity decision.

### CA-026 — Gateway rate-limit is process-local | Scalability | Medium (inferred)
- Location: `apps/api-gateway/src/middleware/rate-limit.ts:5-21,29-43`; `package.json:47-47`.
- Evidence/impact: RateLimiterMemory per process means effective quota changes with replicas. ioredis declared, no first-party import in grep. Single beta instance may be adequate.
- Change: explicitly decide instance/quotas and failure policy before distributed limiter; remove ioredis only after NV-001. Avoid domain logic at Gateway.
- Preserve: IP/trusted proxy policy, health/readiness exemptions, 429/Retry-After.
- Check: two isolated instances, quota and Redis unavailable, trusted proxy tests. Medium operational policy.

### CA-027 — Resume service mixes independent workflows | Maintainability | Medium
- Location: `apps/api/src/modules/resumes/application/resume_service.py:251-351,364-617,680-782,874-927`.
- Evidence/impact: 968-line module covers CRUD/approval, tailoring/assessment, artifact IO and cover letters. File size is not runtime evidence; unrelated functions make debugging harder.
- Change: split within existing module along version, tailoring, artifact and cover-letter responsibilities; keep stable facade/service imports during migration, no new services or factories.
- Preserve: version IDs, transactions, ownership/approval/evidence, schemas, artifact refs and fallback pending CA-025.
- Check: resume studio tests, restore/approve, suggestions, exports/cover letters; OpenAPI/export parity. Medium caller breadth.

### CA-028 — Prompt assets depend on source-tree layout | Packaging | Medium
- Location: `packages/ai/src/hirest_ai/prompts/registry.py:10-10,35-58`; `packages/ai/pyproject.toml:26-27`.
- Evidence/impact: registry reads adjacent templates/*.yaml, silently returns empty if directory absent; package discovery no explicit YAML package-data. Editable may work while wheel omits assets; actual wheel omission unverified.
- Change: inspect wheel, declare required YAML package data if absent, validate production missing assets with clear errors; allow intentional injectable test registries.
- Preserve: prompt IDs/versions and schema validation/AI Gateway. Do not delete dynamic template assets on grep alone.
- Check: temp wheel content/import, expected ID list, fake-adapter prompt tests. Medium packaging; NV-005.

## 3. Needs Verification — candidates, not approved removals

| ID/category/risk | Exact location and evidence | Missing evidence, proposed action, contracts and checks |
|---|---|---|
| NV-001 unused dependencies / Medium | `apps/web/package.json:16-18,24-24`; `apps/api/package.json:7-12`; `package.json:47-47`. No first-party literal import found for dnd-kit sortable/utilities, fontsource Cal Sans, @repo/ui, JS AWS SDKs, ioredis. | Verify CSS, dynamic imports, workspace exports, peer dependency resolution and external scripts. Cal Sans local font exists; @repo/ui tooling may be intentional. Remove individually only after npm explain/tree, clean install, typecheck/build and routes smoke; preserve needed peers/lock reproducibility, auth and font. |
| NV-002 unused starter assets / Low | `apps/web/public/file-text.svg:1-1`, `apps/web/public/globe.svg:1-1`, `apps/web/public/next.svg:1-1`, `apps/web/public/turborepo-dark.svg:1-1`, `apps/web/public/turborepo-light.svg:1-1`, `apps/web/public/vercel.svg:1-1`, `apps/web/public/window.svg:1-1`. No literal tracked URL found outside public/vendor. | Public URL can be external/computed. Check deployed pages/assets and owner; remove only confirmed starter assets. Preserve Next favicon/icon/OpenGraph and fonts/licenses. Build and visual route smoke. |
| NV-003 generated scheduler state / Medium | `apps/workers/celerybeat-jobspy.schedule.bak` (binary whole file), `apps/workers/celerybeat-jobspy.schedule.dir` (whole file), `apps/workers/.gitignore:10-10` ignores celerybeat-schedule*, not custom name. | Exact name not referenced in tracked launcher; external Beat may use it. Confirm operator command and active state. Untrack/ignore generated files only, do not delete live state or launch Beat. Validate isolated scheduler test/no duplicate work. |
| NV-004 public exports/compatibility / Medium | `apps/api/src/modules/job_search/ingestion.py:1-5`; `apps/api-gateway/src/index.ts:1-2`; shared .gitkeep files (empty). | No direct tracked use established; external import/commands may exist. Check exports, wheel and script/ops use. Retain until deliberate deprecation; empty scaffold negligible runtime cost. |
| NV-005 asset packaging and heavy imports / Medium | `packages/ai/pyproject.toml:26-27`, `packages/ai/src/hirest_ai/prompts/registry.py:45-58`, `packages/documents/src/hirest_documents/docling_adapter.py:23-46`, `apps/workers/src/hirest_workers/tasks/resume.py:51-55`, `apps/workers/src/hirest_workers/tasks/resumes.py:26-40`. | Need wheel inspection and cold/warm import/RSS profiling. Resume parser already cached per process; artifact inspection has separate initialization. Don't merge pools/remove Docling/OCR without evidence. Offline parser fixtures and process isolation; preserve extraction fidelity. |
| NV-006 actual trigger and queue wiring / Medium | `apps/api/src/modules/job_alerts/application/alert_service.py:290-340`, `apps/workers/src/hirest_workers/queues.py:40-72`, `apps/workers/src/hirest_workers/tasks/scheduled.py:48-51`. | Verify alert trigger, external producers and deployed subscriptions before changing/removing tasks. Isolated queue registry smoke for enabled tasks; preserve frequency/preferences and safe flags. |
| NV-007 MCP trust & packaging / High | `packages/mcp-tools/src/hirest_mcp/server.py:10-46`, `packages/mcp-tools/src/hirest_mcp/tools.py:8-39`, `packages/mcp-tools/pyproject.toml:8-14`. Tool takes clerk_id input and direct Core imports; tests import MCP. | Need intended trusted identity/caller, actual launch and install dep graph. Not dead; no multi-user exposure until trusted identity established; keep tests. Tenant-isolation and standalone install verification; explicit security architecture decision. |
| NV-008 browser/application execution boundary / High | `packages/browser-automation/src/hirest_browser/submission_executor.py:105-105`, `packages/browser-automation/src/hirest_browser/agent/execution_loop.py:112-317`, `apps/api/src/modules/applications/application/application_service.py:549-619`. Prior audit raised synchronous external effect race. | Fresh detailed claim/concurrency review and product policy candidate final submit needed. Do not simplify approval/loop guard/budgets/policy. Offline mocked browser, durable claim/uncertain result tests and explicit consent; no real applications. |
| NV-009 build output/cache / Medium | `turbo.json:5-18`, `packages/database/turbo.json:3-24`, `packages/auth/package.json:9-19`. Root build outputs .next only while auth tsc exports dist. | Resolve installed Turbo, read bundled docs before changing config, test cache restore in temp checkout. Preserve build order, auth exports, noncached DB side effects. No Turbo commands run. |
| NV-010 provider version inconsistency / Medium | `apps/api/pyproject.toml:20-20`, `apps/workers/pyproject.toml:18-18`, `apps/workers/requirements.txt:7-7`. API broad JobSpy minimum vs worker pin. | Verify uv locks, wheel/image and supported provider contract. Active provider is not unused. Align only after provider fixtures, package health, queue/isolated PG tests and source authorization. |
| NV-011 integrations fanout / Medium | `packages/integrations/src/hirest_integrations/google_adapter.py:166-250`, `packages/integrations/src/hirest_integrations/microsoft_adapter.py:138-212`. | Measure mock HTTP request counts, cursor/page limits, retry and Gmail detail vs Graph list behavior. Keep provider-specific policies and OAuth scopes, encrypted credentials and sanitized data. Avoid generic adapter until parity. |
| NV-012 deeper workflow complexity / Medium | `apps/web/features/resume-studio/components/resume-studio.tsx:1-839`, `apps/api/src/modules/analytics/application/analytics_service.py:1-841`, `packages/ai/src/hirest_ai/gateway.py:219-314`, `packages/browser-automation/src/hirest_browser/agent/execution_loop.py:112-317`. | Large file structures and sync/async workflows identified; no line-by-line correctness proof, measured latency, or duplicated contract proven. Profile/trace each workflow before splitting. Preserve accessible UI, schema, approvals, bounded AI and safety policy; fixture/concurrency/contract tests first. |

No blanket commented-code deletion: explanatory comments about fencing, provider gates, migrations, limits and framework conventions are necessary. No dependency/asset is safe to delete solely by grep. No proposed vendor deletion. Production configurations, external scripts, actual query plans and latency, bundle sizes and live provider permissions remain unknown. Static coverage does not certify absence of other defects.

## 4. Ordered implementation checklist

Approval required separately for each milestone; recheck changed dependencies and present exact file impacts before implementing.

- [ ] **M0 - Test safety net:** CA-001 discovery configuration implemented, CA-029 fixed; 324 collected, 304 passed, 20 skipped in the diagnostic environment. Reproducible locked dependency setup remains blocked (section 8); do not close M0 until verified. Broader contract/queue baselines were not in this pass. Do not remove code before coverage; no database migration.
- [ ] **M1 - Low-risk cleanup:** CA-003 orphan component and CA-004 README implemented (section 11); CA-007 rejection diagnostics and CA-020 truthful HTTP errors implemented (section 12; mock-authenticated browser smoke passed, real auth open, section 14); CA-024 logging-only implemented (section 13; performance deferred to M6). CA-002 generated metadata confirmed, removal deferred pending isolated installation/import checks (section 14; CA-015 dependency). NV-002 starter assets only when verified; NV-003 do not delete operational state. Rollback via individual commits.
- [ ] **M2 — Shared contracts:** CA-005 profile auth parity, CA-006 minimal URL/error helper, CA-015 Core wheel/import boundary, CA-028 if wheel asset omission verified. Decide dev URL fallback and runtime/test extras. No schema change; test public contracts and compatibility.
- [ ] **M3 — Retire duplication:** CA-016 only after M0/M2; migrate matching, scripts and tests then deprecate legacy imports. Keep providers and shared DB records. NV-001/004/010 only once dependency graphs confirmed; approved dependency changes update locks deliberately and run clean builds. Rollback retains old exports until callers migrated.
- [ ] **M4 — Bounded ingestion:** CA-008 workload benchmark/targeted queries; CA-009 transaction failure isolation; CA-010 atomic lock/fencing failure policy. CA-017 measure plans before indexes/pagination. Preserve safe flags, permissions, verified visibility, complete-absence and event keys. Additive Alembic migration/downgrade only if evidence requires index changes.
- [ ] **M5 — Worker fairness and delivery:** CA-011 stale/missing work and candidate progress; CA-012 idempotent delivery, CA-013 truthful status, CA-014 queue coverage, NV-006 trigger verified. Decide tracking support, Redis failure policy and any dispatch semantics. Lease/duplicate/crash/retry and isolated queue tests; do not enable providers during audit/fixes.
- [ ] **M6 — Secondary query/UI scalability:** CA-018 bulk view mapping, CA-019 bounded alert rules after trigger confirmation, CA-021 stale guards, CA-022 fanout/chart profile, CA-023 SSE, CA-024 cache lifecycle after measurements. CA-026 shared quota only if multi-instance architecture chosen. Compare API payload snapshots, tenant isolation, query/request counts.
- [ ] **M7 — Explicit product/architecture decisions:** CA-025 pinned renderer + degraded output policy; CA-027 responsibility split after exporter policy; NV-007 MCP trusted identity, NV-008 application execution/approval, NV-009 cache/output proof, NV-011/012 targeted profiling. Separate each boundary change, preserve approval and no automatic external side effects.

**Handoff:** M0 remains open for locked setup (sections 8-10, 14). Sections 11-14 record independently approved M1 checks and changes: CA-004, CA-003, CA-007, CA-020 (mock browser smoke verified, real authentication open), and CA-024 diagnostics. CA-002 clean builds confirmed generated artifacts but full install/import checks remain blocked; CA-015 is now a verified dependency of its acceptance gate. CA-024 performance changes and all later work require separate approval. See owning paths above and docs/job-search/SPEC.md.

## 5. Validation of the original audit (historical, before M0)

Actual checks: initial Git status/HEAD/inventory, source/reference and test-path searches, Python AST duplicate scan, manifests and runtime wiring review. No tests executed, no timings or live provider probes, no builds/migrations or runtime operations. The audit file is the only intended working-tree change; verification results are recorded below.

- Final HEAD matches baseline: 0deec47dd7d0953c028031645a6a0a58390ff757.
- Final Git porcelain (including all nonignored untracked paths): only `?? CLEANUP_AUDIT.md`. Unstaged and staged tracked-file diff name lists are empty.
- Document structure check: 28 unique CA finding IDs and 12 unique NV verification IDs; all explicitly backticked file/line-range references checked for file existence and valid line bounds at this HEAD (no failures). This verifies reference bounds, not every semantic claim.
- No existing source, test, configuration, dependency or lockfile was modified. No implementation milestone approved or started.

## 6. M0 implementation record — CA-001

**Approved scope:** API pytest discovery, compatibility of test imports, explicit external-integration opt-in and audit record only. No application source, dependency versions, lockfiles, schema/migrations, provider implementation, task registration or deployment changes.

**Starting state:** HEAD 0deec47dd7d0953c028031645a6a0a58390ff757. Git porcelain contained only the pre-existing untracked CLEANUP_AUDIT.md; its SHA256 before this pass was 448E24EC27E0E58F76F021528904AF8541E805D89468DC162E304FE72BC6EB79. Baseline retained; the original audit and its historical validation remain above.

### Reconfirmation and actual collection

Used the existing API virtual environment (.venv/Scripts/python.exe), pytest 9.2.0; no installation, sync or lockfile changes. Original testpaths selected only user and legacy jobs. There are 27 tracked test files across ten module directories, 22 files omitted by the original default. The legacy and canonical test_jobs_engine.py filenames are duplicated; one user test imports helpers by unqualified test_profiles name.

| Module | Test files | Before | After |
|---|---:|---:|---:|
| user | 4 | 19 | 19 |
| jobs (legacy) | 1 | 8 | 8 |
| job_search (canonical, including company, JobSpy and remote providers) | 15 | 0 | 265 |
| applications | 1 | 0 | 3 |
| matching | 1 | 0 | 6 |
| resumes | 1 | 0 | 3 |
| analytics | 1 | 0 | Collection error: hirest_mcp missing |
| integrations (and responses) | 1 | 0 | Collection error: hirest_mcp missing |
| notifications (alerts/followups) | 1 | 0 | Collection error: hirest_mcp missing |
| tracking (interviews/calendar) | 1 | 0 | Collection error: hirest_mcp missing |
| **Total** | **27** | **27** | **304 + 4 collection errors** |

Before: 5 files; after: 23 successfully imported files and 4 failed imports. 277 more collected test nodes; both original suites retain their original counts. The 304 figure is not the total number of tests in the repository or a fully successful collection; the four missing-module suites have unknown collected counts in this environment. All 27 tracked API test files are now in scope.

### Changes and contracts

- apps/api/pyproject.toml: set testpaths to src/modules and addopts to --import-mode=importlib; no production dependency changes.
- apps/api/src/modules/user/tests/test_resume_jobs.py: qualify test_profiles import so pytest importlib mode works without inserting test directories on sys.path.
- apps/api/conftest.py: add --run-postgres, --run-live-provider and --run-renderer options; live provider and renderer fixtures skip with actionable reasons by default.
- apps/api/src/modules/user/tests/conftest.py: gate existing disposable PostgreSQL fixture with --run-postgres, prior to Docker/initdb/migration work.
- apps/api/src/modules/jobs/tests/test_jobs_engine.py and apps/api/src/modules/job_search/tests/test_jobs_engine.py: mark the two existing actual Greenhouse HTTP tests to use live_provider fixture. Mock provider tests remain offline and enabled.
- apps/api/src/modules/resumes/tests/test_resumes_studio.py: gate the real export lifecycle test with renderer_integration because the CLI may fetch external font assets; fixture additionally clears RESUME_BUCKET to force local artifacts and avoid a developer S3 write. No assertions removed. Both pure resume tests remain enabled.
- packages/database/package.json: add --run-postgres to existing explicit integration script, preserving its PostgreSQL opt-in entrypoint; the broader default discovery now also applies to that command, so it can encounter the same missing MCP dependency.
- Existing JobSpy staging rehearsal retains its JOBSPY_STAGING_REHEARSAL=1 gate unchanged. No external integration enabled or executed in this pass.

### Actual execution results

Commands from apps/api, using the existing .venv/Scripts/python.exe (PowerShell):

| Check | Actual result |
|---|---|
| Original default -m pytest --collect-only -q -p no:cacheprovider | 27 collected, exit 0 |
| Original available offline subset (legacy jobs and profiles, excluding 1 live provider and DB-backed profile nodes by -k) | 11 passed, 9 deselected, exit 0 |
| Expanded default -m pytest --collect-only -q -p no:cacheprovider | 304 collected, 4 errors, pytest exit 2; repeated after external gates added, same count |
| Expanded offline -m pytest -q -rs --tb=short --continue-on-collection-errors -p no:cacheprovider | 282 passed, 20 skipped, 2 failed, 4 collection errors in 70.07s; exit 1 |
| Explicit applications suite, -m pytest -q --tb=short -p no:cacheprovider -o addopts= --import-mode=prepend src/modules/applications/tests/test_applications_engine.py | 1 passed, same 2 failed; exit 1. Reproduces failures with previous import mode; no application code changed. |
| -m pytest --collect-only -q -p no:cacheprovider --run-postgres --run-live-provider --run-renderer src/modules/user/tests src/modules/jobs/tests/test_jobs_engine.py src/modules/job_search/tests/test_jobs_engine.py src/modules/resumes/tests/test_resumes_studio.py | 41 collected, exit 0. All opt-in flags accepted; collection only, no external tests executed. |
| git diff --check | Passed (Git LF/CRLF conversion warnings only). |

Offline run forced JOBSPY_STAGING_REHEARSAL=0 and removed GROQ_API_KEY, GEMINI_API_KEY, OPENAI_API_KEY and RESUME_BUCKET from the child command environment only. Continue-on-collection-errors was used to execute available tests while keeping import failures and nonzero exit visible. No xfail or ignore filters added to configuration; no failing assertions changed.

**20 skips:** 15 disposable PostgreSQL nodes (opt-in), 2 real Greenhouse tests (opt-in), 1 existing staging rehearsal (opt-in), 1 renderer export lifecycle (opt-in), 1 existing browser test (missing Chromium executable).

### Existing failures and environment blockers

- Four collection errors: analytics/test_analytics_engine.py, integrations/test_integrations_and_responses.py, notifications/test_notifications_alerts_followups.py and tracking/test_tracking_interviews_calendar.py all raise ModuleNotFoundError: No module named 'hirest_mcp'. Both hirest_mcp and its mcp dependency are absent in the API environment (also checked other existing worker/AI/database virtual environments for MCP). Core dev dependencies do not declare the local MCP package. Installing/declaration/lockfile changes are outside this pass; approve a separate dependency remediation.
- Applications test_controlled_application_lifecycle_approval_dry_run_submit_and_idor at test_applications_engine.py:203: expected completed, received blocked.
- Applications test_authenticated_api_celery_worker_intelligent_pipeline at test_applications_engine.py:401: expected NEEDS_INPUT, received MANUAL_ACTION_REQUIRED.
- Both reproduced under old import mode. Playwright is importable but its Chromium executable is absent (checked executable path existence). This likely contributes to the blocked browser workflows; exact root cause of each failure not proven. No browser install, code fix, bypass or live submit attempted.
- API environment also lacks celery and docx; application suite has its existing Celery stub path and renderer opt-in was not run. Worker virtual environment has celery/docx, but lacks moto and MCP; do not mix environments ad hoc. PostgreSQL integration not run: PGBIN unset, Docker CLI present but no disposable DB/container launched. Staging and live-provider runs not authorized as part of offline validation.

### Runbook and handoff

From apps/api, `uv run --locked pytest` is the intended default after test extras are provisioned; use `uv run --locked pytest --collect-only` for all modules. For current local environment the exact venv commands above avoid unnecessary dependency changes. Explicit existing npm integration command from root automatically passes --run-postgres. Use --run-live-provider only with authorized external access, --run-renderer only with approved renderer assets and local fixture environment, and JOBSPY_STAGING_REHEARSAL=1 only in the existing isolated Compose rehearsal. Opt-in tests are still collected; no silent removal.

**CA-001 status:** implemented and discovery gap closed at configuration level; verification partial/blocked by missing MCP imports and two existing application workflow failures. Not a green test suite; broader M0 acceptance remains open until those blockers and opt-in integration validation are addressed with explicit approval. No later milestone started.

**Final diff scope:** the eight test-configuration/test-only files listed above and this audit file; no production application, lockfile or dependency changes. Review final status and diff before next milestone.

## 7. M0 validation continuation (2026-12-20)

**Scope and starting state:** HEAD `0deec47dd7d0953c028031645a6a0a58390ff757`; pre-existing modified paths were `apps/api/conftest.py`, `apps/api/pyproject.toml`, `apps/api/src/modules/job_search/tests/test_jobs_engine.py`, `apps/api/src/modules/jobs/tests/test_jobs_engine.py`, `apps/api/src/modules/resumes/tests/test_resumes_studio.py`, `apps/api/src/modules/user/tests/conftest.py`, `apps/api/src/modules/user/tests/test_resume_jobs.py`, `packages/database/package.json`, and untracked `CLEANUP_AUDIT.md`. Preserve these CA-001 changes. Validation and a minimal test dependency remediation were approved; no runtime or later milestone changes.

### MCP collection errors and dependency remediation

All four failures were `ModuleNotFoundError: No module named 'hirest_mcp'`:

| Test module / import line | Missing import | Nodes collected after provisioning |
|---|---|---:|
| `apps/api/src/modules/analytics/tests/test_analytics_engine.py:14` | `RecruitmentMCPTools` from `hirest_mcp` | 4 |
| `apps/api/src/modules/integrations/tests/test_integrations_and_responses.py:25` | `RecruitmentMCPTools`, `create_mcp_server` from `hirest_mcp` | 3 |
| `apps/api/src/modules/notifications/tests/test_notifications_alerts_followups.py:16` | `RecruitmentMCPTools` from `hirest_mcp` | 6 |
| `apps/api/src/modules/tracking/tests/test_tracking_interviews_calendar.py:18` | `RecruitmentMCPTools` from `hirest_mcp` | 7 |
| **Total** | | **20** |

`apps/api/pyproject.toml` declares only pytest, moto and ruff in the dev group. Its local editable sources are database, browser, AI and integrations. `packages/mcp-tools/pyproject.toml` already declares `hirest-mcp` (0.1.0), `mcp>=1.3,<2` and `pydantic>=2.7,<3`; its server imports `mcp.server.fastmcp.FastMCP`. Neither the API nor worker lock declares MCP. This is a verified undeclared test dependency, not a collection-mode regression. The minimal proposed remediation is to append `"hirest-mcp"` to the API dev group and add `hirest-mcp = { path = "../../packages/mcp-tools", editable = true }` under `[tool.uv.sources]`, then regenerate `apps/api/uv.lock`; no production dependency or package-boundary changes. This was prototyped only in an isolated source copy.

The repo documents and database integration command use locked uv workflows; a manifest-only edit would leave those commands failing. An isolated locked sync and attempted lock resolution were blocked:

- `uv sync --project "$base/current/apps/api" --locked --offline --cache-dir "$base/uv-cache" --link-mode copy`: created isolated venv and resolved existing 125 locked packages, but failed fetching uncached botocore 1.44.15 from files.pythonhosted.org.
- After adding the proposed dev dependency in the copy: `uv lock --project "$base/current/apps/api" --offline --cache-dir "$base/uv-cache"`: cached universal resolution failed on missing `pywin32>=311` metadata for Windows/Python >=3.14 in the MCP 1.30.0 dependency graph. Do not narrow the supported Python range (`>=3.12`) or fabricate lock metadata.
- `UV_HTTP_RETRIES=0`, `UV_HTTP_TIMEOUT=8`, `uv lock --project "$base/current/apps/api" --cache-dir "$base/uv-cache"`: failed DNS resolution for pypi.org (Windows error 11001, No such host is known).

**Decision:** do not apply an unmatched manifest change to the working tree; keep the existing lock coherent. When package access becomes available, apply the two-line dev-only dependency change, regenerate the lock with uv, inspect the diff and repeat `uv sync --locked` and collection/execution in a fresh env. This is still a blocker for normal reproducible test setup, even though the missing imports were resolved diagnostically.

### Isolated diagnostic environment and exact commands

`$base` is the absolute path of the ignored `.local_artifacts/m0-validation-20261220` directory. Used `git archive --format=zip -o <base>/baseline.zip HEAD apps/api apps/workers packages`, extracted a copy into `<base>/current`, then overlaid the current tracked modified files relevant to that archive. Existing repo venv and cache were not modified. The failed uv sync created a separate venv in the copy. To diagnose without a network install, resolved compatible cached distribution metadata and used genuine cached package archives plus read-only installed API site-packages through `PYTHONPATH`; local editable package source paths refer to the snapshot, not the live repo. This is a diagnostic overlay, **not** a successful clean locked sync. Cached versions: MCP 1.30.0, sse-starlette 4.0.0, pywin32 312, python-multipart 0.0.34, httpx-sse 0.4.3. The paths and versions are recorded in `<base>/overlay.json`. Pytest 9.2.0 and API Playwright 1.65.3 were already installed. No provider or DB credentials used.

PowerShell commands from the repository root (the environment settings also apply to the standalone workflow checks):

```powershell
$base = (Resolve-Path '.local_artifacts/m0-validation-20261220').Path
$overlay = Get-Content "$base/overlay.json" -Raw | ConvertFrom-Json
$env:PYTHONPATH = $overlay.paths -join ';'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PLAYWRIGHT_BROWSERS_PATH = 'C:\Users\YASH\AppData\Local\ms-playwright'
$env:JOBSPY_STAGING_REHEARSAL = '0'
Remove-Item Env:GROQ_API_KEY,Env:GEMINI_API_KEY,Env:OPENAI_API_KEY,Env:RESUME_BUCKET -ErrorAction SilentlyContinue
Push-Location "$base/current/apps/api"
& .\.venv\Scripts\python.exe -c "import mcp,hirest_mcp; import importlib.metadata as m; print('MCP:',m.version('mcp')); print('Hirest MCP source:',hirest_mcp.__file__)"
& .\.venv\Scripts\python.exe -m pytest --collect-only -q -p no:cacheprovider | Tee-Object -FilePath "$base/collection.txt"
& .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short -p no:cacheprovider 2>&1 | Tee-Object -FilePath "$base/offline-run.txt"
Pop-Location
```

Collection completed successfully: **324 collected, 0 errors, exit 0, 19.02 s** (previous M0 result 304 + 4 errors; original default 27). No collection ignores, continue-on-collection-errors, deselection, or added skip/xfail filters. Existing opt-in gates retained.

### Application workflow failures

The previous symptoms (completed vs blocked and NEEDS_INPUT vs MANUAL_ACTION_REQUIRED) were reproduced in section 6. The installed Playwright 1.65.3 (also in the lock) expects Chromium / Chromium headless shell revision 1255, browser version 159.0.8154.6, per its driver `browsers.json`. The expected cached headless executable exists at `C:\Users\YASH\AppData\Local\ms-playwright\chromium_headless_shell-1255\chrome-headless-shell-win64\chrome-headless-shell.exe`; the full Chromium executable does not exist. `packages/browser-automation/src/hirest_browser/execution_policy.py:79-98` launches the configured/default Chromium and has a fallback path. Set `PLAYWRIGHT_BROWSERS_PATH` explicitly to the matching cache (not an arbitrary browser version); no external browser download or code change required. Both tests use disposable SQLite and loopback HTTP fixtures; the pipeline includes its fake AI and task stubs. No real application submission or live provider enabled.

Commands run separately from the live `apps/api` directory, using its existing venv, `PLAYWRIGHT_BROWSERS_PATH` and safe-off environment above (without the diagnostic MCP overlay):

```powershell
& .\.venv\Scripts\python.exe -m pytest -q --tb=long -p no:cacheprovider src/modules/applications/tests/test_applications_engine.py::test_controlled_application_lifecycle_approval_dry_run_submit_and_idor
& .\.venv\Scripts\python.exe -m pytest -q --tb=long -p no:cacheprovider src/modules/applications/tests/test_applications_engine.py::test_authenticated_api_celery_worker_intelligent_pipeline
```

Results: first **1 passed in 33.87 s**, second **1 passed in 21.36 s**, both exit 0. Evidence supports a browser-location/environment issue rather than an M0 regression. No baseline comparison required for these two individually passing tests; the generic browser test still requires the full executable and may skip legitimately.

### Full offline execution and newly exposed baseline failure

The full diagnostic command above finished **1 failed, 303 passed, 20 skipped, 10 warnings in 368.07 s; exit 1**. Both previously failing application workflows passed again. All four MCP test modules collected and ran; 19 of their 20 nodes passed. The 20 skips are exactly 15 disposable PostgreSQL nodes, two real Greenhouse provider nodes, one renderer export, one staging rehearsal and one generic career browser test lacking full Chromium. The 10 warnings concern Pydantic `ReadOnly` TypedDict fields during the notifications MCP suite; no errors suppressed. No external opt-in flags were passed.

**CA-029 - Analytics test uses repository-layout patch target | Debuggability | Low (test-only)**

- Location: `apps/api/src/modules/analytics/tests/test_analytics_engine.py:572-578`; `apps/api/src/modules/analytics/application/analytics_service.py:617-639`.
- Evidence: `test_cache_isolation_insights_fallback_dashboard_and_mcp_idor` fails at entry to `patch("packages.ai.src.hirest_ai.gateway.AIGateway.from_env", ...)` with `ModuleNotFoundError: No module named 'packages'`. The service uses `from hirest_ai import AIGateway`, not the repository-layout namespace. The fallback, dashboard and MCP IDOR assertions after the patch are not reached; the full suite is not green. This is a pre-existing test defect, not evidence of an application-service defect.
- Baseline comparison: explicitly ran this same node on a fresh extraction of `baseline.zip` (HEAD, before M0), using the identical diagnostic venv, cached dependency versions, safe-off settings and fixtures with local package source paths redirected to the baseline. Result **1 failed in 26.60 s, exit 1**, identical traceback at line 572. The default pre-M0 discovery did not select analytics, masking the defect. A separate current standalone attempt was interrupted while the full suite ran; the full-suite traceback and completed baseline run are the actual evidence.
- Proposed fix (not implemented in this diagnosis pass): patch the installed `hirest_ai.AIGateway.from_env` symbol used by the service. Preserve the deterministic error fallback, tenant isolation, dashboard/MCP assertions, and no real AI calls. Low risk because only the test patch target changes. Verify the exact node independently, then all 324 API nodes with no error-suppression flags. If subsequent assertions fail, investigate separately rather than weakening them. Treat as separate follow-up, not an M0 configuration regression.

Exact baseline command (after extracting `<base>/baseline.zip` into `<base>/baseline`, same PowerShell environment as above):

```powershell
$env:PYTHONPATH = ($overlay.paths | ForEach-Object { $_.Replace("$base\current\packages", "$base\baseline\packages") }) -join ';'
Push-Location "$base/baseline/apps/api"
& "$base/current/apps/api/.venv/Scripts/python.exe" -m pytest -q --tb=short -p no:cacheprovider src/modules/analytics/tests/test_analytics_engine.py::test_cache_isolation_insights_fallback_dashboard_and_mcp_idor 2>&1 | Tee-Object -FilePath "$base/analytics-baseline.txt"
Pop-Location
```

### Status and next checks

| Item | Status |
|---|---|
| CA-001 implementation | **Implemented; discovery verified**: 324 nodes from all 27 tracked API test files, 0 collection errors in the diagnostic environment, retaining the 27 original nodes. |
| Original two application failures | **Resolved in local fixtures** using matching cached Playwright headless shell; no M0 regression observed. |
| MCP test dependency | **Diagnosed, diagnostic imports resolved; reproducible setup blocked**: minimal dev-only declaration and lock regeneration still required with package-index access. |
| Remaining offline failure | **Open, pre-existing** (CA-029); verified on pre-M0 HEAD, no unrelated changes made. |
| M0 validation | **Incomplete**: full offline suite has one visible failure and locked clean sync has not succeeded. Full Chromium and external opt-in tests not verified in this pass. |

Ordered follow-up: (1) restore package-index access and apply proposed dev-only dependency declaration plus regenerated lock; (2) clean `uv sync --project apps/api --locked`, verify default collection of 324; (3) address CA-029 separately, rerun exact test and full offline suite with expected browser assets; (4) verify optional integrations only with explicit approval and isolated services. Do not start M1 in this pass.

**Diff review:** no application source, runtime configuration, dependency manifest or lock changes added to the current checkout in this validation pass; isolated dependency experiments and logs are in the ignored validation directory. Existing eight CA-001 modified files preserved. `git diff --check` passed (only LF/CRLF warnings); status has the same eight tracked modifications and the existing untracked audit file. The audit record is the only intended new change in this pass.

## 8. M0 completion attempt (2026-12-20)

**Approved scope:** independently address the test dependency setup and CA-029; preserve CA-001, no runtime application changes, schemas, provider operations or M1. Starting Git status and HEAD were identical to section 7. The dependency experiment was kept in the ignored source snapshot; the analytics change is one separate tracked test-only hunk.

### A. Reproducible dependency setup (blocked)

The root `package.json` workspaces govern npm, not Python. There is no root uv workspace manifest; `apps/api/pyproject.toml` and `apps/api/uv.lock` define the API's independent uv project. `docs/START_GUIDE.md:43-49` documents `uv sync --project apps/api --locked`. `packages/database/package.json:9` uses `uv run --directory ../../apps/api --locked pytest --run-postgres` for its opt-in integration script. The worker installation is separate and has no checked-in lock. Do not add MCP to runtime dependencies or change npm configuration.

Correct minimal dev-only change (tested in the ignored copy, not applied to repo): append `"hirest-mcp"` to `[dependency-groups].dev` and add `hirest-mcp = { path = "../../packages/mcp-tools", editable = true }` under `[tool.uv.sources]`. Its existing manifest declares `mcp>=1.3,<2` and `pydantic>=2.7,<3`. This follows the other local editable sources, preserves the supported Python range, and needs a single regenerated `apps/api/uv.lock`. No migration/backfill, production contract or runtime behavior change. The review gate is a lock diff showing only necessary dependency additions/adjustments and no unrelated upgrades, followed by fresh locked sync/pytest without any hand-provisioned MCP or `PYTHONPATH` overlay.

Actual retry commands, from repository root, using uv 0.11.24 and the isolated prototype from section 7:

```powershell
$base = (Resolve-Path '.local_artifacts/m0-validation-20261220').Path
$env:UV_HTTP_RETRIES = '0'
$env:UV_HTTP_TIMEOUT = '15'
uv lock --project "$base/current/apps/api" --cache-dir "$base/uv-cache" 2>&1 | Tee-Object "$base/lock-retry.txt"
uv lock --project "$base/current/apps/api" --offline --cache-dir "$base/uv-cache" 2>&1 | Tee-Object "$base/lock-offline-retry.txt"
```

- Online retry exit 2: `error: Failed to fetch: https://pypi.org/simple/uvicorn/`; `error sending request for url`; `client error (Connect)`; `dns error`; `No such host is known. (os error 11001)`.
- Offline retry exit 1: `No solution found when resolving dependencies for split (markers: python_full_version >= '3.14' and sys_platform == 'win32')`; MCP 1.30.0 requires `pywin32>=311` for that split, but supported-platform package metadata is unavailable offline. Other MCP versions are uncached. Do not narrow supported Python/platforms or invent a lock.

After failures restored the copy's manifest and lock to the actual working-tree files, then attempted the documented locked setup in a **new** isolated environment:

```powershell
Copy-Item -LiteralPath 'apps/api/pyproject.toml' -Destination "$base/current/apps/api/pyproject.toml"
Copy-Item -LiteralPath 'apps/api/uv.lock' -Destination "$base/current/apps/api/uv.lock"
$env:UV_PROJECT_ENVIRONMENT = "$base/locked-fresh-retry"
uv sync --project "$base/current/apps/api" --locked --cache-dir "$base/uv-cache" --link-mode copy 2>&1 | Tee-Object "$base/locked-sync-retry.txt"
```

Exit 1: created a fresh CPython 3.12.5 environment, resolved 125 original locked packages in 22 ms, then `Failed to download botocore==1.44.15`; `Failed to fetch: https://files.pythonhosted.org/packages/8f/bd/54a671d6220b5a1f6b90380b3a5acad88c73ec964a9def72a0f0dae16107/botocore-1.44.15-py3-none-any.whl`; DNS `No such host is known. (os error 11001)`. The dependency is from `moto` in the existing dev group. No successful sync or fresh locked collection can be claimed. No lockfile diff/upgrades were generated. The source checkout manifest (SHA256 `2B579DA453CE10DEBD7EBB7D03614766348BAD8B3A260D6D71DDA76C8C311071`) and lock (SHA256 `A10F092EF2AC813E2EE585FCDCB5D22F5E1411F8DF7FA2F4C8462580EA29B984`) match their starting hashes: there is no unmatched dependency declaration. Once the package host is accessible, regenerate the universal lock with the two-line dev-only change, review it, and verify a clean locked setup. This remains the M0 closure blocker.

### B. CA-029 test-only fix (independent)

Changed only `apps/api/src/modules/analytics/tests/test_analytics_engine.py:572`: patch `hirest_ai.AIGateway.from_env` instead of `packages.ai.src.hirest_ai.gateway.AIGateway.from_env`. The service's lazy import at `apps/api/src/modules/analytics/application/analytics_service.py:617` resolves the public package symbol re-exported by `packages/ai/src/hirest_ai/__init__.py`, and calls `from_env()` at line 622. The new patch intercepts that same class method. The RuntimeError injection, fallback, dashboard, tenant isolation and MCP assertions remain unchanged. No real AI request or application behavior change; the diff is one replacement line.

Copied the updated test to the same source snapshot used for the diagnostic validation in section 7. The clean locked setup is blocked, so tests use the prior diagnostic venv and cached MCP overlay, not a newly synced environment. Kept the exact matching Playwright 1.65.3 Chromium headless shell 1255 cache and existing safe-off settings. Commands:

```powershell
$base = (Resolve-Path '.local_artifacts/m0-validation-20261220').Path
Copy-Item -LiteralPath 'apps/api/src/modules/analytics/tests/test_analytics_engine.py' -Destination "$base/current/apps/api/src/modules/analytics/tests/test_analytics_engine.py"
$overlay = Get-Content "$base/overlay.json" -Raw | ConvertFrom-Json
$env:PYTHONPATH = $overlay.paths -join ';'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PLAYWRIGHT_BROWSERS_PATH = 'C:\Users\YASH\AppData\Local\ms-playwright'
$env:JOBSPY_STAGING_REHEARSAL = '0'
Remove-Item Env:GROQ_API_KEY,Env:GEMINI_API_KEY,Env:OPENAI_API_KEY,Env:RESUME_BUCKET -ErrorAction SilentlyContinue
Push-Location "$base/current/apps/api"
& .\.venv\Scripts\python.exe -m pytest -q --tb=short -p no:cacheprovider src/modules/analytics/tests/test_analytics_engine.py::test_cache_isolation_insights_fallback_dashboard_and_mcp_idor 2>&1 | Tee-Object -FilePath "$base/ca029-node.txt"
& .\.venv\Scripts\python.exe -m pytest -q --tb=short -p no:cacheprovider src/modules/analytics/tests 2>&1 | Tee-Object -FilePath "$base/ca029-analytics.txt"
& .\.venv\Scripts\python.exe -m pytest --collect-only -q -p no:cacheprovider | Tee-Object -FilePath "$base/final-collection.txt"
& .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short -p no:cacheprovider 2>&1 | Tee-Object -FilePath "$base/final-offline-run.txt"
Pop-Location
```

CA-029 individual test: **1 passed in 8.62 s, exit 0**. All analytics tests: **4 passed in 8.32 s, exit 0**. Collection: **324 tests collected in 13.11 s, exit 0**, zero collection errors. Comparing collected node IDs to section 7's log yielded zero inventory differences. No deselection, xfail, ignore, or continue-on-collection-errors flags; no external opt-in flags.

### C. Full offline result and closure gates

The last command completed **304 passed, 20 skipped, 10 warnings in 85.99 s (exit 0)**. Zero failures and zero collection errors. The actual result matches the expected 324 collected / 304 passed / 20 skipped, with no inventory changes. Both application workflow tests passed, all four analytics tests passed, and all four MCP-importing suites completed. Skips: 15 disposable PostgreSQL, two live Greenhouse, one renderer export, one staging rehearsal, one generic career browser test requiring full Chromium (matching headless shell available; full Chromium not present). Warnings are the same 10 Pydantic `ReadOnly` TypedDict warnings in the notifications/MCP suite; not suppressed. No external service tests or real submissions enabled. The successful run is diagnostic evidence only, not fresh locked setup verification.

| Item | Current status |
|---|---|
| CA-001 | **Implemented; discovery verified** — 324 nodes, all original tests retained, zero collection errors in the diagnostic environment. |
| CA-029 | **Fixed; verified** — exact node passed, analytics suite 4/4, full offline run passed; one test-only line changed, assertions preserved. |
| Dev-only MCP dependency and lock | **Blocked** — prototype declared in isolated copy, online and offline resolution failures; working-tree manifest and lock consistent and unchanged in this pass. |
| Fresh documented locked setup | **Blocked** — original lock resolves, but registry DNS prevents package download; no fresh collection verified. |
| M0 | **Open** — expected offline counts verified with the diagnostic overlay, but reproducible locked setup remains mandatory for closure. M1 not started. |

**Remaining ordered work:** restore access to pypi.org and files.pythonhosted.org; apply the two-line dev-only dependency edit and regenerate the lock using `uv lock --project apps/api` (without `--upgrade`); review lock diff for unrelated changes; run `uv sync --project apps/api --locked` in a fresh isolated environment without `PYTHONPATH`, manually installed MCP or inherited site-packages; from `apps/api`, run `uv run --locked pytest --collect-only -q -p no:cacheprovider` and `uv run --locked pytest -q -rs --tb=short -p no:cacheprovider` with the matching browser cache and safe-off settings. Expect all 324 nodes and 304 passes / 20 skips (or explain any changed browser/inventory result). Close M0 only after those checks succeed. External integrations remain opt-in; separate approval for M1.

**Diff review:** starting eight CA-001 tracked modifications preserved; new tracked change is solely the one-line CA-029 test fix, plus updated untracked audit. All nine modified tracked files matched the diagnostic source copy by SHA256; API manifest and lock starting hashes unchanged. No unrelated source/dependency/configuration changes, no stages/commits. `git diff --check` passed (only LF/CRLF warnings). Logs retained in ignored `.local_artifacts/m0-validation-20261220/` for review.

## 9. M0 locked setup retry (2026-12-20)

**Starting state:** HEAD `0deec47dd7d0953c028031645a6a0a58390ff757`; same nine tracked modifications and untracked audit as at section 8 handoff. Compared all nine tracked modified paths with the diagnostic source snapshot by SHA256; no differences. Reconfirmed the dev-only local editable dependency strategy from the npm workspace manifest, API Python manifest/lock, local MCP manifest, and `docs/START_GUIDE.md` locked setup. The CA-029 test already patches `hirest_ai.AIGateway.from_env` (line 572), matching service lines 617/622 and public package export at `packages/ai/src/hirest_ai/__init__.py:20`; no further test change required. No production, schema, deployment or M1 changes.

### A. Dependency retry and fresh locked environment

Reapplied the same two-line dev dependency prototype only to the ignored snapshot (section 8). Using uv 0.11.24, attempted the following commands from repo root:

```powershell
$base = (Resolve-Path '.local_artifacts/m0-validation-20261220').Path
$env:UV_HTTP_RETRIES = '0'
$env:UV_HTTP_TIMEOUT = '15'
uv lock --project "$base/current/apps/api" --cache-dir "$base/uv-cache" 2>&1 | Tee-Object "$base/lock-retry-2.txt"
uv lock --project "$base/current/apps/api" --offline --cache-dir "$base/uv-cache" 2>&1 | Tee-Object "$base/lock-offline-retry-2.txt"
```

- Online exit 2: `error: Failed to fetch: https://pypi.org/simple/fastapi/`; error sending request for URL; client error (Connect); DNS error `No such host is known. (os error 11001)`.
- Offline exit 1: no solution for split `python_full_version >= '3.14' and sys_platform == 'win32'`; MCP 1.30.0 requires pywin32>=311 for this split, but registry metadata/artifacts remain unavailable; older MCP versions are likewise not available offline. Do not narrow supported Python/OS or invent lock entries to obtain a local-only lock.

Restored the snapshot manifest and lock from the unchanged working tree. Tried fresh venv (no PYTHONPATH overlay or manually installed MCP):

```powershell
Copy-Item -LiteralPath 'apps/api/pyproject.toml' -Destination "$base/current/apps/api/pyproject.toml"
Copy-Item -LiteralPath 'apps/api/uv.lock' -Destination "$base/current/apps/api/uv.lock"
$env:UV_PROJECT_ENVIRONMENT = "$base/locked-fresh-retry-2"
Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
uv sync --project "$base/current/apps/api" --locked --cache-dir "$base/uv-cache" --link-mode copy 2>&1 | Tee-Object "$base/locked-sync-retry-2.txt"
```

Exit 1: fresh CPython 3.12.5 venv created, 125 packages resolved in 11 ms; `Failed to download pypdf==7.2.0`; URL `https://files.pythonhosted.org/packages/9d/b5/36b52010264f40f35fcd469f62586c0d88753c16682f2e156c42347f884b/pypdf-7.2.0-py3-none-any.whl`; client error (Connect), DNS `No such host is known. (os error 11001)`. pypdf is an existing runtime dependency, so even the original lock cannot be cleanly synced in this environment. The two failures concern different registry paths from the prior attempt but the same connectivity blocker. No successful lockfile diff to review; no dependency declaration or lock change in live checkout. Fresh locked collection not possible until package-index access is restored.

### B. CA-029 and full offline diagnostic recheck

Used same diagnostic snapshot and cached MCP overlay from section 7, identical source to live checkout for the nine tracked modified files; exact Playwright 1.65.3 headless shell revision 1255 still present. No changes to the prior CA-029 patch or test assertions. Commands (from repo root, safe-off local fixtures only):

```powershell
$base = (Resolve-Path '.local_artifacts/m0-validation-20261220').Path
$overlay = Get-Content "$base/overlay.json" -Raw | ConvertFrom-Json
$env:PYTHONPATH = $overlay.paths -join ';'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PLAYWRIGHT_BROWSERS_PATH = 'C:\Users\YASH\AppData\Local\ms-playwright'
$env:JOBSPY_STAGING_REHEARSAL = '0'
Remove-Item Env:GROQ_API_KEY,Env:GEMINI_API_KEY,Env:OPENAI_API_KEY,Env:RESUME_BUCKET -ErrorAction SilentlyContinue
Push-Location "$base/current/apps/api"
& .\.venv\Scripts\python.exe -m pytest -q --tb=short -p no:cacheprovider src/modules/analytics/tests/test_analytics_engine.py::test_cache_isolation_insights_fallback_dashboard_and_mcp_idor 2>&1 | Tee-Object -FilePath "$base/ca029-node-retry-2.txt"
& .\.venv\Scripts\python.exe -m pytest -q --tb=short -p no:cacheprovider src/modules/analytics/tests 2>&1 | Tee-Object -FilePath "$base/ca029-analytics-retry-2.txt"
& .\.venv\Scripts\python.exe -m pytest --collect-only -q -p no:cacheprovider | Tee-Object -FilePath "$base/final-collection-retry-2.txt"
& .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short -p no:cacheprovider 2>&1 | Tee-Object -FilePath "$base/final-offline-run-retry-2.txt"
Pop-Location
```

Results: CA-029 exact node **1 passed in 11.23 s, exit 0**; analytics suite **4 passed in 9.58 s, exit 0**; collection **324 collected in 13.51 s, exit 0** with zero differences in collected node IDs versus section 8. Full offline suite **304 passed, 20 skipped, 10 warnings in 71.70 s, exit 0**; zero failures or collection errors. Matches expected counts exactly. Same skip reasons as section 8 (15 PostgreSQL, two live provider, one renderer, one staging, one missing full Chromium); matching headless shell used for application workflows. No external integration enabled and no suppressed failures. The warnings remain Pydantic TypedDict ReadOnly warnings. This is diagnostic, not proof of reproducible locked setup.

| Item | Latest status |
|---|---|
| CA-001 | **Implemented and verified in diagnostic environment**: 324 collected, original test inventory preserved. |
| CA-029 | **Fixed and reverified**: exact test and all four analytics tests pass, prior one-line test change preserved. |
| Full offline suite | **Passed in diagnostic environment**: 304 passed, 20 skipped. |
| Dev dependency / locked clean setup | **Blocked**: registry DNS failures online, incomplete cache offline. |
| M0 | **Open**: clean locked setup and tests from that environment must succeed before closing. |

**Next action requires package-index access, not further test edits.** On a network-enabled terminal, apply the dev-only manifest changes described in section 8 and run `uv lock --project apps/api` without `--upgrade`. Alternatively, uv help confirms `uv add --dev --editable --no-sync ../../packages/mcp-tools` from `apps/api` is the corresponding package-manager operation (suggested command, not executed against the live checkout). Review the resulting manifest/lock diff; restore the previous pair if generation fails. Then execute the fresh locked sync and full test checks in section 8, without the diagnostic overlay. Do not close M0 or begin M1 until verified.

**Final diff:** the nine starting tracked edits and their snapshot hashes match; no new tracked edits in this retry. API manifest SHA256 `2B579DA453CE10DEBD7EBB7D03614766348BAD8B3A260D6D71DDA76C8C311071` and lock SHA256 `A10F092EF2AC813E2EE585FCDCB5D22F5E1411F8DF7FA2F4C8462580EA29B984` unchanged. Only this audit record updated; retry logs and new failed isolated sync environment are ignored. No application, dependencies, lockfile, or later milestone changes.

## 10. M0 exact dependency-add and clean-sync attempt (2026-12-20)

**Approved scope:** remaining dependency setup and locked-only validation; preserve CA-001/CA-029, no M1. Starting HEAD `0deec47dd7d0953c028031645a6a0a58390ff757`; same nine tracked changes and untracked audit as section 9. API package remains an independent uv project with a local editable MCP dev dependency proposed; no runtime contract, schema, migration, or deployment change. Retained byte copies of the current manifest and lock (including CA-001's existing discovery settings) within the ignored validation directory. The exact requested `uv add` was run from the actual `apps/api` checkout this time, using the isolated uv cache and bounded network retry settings.

```powershell
$base = (Resolve-Path '.local_artifacts/m0-validation-20261220').Path
$attempt = Join-Path $base 'locked-add-retry-3'
New-Item -ItemType Directory -Path $attempt | Out-Null
Copy-Item -LiteralPath 'apps/api/pyproject.toml' -Destination "$attempt/pyproject.before.toml"
Copy-Item -LiteralPath 'apps/api/uv.lock' -Destination "$attempt/uv.before.lock"
$env:UV_CACHE_DIR = "$base/uv-cache"
$env:UV_HTTP_RETRIES = '0'
$env:UV_HTTP_TIMEOUT = '15'
Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
Push-Location apps/api
uv add --dev --editable --no-sync ../../packages/mcp-tools 2>&1 | Tee-Object "$attempt/uv-add.txt"
# On failure, compare with the saved byte copies and restore either file only if changed.
Pop-Location
```

uv 0.11.24, exit **2**. Exact error:

```text
error: Failed to fetch: `https://pypi.org/simple/beautifulsoup4/`
  Caused by: error sending request for url (https://pypi.org/simple/beautifulsoup4/)
  Caused by: client error (Connect)
  Caused by: dns error
  Caused by: No such host is known. (os error 11001)
```

Both live files matched their byte backups after the command; no restore was necessary. Reviewed `git diff -- apps/api/pyproject.toml apps/api/uv.lock`: only pre-existing CA-001 pytest settings, no declared MCP addition, no lockfile diff, and no unrelated upgrades. This is a failed dependency addition, not a completed lock update.

Attempted `uv sync --locked` against the existing unchanged lock in the isolated source snapshot as a separate check of clean setup. Verified SHA256 equality for the nine tracked modified files and lock against the working checkout before running. Used a new Python venv, no inherited site-packages (`include-system-site-packages = false` in `pyvenv.cfg`), no `PYTHONPATH`, `PYTHONHOME`, or active virtual environment. This was not the diagnostic overlay.

```powershell
$env:UV_PROJECT_ENVIRONMENT = "$attempt/fresh-venv"
$env:UV_LINK_MODE = 'copy'
Remove-Item Env:PYTHONPATH,Env:PYTHONHOME,Env:VIRTUAL_ENV -ErrorAction SilentlyContinue
Push-Location "$base/current/apps/api"
uv sync --locked 2>&1 | Tee-Object "$attempt/uv-sync.txt"
Pop-Location
```

Same cache and timeout settings as `uv add`. Exit **1**: fresh CPython 3.12.5 venv created, 125 locked packages resolved in 10 ms; then `Failed to download rpds-py==2026.9.1`, URL `https://files.pythonhosted.org/packages/1c/84/1700cc748d0eaa747486e4e82882d2575224e6e9a3148df583058850c629/rpds_py-2026.9.1-cp312-cp312-win_amd64.whl`; client error (Connect), DNS `No such host is known. (os error 11001)`. Existing transitive chain: API -> hirest-ai -> litellm -> jsonschema -> rpds-py. The original lock can resolve but cannot complete package installation here. The matching Playwright Chromium headless shell revision 1255 is present; collection and offline tests were **not run in this pass** because sync failed, so locked-only dependencies are not available. No manual installs, diagnostic overlay, or external integration tests were used to substitute for clean verification.

| Item | Current status |
|---|---|
| CA-001 | Implemented; prior diagnostic verification 324 collected; unchanged. |
| CA-029 | Fixed; prior diagnostic verification 4/4 analytics; unchanged. |
| MCP dev dependency and lock | Blocked: exact `uv add` failed, consistent original manifest/lock retained. |
| Fresh locked sync | Blocked: package download DNS failure. |
| Full locked-only suite | Not run; sync prerequisite failed. Prior diagnostic results remain 304 passed / 20 skipped (section 9), not claimed as locked-only. |
| M0 | **Open** until exact dev dependency addition, clean locked sync and full offline verification succeed. M1 not started. |

**Diff verification:** after failed add and sync, manifest SHA256 `2B579DA453CE10DEBD7EBB7D03614766348BAD8B3A260D6D71DDA76C8C311071` and lock SHA256 `A10F092EF2AC813E2EE585FCDCB5D22F5E1411F8DF7FA2F4C8462580EA29B984` match their byte backups. Git status still has exactly the nine starting tracked modifications, plus this untracked audit. `git diff --check` exit 0 (LF/CRLF warnings only). No unrelated changes. Logs/backups/new failed venv live under ignored `<base>/locked-add-retry-3/`.

**Required next step:** restore network access to `pypi.org` and `files.pythonhosted.org` in the execution environment (or execute in a network-enabled terminal). Retry the exact command from `apps/api`, review manifest and lock diff for only required changes, then run `uv sync --locked` in a fresh isolated venv. Only after successful sync run the two full pytest commands in section 8 using that fresh venv's Python, no overlay, matching browser cache, safe-off flags and local fixtures. Expected 324 collected / 304 passed / 20 skipped; record actual counts before closing M0. No other changes required on the evidence so far.

## 11. Independent M1 subset: CA-004 / CA-003 (2026-12-20)

**Scope:** user approved README correction and verified orphan component removal independently of open M0. Defer CA-002; do not modify dependency manifests, locks, config, packaging metadata, active browsing/dashboard code or other M1 items. Starting HEAD `0deec47dd7d0953c028031645a6a0a58390ff757`, same nine M0 modified tracked paths and untracked audit as section 10. Read root and web AGENTS guidance, README, start guide, repository context, architecture, standards, project-context maps and relevant job search specification; treated source/manifests as authority. Reviewed installed Next.js 16.5.0 project-structure guidance (`node_modules/next/dist/docs/app/getting-started/project-structure.md`) and installed Turborepo documentation for existing task commands. No migrations, runtime operations, contract or security-boundary changes. Rollback is independent README edit and restoring one component.

### CA-004 — README setup and architecture correction

**Implemented:** `README.md` only. Verified absence of a tracked Makefile, nonexistent planned top-level services/packages and CI configuration; removed Make commands and unsupported stack claims (Next 15, asyncpg/async SQLAlchemy, WebSocket transport, APScheduler, unproven Git hooks/CI, placeholder clone URL and legacy port 8000). Replaced with repo-relative paths for current apps/packages and the actual Gateway/Core/worker/Beat/Redis topology. Documented current npm workspace scripts, uv per-project locked commands, the worker's separate installation via `docs/START_GUIDE.md`, correct ports 3000/4000/4001, configuration and migration links, existing API opt-in flags and the M0 locked dependency caveat. Clarified npm `^11.5.2` requirement, not any version >=11.5. No credentials or new startup workflows invented. Kept full operational sequence in the start guide instead of duplicating it; no migrations or services started.

Evidence: root `package.json` scripts and devEngines/workspaces; `apps/api/package.json` (`@repo/api`, dev invokes locked Uvicorn on 4001); `apps/api-gateway/package.json` (dev/build/check-types/test); `apps/web/package.json` (dev on 3000, lint, check-types, webpack build); `packages/database/package.json`, `apps/api/pyproject.toml`, `packages/database/pyproject.toml`, `apps/workers/pyproject.toml`, actual `apps/workers/src/hirest_workers/queues.py`, `apps/workers/src/hirest_workers/celery_app.py`, `packages/database/alembic.ini`, `.env.example` paths, `turbo.json`, `docs/START_GUIDE.md` and all four Compose definitions. Root scripts are task orchestration, not a promised all-service runner. Repository-path links in updated README checked using PowerShell `Test-Path` over Markdown relative links: no missing targets. Setup commands validated against source, not executed as an end-to-end external stack.

Read-only Compose checks (service names only, no containers or credentials printed):

| Command | Result |
|---|---|
| `docker compose -f apps/workers/docker-compose.redis.yml config --services` | exit 0; redis-broker |
| `docker compose -f infrastructure/docker-compose.dev.yml config --services` | exit 0; redis, api, worker (not complete stack) |
| `docker compose -f infrastructure/docker-compose.jobspy-smoke.yml config --services` | exit 0; redis, worker |
| `docker compose -f infrastructure/docker-compose.jobspy-staging.yml config --services` | exit 1; postgres depends on undefined redis; expected for standalone overlay, not a valid standalone workflow |
| `docker compose -f infrastructure/docker-compose.jobspy-smoke.yml -f infrastructure/docker-compose.jobspy-staging.yml config --services` | exit 0; redis, postgres, worker; overlay documented in acceptance criteria |

### CA-003 — Remove only orphan alternate JobsBoard

**Implemented:** delete `apps/web/components/jobs-board.tsx` (286 lines). Before removal: `git grep -n -i -E 'jobs-board|jobsboard|jobs_board' -- ':!package-lock.json'` returned only the component's own named export at line 60 and two textual historical references (`docs/project-context/API_WORKFLOWS.md:138`, `docs/project-context/COMPONENT_GUIDE.md:9`). No tracked workspace import, re-export, runtime registration or package export. Searched dynamic module references (`next/dynamic`, `React.lazy`, `import()`, `require()`, `require.context`, `import.meta.glob`, `export *`), path aliases (`apps/web/tsconfig.json` maps `@/*`), Next config, `proxy.ts`, framework App Router page/layout entrypoints, workspace/shared package configs; no dynamic or indirect caller found. Installed Next docs confirm ordinary `components/` files outside route conventions are not routes. The active `/jobs` page (`apps/web/app/(candidate)/jobs/page.tsx:1-46`) authenticates and loads initial jobs data, renders `JobDiscovery`. Dashboard and profile setup use `CandidatePage`, which renders `ProfileEditor` and `PersonalizedFeed` (dashboard). Verified their direct references; all these files, components and job/profile API helpers are unchanged. No other component, asset or import removed. Two historical context documents still mention the retired component; they are not runtime callers, and were left outside this README/component-only scope. Post-delete repo grep confirmed only those historical text references; no source reference remains.

Validation environment had Node v26.13.1 and npm 12.2.3, incompatible with root devEngines `^11.5.2`. Baseline `npm run lint --workspace=web` and `npm run check-types --workspace=web` both exited 1 with `EBADDEVENGINES` before checks ran. Rather than alter manifests or install a new package manager, ran exact existing script bodies using installed local executables in `apps/web`. These checks succeeded before and after deletion; no flags suppressed lint/type issues.

```powershell
# From root; execute the script bodies directly using existing dependencies.
$root = (Get-Location).Path
Push-Location apps/web
& "$root/node_modules/.bin/eslint.cmd" --max-warnings 0
& "$root/node_modules/.bin/next.cmd" typegen
& "$root/node_modules/.bin/tsc.cmd" --noEmit
# Post-deletion production build (script body):
$env:NEXT_TELEMETRY_DISABLED = '1'
& "$root/node_modules/.bin/next.cmd" build --webpack
Pop-Location
```

Baseline: direct ESLint exit 0, Next route type generation exit 0, TypeScript exit 0. Post-deletion: direct ESLint exit 0, route type generation exit 0, TypeScript exit 0. Logs in ignored `.local_artifacts/m1-ca003-004/`.

Production build: Next.js 16.5.0 Webpack log reports compiled successfully in 14.3 s, TypeScript completed, all six static pages generated, page optimization/traces finished and the complete route table printed. The outer shell exit code was not recovered after the command session ended; verified the generated `apps/web/.next/BUILD_ID` and `app-path-routes-manifest.json` exist, with `/jobs`, `/dashboard` and `/profile-setup` still mapped to their original dynamic pages. Build emitted a warning that `metadataBase` is unset for social images; no change made to that separate concern. Authenticated live dashboard/job browsing smoke was not executed (requires configured external Clerk/backend services); build and route verification cover static wiring, not a live authenticated transaction. No additional changes required for this orphan removal on current evidence.

### CA-002 — Deferred

No generated egg-info was deleted/untracked. Wheel and clean editable-install validation remain prerequisites for that finding; M0 package-index DNS blocker is unresolved. Defer until verified and separately approved; no package manifest or lockfile edits in this pass.

### Final review and handoff

| Item | Status |
|---|---|
| CA-004 | Implemented; checked README commands/paths against declared source, Compose configuration and start guide. No live startup claimed. |
| CA-003 | Implemented; removed one orphan component; baseline and post lint/typecheck passed, production build log/artifacts verified. Authenticated smoke not run. |
| CA-002 | Deferred pending wheel/editable-install checks. |
| M0 | Still open pending reproducible locked MCP development setup; prior CA-001/CA-029 changes preserved. |
| M1 | Partial; only the two independently approved items implemented. |

Final changes for this pass: `README.md`, deletion of `apps/web/components/jobs-board.tsx`, and this audit. All nine existing M0 modified tracked paths matched previous diagnostic source snapshot SHA256 values; API manifest and lock hashes unchanged from section 10. No new manifest/lockfile/config changes or unrelated source changes. `git diff --check` exit 0 (LF/CRLF conversion warnings only). Next approval required for additional M1 items; unblock M0 networking and verify locked installation separately. Recommended use npm matching `^11.5.2` for ordinary workspace commands; do not change the declared package-manager range to accommodate this machine.

## 12. Independent M1 subset: CA-007 / CA-020 (2026-12-20)

**Scope and baseline:** approved rejection diagnostics and truthful job/personalization error states only. Starting HEAD `0deec47dd7d0953c028031645a6a0a58390ff757`; same existing nine M0 modified paths, README modification, orphan JobsBoard deletion and untracked audit as the end of section 11. Read root/web AGENTS guidance, architecture/context/standards/project-context maps, Job Search SPEC and audit, and installed Next.js fetching/server-client guidance. Traced general discovery through the worker, operator/admin and seed callers to canonical persistence; separate company-presence snapshot flow remains unchanged. Traced `/jobs` server entry, `JobDiscovery`, dashboard `CandidatePage`/`PersonalizedFeed`, URL helpers, gateway request-ID generation/header policy and existing Core endpoints. No schema, worker routing, provider flags, credentials, authorization, API contracts or persistence behavior changes. CA-021 stale-response/race handling and broader CA-006 client consolidation remain separate findings.

### CA-007 - Sanitized aggregated rejection diagnostics

**Implemented:** `apps/api/src/modules/job_search/discovery/ingestion.py` counts the existing three rejection branches in memory and emits one warning per batch with rejections, including `run_id`, `source_id`, total and deterministic reason counts (`missing_title_or_source_url`, `unsafe_url`, `invalid_value`). `UnsafeUrlError` is caught before its parent `ValueError`; no exception text, posting fields, URLs, provider configuration or credentials are interpolated. No per-post warning and no new persisted counter. The existing skip rules, fetched/created/updated/deduped counters, run status, outbox, and unverified-by-default visibility are preserved. Zero rejections emit no warning. Other exceptions still propagate as before.

**Regression:** in `apps/api/src/modules/job_search/tests/test_jobs_engine.py`, a static local provider emits five postings: one valid, missing title, missing URL, unsafe URL containing dummy credentials/payload, and a metadata-only company-policy refusal. The test asserts the completed run, unchanged counters (5 fetched, 1 created, 0 updated/deduped), exactly one unverified job, one source mapping and one outbox event; exactly one warning with matching IDs and reason totals 2/1/1; no URL, token or payload markers. The existing M0 live-provider opt-in fixture remains in place. No external provider, DB or application submission enabled.

Focused command (existing diagnostic API environment, SQLite/local fixtures; not a fresh locked install):

```powershell
Push-Location apps/api
$env:JOBSPY_STAGING_REHEARSAL = '0'
Remove-Item Env:GROQ_API_KEY,Env:GEMINI_API_KEY,Env:OPENAI_API_KEY,Env:RESUME_BUCKET -ErrorAction SilentlyContinue
& .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short -p no:cacheprovider src/modules/job_search/tests/test_jobs_engine.py src/modules/job_search/tests/test_remote_providers.py src/modules/job_search/tests/test_company_registry.py
Pop-Location
```

Result: **76 passed, 1 skipped** (live provider), in 5.40 s, exit 0. No production logging or throughput measurement claimed. This adds one test to the historical API inventory; assuming no other test changes, the next full locked collection/offline run should yield 325 collected, 305 passed, 20 skipped rather than the historical 324/304/20. Full collection not rerun in this focused M1 pass.

### CA-020 - Explicit load errors and checked personalization mutations

**Implemented files and contracts:**

- `apps/web/app/(candidate)/jobs/page.tsx`: distinguish failed initial request from successful zero results, keep Clerk authentication and existing 10-second initial timeout.
- `apps/web/components/job-discovery.tsx`: display alert and Retry jobs for failed initial/client searches, retry the attempted page/source using current filter inputs, clear error after success; hide stale results/count/pagination/detail on failure. Successful empty results retain the existing empty message. Keep source selection, pagination, inspect and apply/draft contracts.
- `apps/web/lib/jobs.ts`: shared authenticated no-store load using unchanged gateway search URLs.
- `apps/web/lib/request-error.ts`: narrowly scoped HTTP status check and safe fixed error messages; only append an `X-Request-Id` matching the gateway-generated UUID form, never read/display raw error bodies or arbitrary network exception text.
- `apps/web/features/personalization/api/client.ts` and `apps/web/features/personalization/components/personalized-feed.tsx`: check both recommendations and context responses before displaying data; failure distinct from a successful empty feed, with Retry recommendations. Check feedback POST (save/dismiss/unsave), evidence PATCH and refresh POST before reloading; failed mutations show a safe alert and do not trigger a reload. Match detail/evaluation status handling remains checked. Keep request URLs, methods, payloads, token headers, no-store loads and existing core behavior. No changes to backend/gateway API or data contracts.
- `apps/web/lib/job-loading.test.ts` (13 tests): mock HTTP success and empty results, HTTP 401/403/422/429/503, network failure and sanitization, recommendations/context separately failing, successful empty feed, and all three mutation endpoints failing HTTP/network before successful reload. Verify callback is not invoked on failure and valid UUID references are retained safely.
- `apps/web/components/job-discovery.test.tsx` (4 tests): server-rendered actual jobs page with mocked Clerk/router/fetch, successful result, successful empty, HTTP and network failure with alert/retry and no empty message or private text. `apps/web/vitest.config.ts` is a test-only config using the existing root Vitest installation, the existing TS aliases and automatic JSX transform (Next's normal tsconfig preserves JSX); no runtime build config or dependency changes.

**Checks:** Node v26.13.1, npm 12.2.3. `npm run lint --workspace=web` exited 1 with `EBADDEVENGINES` (root requires npm `^11.5.2`); ran installed script bodies directly rather than change the manifest. Initial HTTP fixture run (13 tests) passed; initial typecheck caught two possibly-undefined mock-call assertions, corrected with optional indexed access. Initial render-suite invocation surfaced the Next tsconfig JSX-preserve incompatibility; added the narrow test-only Vitest config, then reran both suites and checks. No assertion or lint/type errors suppressed.

```powershell
$root = (Get-Location).Path
Push-Location apps/web
& "$root/node_modules/.bin/vitest.cmd" run lib/job-loading.test.ts components/job-discovery.test.tsx
& "$root/node_modules/.bin/eslint.cmd" --max-warnings 0
& "$root/node_modules/.bin/next.cmd" typegen
& "$root/node_modules/.bin/tsc.cmd" --noEmit
$env:NEXT_TELEMETRY_DISABLED = '1'
& "$root/node_modules/.bin/next.cmd" build --webpack
Pop-Location
```

Final results: **17 tests passed across 2 files**, exit 0 (488 ms); ESLint exit 0, Next typegen exit 0, TypeScript exit 0; production Webpack build **exit 0**, compiled in 6.7 s, all six static pages generated, `/jobs`, `/dashboard`, `/profile-setup` remain dynamic routes. Existing `metadataBase` warning is unchanged/unrelated. Verification gap: rendered markup and mocked HTTP tests cover error/empty and mutation outcomes, including no reload on failed mutation; no hydrated browser click-through of retry or mutation alerts and no authenticated end-to-end dashboard/job browsing transaction against Clerk/gateway/Core. Those require a browser interaction fixture or configured service stack; no live service calls or real applications performed. Recheck with local mocked browser interactions or an approved isolated authenticated environment before claiming end-to-end validation.

### Final review and handoff

| Item | Status |
|---|---|
| CA-007 | Implemented, focused mixed-batch test and related suites pass. |
| CA-020 | Implemented, mocked HTTP + rendered initial states, lint/typecheck/build pass; interactive authenticated smoke unverified. |
| CA-003 / CA-004 | Prior changes preserved. |
| CA-002 | Deferred pending verified clean wheel/editable installs. |
| CA-001 / CA-029 | Prior changes preserved; M0's fresh locked setup remains open. |
| M1 | Partial; four independent approved items implemented, remaining items deferred/unapproved. |

Final diff reviewed: only the files explicitly listed above plus this audit added/modified in this pass. The job-search test file retains its prior M0 live fixture hunk; README and orphan JobsBoard deletion unchanged. API manifest and lock SHA256 match section 10 (`2B579DA453CE10DEBD7EBB7D03614766348BAD8B3A260D6D71DDA76C8C311071`, `A10F092EF2AC813E2EE585FCDCB5D22F5E1411F8DF7FA2F4C8462580EA29B984`); no dependency manifest, lockfile or production configuration changes. `git diff --check` exit 0 (existing line-ending warnings only). No retry of package-host DNS/install attempted; previous errors remain the M0 blocker. Next: complete the locked MCP addition/sync and full offline verification independently (section 10), use supported npm for workspace scripts, verify clean wheel/editable installs before CA-002 and obtain approval for any remaining cleanup.

## 13. Independent M1 subset: CA-024 diagnostics only (2026-12-20)

**Approved scope and baseline:** HEAD `0deec47dd7d0953c028031645a6a0a58390ff757`; starting status matched end of section 12 (17 tracked changed paths including the JobsBoard deletion, plus the audit and four untracked web test/helper files). Recorded SHA256 for existing modifications before editing. Root AGENTS, audit, architecture/context/standards/project-context maps and TASK-09D architecture/API contracts informed this pass. No cache policy, data, authorization, deployment, scheduling, dependency or schema changes. Rollback is independent of prior milestones: revert the cache logging and new regression tests only; retain the CA-029 mock target.

**Evidence / callers:** `apps/api/src/modules/analytics/infrastructure/cache.py` previously returned `None` for absent configuration, failed client construction, normal `GET` miss, failed `GET` and failed `json.loads`; failed writes and invalidation returned `None`/`0` without diagnostics. `analytics_service.py:177-229,543-648` uses these reads/writes for the overview (120-second TTL) and career insights (300-second TTL); ordinary misses and the adapter's existing error fallback recompute using the database. The dashboard and FastAPI routers, MCP tools (`packages/mcp-tools/src/hirest_mcp/tools.py`), and Celery's `refresh_active_analytics` (`apps/workers/src/hirest_workers/tasks/analytics.py`, dispatched via `scheduled.py:71-73`) transitively call the same service. Workspace search for `invalidate_profile_cache` found only its definition and the existing test as executable references; missing mutation-hook wiring (documented separately in ANA-003) is outside this logging-only approval. Source is authoritative: actual key order is `analytics:{profile_id}:{version}:{scope}:{digest}`, regardless of older architecture prose. Valid JSON with an invalid response-schema shape can still fail downstream model validation; this is not the existing malformed-JSON fallback and is deliberately unchanged.

**Implementation:** `apps/api/src/modules/analytics/infrastructure/cache.py` uses the existing `logging.getLogger(__name__)` / `logger.warning` convention. Fixed message prefix `Analytics cache failure` and static labels below are the only message fields. No raw exception strings or tracebacks, cache keys, cached values, profile IDs, Redis URLs, or credentials. Ordinary successful reads/writes, disabled caching, empty reads and empty invalidation remain quiet.

| Operation | Reason | Existing return on failure |
|---|---|---|
| `client_init` | `redis_client_error` | `None` client, existing disabled/fallback result |
| `get` | `redis_error` | `None` |
| `get` | `invalid_cached_data` | `None` |
| `set` | `serialization_error` | `None` |
| `set` | `redis_error` | `None` |
| `scan` | `redis_error` | `0` |
| `delete` | `redis_error` | `0` |

The existing broad fail-open catches are retained; separate operation/decode/serialization blocks identify where they occur without narrowing the previous fallback. The environment precedence, socket timeouts, tenant key generation, `json.dumps(default=str)`/`json.loads`, 120/300s TTLs, tenant scan pattern/count, materialized key list and single delete remain unchanged. Diagnostics only, no measured performance claim, no client pooling, batching, eviction policy, counters/metrics infrastructure, or new invalidation hooks introduced.

**Regression tests:** new `apps/api/src/modules/analytics/tests/test_analytics_cache.py` adds ten adapter cases: disabled cache, client-construction failure with dummy URL, successful hit/ordinary miss/empty/null, invalid JSON and UTF-8, unavailable read, successful write and serialization/Redis write failures, scan/delete success/empty/failures. Assert unchanged return values/TTL/tenant scan and exact safe warning text, severity and no exception info. `apps/api/src/modules/analytics/tests/test_analytics_engine.py` adds two parameterized route regressions (overview and career insights) using the existing SQLite seed and an in-memory mock Redis. Both assert quiet miss/hit, no write on hit, same metrics on malformed cached JSON or Redis read error (exclude only newly generated timestamp), same key and TTL on fallback write, and exact warning text. Existing CA-029 patch remains `hirest_ai.AIGateway.from_env`. No live services or real submissions enabled.

**Exact checks and environment:** existing API `.venv` works for cache-only tests. `apps/api/.venv/Scripts/python.exe -c 'import pytest, hirest_mcp; print(pytest.__version__); print(hirest_mcp.__file__)'` exited 1 with `ModuleNotFoundError: No module named 'hirest_mcp'`, consistent with open M0. For the full focused analytics suite reused the cached external MCP dependency paths (first eight entries of the existing section 9 `overlay.json`) and the **current** local MCP source, not the earlier source snapshot. No install, manifest or lock changes. Cleared Redis/AI/storage credentials from the test process and kept staging/provider/DB integrations off.

```powershell
# From repository root: adapter-only tests with existing venv, mocked Redis.
Push-Location apps/api
$env:PYTHONDONTWRITEBYTECODE='1'
& .\.venv\Scripts\python.exe -m pytest -q --tb=short -p no:cacheprovider src/modules/analytics/tests/test_analytics_cache.py
Pop-Location

# Full analytics suite with existing diagnostic overlay, current checkout.
$base=(Resolve-Path '.local_artifacts/m0-validation-20261220').Path
$overlay=Get-Content "$base/overlay.json" -Raw | ConvertFrom-Json
$root=(Get-Location).Path
$env:PYTHONPATH=(@($overlay.paths[0..7])+@("$root/packages/mcp-tools/src")) -join ';'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:JOBSPY_STAGING_REHEARSAL='0'
Remove-Item Env:REDIS_BROKER_URL,Env:REDIS_URL,Env:GROQ_API_KEY,Env:GEMINI_API_KEY,Env:OPENAI_API_KEY,Env:RESUME_BUCKET -ErrorAction SilentlyContinue
Push-Location apps/api
& .\.venv\Scripts\python.exe -m pytest -q --tb=short -p no:cacheprovider src/modules/analytics/tests
& .\.venv\Scripts\ruff.exe check src/modules/analytics/infrastructure/cache.py src/modules/analytics/tests/test_analytics_cache.py src/modules/analytics/tests/test_analytics_engine.py
Pop-Location
git diff --check
```

| Check | Actual result |
|---|---|
| Adapter-only pytest | 10 passed in 0.12 s, exit 0. |
| Full focused analytics pytest | 16 passed in 11.57 s, exit 0 (includes the 10 adapter tests; 4 prior + 12 new). |
| Ruff on all three touched Python files | Initial I001 import grouping in two test files, corrected with blank-line separation; final all checks passed, exit 0. |
| Git diff check | Exit 0; pre-existing LF/CRLF warnings only. |

**Verification gaps / handoff:** no live Redis/worker or production logging smoke; logging assertions use mocks and real service routes on SQLite. No full API collection/offline run or locked sync attempted. With CA-007's one additional test and these 12 new cases, the projected full inventory becomes 337 collected / 317 passed / 20 skipped under the same conditions as the historical diagnostic run; verify actual counts in the future locked run. npm commands were unnecessary in this Python-only pass, so the previous npm mismatch is unchanged, not re-tested. CA-024 diagnostics **implemented and verified**, performance portion **deferred** to M6 (measurement, batched scanning/deletion, client lifecycle). CA-020 browser smoke **open**, CA-002 packaging verification **deferred/open**, M0 **open** pending fresh locked MCP install and full verification; CA-001 / CA-029 and completed M1 changes preserved. No new milestone or product/architecture change approved.

**Final diff review:** only three Python files and this audit changed in this pass. All other starting modified/untracked file hashes and the JobsBoard deletion match the initial state; the earlier CA-029 hunk is intact in the touched analytics test file. API manifest and lock still match the SHA256 values in section 10. No unrelated edits, installs, configuration changes, staging or commits.

## 14. Independent closure checks: CA-020, CA-002, M0 (2026-12-20)

**Scope and starting state:** HEAD `0deec47dd7d0953c028031645a6a0a58390ff757`; starting working tree matches end of section 13 (18 tracked changed paths including JobsBoard deletion, six untracked files including audit). Reviewed root/web AGENTS, audit, current app/worker call paths, manifests, build data declarations, existing tests, and TASK-10D browser hardening notes. No changes to application behavior, auth boundaries, dependencies, schema, operational services or previous findings. Each check executed independently. Scratch scripts, source copies, build and test logs under ignored `.local_artifacts/m1-close-20261220/` (`$work` below); no new test dependencies. No stages or commits.

### A. CA-020 — Browser interaction smoke (mock authentication)

No tracked web Playwright configuration, dedicated Clerk test-account setup or authenticated browser harness found (workspace manifests, existing Vitest config/tests and `docs/hardening/execution-plan.md`, TASK-10D pending). Real authentication requires an approved isolated Clerk account and Gateway/Core service stack; do not use a real candidate account or submit real applications. Instead used the installed React/esbuild toolchain with existing Python Playwright **1.65.3** and exact Chromium headless shell revision **1255** (browser version `159.0.8154.6`). The fixture compiles the actual `JobsPage`, `JobDiscovery`, `PersonalizedFeed`, shared UI and HTTP helpers into a local-only bundle. Stub only Clerk session/token and Next navigation in this temporary fixture (same approach as the existing Vitest render test). Playwright intercepts **all** requests on a fixture `.test` origin, returns controlled responses, aborts unexpected requests, validates fixture authorization header, and records actual counts. No production auth bypass or real network request. Scripts `browser-auth.tsx`, `browser-entry.tsx`, `browser-build.mjs`, `browser-smoke.py` are retained in `$work` for local rerun (not tracked runtime or CI files).

```powershell
node .local_artifacts/m1-close-20261220/browser-build.mjs
$env:PLAYWRIGHT_BROWSERS_PATH='C:/Users/YASH/AppData/Local/ms-playwright'
& apps/api/.venv/Scripts/python.exe .local_artifacts/m1-close-20261220/browser-smoke.py
```

Both commands exit 0. Actual browser assertions:

| Scenario | Result |
|---|---|
| Jobs initial HTTP 503 | Alert and Retry visible; no false empty state. |
| Click Retry jobs | Successful fixture job appears, alert clears. |
| Successful search with zero results | Empty state appears, no alert. |
| Recommendations HTTP 503 | Alert and Retry visible; no false empty state. |
| Click Retry recommendations | Fixture recommendation appears, alert clears. |
| Save returns HTTP 422 | Safe alert appears, existing card/Save button remain; exactly one POST, no recommendations/context GET following failure. |
| Successful filter yielding zero recommendations | Empty state appears, prior error clears. |

Observed counts: jobs GET 3, recommendation GET 3, candidate-context GET 3, feedback POST 1; failed Save body checked (`job_id=fixture`, `action=save`); no unexpected requests, browser page exceptions or private error body visible. Verified live browser interaction and actual React state transitions, not Next server/client hydration, Clerk sign-in/session verification, gateway JWT forwarding, real Core authorization/database transaction, or live CSS/layout. **CA-020 mocked browser smoke passes; real authenticated smoke remains open.** Previous 17 Vitest tests and web build results remain section 12; no npm script or package-manager change in this verification pass.

### B. CA-002 — Generated metadata and packaging gate

`git ls-files '*egg-info/*'` confirms 15 files, five each (`PKG-INFO`, `SOURCES.txt`, `dependency_links.txt`, `requires.txt`, `top_level.txt`) in `apps/api/src/hiristai_core.egg-info`, `packages/browser-automation/src/hirest_browser.egg-info`, `packages/integrations/src/hirest_integrations.egg-info`. `git grep -n -i 'egg-info' -- ':!**/*.egg-info/**' ':!package-lock.json'` found only `.dockerignore` and four scoped Python ignore rules, not executable references. Browser and integrations explicitly declare setuptools >=68; Core uses the default setuptools backend. Browser's package-data rule includes Markdown playbooks. Metadata is generated, not a source contract.

**Reproduction:** copied current tracked source files for affected projects plus AI/database local dependencies into two separate clean ignored source copies (`packaging`, `editable-source`), excluding all tracked `.egg-info`; no `.env`, existing venv, or build directories copied. No real working-tree metadata removed even temporarily. The commands below use the existing diagnostic interpreter only as the Python version selector, not as inherited site-packages. Both fresh venvs report `include-system-site-packages = false`. No `PYTHONPATH` overlay in packaging checks.

```powershell
$root=(Get-Location).Path
$work=Join-Path $root '.local_artifacts/m1-close-20261220'
$snapshot=Join-Path $work 'packaging'
$editable=Join-Path $work 'editable-source'
$projects=@('apps/api','packages/browser-automation','packages/integrations')
$files=git ls-files -- apps/api packages/browser-automation packages/integrations packages/ai packages/database
foreach($copy in @($snapshot,$editable)) {
  foreach($f in $files) {
    if($f -match '\.egg-info/' -or -not (Test-Path -LiteralPath $f -PathType Leaf)){continue}
    $dst=Join-Path $copy $f
    New-Item -ItemType Directory -Path (Split-Path -Parent $dst) -Force | Out-Null
    Copy-Item -LiteralPath $f -Destination $dst
  }
}
$env:UV_CACHE_DIR=Join-Path $root '.local_artifacts/m0-validation-20261220/uv-cache'
$env:UV_LINK_MODE='copy'
Remove-Item Env:PYTHONPATH,Env:PYTHONHOME,Env:VIRTUAL_ENV -ErrorAction SilentlyContinue
foreach($p in $projects) {
  $name=($p -split '/')[-1]
  uv build --wheel --offline --no-python-downloads --python "$root/apps/api/.venv/Scripts/python.exe" --out-dir "$work/wheels/$name" "$snapshot/$p"
}
```

Initial three wheel builds exit 2: missing cached `setuptools==84.2.1` download from `files.pythonhosted.org`. Found current compatible unpacked setuptools wheel archive in the existing user uv cache (same matching cache pointer); copied only the missing cache entry into the writable diagnostic cache, no dependency declaration or source edits:

```powershell
$archive='NMZWvH-P9Sz7lU1q'
$dest=Join-Path $env:UV_CACHE_DIR "archive-v0/$archive"
if(-not (Test-Path -LiteralPath $dest)) {
  Copy-Item -LiteralPath "C:/Users/YASH/AppData/Local/uv/cache/archive-v0/$archive" -Destination $dest -Recurse
}
# Repeat the same uv build loop above (retry logs build-*-retry.log).
```

All three retries **exit 0**. Build logs show `running egg_info` / `creating src/...egg-info` and all five expected metadata files recreated in each clean source copy. Wheel archive inspection confirms `hiristai_core-0.1.0-py3-none-any.whl` (188 members), `hirest_browser-0.1.0-py3-none-any.whl` (32), `hirest_integrations-0.1.0-py3-none-any.whl` (13); each has dist-info metadata and no egg-info directory. Browser wheel contains all eight nonempty Markdown playbooks and upstream `LICENSE.upstream` / `NOTICE.upstream`. This proves regeneration and declared browser package data inclusion, not import/runtime compatibility.

```powershell
uv venv --offline --no-python-downloads --python "$root/apps/api/.venv/Scripts/python.exe" "$work/wheel-env"
uv venv --offline --no-python-downloads --python "$root/apps/api/.venv/Scripts/python.exe" "$work/editable-env"
$wheels=@(Get-ChildItem "$work/wheels" -Recurse -Filter '*.whl' | Select-Object -ExpandProperty FullName)
uv pip install --offline --python "$work/wheel-env/Scripts/python.exe" $wheels "$snapshot/packages/ai" "$snapshot/packages/database"
uv pip install --offline --python "$work/editable-env/Scripts/python.exe" -e "$editable/apps/api" -e "$editable/packages/browser-automation" -e "$editable/packages/integrations" -e "$editable/packages/ai" -e "$editable/packages/database"
# Supplemental diagnostics only; not substitutes for dependency-complete installs.
uv pip install --offline --no-deps --python "$work/wheel-env/Scripts/python.exe" $wheels
uv pip install --offline --no-deps --python "$work/editable-env/Scripts/python.exe" -e "$editable/apps/api" -e "$editable/packages/browser-automation" -e "$editable/packages/integrations"
Push-Location $work
& .\wheel-env\Scripts\python.exe -I .\package-inspect.py
& .\editable-env\Scripts\python.exe -I .\package-inspect.py
Pop-Location
```

Both dependency-complete installations failed resolving unavailable cached registry versions of `python-jobspy>=1.1.75` and its `pandas>=2.1.2` dependency; `uv` reports `No solution found when resolving dependencies` and explains network-disabled cache restrictions. Wheel-only `--no-deps` install succeeded (3 distributions), but isolated imports failed: `ModuleNotFoundError: No module named 'src'` for `src.modules.analytics.infrastructure.cache`, `No module named 'hirest_ai'` for `hirest_browser` and `No module named 'pydantic'` for `hirest_integrations`. The latter two lack dependencies by design of the supplemental install, so are not package defects. The Core namespace failure is independent: wheel contains `main.py` and `modules/` at top level, no `src/main.py` or `src/` directory; `find_spec('src')` is None in isolated wheel env. `apps/api/package.json` and worker analytics task use `src.main` / `src.modules` respectively. This directly corroborates **CA-015**, not a consequence of removing metadata; no architecture fix attempted. Editable `--no-deps` failed exit 1 in `setuptools.build_meta.build_editable` with `_distutils.util.subst_vars` `ValueError: invalid variable '<sandbox GUID>'` (first traceback GUID `277a41aa-2699-4c68-b302-92d5efaa866b`). Retried with process-local `PYTHONUSERBASE`, `APPDATA`, `LOCALAPPDATA` pointing to directories in `$work` and the same `uv pip install --offline --no-deps ...`; same failure with a different GUID. Editable import probe exits 1: no installed `hiristai-core` metadata. Detailed logs retained in `$work` (`wheel-install.log`, `editable-install.log`, `*-no-deps*.log`, `*-imports*.log`). Generated directories appeared in the isolated source snapshots; successful dependency-complete editable install/imports not verified. Do not weaken acceptance by copying previous environment site-packages.

**Decision:** CA-002 remains **open**. All 15 real tracked artifacts preserved, root `.gitignore` unchanged (defer proposed `*.egg-info/` rule together with tracked removal). `git diff --exit-code -- apps/api/src/hiristai_core.egg-info packages/browser-automation/src/hirest_browser.egg-info packages/integrations/src/hirest_integrations.egg-info .gitignore` exit 0. Requires working dependency index and successful normal wheel/editable installations and package imports; resolve CA-015 Core import namespace with separate approval before claiming complete verification. No dependency, package-data, licensing or import-path changes made.

### C. M0 — Package index and full diagnostic API check

One reachability check (no repeated package-index attempts):

```powershell
foreach($hostName in @('pypi.org','files.pythonhosted.org')) {
  try { $addresses=[System.Net.Dns]::GetHostAddresses($hostName); Write-Output "$hostName resolved ($($addresses.Count) addresses)" }
  catch { Write-Output "$hostName DNS failure: $($_.Exception.InnerException.Message)" }
}
```

Both hosts returned `DNS failure: No such host is known.` This reconfirms the blocker in section 10. Per approval, did not retry the manifest-mutating `uv add --dev --editable --no-sync ../../packages/mcp-tools` or a fresh locked sync while the prerequisite was unavailable. API manifest/lock hashes unchanged (`2B579DA453CE10DEBD7EBB7D03614766348BAD8B3A260D6D71DDA76C8C311071`, `A10F092EF2AC813E2EE585FCDCB5D22F5E1411F8DF7FA2F4C8462580EA29B984`); no lock upgrades or inconsistent dependency declaration. The exact prior add/sync reproduction and future required steps are section 10.

To measure current regression inventory independently, reran the full **diagnostic** API suite using the existing MCP overlay, current checkout and matching headless browser (not a replacement for fresh locked verification):

```powershell
$root=(Get-Location).Path
$base=(Resolve-Path '.local_artifacts/m0-validation-20261220').Path
$work=Join-Path $root '.local_artifacts/m1-close-20261220'
$overlay=Get-Content "$base/overlay.json" -Raw | ConvertFrom-Json
$env:PYTHONPATH=(@($overlay.paths[0..7])+@("$root/packages/mcp-tools/src")) -join ';'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PLAYWRIGHT_BROWSERS_PATH='C:/Users/YASH/AppData/Local/ms-playwright'
$env:JOBSPY_STAGING_REHEARSAL='0'
Remove-Item Env:REDIS_BROKER_URL,Env:REDIS_URL,Env:GROQ_API_KEY,Env:GEMINI_API_KEY,Env:OPENAI_API_KEY,Env:RESUME_BUCKET -ErrorAction SilentlyContinue
Push-Location apps/api
& .\.venv\Scripts\python.exe -m pytest --collect-only -q -p no:cacheprovider 2>&1 | Tee-Object "$work/diagnostic-collection.log"
& .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short -p no:cacheprovider 2>&1 | Tee-Object "$work/diagnostic-offline.log"
Pop-Location
```

Actual collection **337 tests** in 12.39s (exit 0); offline run **317 passed, 20 skipped, 10 warnings in 73.30s** (exit 0), zero failures or collection errors. The 13 additional nodes over historical 324/304/20 are the one CA-007 rejection test and 12 CA-024 analytics cases. Skip reasons unchanged: 15 opt-in disposable PostgreSQL, two live providers, one renderer, one staging rehearsal, one generic career requiring full Chromium rather than the headless shell. Both application workflows passed with compatible shell; same 10 Pydantic TypedDict `ReadOnly` warnings as previous run. External services and real submissions not enabled. **M0 remains open** because no fresh locked MCP setup was verified.

### Final statuses and review

| Item | Status |
|---|---|
| CA-020 | Implemented and mocked browser interaction passed; real authenticated smoke remains open. |
| CA-002 | Generated artifacts confirmed, all three wheels build and browser data present; preserve metadata pending full isolated installs/imports and CA-015 namespace resolution. |
| CA-001 / CA-029 | Existing fixes preserved; current diagnostic collection and full offline run pass. |
| M0 | Open: index hosts unavailable, locked setup unverified. |
| M1 | Partial: independent requested checks attempted, outstanding real auth and packaging gates. |
| CA-024 | Diagnostics complete; performance work deferred to M6. |

Only this audit file changed in the working tree this pass; SHA256 comparison confirms all other 23 starting modified/untracked/deleted paths match their original state (including the absent JobsBoard). Two new transient `debug.log` files generated at root and `apps/api` were moved to `$work/generated-root-debug.log` and `$work/generated-api-debug.log`, respectively, not deleted; all scripts/logs/builds are now in ignored scratch paths. `git diff --check` exit 0 (existing line-ending warnings only); metadata diff exit 0, API manifest and lock unchanged. Preserve all prior improvements. Next: run the approved locked setup on a network-enabled runner; obtain isolated Clerk test session for real smoke; resolve Core wheel import namespace under separate CA-015 approval and verify clean dependency-complete packaging before deleting the generated metadata. Do not start unrelated milestones.

## 15. Cleanup checkpoint before UI improvements (2026-12-20)

**Verdict: Ready for UI work (local validated frontend scope).** This is a checkpoint, not a declaration that all milestones or production integration checks are complete. The API offline diagnostic suite, offline worker suite, frontend tests/lint/types/production build and mocked jobs/personalization browser smoke are green. Remaining packaging, live services, real-auth and benchmark portability gates below do not block frontend presentation work against the existing contracts. Do not claim end-to-end production readiness.

### Scope, preservation and deletions

Starting HEAD `0deec47dd7d0953c028031645a6a0a58390ff757`; 18 tracked changes (including one deletion) and six untracked files matched section 14. Recorded SHA256 of every existing changed path and checked root/web AGENTS, repository diff, manifests, tests and existing audit. Kept application structure, module boundaries, routes, schema, task registrations, existing dependency directories, manifests and locks. No runtime application logic edits in this checkpoint.

- CA-001 / CA-029, CA-003 / CA-004, CA-007 / CA-020 and CA-024 logging are preserved. CA-024 performance work is deferred.
- Existing deletion inventory (the only tracked deletion, no new deletions):

| Path | Evidence and post-removal checks |
|---|---|
| `apps/web/components/jobs-board.tsx` | CA-003, section 11: no executable callers, re-exports, dynamic or framework entrypoints, task/script/build references. Active `app/(candidate)/jobs/page.tsx` renders `JobDiscovery`; `components/candidate-page.tsx` retains `PersonalizedFeed` for dashboard. Web lint, types, 17 tests, production build and mocked browser smoke pass again in this checkpoint. Two stale documentation references in `docs/project-context/API_WORKFLOWS.md` and `docs/project-context/COMPONENT_GUIDE.md` were corrected to the active paths; `git grep -n -i 'jobs-board\\|JobsBoard' -- ':!packages/resume-renderer/vendor/*'` returns no tracked references (exit 1). Historical audit references are intentional. |

- NV-002: seven starter SVG candidates (`apps/web/public/file-text.svg`, `globe.svg`, `next.svg`, `turborepo-dark.svg`, `turborepo-light.svg`, `vercel.svg`, `window.svg`, all in the same public directory) had no references in the tracked source/config/scripts/docs search: `git grep -n -i -E 'file-text\\.svg|globe\\.svg|next\\.svg|turborepo-dark\\.svg|turborepo-light\\.svg|vercel\\.svg|window\\.svg' -- ':!apps/web/public/*' ':!packages/resume-renderer/vendor/*'`. Next public paths are directly addressable and external/deployed URL consumption was not verifiable. Preserve these assets until owner/deployment usage is confirmed. Existing favicon/icon/opengraph routes are distinct.
- NV-003: preserve Beat operational state; runtime owner/volume reconciliation not verified. CA-002: preserve all 15 tracked egg-info files, pending CA-015 and dependency-complete isolated installs (see section 14). No ignore change. No dependency directory removal: manifests/locks exist, but clean reinstall cannot be proven.
- Safe compatibility/lint cleanup limited to import grouping in already-edited API test files: `src/modules/job_search/tests/test_jobs_engine.py`, `src/modules/resumes/tests/test_resumes_studio.py`, `src/modules/user/tests/conftest.py`, `src/modules/user/tests/test_resume_jobs.py` (all under `apps/api`). Five Ruff I001 findings: four also fail against HEAD via `git show HEAD:apps/api/$file | & .\.venv\Scripts\ruff.exe check --stdin-filename $file - --output-format concise`; the resume-jobs import grouping arose with M0. Applied only I001 auto-fix, no assertions or test behavior changed. Focused retest below passes.

### Exact checks and environments

All commands below are PowerShell, with logs under ignored `.local_artifacts/cleanup-checkpoint-20261220/`. Existing environments only; no packages manually added in this pass. Python test flags keep integrations opt-in; no real applications or live-provider requests enabled. Node v26.13.1, npm 12.2.3, uv 0.11.24, Vitest 5.1.2, Next 16.5.0, Python 3.12 API interpreter, Playwright 1.65.3 with headless Chromium revision 1255 (159.0.8154.6).

```powershell
$root=(Get-Location).Path
$work=Join-Path $root '.local_artifacts/cleanup-checkpoint-20261220'
foreach($hostName in @('pypi.org','files.pythonhosted.org','registry.npmjs.org')) {
  try { $addresses=[System.Net.Dns]::GetHostAddresses($hostName); Write-Output "$hostName resolved ($($addresses.Count) addresses)" }
  catch { Write-Output "$hostName DNS failure: $($_.Exception.InnerException.Message)" }
}
```

All three hosts failed: `No such host is known.` No retry of mutating `uv add --dev --editable --no-sync ../../packages/mcp-tools` or fresh locked sync, no npm reinstall; preserve original dependency directories. Prior exact package-manager failures and locked rerun commands are section 10; manifest and lock remain consistent.

**API diagnostic (not fresh locked installation):**
```powershell
$base=(Resolve-Path '.local_artifacts/m0-validation-20261220').Path
$overlay=Get-Content "$base/overlay.json" -Raw | ConvertFrom-Json
$env:PYTHONPATH=(@($overlay.paths[0..7])+@("$root/packages/mcp-tools/src")) -join ';'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PLAYWRIGHT_BROWSERS_PATH='C:/Users/YASH/AppData/Local/ms-playwright'
$env:JOBSPY_STAGING_REHEARSAL='0'
Remove-Item Env:REDIS_BROKER_URL,Env:REDIS_URL,Env:GROQ_API_KEY,Env:GEMINI_API_KEY,Env:OPENAI_API_KEY,Env:RESUME_BUCKET -ErrorAction SilentlyContinue
Push-Location apps/api
& .\.venv\Scripts\python.exe -m pytest --collect-only -q -p no:cacheprovider
& .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short -p no:cacheprovider
& .\.venv\Scripts\ruff.exe check conftest.py src/modules/analytics/infrastructure/cache.py src/modules/analytics/tests/test_analytics_cache.py src/modules/analytics/tests/test_analytics_engine.py src/modules/job_search/discovery/ingestion.py src/modules/job_search/tests/test_jobs_engine.py src/modules/jobs/tests/test_jobs_engine.py src/modules/resumes/tests/test_resumes_studio.py src/modules/user/tests/conftest.py src/modules/user/tests/test_resume_jobs.py
& .\.venv\Scripts\ruff.exe check --select I001 --fix src/modules/job_search/tests/test_jobs_engine.py src/modules/resumes/tests/test_resumes_studio.py src/modules/user/tests/conftest.py src/modules/user/tests/test_resume_jobs.py
# Repeat the touched-file Ruff check above; then rerun affected suites:
& .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short -p no:cacheprovider src/modules/job_search/tests/test_jobs_engine.py src/modules/resumes/tests/test_resumes_studio.py src/modules/user/tests
Pop-Location
```

Collection **337**, exit 0 in 9.27 s; full offline **317 passed, 20 skipped, 10 warnings**, exit 0 in 72.95 s (before import-only tidy-up). Inventory unchanged from section 14: 13 additional cases relative to early M0, same skip reasons (15 disposable PostgreSQL, two live providers, one renderer, one staging rehearsal, one requiring full Chromium), both application workflow tests succeeded with matching browser. Ruff initial exit 1 (five I001), fix all five then repeat exit 0. Affected suites after import grouping: **17 passed, 17 skipped**, exit 0 in 1.39 s. No fresh locked install demonstrated.

**Workers and shared Python packages:** In a separate PowerShell process, run with external features safe-off:
```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:GROQ_API_KEY=''; $env:GEMINI_API_KEY=''; $env:OPENAI_API_KEY=''
$env:NEON_TEST_ENABLED='0'; $env:JOBSPY_STAGING_REHEARSAL='0'; $env:JOBSPY_SMOKE_BROKER='memory'
$env:JOBSPY_ENABLED='false'; $env:JOBSPY_PUBLICATION_ENABLED='false'
$env:JOB_SEARCH_COMPANY_DISPATCH_ENABLED='false'; $env:JOB_SEARCH_COMPANY_COLLECTION_ENABLED='false'
$env:REMOTE_FEED_COLLECTION_ENABLED='false'; $env:REMOTE_FEED_PUBLICATION_ENABLED='false'; $env:REMOTE_FEED_OFFLINE_PILOT_ENABLED='false'
$env:REDIS_BROKER_URL='redis://127.0.0.1:6379/0'; $env:REDIS_RESULT_BACKEND='redis://127.0.0.1:6379/1'
$env:HF_HUB_OFFLINE='1'; $env:TRANSFORMERS_OFFLINE='1'
$env:PLAYWRIGHT_BROWSERS_PATH='C:/Users/YASH/AppData/Local/ms-playwright'
Remove-Item Env:JOBSPY_TEST_PGBIN,Env:JOBSPY_WORKER_WHEEL,Env:RESUME_BUCKET,Env:PYTHONPATH -ErrorAction SilentlyContinue
Push-Location apps/workers
& .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short -p no:cacheprovider
Pop-Location
Push-Location packages/ai
& .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short -p no:cacheprovider
Pop-Location
Push-Location packages/database
& .\.venv\Scripts\python.exe -m pytest -q -rs --tb=short -p no:cacheprovider -m "not neon"
& .\.venv\Scripts\ruff.exe check .
Pop-Location
Push-Location packages/browser-automation
& "$root/apps/api/.venv/Scripts/python.exe" -m pytest -q -rs --tb=short -p no:cacheprovider tests
Pop-Location
Push-Location packages/documents
& "$root/apps/workers/.venv/Scripts/python.exe" -m pytest -q -rs --tb=short -p no:cacheprovider tests
Pop-Location
# Retest workers without local .env or jobspy board/proxy overrides, same safe-off settings.
$scratch=Join-Path $work 'worker-clean-cwd'
New-Item -ItemType Directory -Force $scratch | Out-Null
Remove-Item Env:JOBSPY_PROXY,Env:JOBSPY_BOARDS,Env:JOBSPY_PUBLISH_BOARDS -ErrorAction SilentlyContinue
Push-Location $scratch
& "$root/apps/workers/.venv/Scripts/python.exe" -m pytest -q -rs --tb=short -p no:cacheprovider -c "$root/apps/workers/pyproject.toml" "$root/apps/workers/tests"
Pop-Location
```

| Suite | Actual outcome |
|---|---|
| Worker initial | 51 passed, 4 skipped, 2 failed, 2 warnings, exit 1 in 80.49s. `test_live_linkedin_task_requires_proxy` hit `RuntimeError: Set DATABASE_URL.` instead of proxy-required; `test_jobspy_configuration_validates_proxy_and_defaults_safe_off` expected `naukri,indeed,linkedin` but got `naukri,indeed`. Worker config reads cwd `.env` (`config.py:35-36`, `celery_app.py:39`). No DB connection attempted after missing setting. |
| Worker clean cwd | **53 passed, 4 skipped, 2 warnings**, exit 0 in 44.06s. Same source and interpreter; local config interference confirmed by passing with clean cwd and no board/proxy overrides. Three disposable PostgreSQL rehearsal skips and one worker-wheel check skip. Future: make tests isolate configuration from developer env by default; run wheel and disposable DB gates when available. |
| AI | 5 passed, 5 skipped (live Groq key), 4 warnings, exit 0 in 25.06s. |
| Database | 5 passed, 1 deselected (Neon), exit 0 in 1.75s; Ruff exit 0. |
| Documents | 2 passed, 2 Docling/Pydantic deprecation warnings, exit 0 in 17.27s; model caches used offline. |
| Browser-automation package benchmark | 1 failed, exit 1 in 64.30s: `test_16_fixtures_and_benchmark` in `packages/browser-automation/tests/test_aihawk_intelligent_engine.py:554-558` attempts proof output to hardcoded `C:\Users\musaq\.gemini\antigravity\brain\...\scratch\controlled_ats_proof.png`, fails `PermissionError: [WinError 5] Access is denied: 'C:\\Users\\musaq'` after preceding fixture assertions. Remaining assertions in that test not reached. Test and implementation unchanged versus HEAD (`git diff --exit-code -- apps/workers packages/browser-automation` exit 0). Separate portability issue, not a cleanup regression or the web smoke test. |

New follow-up **CA-030 (test portability, Low risk)**: replace the benchmark's developer-specific proof path with pytest `tmp_path` or a caller-configured artifact directory; preserve all 16 fixtures, local fixture-only submissions, proof and isolation assertions; rerun the exact browser-automation package command and confirm exit 0. Also isolate worker test configuration (clean cwd workaround above) before CI use. No changes to these unrelated test suites in this checkpoint. Other packages have no independent first-party test scripts/inventory beyond tests exercised through API, workers, or frontend (renderer vendor helpers are not standalone suites); actual renderer/export integration remains opt-in.

**Web and TS checks:** `npm run lint --workspace=web` failed exit 1, `EBADDEVENGINES: Invalid semver version "^11.5.2" does not match "12.2.3" for "packageManager"`. Did not bypass engine settings or change npm/config. Instead ran the installed script bodies and Vitest directly:
```powershell
$bin=Join-Path $root 'node_modules/.bin'
Push-Location packages/auth
& "$bin/tsc.cmd"
& "$bin/vitest.cmd" run
& "$bin/tsc.cmd" --noEmit
Pop-Location
Push-Location apps/api-gateway
& "$bin/vitest.cmd" run src
& "$bin/tsc.cmd" --noEmit
Pop-Location
Push-Location packages/ui
& "$bin/eslint.cmd" . --max-warnings 0
& "$bin/tsc.cmd" --noEmit
Pop-Location
Push-Location apps/web
& "$bin/vitest.cmd" run
& "$bin/eslint.cmd" --max-warnings 0
& "$bin/next.cmd" typegen
& "$bin/tsc.cmd" --noEmit
$env:NEXT_TELEMETRY_DISABLED='1'
& "$bin/next.cmd" build --webpack
Pop-Location
```

All direct commands exit 0: auth 9 tests, build/types; gateway 33 tests and compile/typecheck (both scripts use `tsc --noEmit`); UI lint/types; web 17 tests across two files, lint, typegen/typecheck and production build (compiled in 4.2s, all six static pages generated, including dynamic routes /jobs and /dashboard in build output). Existing metadataBase warning about localhost fallback is unrelated. Root npm/Turbo orchestration not verified under the mismatched package manager; no Turbo configuration changed. Database build script equivalent verified separately against the clean snapshot from section 14, with all tracked database source/manifest files hash-matching current checkout (zero mismatches):
```powershell
$env:UV_CACHE_DIR=Join-Path $root '.local_artifacts/m0-validation-20261220/uv-cache'
$env:UV_LINK_MODE='copy'
Remove-Item Env:PYTHONPATH,Env:PYTHONHOME,Env:VIRTUAL_ENV -ErrorAction SilentlyContinue
uv build --offline --no-python-downloads --python "$root/apps/api/.venv/Scripts/python.exe" --out-dir "$work/database-dist" "$root/.local_artifacts/m1-close-20261220/packaging/packages/database"
```
Exit 0 (sdist and wheel `hiristai_database-0.1.0`); this is a build, not an isolated dependency-complete install or CA-002 gate.

**Browser UI regression smoke, same mocked auth harness as section 14:**
```powershell
node .local_artifacts/m1-close-20261220/browser-build.mjs
$env:PLAYWRIGHT_BROWSERS_PATH='C:/Users/YASH/AppData/Local/ms-playwright'
& apps/api/.venv/Scripts/python.exe .local_artifacts/m1-close-20261220/browser-smoke.py
```
Both exit 0. Jobs HTTP failure/retry/recovery and successful empty result; recommendation failure/retry/recovery, failed Save without refresh, successful empty result all passed. Counts 3 jobs GET, 3 recommendation GET, 3 context GET, 1 feedback POST; no unexpected requests or page errors. Local fixture interception and mocked Clerk authentication only, not actual Clerk sessions, real Gateway/Core integration, Next hydration or visual QA.

### Handoff and open gates

| Item | Status / concrete next step |
|---|---|
| M0: CA-001 and CA-029 | Implemented; diagnostic green. **M0 open:** when package hosts reachable, run approved `uv add --dev --editable --no-sync ../../packages/mcp-tools` from API; review manifest/lock, fresh `uv sync --locked`, collect 337 / run expected 317+20 with matching Chromium and no overlay. |
| M1: CA-003, CA-004, CA-007, CA-024 diagnostics | Completed; keep existing changes. CA-024 performance scoped to M6. |
| M1: CA-020 | Mocked regressions verified; real-auth open. Obtain isolated Clerk test account and Gateway/Core stack; exercise same jobs/recommendation/mutation scenarios, including JWT forwarding and persistence, without real applications. |
| M1: CA-002 and M2: CA-015 | Open; preserve generated metadata. Seek approval for Core package namespace change and verify wheel imports match `src.main` / `src.modules` runtime contracts; dependency-complete wheels/editables with data and regenerate metadata in clean installs, then add ignore rule/remove tracked files. |
| NV-002/NV-003 | Confirm deployed public asset URLs before deletion; verify Beat state owners/volumes and safe regeneration before any operational removal. |
| npm mismatch | Use required npm ^11.5.2 once available, clean locked reinstall in isolation, run standard root scripts before considering dependency-directory removal. |
| CA-030 / external test gates | Repair only test artifact path and worker configuration isolation in next approved cleanup; run benchmark and opt-in DB/Neon/wheel/live-provider/renderer gates on safe isolated fixtures and authorized infrastructure. |
| M2–M7 | Remain unstarted; resume ordered checklist in section 4, with separate approval for structure, shared contracts, migrations, workload measurement, queues, performance or product changes. |

**Final review:** existing CA-003 deletion retained, no new source/asset/metadata/dependency deletions. Three new test-generated debug.log files (root, apps/api, packages/browser-automation) moved to ignored scratch logs, not deleted. Final `git diff --check` passed (exit 0; existing LF/CRLF warnings only); SHA256/status comparison against the initial working tree confirmed only four already-modified test files (import grouping), two project-context docs (stale reference corrections) and this audit differ from starting state. Protected metadata, .gitignore and lockfile diff check exited 0. Final status: 20 modified/deleted tracked paths, six untracked paths, only the original JobsBoard deletion. No changes to dependency manifests or lockfiles in this checkpoint, no staging/commits. The user can begin UI work; keep the open gates explicit rather than describing M0/M1 as fully closed.

