# Job Search integration architecture

## Current entrypoints

Core mounts the job_search API from `apps/api/src/main.py`. Candidate catalog queries read persisted jobs. Operator routes in `job_search/api/admin_routes.py` create sources, trigger discovery and request verification. The canonical module exports discovery and verification functions. Beat calls scheduled worker tasks, but the two job tasks currently import those functions from the older `modules.jobs` package. See the [handoff evidence](IMPLEMENTATION.md#evidence-for-the-first-change).

## Proposed data flow

| Stage and owner | Input → output | Failure boundary |
| --- | --- | --- |
| Company discovery in Core | Curated registry plus repeatable automated discovery from permitted directories including YC → company candidate with identity and provenance | Ambiguous identities stay pending. India and remote relevance guide company selection. |
| Career-source validation in Core | Official employer domain → evidenced careers page or authorized ATS tenant → validated source configuration | Revalidate redirects, connected destinations and permissions. Retain unfamiliar official pages for generic extraction assessment. Activate only after a permitted strategy passes validation and the activation flag is enabled. Quarantine unsafe or unrecoverable sources. |
| Dispatch in workers | Single Beat tick → due eligible source → Redis task carrying a source identifier and claim | Check source eligibility again on execution. Expired ownership cannot finalize a run. |
| Provider registry and extraction | Validated configuration → typed postings plus run completeness evidence | Prefer ATS, structured HTTP/XHR, HTML/JSON-LD, then bounded browser. Optional LiteLLM recovery produces data requiring deterministic validation. |
| Canonical persistence in Core and shared database | Normalized postings → source mappings, canonical jobs, run history and existing events | Fetch outside long write transactions. Commit consistent changes with an ownership check. Commit observations and absence counts once per owned run. |
| Verification and catalog | Independent availability probe → verification log and state → existing catalog reads | Preserve last successful verification across transient failures. Keep ingestion independent of user identity and profile data. |

## Persistence and compatibility

`packages/database/src/hiristai_database/job_models.py` owns Company, JobSource, Job, JobSourceMapping, DiscoveryRun, JobVerificationLog and OutboxEvent. JobSourceMapping already enforces uniqueness on source ID and external ID. That constraint protects a source identity. Cross-source reconciliation also needs evidence that two postings describe the same opening. Keep uncertain matches distinct and preserve a canonical job's ID when an authoritative mapping reappears.

Migration 0012 provides company directory metadata. Compare the deployed revision and current fields with the proposed provenance, configuration version, next-due time and claim state before designing an additive migration. Keep existing readers compatible during backfill and rollback.

## Deployment boundary

Development Compose subscribes to discovery and verification. Validate packaged imports, actual worker subscriptions, Beat ownership and egress rules in the target environment. The existing all-source task and the proposed dispatcher need exclusive ownership per source during rollout. Stop dispatch and reconcile outstanding claims before handing ownership back. Review security gates and rollout thresholds in the [specification](SPEC.md).

## Ownership and listing state

The checked-in [Beat schedule](../../apps/workers/src/hirest_workers/celery_app.py) dispatches existing discovery every 20 minutes and verification every six hours. Capture actual environment settings before cutover. Preserve existing provider cadence. Newly onboarded, eligible company career sources have staggered initial due times and a rolling 24-hour interval. PostgreSQL owns fenced leases shared by manual, legacy and scheduled runs. Celery and Redis deliver work. Recheck the fence before committing and recover expired claims after worker loss or failed publication. On rollback a new source without a prior owner stays paused.

Track consecutive absences per job-source mapping with a configurable threshold, default three. Increment once per distinct, committed, successful, complete authoritative crawl that omits the posting. Failed, partial, blocked, stale or suspiciously empty runs leave the count unchanged and cannot close listings. Reset the count on validated presence. At threshold deactivate that mapping. Close the canonical job only when no authoritative mapping remains active. Reactivate the mapping and reopen the original job ID on return.
