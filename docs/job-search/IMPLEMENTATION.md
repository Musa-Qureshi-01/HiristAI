# Job Search implementation handoff

Use this guide with the [feature specification](SPEC.md) and [repository instructions](../../AGENTS.md). Use the [phase plan](IMPLEMENTATION_PLAN.md) to map numbered packets to M1–M7. Phase 01 spans two separate approvals. The first code change proposed below is deliberately small enough to verify through both the API and the worker.

## Master prompt

Use the [master execution prompt](prompts/MASTER_PROMPT.md) with the numbered packet named in the approval.

## Evidence for the first change

| Question | Finding in the checkout | Consequence |
| --- | --- | --- |
| Who writes the first verification state? | Both Core's mounted `job_search/discovery/ingestion.py` and legacy `jobs/ingestion.py` create rows with a verified status and a timestamp. | An API-only correction would still allow scheduled ingestion to produce false verification. |
| Can workers use the canonical implementation? | `apps/api/src/modules/job_search/__init__.py` exports both functions imported from legacy ingestion by `apps/workers/src/hirest_workers/tasks/jobs.py`. The worker computes an API search path relative to its source file. | Exercise both task entrypoints from the worker layout. An import from the API working directory alone cannot establish compatibility. |
| Do existing records require a migration? | `packages/database/src/hiristai_database/job_models.py` already defaults verification status to `unverified` and permits a null timestamp. The canonical availability probe records an outcome and sets the timestamp on success. | M1 needs no schema change. Historical rows require separate evidence and a separately reviewed correction if needed. |
| Who observes this state? | Candidate and admin routes expose verification state. The jobs worker prioritizes active records with null verification timestamps. The outbox consumer handles `job.discovered`. | Preserve IDs, route schemas, event shape and worker task results. Check that pending rows reach verification. |
| Which infrastructure is demonstrated? | Development Compose subscribes to discovery and verification. The current discovery task uses one transaction across enabled sources and proceeds if its Redis lock is unavailable. | Production subscriptions remain unverified. The future per-source scheduler needs ownership checks independent of the existing best-effort lock. |

The local reference separates career-page location (`discovery/findCareersPage.js`), ATS/XHR/DOM detection (`discovery/detectCategory.js`) and collection (`dailyRunner.js`). Use this separation when designing source configuration. HiristAI already owns provider registration, PostgreSQL persistence and Celery scheduling.

## Milestone prompts

### M1. Canonical ingestion and truthful verification

> Inspect `apps/api/src/modules/job_search/discovery/ingestion.py`, its availability and ghost-signal helpers, the legacy counterpart and both discovery and verification call sites in `apps/workers/src/hirest_workers/tasks/jobs.py`. Route those two tasks through the canonical exports. Correct new-row persistence and initial risk calculation to use an absent verification timestamp until a successful probe. Preserve genuine verification history on rediscovery. Check worker import resolution from its normal entrypoint and fix it within this path if necessary. Preserve task names, arguments, result counters, provider registry and catalog contracts.

**Acceptance.** With fixture provider data, ingest through the mounted path and scheduled task. Confirm both yield one stable job ID on replay, `unverified` and null time before probing, and a timestamp after a successful probe. Cover a transient failure that leaves the job open. Run the canonical engine tests and relevant worker tests, including the actual lazy task imports. Check catalog serialization and unchanged outbox behavior. No production reprocessing, migration or legacy deletion is needed. Reverting this code restores the old writer behavior, so assess verification accuracy before any rollback.

### M2. Source security and operator authorization

> Trace `job_search/security.py`, each provider's transport, redirect and verification paths, the gateway internal JWT signer and Core admin routes. Propose a trusted operator identity path and connection-time egress enforcement. Enumerate callers and deployment dependencies before changing either boundary. Keep automated discovery disabled.

**Acceptance.** Fixture tests cover allowed destinations, blocked destinations and redirects, network limits, ordinary user denial, trusted operator access and auditable actions. Verify runtime egress controls in the intended environment before enabling any automatic source activation.

### M3. Company and official source onboarding

> Extend the existing company directory and provider registry for curated employers and repeatable automated discovery beyond the seeds from permitted inputs including YC. Confirm the authorized input and official-domain evidence policy first. Store provenance, deduplicate repeated imports, classify supported ATSs and quarantine ambiguous candidates. Propose additive fields only after comparing job_models.py and migration 0012 with the required states.

**Acceptance.** Re-importing a company preserves identity. An unfamiliar official site enters generic extraction assessment. Activation requires a validated strategy and the activation flag. An ambiguous employer or unsupported site remains pending. Demonstrate existing seed and provider compatibility and, for schema changes, upgrade and rollback behavior on pre-upgrade data.

### M4. Per-source scheduling and run ownership

> Trace worker Beat configuration, scheduled tasks, queue routes, worker image and deployment commands. Implement staggered rolling 24-hour dispatch for eligible company career sources. Preserve 20-minute general discovery and six-hour availability verification. Use PostgreSQL fenced leases, recover failed publication and worker loss with bounded retries, and keep external network operations outside database transactions. Share exclusive ownership across manual, scheduled and legacy ingestion. Keep the dispatcher off by default.

**Acceptance.** Advance a test clock across due times. Exercise duplicate dispatch, stale completion, retry and disablement while queued. Verify an unsubscribed queue is observable. Demonstrate that disabling the dispatcher preserves existing schedules and pauses new sources that lack a previous owner.

### M5. Extraction and listing lifecycle

> Extend typed provider results with sufficient evidence of listing completeness. Implement the ordered extraction and configuration reuse in SPEC sections 3–4. Integrate the shared browser package and LiteLLM only behind independent flags and budgets. Apply the configurable three-consecutive-complete-authoritative-absence default per mapping. Commit each distinct run once, reset misses on presence and ignore inconclusive absence. Reconcile mappings transactionally, preserving canonical identity across partial results, close and reopen.

**Acceptance.** Use fixture feeds for complete and truncated pagination, suspicious empty responses, multi-source overlap, changed fields and reopened IDs. Verify recovery configurations deterministically before reuse. Verify browser and AI failures quarantine the source safely, with bounded cost and no unintended writes.

### M6. Canary and rollout

> Prepare the dry run, operator-owned canary and kill-switch procedure from SPEC sections 8–11. Record the cohort, source permissions, observation window and agreed thresholds before requesting operational approval. Compare source results, persisted IDs and catalog output. Expand toward 50–100 validated companies only after the canary evidence meets those thresholds.

**Acceptance.** Record observed freshness, failures, duplicates, false closures and fallback spend. Demonstrate rollback while other sources continue their prior ingestion. Obtain separate approval before changing production state.

### M7. Legacy cleanup

> After canonical task cutover and canary validation, search direct and dynamic imports, scripts, tests, package manifests, worker startup paths and external callers for legacy jobs dependencies. Inventory any compatibility surface and propose its migration or deprecation. Request separate approval for deletion.

**Acceptance.** Exercise the catalog, admin discovery and both worker entrypoints from their packaged environments after migration. Confirm stable IDs and downstream references. An unresolved external caller keeps removal pending.
