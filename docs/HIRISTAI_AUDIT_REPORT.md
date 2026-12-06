# HiristAI Codebase Audit

**Date:** 2026-12-07  
**Scope:** Current working tree, including staged, unstaged, and untracked application code in the repository. Findings are prioritized by severity and exploitability. No code was changed.

## Findings

### High

#### [Potential] DNS rebinding can bypass outbound URL checks and reach private services

- **Location:** `apps/api/src/modules/job_search/security.py:91-97`; also `packages/browser-automation/src/hirest_browser/execution_policy.py:48-62`
- **Root cause:** The code resolves and validates a hostname, then gives the original hostname to HTTPX or Chromium, which performs a separate DNS lookup at connection time. The checked address is not pinned to the connection.
- **Impact:** A posting URL on an attacker-controlled domain can resolve to a public IP during validation and a private or metadata IP during the subsequent request. This could expose internal HTTP services from the API or browser worker. **Potential vulnerability:** exploitation depends on control of a rebinding domain and resolver/network behavior; no live exploit was run.
- **Recommended fix:** Resolve once, reject every non-public result, and bind the outbound connection to the checked address while preserving TLS hostname verification and the HTTP Host header. Apply equivalent egress restrictions at the network/container layer.

### Medium

#### Reject untrusted application URLs before exposing them as links

- **Location:** `apps/api/src/modules/job_search/discovery/ingestion.py:83-85`; `apps/web/components/job-discovery.tsx:90-91,128`
- **Root cause:** The posting URL is validated, but the provider-supplied `apply_url` is only canonicalized and persisted. The candidate UI uses that value as an external link.
- **Impact:** Compromised or malicious listing data can send candidates to arbitrary schemes or deceptive destinations. This is a confirmed validation gap; browser script execution was not verified and is not claimed.
- **Recommended fix:** Accept only absolute HTTP(S) application URLs without embedded credentials; reject malformed values and display a safe fallback. Consider a visible destination hostname before navigation.

#### Do not label newly ingested jobs as verified before checking availability

- **Location:** `apps/api/src/modules/job_search/discovery/ingestion.py:196-197`
- **Root cause:** New jobs are written with `verification_status="verified"` and `last_verified_at=now` although this path only validates the URL format/DNS; it does not request the posting or confirm it is live.
- **Impact:** Candidates can be shown a false verification claim and stale or unavailable listings may appear trustworthy.
- **Recommended fix:** Create records as unverified with no verification timestamp, then mark them verified only after a successful availability check.

#### Do not report submission success from generic page text alone

- **Location:** `packages/browser-automation/src/hirest_browser/agent/result_verifier.py:199,216`
- **Root cause:** The verifier treats generic phrases such as “thank you” or “confirmation” anywhere in the page body as success evidence. It can accept unchanged page text and returns success when no LLM verifier is configured.
- **Impact:** A form that did not submit can be recorded as submitted, creating false receipts and misleading application status.
- **Recommended fix:** Require new, post-click evidence tied to the form submission (for example a changed confirmation state or receipt identifier), compare against pre-click content, and retain an uncertain result when evidence is ambiguous.

#### Bound job-search query cost and result offsets

- **Location:** `apps/api/src/modules/job_search/catalog/queries.py:33,52-57,76,94`; `apps/api/src/modules/job_search/api/candidate_routes.py:66-67`
- **Root cause:** Search runs contains-style `ILIKE` filters, including against full descriptions, and counts the full filtered result set. The result query loads full `Job` ORM rows even though the response uses only summary fields. `page` has no upper bound, so clients can request arbitrarily large offsets.
- **Impact:** Authenticated callers can trigger repeated full-catalog scans, unnecessary description/intelligence reads, expensive counts, and deep-offset scans. This can drive database latency and resource usage as the catalog grows.
- **Recommended fix:** Escape wildcard characters, use indexed full-text/trigram search, select only summary columns, cap or replace offsets with keyset pagination, and add database statement timeouts and per-user limits.

#### Provide a token path for job-administration routes

- **Location:** `apps/api-gateway/src/auth/internal-jwt-signer.ts:42-50`; `apps/api/src/modules/job_search/api/admin_routes.py:24-28`
- **Root cause:** The gateway's user-token signer emits only the `user:request` scope. The service-token signer is used for the Clerk webhook scope. The admin dependency requires an `admin`/`operator` role or `admin:jobs` scope, and no route or signer path in the repository issues either claim.
- **Impact:** The mounted source-management, discovery, and verification endpoints reject every token the gateway can currently mint, so those administrative APIs are unusable through the implemented gateway flow.
- **Recommended fix:** Add a separate, explicitly authorized admin identity/scope issuance flow, restrict it to trusted administrators, and add an end-to-end authorization test for allowed and denied callers.

#### Enforce the configured per-source request rate

- **Location:** `apps/api/src/modules/job_search/discovery/ingestion.py:237-272`; configured field: `packages/database/src/hiristai_database/job_models.py:54`
- **Root cause:** `run_source_discovery` calls the provider directly and never reads `source.rate_limit_rpm`; the field is accepted and stored but has no enforcement in the ingestion path.
- **Impact:** Repeated source runs can exceed the operator-configured rate, causing provider throttling, blocked source accounts, and unstable ingestion. The administrative API is currently unreachable through gateway-minted claims (finding above), but direct task/maintenance invocation remains possible.
- **Recommended fix:** Enforce a shared per-source limiter across worker and API processes, and make it atomic/distributed so replicas cannot exceed the configured rate collectively.

## Additional review notes

- **Credentials:** No obvious live credentials were found in the tracked files surfaced by the source/configuration scan. Tracked environment files are examples. This was not a secret-history scan; rotate any credential previously committed or shared outside the repository.
- **Authentication and tenant isolation:** Candidate routes consistently derive the candidate identity from a verified internal JWT and pass that identity into profile/application/resume service methods. No cross-user object access issue was confirmed in the reviewed paths.
- **AI and prompt injection:** Prompt templates and browser-agent instructions mark job/page text as untrusted; the browser tool set also constrains approved field values and separates form completion from the submit tool. No prompt-injection bypass was confirmed. Model compliance and malicious ATS behavior remain residual risks; no adversarial evaluation was run.
- **Dependencies:** Node and Python lockfiles are present. No live package-advisory scan was run, so current CVE exposure is unverified.
- **Verification limits:** Tests, builds, deployment configuration, live provider behavior, production network egress policy, storage bucket policy, and LLM-provider data-retention settings were not exercised or independently verified.

