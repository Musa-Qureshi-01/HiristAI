# Job Search acceptance criteria

Record the fixture or environment, command or observation, expected result, actual result and unresolved gaps in [progress](PROGRESS.md). These are release checks. Their presence here does not establish a pass.

| ID | Exercise | Pass condition |
| --- | --- | --- |
| A1 | Ingest the same posting through the mounted path and worker, then probe it | One stable job ID. New rows start unverified with a null verification timestamp. A successful probe records the timestamp. A transient failure leaves the job open. |
| A2 | Exercise operator endpoints with ordinary and trusted operator identities. Fetch from controlled test destinations through HTTP and browser paths | Ordinary users cannot manage sources. Operator actions are attributable. Destination and redirect policy, time, size and concurrency limits hold on every fetch. |
| A3 | Upgrade a representative pre-upgrade database, complete the proposed backfill and exercise the old reader | Existing company and job IDs, foreign keys, mappings, catalog fields and event payloads survive. Document a tested rollback or forward recovery for each migration. |
| A4 | Replay curated and permitted YC samples, including duplicate domains, ambiguous names and an unofficial board | Stable company identity and recorded evidence. Only validated official sources activate. All valid roles and locations from those sources are eligible for persistence. |
| A5 | Run ATS, XHR, JSON-LD/HTML and read-only browser fixtures with pagination, truncation and changed configuration | Source selects the earliest successful permitted strategy, validates and reuses the configuration, bounds requests and explicitly records incomplete results. Existing providers continue to work. |
| A6 | Feed unfamiliar content and invalid output to the optional AI fallback with a bounded test budget | Disabled fallback makes zero model calls. Enabled recovery respects the budget and schema, rejects invented or unsafe fields and cannot initiate requests or writes. Failed recovery quarantines the source. |
| A7 | Replay and concurrently deliver a run. Change, remove and restore a posting across two sources | No duplicate canonical job or mapping on replay. Partial runs preserve presence. Only reaching the configured consecutive-absence threshold ends the affected mapping. The job closes only when authoritative presence ends and reopens with its original ID. |
| A8 | Advance a test clock across the configured new-source interval, fail publication, duplicate a delivery, lose a worker and disable a queued source | Only eligible due sources run. Each source has one current owner, abandoned claims recover with bounded retries, and stale completions cannot overwrite newer results. An unrelated source can run while another backs off. |
| A9 | Execute worker tasks in the packaged environment and query catalog list/detail before and after cutover | Task names, response contracts, pagination, IDs and downstream references remain compatible. Capture an actual consumed task and observable run outcome. |
| A10 | Dry-run a curated subset, exercise flag disablement and reconcile in-flight runs | Named operator records the observation window, freshness, failures, queue lag, duplicates, false closures and spend against agreed thresholds. Rollback preserves catalog data and ongoing ingestion for other sources. |

| A11 | Capture existing provider dispatches with a fake clock before and after enabling the new dispatcher. Add two new career sources with different due times, one using an existing ATS adapter | General discovery stays at 20 minutes and availability verification at six hours. Company sources independently honor staggered rolling 24-hour due times. |
| A12 | Run automated discovery twice against a permitted directory fixture that adds a previously unseeded company and repeats an existing domain | The new employer is found without editing seeds. Replays preserve identity and provenance. An unfamiliar official site stays pending until a generic strategy validates. A lookalike cannot activate. |
| A13 | Omit one posting on consecutive qualifying runs under the default, repeat with threshold two, then return the posting | Default counts one and two keep the mapping active. Three deactivates it. The override takes effect at two. Presence resets the counter and restores the original ID. Another active authoritative mapping keeps the job open. |
| A14 | Interleave qualifying misses with failed, blocked, partial, stale, replayed and suspiciously empty results | Only distinct qualifying misses advance the counter. Inconclusive absences preserve the previous count and active state. A validated sighting between misses restarts the sequence. |
| A15 | Race manual, old all-source and new scheduled execution. Lose the lease or ownership store mid-run | Only one live claim can commit per source. Unavailable ownership defers work. Stale completion cannot update data, counters or next due time. |
| A16 | Exercise HTTP redirects, browser navigation and subresources using controlled allowed and blocked destinations | Every connection enforces destination policy, including the connected peer. Blocked requests cannot read content. Budget and timeout limits apply across redirects. |
| A17 | Count mocked LiteLLM calls with fallback off, deterministic success, budget exhausted and approved recovery | First three cases make zero model calls. Enabled recovery respects per-run and aggregate caps. Invalid output cannot change configuration or persist jobs. |
| A18 | After canary, inventory legacy references and exercise packaged worker, admin and catalog entrypoints after proposed removal | Every consumer is migrated or has a tested compatibility path. Unknown external consumers block deletion. Reverting the cleanup restores the prior package layout. |
| A19 | Compare representative catalog list/detail, job references used by matching and applications, and event consumers on pre-existing data | IDs, foreign keys, pagination, payloads and event semantics remain compatible. Record downstream regression results. |
| A20 | Disable all new capabilities with queued and in-flight canary work | Reject stale writes, reconcile claims, pause ownerless new sources and confirm existing provider dispatch and ingestion still succeed on baseline cadence. |

Broad enablement requires the gates in [SPEC sections 6–11](SPEC.md). Production authorization, provider permissions and target queue subscriptions require environment-specific evidence.

## JobSpy India offline milestone

- Run a synthetic response for each of Naukri, Indeed India and LinkedIn India through the worker entry point. Verify a single board and India parameters, a 20-row cap, safe handling of missing fields, and distinct success, empty, blocked, partial and malformed outcomes. Partial runs retain valid rows and never establish absence.
- Validate the JobSpy public import in the worker image build and exercise startup with the dependency present and missing. Missing JobSpy must be reported before any pilot task can start. The offline entry point remains outside the Celery registry and writes no job data.

## JobSpy India offline persistence milestone

- Seed three offline board controls in the disabled state. Reject an unconfigured, disabled or outdated attempt before invoking the fixture. Confirm the reservation is committed before fetch and that a separate transaction owns observation writes.
- Stage 20 observations, replay the same 20 and then ingest five new observations in a batch within the 20-row bound. Preserve the original observation IDs, record each attempt, and emit no canonical jobs or discovery events. A partial run updates the rows it saw and preserves unseen rows.
- Race two claims, expire and replace a lease, and disable a board during fetch. Expect one active claim, no stale writes, and intact observation history. Verify the persisted one- and two-minute retry delays and exhaustion after three attempts. Verify an unrelated board can still claim work.

## JobSpy India offline verification milestone

- Verify a board-specific listing URL and one structured posting for a technical or approved adjacent role. Confirm the employer, title and explicit India geography. Exercise HTTP 200 closure, generic and job-specific sign-in, invalid redirects, and mismatched identity or geography.
- Replay identical content from different boards with separate employer opening URLs or requisitions. Keep separate job IDs. Merge only when the host, employer, title and geography agree and verified employer URL or requisition evidence establishes the same opening.
- Preserve a selected Apply path after a temporary error within its freshness and retry budget. Confirm closure or exhaust retries, switch to a fresh verified fallback with the correct label, or disable Apply while the listing qualifies. Verify the 24-hour boundary and test that stale verification, including an in-flight check from a disabled board, cannot change a newer decision.
- Test the candidate detail contract on a fixture app. Its selected path includes the URL, label, board, verification time, job ID, path ID and source observation ID. The production app does not mount the fixture router.

## JobSpy India offline release rehearsal

- Starting from a stamped 0015 baseline in disposable PostgreSQL, upgrade through 0016 and 0017. Inspect board defaults, constraints and schema revision. Downgrade the empty pilot tables, reapply them, then verify downgrade is refused once run history exists.
- Start a discovery worker from the built wheel with an in-memory broker. The startup import check must run, all three fixture boards must load, and the pilot must have no registered live task. This check depends on the existing Core package and local worker dependencies.
- Evaluate each board's authorization and release evidence against its own configuration version. Missing, incomplete, expired or foreign-board records block release review. A passing review assessment leaves live activation disabled.
- Race claims and disable each board while a run is held. The old version must be rejected and its run history retained. The rehearsal must avoid deployed databases, worker queues and live board access.

## JobSpy board authorization checklist

All three boards are **disabled**. Keep one record per board and configuration version. The links below identify where to confirm access. They do not authorize HiristAI to collect or display listings.

| Board | Evidence to obtain before review | Status |
| --- | --- | --- |
| Naukri | Obtain an Info Edge or Naukri approval that names the feed, endpoint or other permitted collection method and explicitly covers storing and displaying listings to HiristAI candidates. [Info Edge corporate contact](https://www.infoedgeindia.com/Contact/RegisteredCorporateOffice) | Pending |
| Indeed India | Confirm the approved integration covers receiving and displaying India listings. Record the relevant product and scope. The Job Sync documentation describes creating and managing postings on Indeed. [Indeed Developer Agreement](https://docs.indeed.com/legal-terms/developer-agreement) · [Job Sync API](https://docs.indeed.com/job-sync-api) | Pending |
| LinkedIn India | Obtain partner approval for receiving and displaying LinkedIn India listings. Confirm permitted linking and job-specific sign-in handoffs in the agreement. [LinkedIn partner application](https://business.linkedin.com/hire/ats-partners/partner-application) · [Job Posting API terms](https://www.linkedin.com/legal/l/job-posting-api-terms) | Pending |

Before submitting each board for review:

- [ ] Record the rights holder, accountable operator, approval reference, exact board and configuration version, permitted access method and destinations, and review or expiry date. Store credentials separately in the secrets store.
- [ ] Record the approved cadence, rate and concurrency limits, permitted fields and uses, retention or deletion obligations, and required attribution.
- [ ] Record the pilot dates and sampling method for new verified listings and working Apply links.
- [ ] Verify that the permitted transport enforces connection-time destination checks, redirect checks, response and time limits, and the board's request budget. Fail closed if access is blocked or the allowed transport cannot enforce its limits.
- [ ] Record a verified worker image and target queue test, one scheduling owner, and a rollback rehearsal that rejects stale writes and preserves authorized audit history. Document how to stop queued work and handle expired or revoked rights.
- [ ] Ask for separate release approval. A passing checklist only makes the board ready for review.

### Offline Docker queue smoke

From the repository root, run the following in a dedicated Compose project. The Redis service has loopback only, the worker shares its network namespace, and the smoke services use no application env files, database or Beat process.

```powershell
docker compose -p hiristai-jobspy-smoke -f infrastructure/docker-compose.jobspy-smoke.yml build worker
docker compose -p hiristai-jobspy-smoke -f infrastructure/docker-compose.jobspy-smoke.yml up --abort-on-container-exit --exit-code-from worker
docker compose -p hiristai-jobspy-smoke -f infrastructure/docker-compose.jobspy-smoke.yml down
```

The smoke test starts the discovery and verification worker, verifies the existing task routes, and sends test-only tasks containing synthetic board responses through both queues. It confirms that the pilot has no registered Celery task or Beat entry.

### Isolated staging rollback rehearsal

Reuse the image from the Docker queue smoke, pull the PostgreSQL fixture image, and run the two Compose files together under a dedicated project. The fixture database is empty on startup and uses temporary storage. The staging override has no published ports, application env files, or deployed connections.

```powershell
docker pull pgvector/pgvector:pg18
docker compose -p hiristai-jobspy-staging -f infrastructure/docker-compose.jobspy-smoke.yml -f infrastructure/docker-compose.jobspy-staging.yml up --no-build --pull never --abort-on-container-exit --exit-code-from worker
docker compose -p hiristai-jobspy-staging -f infrastructure/docker-compose.jobspy-smoke.yml -f infrastructure/docker-compose.jobspy-staging.yml down
```

The rehearsal applies the full Alembic history, consumes synthetic collection and verification tasks through Redis, and disables each fixture board while verification is held and collection is queued. Passing means the old generation is rejected, another enabled fixture board can still collect, and the existing observations and verification history survive. The result must contain zero canonical jobs and zero outbox events. Use this run as local staging evidence only.

### Remote staging runbook

Run the rehearsal on the approved staging host with the exact candidate worker image. The current harness uses its own Redis and PostgreSQL containers on loopback. It can prove the image, queue routes, and rollback on that host. An existing managed staging broker or worker requires separate target evidence.

#### Access and preflight

- Obtain the staging environment name, runner or host access, the reviewed repository revision, and the candidate worker image reference by digest. The image must contain Core, the worker, pytest, and the fixture helpers from that revision.
- Obtain permission to pull the worker image and the two fixture service images, run and remove one disposable Compose project, and retain its redacted logs. Use the existing registry login or secret-manager binding. The rehearsal database is created inside the project and uses temporary storage.
- For an existing managed staging deployment, obtain read-only workload, scheduler, queue, and log access. Capture the active image digest, worker subscriptions for `discovery` and `verification`, and whether Beat has a JobSpy pilot entry. Verify the broker and result backend are staging endpoints. For shared Redis, check TLS, password authentication, certificate verification, and hostname verification through the platform without printing its URL or credentials.
- Stop if the target environment or image cannot be confirmed, the runner cannot isolate the services, or any pilot live collector or schedule is present. Keep all three boards off. Provider credentials and real board traffic are outside this synthetic rehearsal.

#### Execute on the staging runner

Run from the reviewed checkout on a Linux runner. Supply `WORKER_IMAGE` as the approved immutable registry reference, for example the registry and repository followed by `@sha256:<digest>`. Pull the images before starting the fixture project. The override changes the worker image only.

```bash
set -eu
: "${WORKER_IMAGE:?Set the approved staging worker image by digest}"
printf '%s\n' "$WORKER_IMAGE" |
  grep -Eq '^[A-Za-z0-9._:/-]+@sha256:[a-f0-9]{64}$'
project="hiristai-jobspy-rehearsal-$(date -u +%Y%m%d%H%M%S)-$$"

compose() {
  printf 'services:\n  worker:\n    image: "%s"\n' "$WORKER_IMAGE" |
    docker compose --env-file /dev/null -p "$project" \
      -f infrastructure/docker-compose.jobspy-smoke.yml \
      -f infrastructure/docker-compose.jobspy-staging.yml -f - "$@"
}

compose config --quiet
compose pull redis postgres worker
existing_containers="$(compose ps -aq)"
test -z "$existing_containers"
cleanup() {
  rc=$?
  trap - EXIT
  compose down || { test "$rc" -ne 0 || rc=1; }
  exit "$rc"
}
trap cleanup EXIT
compose up --no-build --pull never --abort-on-container-exit --exit-code-from worker
```

Capture the UTC run time, repository revision, resolved worker and fixture image digests, Compose project name, worker exit status and redacted logs. Keep the project-specific cleanup result with the record. The run must show the packaged worker consuming synthetic messages through both queues from Redis and applying the migration chain on a fresh database.

#### Rollback checks and decision

| Check | Expected result |
| --- | --- |
| Naukri, Indeed India, and LinkedIn India | Each board collects and verifies its fixture through the worker. Each board is then disabled separately. |
| In-flight verification and queued collection | The superseded verification returns `stale`, and old-generation collection returns `not_claimed`. Another enabled board can still collect. |
| Data and events | Three observations and three verification records remain until fixture teardown. Catalog jobs and discovery outbox events remain at zero. |
| Final state | All three offline board controls are disabled. The fixture project is removed. Live pilot collection stays disabled. |

If a check fails, capture the failing step and redacted logs. Stop the rehearsal project and retain the evidence. Use board disablement and configuration-version fencing for rollback. Preserve history wherever a pilot database already contains records. Avoid schema downgrade after history exists and avoid purging a shared queue.

For a managed staging broker, collect read-only deployment evidence separately. The current loopback-only fixture harness cannot send tasks to that broker. Before a functional test there, agree on a dedicated worker and broker or isolated queues, a disposable database, restricted egress, and a test-only task route that normal discovery and Beat cannot consume. A passing isolated rehearsal does not authorize a live rollout.
