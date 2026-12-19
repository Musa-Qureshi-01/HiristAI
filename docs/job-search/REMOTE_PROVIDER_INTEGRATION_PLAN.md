# Remote job provider integration assessment and plan

Audit date: 19 December 2026, 00:38 IST (18 December 2026, 19:08 UTC). The live data assessment below records that historical snapshot. M1–M4 were approved for offline implementation. M5 supersedes the earlier offline-only restriction for the configured development environment and permits unverified candidate browsing.

## M5 live collection and candidate publication

M5 was explicitly approved for live public-feed collection and immediate candidate browsing. The documented public feed conditions were rechecked for [Himalayas](https://himalayas.app/api), [Jobicy](https://github.com/Jobicy/remote-jobs-api), [Remote OK](https://remoteok.com/api) and [We Work Remotely](https://weworkremotely.com/remote-job-rss-feed). The public access tier is used, with provider attribution and original URLs retained.

- The separate live adapter registry calls the existing bounded HTTP transport with exact provider host allowlists, response limits and redirect checks. The leased staging execution records live run provenance and explicit India eligibility. Candidate reads require a committed live run and current live source configuration, with a seven-day freshness cutoff and source expiry exclusion.
- The `remote_feeds` candidate search source and detail lookup expose unverified listings through the existing Jobs API. The web Jobs page includes a Remote job feeds view, visible source attribution, the exact supplied Apply URL when present and the original provider listing. Jobicy and WWR public listings provide a provider-mediated destination. These paths do not create application automation records. Counts are source-scoped observations, with employer-requisition resolution deferred until sufficient identity evidence exists.
- The approved migrations `0019_remote_feed_staging` and `0020_remote_feed_verification` were applied to the configured development database. Core `/ready` succeeded afterward. Both local service environments set `REMOTE_FEED_COLLECTION_ENABLED=true`, `REMOTE_FEED_PUBLICATION_ENABLED=true`, and `REMOTE_FEED_OFFLINE_PILOT_ENABLED=false`. Default example flags remain safe-off. Setting publication false and restarting Core withdraws the candidate projection; setting collection false and restarting workers/scheduler stops new collection while retaining staged history.
- `collect_live` processes bounded sequential batches using the saved cursor. The local rehearsal used a dedicated Redis/Celery queue restricted to public-feed collection and a scheduler restricted to these four remote-source entries. The normal Beat configuration schedules each source when live collection is requested. Source polling cooldowns prevent premature new traversals.

Observed live collection snapshot after initial runs and two continuations:

| Provider | Committed pages | Staged source identities | India-eligible candidate listings | Traversal |
| --- | ---: | ---: | ---: | --- |
| Himalayas | 10 | 200 | 13 | Continuation saved |
| Jobicy | 16 | 1,568 | 26 | Complete, hourly cooldown |
| Remote OK | 1 | 99 | 1 | Complete, six-hour cooldown |
| We Work Remotely | 1 | 99 | 70 | Complete, six-hour cooldown |
| Total | 28 | 1,966 | 110 | |

Validation performed: 144 focused remote-feed fixture tests passed, 268 API regression tests passed with two existing skips and two live Greenhouse tests deselected under the offline flag settings, 37 selected worker regression tests passed, and 22 focused API pilot and JobSpy verification tests passed after confirming fixture flag isolation. TypeScript checking and scoped Ruff checks passed. The signed-in Chrome Jobs page displayed 110 unverified remote openings with their attributed source links. A read-only API rehearsal returned 1,139 employer-career openings, 53 JobSpy openings and 110 remote-feed openings, with HTTP 200 for remote detail. These are development-environment counts and may change as scheduling continues. Live application links were displayed as supplied, without individual application-path probes.

## India-targeted collection enhancement

The original 1,966 live observations consisted of 110 explicit India/worldwide matches, 1,699 explicit geographic exclusions and 157 unknown or conflicting eligibility results. Fifty-six of the unknown observations had broad Asia/APAC scope. Candidate display continues to require affirmative India eligibility and an unexpired source posting, regardless of application-path verification.

The approved additive migration `0021_remote_feed_india` creates independent India search checkpoints for Himalayas and Jobicy. Existing browse cursors, source-scoped identities and candidate records are retained. The source lease and polling cooldown remain shared between the two collection modes. The Himalayas search uses `country=IN`, `timezone=UTC+05:30` and `sort=recent`, advances the page number through short pages and stops on an empty response. Repeated source IDs are upserted without creating duplicate observations. Jobicy's current [location taxonomy](https://jobicy.com/api/jobs?get=locations) lacks an India-specific slug, so the filtered pass uses `geo=anywhere,apac`, retains the exact cursor and only publishes explicit eligibility. Both targeted collection modes remain subject to the existing bounded HTTP transport and cooldowns.

The scoped worker and scheduler were restarted with the India-targeted modes. The Himalayas global browse checkpoint advanced from page 10 to page 25 before targeted collection began. The rolling Remote OK and WWR feeds retain their six-hour cooldown; Jobicy retains the one-hour cadence after reaching a terminal cursor. Database interruptions leave the most recently committed checkpoint intact and the source lease expires for the next scheduled attempt.

Validation performed: 145 focused feed tests passed, including the migration, preservation of the browse cursor, repeated identities across search pages, India filters, Jobicy filtered cursor preservation and candidate eligibility. The API regressions passed 269 tests with two skips and two live tests deselected, the selected worker regression checks passed 37 tests, and scoped Ruff passed. The target migration was applied to the configured development database.

After the scheduler's first filtered passes and three manually resumed Himalayas search batches, the live database contained 2,877 source-scoped observations and 725 candidate-visible India-compatible remote listings. Himalayas had 1,102 staged and 628 visible listings with 25 browse and 32 filtered pages committed; Jobicy had 1,577 staged and 26 visible listings with its two-page filtered pass completed; Remote OK had 99 staged and one visible listing; WWR had 99 staged and 70 visible listings. The India-filtered API returned HTTP 200 and 645 listings during the continuation, then the final database query measured 725 after the third batch. Core readiness and Gateway health both returned success, and the scoped scheduler and worker remained running. The application continues to publish source links as unverified and exclude insufficient or contradictory India evidence.

## M1 implementation handoff (19 December 2026)

M1 is complete for offline validation. All four adapters remain disabled for live collection and publication.

- Implemented Himalayas cursor browse, Jobicy public cursor feed, Remote OK JSON and WWR RSS in [remote_feeds.py](../../apps/api/src/modules/job_search/providers/remote_feeds.py). The adapters preserve source links and attribution, structured geographic restrictions, salary periods and expiry metadata without changing the shared DTO or schema.
- Added a separate offline registry in [registry.py](../../apps/api/src/modules/job_search/providers/registry.py). Only an explicit `httpx.MockTransport` is accepted for fixture execution; normal provider lookup rejects the four sources. No source seed, worker task, scheduler entry, credential configuration or migration was added.
- Added collection and persistence guards in [ingestion.py](../../apps/api/src/modules/job_search/discovery/ingestion.py). The canonical catalog cannot admit these feed results through the general ingestion path.
- Added [54 offline fixture tests](../../apps/api/src/modules/job_search/tests/test_remote_providers.py) covering normalization, source URL preservation, continuation handling, disabled admission, malformed schemas, blocked responses, unexpected redirects, duplicate identities, bounded responses and XML entity rejection.

Validation performed: 54 new fixtures passed; 178 API Job Search and legacy Jobs tests passed, with two existing skips and two live Greenhouse tests deselected from the offline run. The initial unfiltered API run failed those two live tests because the sandbox could not resolve the external Greenhouse host. The selected 48 worker regression tests passed when run from the repository root without loading the worker development `.env`; two library deprecation warnings remained. Ruff passed for the new adapter, registry and fixture test files. `git diff --check` reported no whitespace errors.

No live remote-provider fetches or application-link verification occurred during M1. The prior live audit remains the publication-risk evidence. Production enablement remains gated on M3 and M4.

## M2 implementation handoff (19 December 2026)

M2 implementation and offline validation are complete for all four providers. Migration [0019_remote_feed_staging.py](../../packages/database/src/hiristai_database/migrations/versions/0019_remote_feed_staging.py) is additive after revision 0018. It seeds four disabled remote-feed source records with documented public-feed references, fixture permissions, link policy and minimum polling cadence. The [remote-feed models](../../packages/database/src/hiristai_database/remote_feed_models.py) register four separate tables for sources, checkpoints, leased page attempts and observations. Canonical JobSource, jobs, outbox and recommendation contracts are untouched.

The [RemoteFeedExecution service](../../apps/api/src/modules/job_search/discovery/remote_execution.py) accepts a mock transport only. Offline fixture admission is explicitly configured and versioned. A source-row write lock fences one page attempt. Observations keyed by `(source_id, external_id)`, the continuation cursor and page/run state commit together. Failed writes roll back together; stale leases, duplicated identities or cursors across pages, partial/malformed responses and blocked requests cannot advance checkpoints. Expired Jobicy cursors restart a traversal without closing earlier observations. Both completed and explicitly restarted traversals respect source cadence and cooldown, with Retry-After considered for blocked responses. Repeated listings across independent traversals update the source observation without creating canonical jobs.

The service has no public API, scheduler, worker registration or catalog publication path. Disabling offline admission cancels active leases and retains observations and cursors. The migration rejects rollback if sources remain offline-enabled or staging history exists. Empty disabled staging can be downgraded safely without changing existing tables.

Validation performed:

- [M2 fixture suite](../../apps/api/src/modules/job_search/tests/test_remote_execution.py): 25 passed on the final staging implementation, including all providers, transaction rollback, concurrent ownership, crash/resume, stale completion, cross-provider identity separation, expired/repeated cursors, source disable, cooldown and protected downgrade.
- API Job Search and legacy Jobs regression run: 202 passed, two pre-existing skips and two network-dependent Greenhouse cases deselected. A final focused M2 run exercised the additional explicit-restart cadence regression.
- The selected worker regression suite passed 48 tests. Database configuration and storage usage regression tests passed five tests.
- [Disposable PostgreSQL rehearsal](../../apps/workers/tests/test_remote_feed_postgres.py): one passed. Verified upgrade from 0018 through 0019, empty rollback to 0018, re-upgrade, concurrent fencing on PostgreSQL, page staging and refusal to downgrade when staged history exists. The preceding JobSpy migrations and a sentinel table were preserved. The full earlier pgvector-dependent migration chain was outside this rehearsal.
- Ruff passed for the changed staging, model, migration and fixture files. Alembic reports one head, `0019_remote_feed_staging`.

The configured application database is remote. This offline milestone did not apply the migration to it or inspect its live revision; all migration testing used disposable local SQLite and PostgreSQL. Confirm the intended development target before applying the additive revision there. No provider was activated for live collection or publication, and no external job data was fetched during M2.

## M3 implementation handoff (19 December 2026)

M3 implementation and offline validation are complete for all four providers. No live collection or publication path is enabled.

- [Remote eligibility assessment](../../apps/api/src/modules/job_search/discovery/remote_eligibility.py) uses the established company title taxonomy and description evidence. Himalayas requires explicit country and IST compatibility. Jobicy, Remote OK and WWR retain source geography, broad-region uncertainty and separate employer office geography. Listing, employer and application-page applicant geography and descriptions are recorded separately, including conflicting restrictions, work authorization, visa sponsorship and relocation evidence. A remote flag alone cannot establish India eligibility.
- [Application and listing evidence](../../apps/api/src/modules/job_search/verification/remote_evidence.py) examines bounded HTML fixtures with explicit redirect chains and destination host allowlists. It confirms the provider job identity independently of the employer application path. A verified path requires a matching job-specific employer opening, compatible applicant geography, an active application form with applicant/email or resume fields and a submit control. It recognizes common supported ATS opening ID paths, rejects generic landing pages and account gates, and preserves the exact provider-permitted candidate URL and attribution. No form is submitted or URL fetched by this service.
- [Remote verification service](../../apps/api/src/modules/job_search/verification/remote_verification.py) fences checks against the source configuration and staged observation run. An additive [0020 migration](../../packages/database/src/hiristai_database/migrations/versions/0020_remote_feed_verification.py) creates a global verification revision, staged employer openings and append-only verification checks. Concurrent transactions merge only on proven employer requisition or job-specific canonical URL evidence with matching employer, title and geographic scope. Previously proven alternate employer URLs are retained. Company/title-only matches remain review candidates. Conflicting identities remain ambiguous and are excluded from the staging selection.
- The staging-only selection requires a currently enabled offline source, current observation/configuration version, technical or adjacent category, explicit India eligibility, confirmed listing and application, unexpired evidence and freshness within 24 hours. An expired or blocked source path cannot be selected; another fresh verified path for the same proven employer opening can be selected. Account gates, disappeared feed rows, incomplete checks and provider-mediated URLs do not establish employer application readiness. Blocked listing evidence imposes a source cooldown and blocked application evidence an observation cooldown.

Validation performed:

- [M3 fixtures](../../apps/api/src/modules/job_search/tests/test_remote_verification.py): final 60 passed, covering the four providers, conflicting geography, source-required links, verified same-opening matches, review candidates, unsupported/mismatched destinations, login gates, forms, employer expiry, stale checks, source disable, fallback and rollback protections.
- API Job Search and legacy Jobs regression: 261 passed, two existing skips and two network-dependent Greenhouse cases deselected. The final focused M3 run additionally rechecked the last form and ATS URL cases.
- Selected worker regression tests: 48 passed, with two existing library deprecation warnings. Offline database configuration and storage usage tests: five passed.
- [Disposable PostgreSQL rehearsals](../../apps/workers/tests/test_remote_feed_postgres.py): two passed, including migration from 0019 to 0020, empty rollback and re-upgrade, protected history, and two concurrent source checks resolving to one opening. An initial parallel rehearsal timed out during cluster initialization; retrying sequentially succeeded. Previous M2 staging migration and lease checks also passed in the retry.
- Ruff passed and Alembic has a single migration head, `0020_remote_feed_verification`. `git diff --check` reported no whitespace errors.

The configured remote development database was neither migrated nor inspected during M3. Revisions 0019 and 0020 were validated only on disposable databases. The implementation cannot be taken as live application-link verification; the prior live audit's provider gates and access failures remain unresolved. The normal provider registry, collection scheduler, catalog, matching and application workflows have no new remote-feed activation path. M4 requires separate approval and an identified deployment target.

## M4 implementation handoff

The controlled offline worker and operator catalog pilot covers Himalayas, Jobicy, Remote OK and We Work Remotely. All three environment flags default to false in the API and worker examples: `REMOTE_FEED_OFFLINE_PILOT_ENABLED`, `REMOTE_FEED_COLLECTION_ENABLED`, and `REMOTE_FEED_PUBLICATION_ENABLED`. The pilot requires an explicit offline flag with both live flags false. No release record or setting can activate the live paths in this implementation.

- [Worker tasks](../../apps/workers/src/hirest_workers/tasks/remote_feeds.py) register `dispatch_fixture_pilot` and `run_fixture_page` on the existing discovery queue and `verify_fixture` on the verification queue. Dispatch selects one due, explicitly supplied fixture according to source admission, configuration version, cooldown and checkpoint. Existing leases and version checks prevent stale or concurrent deliveries from advancing a checkpoint. There is no remote-feed Beat entry.
- [Fixture message contracts](../../apps/api/src/modules/job_search/discovery/remote_pilot.py) bound input sizes and bind collection and verification to the expected source and checkpoint or observation. The fixture transport uses mock responses and requires no external DNS.
- [Operator APIs](../../apps/api/src/modules/job_search/api/admin_routes.py) expose `GET /remote-feeds/status`, `POST /remote-feeds/{source_id}/offline-admission`, `GET /remote-feeds/pilot/jobs` and `GET /remote-feeds/pilot/jobs/{opening_id}` through existing trusted admin authorization and auditing. The [preview catalog](../../apps/api/src/modules/job_search/catalog/remote_feeds.py) includes only current, eligible, deduplicated, fixture-verified openings with source attribution and the source-specific application link. Results carry explicit fixture-only provenance. Candidate catalog, matching, applications and tracking have no new publication path.
- [Release assessment](../../apps/api/src/modules/job_search/discovery/remote_release.py) evaluates source-bound authorization, permitted use, target, worker artifact, migration, rollback and fresh authorized live verification evidence for review. Evidence can establish readiness for review only. No provider license or live Apply path was verified in M4.

Validation: 267 API Job Search and legacy Jobs tests passed (two existing skips and two live Greenhouse checks deselected). All four M4 API pilot tests passed again after adding the authorized detail and candidate exclusion assertions. Three worker pilot tests passed, including the memory-broker delivery rehearsal for all four providers, single-source dispatch, deduplication, and no canonical writes. The selected worker regression suite passed 48 tests with two existing dependency deprecation warnings. Five database configuration and usage tests passed. The worker wheel built offline and the packaged worker started on the discovery and verification queues with its remote tasks registered and disabled by default. Ruff passed on the M4 implementation and test files.

No new database migration is needed for the offline pilot. Revisions 0019 and 0020 remain pending on the real development target. A production deployment, live transport, authorized source-by-source collection, live application probes, candidate publication contract and operational release approval are outstanding. Keep all three flags false outside an isolated offline fixture rehearsal.

## Executive decision

| Provider | Collection feasibility | Candidate publication decision |
| --- | --- | --- |
| Himalayas | Official public search and cursor API. Optional free key. | Stage first. Required application links returned HTTP 403 in the sample. |
| Jobicy | Official public cursor API. Commercial key optional. | Stage first. Public links lead to Jobicy, commercial access can provide original employer URLs. Verify job-specific Apply paths individually. |
| Remote OK | Public JSON feed. | Stage first. Explicit region eligibility needs review and sampled Apply controls returned users to the provider listing. |
| We Work Remotely (WWR) | Official RSS feed. | Stage first. Sampled application controls required account registration. Publication needs an explicit product decision about provider-mediated links and verification. |

All four permit the documented public feed use subject to their published conditions. This audit did not establish employer-level publication readiness for any tested opening.

## Live inventory and sampling boundaries

The test used the official public endpoints without credentials. The bounded scan did not call the application database, persist canonical jobs, start workers, or submit applications.

| Provider | Provider-reported total | Observed distinct source IDs | Technical + adjacent under current HiristAI company title classifier | Explicit India or worldwide eligibility among classified roles | Regional India possible among classified roles | Traversal |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Himalayas | 124,244 overall, 7,598 for India + IST search | 160 | 24 | 24 | 0 | 8 India search pages plus one browse metadata request, incomplete |
| Jobicy | Not reported | 1,000 | 152 | 4 | 1 | 10 pages; cursor remained, incomplete |
| Remote OK | Not reported | 100 | 11 | 0 | 1 | Returned public feed consumed |
| WWR | Not reported | 99 | 31 | 25 | 0 | Returned RSS consumed; 100 entries, one repeated GUID |
| Total | Cannot sum global estimates with observed samples | 1,359 | 218 | 53 | 2 | Mixed coverage |

An additional broad title heuristic identified 116 India-relevant technical or adjacent leads (64 Himalayas, 14 Jobicy, 4 Remote OK and 34 WWR). This is intentionally exploratory and can include roles outside the approved taxonomy. Use the stricter repository classifier count of 55 (53 explicit, two regional) for planning. Regional APAC/Asia evidence is provisional. Explicit India or worldwide evidence also remains subject to contradictory description or employer-level restrictions. In the four feeds combined, the raw eligibility breakdown was 237 explicitly India/worldwide-compatible, 29 regionally possible, 981 geographically excluded, and 112 unknown. The source-level classification is a screening heuristic. The audit evaluated IST availability for Himalayas only. The Himalayas count is already India-filtered and cannot represent its entire feed.

Himalayas search totals are estimates and may be stale. Its public search endpoint uses 20 jobs per page; 7,598 reported India + IST matches imply about 380 pages at 20 each, potentially more on short pages. The 160-row sample cannot establish a population-wide technical ratio. Jobicy's available feed is a rolling seven-day publication window; it can exclude older still-active jobs. Remote OK and WWR counts refer to the returned feed snapshot, not their full commercial inventories or career databases.

### Deduplication

- 1,359 distinct provider-scoped IDs were observed after same-provider deduplication (one repeated WWR GUID removed).
- No shared normalized listing, supplied application or sampled final URL was found across the four providers.
- Ten company/title matches across the entire inventory were candidate duplicates. Several have conflicting geographies, including India versus UK and India versus Argentina, so a title match cannot establish the same opening.
- The broad India-compatible technical set had one candidate company/title match (Datadog Enterprise Sales Engineer, APAC versus WWR worldwide with Thailand company location). No same-requisition evidence established a merge. The 116 observations would be 115 if that pair were proved identical.
- The 55 strict title-taxonomy candidates had no cross-provider company/title match in this sample. Their 55 source identities are provisional distinct opportunities; full employer-requisition uniqueness and actual incremental volume over HiristAI's existing catalog are unverified.

### Application evidence

The first bounded probe pass fetched 40 supply URLs (up to 12 per source, all four broad India-possible Remote OK rows). A second pass inspected three job-specific listing pages and Apply controls for each of Jobicy, Remote OK and WWR. The public feed itself was successful for all four sources.

| Provider | URL probes | Listing evidence | Sampled Apply control |
| --- | ---: | --- | --- |
| Himalayas | 12 | All returned 403 | Required applicationLink unresolved, no additional checks after audit |
| Jobicy | 12 | 10 title matches; 2 reachable but unconfirmed | 3 controls point to an on-page application fragment; external employer destination unconfirmed |
| Remote OK | 4 | 4 title matches | 3 job-ID-specific /l/ routes resolved back to provider job pages |
| WWR | 12 | 12 title matches | 3 Apply controls require registration; their target returned 403 |

Only 26 of 40 initial probes had both HTTP 200 and title match. The other 12 were blocked and two had unconfirmed title matches. A reachable listing is insufficient to certify a complete application path. The sampled deeper controls did not confirm a direct, accessible employer application destination, so zero such paths were established by this research. The 40 probes include broad title matches; within the strict 55 role candidates, 16 were initially attempted, with nine title-matching pages, one reachable but unconfirmed, and six blocked. This is limited sampled link evidence. Remaining listings were not probed.

The research script continued its bounded probes after the first Himalayas 403 and repeated WWR registration-target requests. Production must stop on the first access-control response and use a durable cooldown. Do not repeat the audit's behavior. No bypass, login, or submission was attempted.

## Provider contracts and allowed routes

### Himalayas

- Browse: GET `https://himalayas.app/jobs/api?limit=20&cursor=...`.
- Search: GET `https://himalayas.app/jobs/api/search?country=IN&timezone=UTC%2B05%3A30&sort=recent&page=...`. Search includes worldwide matches and uses estimated total; deduplicate by `guid`. Prefer cursor browse for an authorized full traversal, or constrained India/IST search for a pilot.
- Provider ID: `guid`; preserve `applicationLink` byte-for-byte, including tracking parameters. Persist company slug/name, title, description/excerpt, employment type, salary min/max/currency/pay period, seniority, countries, UTC offsets, category and expiry.
- India acceptance requires explicit India or unrestricted country list and timezone allowance for +5.5 hours. Missing or conflicting evidence remains unknown. Treat expiry as explicit lifecycle evidence.
- Optional free API key; current documented allowance is 60 requests/minute and 10,000/day with key; lower anonymous limits. Cache for at least one hour and use hourly or less frequent scans.
- Source attribution must be visible. Do not replace the supplied Apply URL with an employer URL or redistribute to external boards/structured feeds. Keep API keys server-side. Block publication if the product cannot safely display the required link.
- Official source: https://himalayas.app/api and https://himalayas.app/terms

### Jobicy

- GET `https://jobicy.com/api/jobs?count=100`; pass the exact nextCursor, holding all effective filters/order constant. Query country/location taxonomies before introducing country filters. Cursor expiry is 24 hours.
- Provider ID: `id`; preserve public `url`, company, title, description/excerpt, geo and geo slugs, seniority, employment and category slugs, publication/expiry, salary, source attribution.
- Geography is structured but broad regional labels need further review; unambiguous India/worldwide evidence may be marked eligible after conflict checks. Use documented single-job or batch status endpoints to distinguish closure from falling out of the seven-day feed.
- Public access needs no key and requires original Jobicy attribution/link preservation. Commercial access, when authorized, can return original employer URL and costs USD 0.010 once per job with available direct application link; separate budget approval and cost controls before enabling.
- Start at most one sync per hour, sequential cursor pages within a sync. A few daily runs may suffice.
- Official source: https://github.com/Jobicy/remote-jobs-api

### Remote OK

- GET `https://remoteok.com/api` JSON, preserving the first non-job legal metadata record as terms evidence. Treat the public 100-record response as a rolling feed.
- Provider ID: `id` (not the legal record); preserve position, company, date, description, location, tags, salary range, listing and apply_url when supplied.
- Blank geographic location stays unknown. Explicit country/region restrictions must be stored verbatim. Asia is regional evidence only.
- Public access has no key. Respect feed-provided attribution/backlink instructions and avoid Remote OK logo without written permission. Do not infer direct employer application from the feed's apply_url when it is a listing URL or a provider route.
- Poll on a conservative 6-hour schedule, cache, and honor access restrictions. No closure from disappearance from the rolling feed.
- Official source: https://www.remoteok.com/faq

### We Work Remotely

- GET `https://weworkremotely.com/remote-jobs.rss`; category feeds are available if needed. Parse bounded XML with DTD/entity resolution disabled. Normalize GUID, title, company (only if identified), category, region, description, publication date, listing URL. Deduplicate across categories by GUID.
- Distinguish advertised worldwide region from company-office geography. Preserve uncertainty and contradictory restrictions. No assumption of India eligibility from the term remote.
- Public RSS usage is expressly allowed with linked source credit. No API key. Use a 6-hour conservative refresh initially.
- Official listing pages can require a WWR account. Treat signup/login destinations as blocked or provider-mediated rather than employer application links. Do not try to obtain content behind the access boundary. No closure from absence from RSS.
- Official source: https://weworkremotely.com/remote-job-rss-feed

## Current architecture fit and gaps

The existing provider protocol in `apps/api/src/modules/job_search/providers/contracts.py` returns `RawJobPosting` and `ProviderFetchResult`. It includes raw source/application URLs, metadata, completeness, observed IDs and errors. It lacks a typed source-specific application policy, eligibility proof, expiry, salary period and cursor checkpoint contract.

The generic path `discovery/ingestion.py::_upsert_job_from_raw` currently canonicalizes and can fall back to source URL when no apply_url exists, and deduplicates on active company/title/geography fingerprint. Those are unsuitable for these source-specific URLs without a dedicated policy. General availability checks in `verification/availability.py` treat successful listing HTTP status as verified; the remote feeds need separate application-path proof. Existing `catalog/queries.py::candidate_visible` uses verified status; the new source mappings must be admitted only via source-specific evidence and a configuration/version check. The JobSpy pilot is a useful pattern for staging, external-ID idempotency, continuation and trusted release decisions, but its board enums, tables, flags and verification routes bind it to JobSpy and five specific boards. These are different providers.

Reference checkout: Ever Jobs provider folders contain parsers, wire schemas, and test fixtures for all four. Career-ops' direct ATS fetchers and scheduling support company snapshots; retain their bounded transport and source-normalization ideas where applicable. No direct dependency on either reference checkout. Implement new Python adapters within HiristAI, with fixtures derived from documented response schemas. Preserve existing license boundaries.

## Proposed milestone sequence

### M1. Offline transport and normalization

Files: add `providers/remote_feeds.py` and focused provider modules under `apps/api/src/modules/job_search/providers/`; extend `providers/contracts.py` additively only if required; add `tests/test_remote_providers.py`; register adapter types in `providers/registry.py` under explicit remote-feed entries. No new live scheduler or source activation. Use existing `security.py::safe_http_get` with fixed HTTPS hosts and byte/deadline/redirect caps, connection-time address validation, response-schema checks, no external XML entities, 429 Retry-After and per-host 403 circuit breaker. Store IDs and raw provenance; do not place credentials in logs. Keep AI enrichment outside this milestone.

Acceptance: offline fixture coverage for each valid/invalid payload, duplicate ID, missing fields, oversized body, unexpected hosts/redirects, query and canonical URL preservation, cursor repetition, rate limits, and provider-specific region, salary and expiry values. Existing JobSpy and company provider regression suites pass.

### M2. Durable observations and checkpointing

Files: propose new `discovery/remote_execution.py`, additive database models in `packages/database/src/hiristai_database/` and a next-numbered migration (confirm migration heads before choosing revision); reusable database session and execution mechanics from `discovery/jobspy_execution.py` and `discovery/company_execution.py`. Keep four disabled source records with documented permissions, permitted fields, review date, source version, rate and link policy.

Persist observations keyed by (source_id, external_id), unique run/lease ownership, cursor checkpoints and page counts, per-source health and cooldown. Atomically commit a page and its next cursor. Complete an authoritative traversal only on a valid terminal response. Treat repeating/expired cursor, errors, partial results and feed absence as inconclusive. Stage jobs without creating canonical jobs, outbox records or recommendations until evidence passes. Rollback disables these sources and removes only new inactive staging data with explicit operator approval; existing source mappings and jobs remain intact.

Acceptance: migrations on dev and disposable Postgres, concurrent lease tests, crash/restart after checkpoint, duplicate retry and incomplete-run tests, scenario-based source disable and rollback.

### M3. Eligibility, deduplication and availability evidence

Files: `discovery/company_classification.py` reuse current role_category/assess_india rules and add provider-specific evidence helpers; new remote-feed verification module under `verification/`; `discovery/ingestion.py` and `catalog/queries.py` only via additive source-specific path. Review all consumers in `api/candidate_routes.py`, matching, application preparation and tracking to preserve existing jobs, API shape and downstream IDs.

Use explicit India country/timezone constraints, description contradictions, visa/work authorization signals and role category. Unknown geography remains an unknown observation; regional matches stay provisional. Preserve evidence per source instead of overwriting one source's restrictions with another's. Identify same opening via exact verified employer requisition or job-specific canonical employer URL and compatible geography. Company/title matches generate review candidates only. Preserve each mapping's source and link policy.

Record independent listing status and application status (missing, provider-mediated, confirmed application, blocked, expired, ambiguous). A 200 page or Apply text alone is insufficient. When permitted, validate each job-specific destination and redirect, with exact source-provided URL retained for the candidate. Do not follow account gates or invent an employer URL. Keep list/API detail and candidate visibility gated on fresh evidence. Expiry or explicit closed status closes that source, with verified same-opening fallback retained. Rolling-feed absence cannot close. Recheck published evidence within 24 hours; errors cause unavailability/cooldown without implying closure.

Acceptance: tests for cross-region duplicates, conflicting eligibility, provider-required URLs, expiry, blocked redirects, login pages, generic landing pages, stale checks and safe fallback. No job is marked verified from HTTP 200 alone.

### M4. Controlled worker and catalog pilot

Files: `apps/workers/src/hirest_workers/{config.py,celery_app.py,queues.py,tasks/jobs.py,tasks/scheduled.py}`, worker environment example, package/import tests and relevant deployment definitions; trusted admin configuration in `api/admin_routes.py`. Preserve the existing single Beat scheduler and discovery/verification queues. Add disabled collection and publication flags separately; no new public endpoint without contract review. Prevent ordinary general-source scans from accidentally selecting these staged providers.

Enable one provider at a time in authorized staging, using one leased execution per source. Start with Jobicy/Himalayas for documented APIs, then Remote OK/WWR. Limit page requests, link probes and total execution duration. Use server-side optional Himalayas key, Jobicy commercial credentials only after budget approval. Stagger schedules and enforce one Jobicy polling pass per hour maximum. Track source count, explicit India matches, unknowns, duplicates, genuine newly verified jobs, cooldowns, missing applications and publication rejection reasons independently.

Acceptance: release evidence under trusted identity, staged real-source pilot, scheduler/worker wheel/import smoke, bounded egress/security tests, no unintended canonical writes, zero duplicate publication events, attribution and allowed Apply URL visible in signed-in Jobs. Require release approval separately from implementation. If WWR or Remote OK only permit provider-mediated access in observed flows, obtain the product decision on whether to list provider-mediated opportunities with an explicit destination label or hold them pending proof. No unverified listing published as verified.

## Expected yield and next approval

The observed strict eligible/possible lead counts suggest Himalayas and WWR are promising but their sampled access paths require resolution; Jobicy provides structured geography, status and a documented commercial route. Remote OK is supplementary. There is no verified estimate of incremental production volume until full bounded traversal, identity resolution against the existing catalog and per-opening verification are complete. No application code, migrations or operational configuration were modified by this assessment.

The M5 handoff above records the approved development deployment, live public-feed collection and unverified candidate publication. Further production rollout and live application-path verification remain separate milestones.

