# HiristAI private beta product requirements

**Status** · Draft for product review and low-level design (LLD)  
**Baseline** · 24 November 2026, repository revision `a9062f5`  
**Audience** · Founder, engineers, and coding agents delivering the India-first private beta

## Product outcome

A candidate who finds a relevant opening should be able to answer three questions before applying. Where did this job come from? Why does it fit me? What exactly will the employer receive? Today the candidate has to check the listing, reconcile it with their resume, re-enter the same facts on an employer form, and remember which version they sent.

HiristAI brings those steps into one workflow. The candidate can inspect a sourced opening, correct their career facts, approve a tailored package, prepare a supported form, submit it personally, and later retrieve the job and documents associated with that application. The beta serves up to **100 active users**. Its product goal is to reduce repeat work while keeping claims truthful and submission history accurate.

### People and responsibilities

| Actor | What they need to accomplish | Decision they own |
|---|---|---|
| Candidate | Find suitable openings, reuse verified facts, review documents, and track outcomes | Which facts are accurate, which changes to approve, whether to submit, and when to delete their data |
| Founder/operator | Run permitted sources and recover failed scans, jobs, generations, and extension runs | Which providers and tested adapters to enable, when to pause or retry work |
| Employer or applicant tracking system (ATS) | Receive an application through its existing workflow | Form fields, access rules, submission controls, and available success evidence |

### Scope and authority

The beta covers company career pages, a personalized web experience, and a Chrome extension for explicitly supported forms. Supplemental providers require an access policy and a source-confidence policy. Native mobile, job-site credential storage, automatic final submission, access-control bypass, and blanket support for custom forms are outside beta scope. Billing and daily digests have no delivery gate in the approved beta plan.

Use this PRD for observable behavior, the architecture for ownership and dependencies, and the development plan for sequencing. Earlier README descriptions of headless submission and named job boards describe a broader vision. A provider name in repository prose grants no permission to integrate it. The numbered requirements below express the approved plan as acceptance scenarios. Proposed measures and unresolved decisions are identified separately. [Architecture](architecture.md) · [Approved development plan](development-plan.md)

## Implementation baseline

| Area | Evidence at the baseline | Consequence for LLD |
|---|---|---|
| Gateway | Express proxies configured service names under `/api/v1`, verifies Clerk sessions, issues internal JWTs, exposes public verification keys, forwards verified lifecycle webhooks, and provides health, readiness, request IDs, gateway errors, and per-IP limits. [Composition](../apps/api-gateway/src/app.ts) · [Routes](../apps/api-gateway/src/routes/gateway-routes.ts) · [Tests](../apps/api-gateway/src/server.test.ts) | Extend the existing gateway. Preserve its external paths and error envelope. The header policy replaces client authorization with an internal token. Use this behavior when reading the earlier API notes. [Header policy](../apps/api-gateway/src/proxy/header-policy.ts) · [API notes](api.md) |
| Core and workers | The core API, worker, and database directories contain placeholders. The gateway can send a verified Clerk delivery to core. [Core](../apps/api/) · [Workers](../apps/workers/) · [Database](../database/) · [Forwarder](../apps/api-gateway/src/proxy/core-webhook-forwarder.ts) | Core token verification, identity persistence, consent, ownership, migrations, durable tasks, and all seven domain modules need implementation. Routing a module name establishes reachability only once its upstream exists. |
| User surfaces and platform | Web and docs have starter screens. Shared UI and tooling exist. Shared service directories are placeholders. The tracked tree has no Chrome extension workspace or CI workflow. [Web entry](../apps/web/app/page.tsx) · [Docs entry](../apps/docs/app/page.tsx) · [Packages](../packages/) · [Shared services](../shared/) | Plan candidate screens and extension flows as new work. Establish contracts, delivery checks, private storage, observability, and worker operations alongside their first consumers. |

The gateway suite passed 14 tests across three files and its TypeScript check passed at this baseline. These checks exercise the gateway in isolation, including with test upstreams. End-to-end milestone acceptance still requires the core and product surfaces.

## Candidate journey

1. **Set up.** A candidate signs in, reviews consent, and enters role, location, work mode, and other preferences. They upload a resume, correct an extracted date, and confirm the facts HiristAI may reuse.
2. **Choose an opening.** The feed explains why a job appeared, lists a skill gap, and links to the original listing. The candidate can save it, dismiss it, or prepare an application.
3. **Approve the package.** The candidate previews a proposed resume and cover note against that job snapshot. They can reject a change or supply a missing fact. Approval fixes the versions the extension may use.
4. **Prepare and submit.** In their own browser session, the candidate starts the extension. It fills supported fields, leaves an unknown answer for the candidate, and stops at final review. The candidate decides whether to submit.
5. **Track the result.** If the candidate closes the form at review, the tracker shows preparation only. User confirmation or a supported success page records submission. The candidate can later open the original package, record an interview, and set a follow-up.

## Requirements and acceptance criteria

Each ID describes a capability and a result that a reviewer can observe. Milestone letters refer to the release gates below. Requirements apply to the owning module even when a user reaches it through another surface.

### Foundation · before milestone A

| ID | Required behavior | Acceptance example |
|---|---|---|
| FND-01 | Web and extension clients use the public gateway. Core verifies the signed internal identity and scope before serving private data. Keep domain logic in the owning module. | A valid session reaches an owner-scoped operation. A missing session receives a gateway authentication error. Core rejects a token with the wrong audience or scope. A failed request carries a correlation ID usable by support. |
| FND-02 | Support sign-in, verification, recovery or the selected identity-provider flow, session refresh, sign-out, and revocation. Synchronize Clerk user creation, update, and deletion. | A candidate can establish and end a session. A revoked session cannot start new private work. Replaying a verified lifecycle delivery produces one effective change. |
| FND-03 | Record terms, privacy, AI-processing, and notification choices with timestamp and policy version. Enforce ownership on profiles, files, matches, packages, history, worker tasks, and extension sessions. | With AI consent withheld, generation does not start. With notifications off, delivery is suppressed. Candidate B cannot open candidate A's package by ID. An operator can see its failed job reason with document contents excluded. |
| FND-04 | Accept an account deletion request and track cleanup across modules and private storage. Retain candidate documents and history until user deletion under the agreed retention policy. | Foundation can queue a test account for deletion. By milestone D the profile, source and generated files, matches, and application history are removed for that account. A retry or late worker task cannot restore them. |

### 1. Job Sources · milestone A

| ID | Required behavior | Acceptance example |
|---|---|---|
| SRC-01 | An operator enables a permitted direct-company career source with its access policy, rate limit, schedule, and health. Keep source configuration distinct from a candidate's target-company preference. | Adding a company to a target list alone cannot start a fetch. An enabled fixture source yields a traceable raw fetch and last-success time. A disabled or unapproved source receives no scheduled requests. |
| SRC-02 | Schedule two checks per weekday and one per weekend day within the provider's access limits. Record failures, retry within bounds, and surface repeated failures. | A simulated week schedules 12 checks for an enabled source whose policy permits that cadence. A rate-limited fetch respects the provider limit. An exhausted retry appears in the operator queue with source and correlation ID. |

### 2. Job Ingestion · milestone A

| ID | Required behavior | Acceptance example |
|---|---|---|
| JOB-01 | Publish searchable canonical postings with title, company, original and canonical URL, location, work mode, employment type, description snapshot, source confidence, and discovery time. Preserve posted date and salary when supplied. | Two scans of an unchanged opening give one posting and one material snapshot. A candidate can inspect the source. An absent salary remains unknown. A malformed record is available for operator review. |
| JOB-02 | Detect material changes cheaply before downstream AI work. Preserve revisions and mark expired or removed openings. | A changed description creates a new snapshot for the same job. Confirmed expiry removes the opening from active opportunities while its historical snapshot remains available to the application tracker. A failed fetch alone supplies no evidence of expiry. |

### 3. Candidate · milestone B

| ID | Required behavior | Acceptance example |
|---|---|---|
| CAN-01 | Candidates can create, edit, and delete contact details, experience, education, certifications, skills, work authorization, notice period, and salary expectations. Identify each fact as user-confirmed, resume-extracted, or missing. Show edit history and completeness guidance. | An extracted employment date is shown for review. Correcting and confirming it makes the corrected value available to downstream modules. A missing work-authorization answer stays unresolved until the candidate supplies it. |
| CAN-02 | Support saved preferences for role, location, experience, salary, work mode, job type, and skills. Candidates manage target companies and can inspect the rationale for recommended companies. | A candidate can change a work-mode preference, remove a target company, and see why another was recommended. A change relevant to matching triggers reevaluation for that candidate. |

### 4. Resumes · milestone B

| ID | Required behavior | Acceptance example |
|---|---|---|
| RES-01 | Validate and scan private uploads before extraction. Let the owner preview, correct, and confirm parsed facts before reuse. | A rejected file shows an actionable failure and never reaches generation. A successful parse displays extracted facts for review. Only approved facts can support a tailored claim. |
| RES-02 | Generate a job-specific resume change set and cover note against a particular job snapshot. Retain fact provenance, model version, and prompt/template version. Let the candidate inspect every change and approve or reject the draft. | If the job asks for a certification absent from approved facts, the draft cannot claim it. A grounding evaluation catches unsupported employers, titles, dates, qualifications, or skills. Failed grounding prevents package approval and identifies the item needing review. |
| RES-03 | Approval fixes the resume version, cover note, job reference, and provenance in an immutable package. Provide owner-scoped, short-lived access, export, and deletion. | A later profile correction or regeneration leaves the earlier approved package intact. Changing an approved document requires a new version and approval. A rejected draft cannot be handed to the extension. |

### 5. Matching · milestone B

| ID | Required behavior | Acceptance example |
|---|---|---|
| MAT-01 | Apply deterministic eligibility rules before semantic scoring. Return a paginated, ranked feed with match reasons, skill overlaps and gaps, source confidence, and a link to the relevant posting. | A job failing a configured hard constraint is excluded before any model call. For an eligible job, the candidate can see the supporting facts and a missing skill. Reprocessing identical candidate and job inputs causes no new scoring call. |
| MAT-02 | Candidates can filter, save, dismiss, or start preparing a match. Deliver high-confidence match notifications according to consent and preferences. Measure AI cost per active user. | Saving or dismissing persists across sessions for that owner. A material job or relevant profile change refreshes affected results. A disabled notification preference suppresses delivery even when a match qualifies. |

### 6. Application Assistant · milestone C

| ID | Required behavior | Acceptance example |
|---|---|---|
| AST-01 | Start or resume a short-lived, consented Chrome extension session with minimal site permissions. In the candidate's existing browser login, map approved facts and the selected package to tested fields, including file attachments and multi-step forms. | On each supported fixture the extension attaches the approved file, preserves progress across supported steps, and reaches final review. An expired session requires renewed authorization before reading private content. |
| AST-02 | Deliver adapters in order for Greenhouse, Lever, Workday, then explicitly tested custom forms. Show unsupported, needs-attention, or failed states with a reason. The candidate owns every final Submit click. | An unknown form stays untouched. An ambiguous high-impact question is left for the candidate. CAPTCHA, OTP, identity verification, or an assessment pauses automation. Closing the tab at final review records no submission. |

### 7. Applications · milestone D

| ID | Required behavior | Acceptance example |
|---|---|---|
| APP-01 | Link an application to its selected job snapshot and approved package. Record preparation separately from submission. Mark it applied only on explicit user confirmation or supported success-page evidence for that application. | A prepared form remains ready to submit. A user confirmation followed by a duplicate success signal produces one applied transition. The candidate can see the evidence type and retrieve the associated job and approved documents after the listing expires, subject to deletion. |
| APP-02 | Provide a filterable tracker, activity timeline, manual outcome updates, notes, and follow-up reminders with optional notifications. | The candidate can distinguish saved, preparing, ready to submit, needs attention, and applied. After submission, they can record shortlisted, interview, offer, rejected, or withdrawn and see dated changes. A reminder respects the owner's delivery preferences. |

## Operating and quality requirements

| ID | Constraint | What a release reviewer checks |
|---|---|---|
| OPS-01 | Keep HTTP work bounded. Run scans, parsing, matching, generation, exports, and notifications through workers. Apply idempotency to generation and application creation. | A retry after a timeout or concurrent delivery yields one logical result. Exhausted retries move to a review queue with a correlation ID. Candidates see pending, success, or actionable failure states. |
| OPS-02 | Keep documents encrypted and private. Exclude resumes, answers, credentials, tokens, and unnecessary personal data from logs and error reports. Audit sensitive actions. | Expired file access is denied. A reviewer follows a failed generation from request to worker using identifiers and sees no raw document text or credentials. |
| OPS-03 | Operate the 100-user beta with best-effort monitoring and next-business-day recovery. Monitor uptime, source health, queue depth, failures, and AI spend. Gate providers and expensive paths with feature flags and cost caps. | The operator can locate a failed task, pause an affected integration, and retry safely. A capped generation returns a visible outcome. Cheap change detection and eligibility checks run before paid work. |
| OPS-04 | Keep one modular backend, module-owned tables and migrations, and internal interfaces or events for cross-module access. Apply versioned contracts, validation, pagination, ownership checks, and rate limits at the appropriate boundary. | Each slice has contract and integration coverage for success, invalid input, unauthorized access, retries, and dependency failure. User surfaces cover loading, empty, unsupported, and failed states where applicable. |

## Delivery gates

| Gate | Demonstration required |
|---|---|
| Foundation | Deployable core, worker, and extension skeleton. CI checks builds, types, tests, and migrations. Observe a failed worker task and HTTP error. Exercise protected gateway routing, core identity verification, per-owner access, consent history, and deletion queuing. |
| A · Trusted job catalog | From a permitted scheduled scan, show a normalized opening with a source link. Replay it, change it, then expire it. Verify counts, snapshots, and source-failure diagnostics. |
| B · Personalized job intelligence | A signed-in candidate corrects an extracted fact, receives an explainable match, reviews a grounded change set, and exports the approved package. Demonstrate a rejected unsupported claim. |
| C · User-controlled preparation | With test accounts, prepare supported Greenhouse, Lever, and Workday forms up to final review. Demonstrate an unsupported form and an ambiguous question. Verify that the extension performs zero final submissions. |
| D · Closed-loop beta | Confirm a submission, update an outcome, retrieve the original materials, and complete account deletion. The founder can diagnose source, worker, AI, and extension failures from redacted evidence. |

Build in the approved order within these gates. Shared infrastructure needed for a gate belongs in that gate. For the module-owned events and their consumers, use the existing contracts in the [architecture](architecture.md) and the completion criteria in the [development plan](development-plan.md).

## Measuring beta outcomes

These are proposed measures for the founder to review. Collect a baseline before setting conversion or latency targets. Report counts with rates for this small cohort.

| Question | Measure |
|---|---|
| Do candidates reach a useful result? | Weekly count of new candidates who see their first explainable match, divided by new candidates who completed their profile and preferences that week. Also report elapsed time from profile completion to first match. |
| Are recommendations worth pursuing? | Distinct viewed matches subsequently saved or used to start preparation, divided by distinct viewed matches in the same cohort and observation window. Break out dismissals and empty feeds. |
| Does preparation reduce effort? | Median time from extension start to final review for successful runs, alongside completed, needs-attention, unsupported, and failed counts by adapter. Compare with a manual baseline collected from consenting beta participants. |
| Can the founder sustain the service? | Weekly AI spend per active candidate, duplicate scoring calls for unchanged inputs, scheduled checks completed, and age of unresolved failures. |

Trust checks are release criteria. The acceptance fixtures must produce zero unsupported factual claims in approved output, zero extension-triggered submissions, zero cross-owner document disclosures, and zero applied records without submission evidence. A passing fixture suite establishes those tested cases only.

## Decisions still needed

These decisions affect specific slices. Other LLD work can proceed using fixtures and configurable policies.

| Decision | Needed by | Unresolved detail |
|---|---|---|
| D1 · Source launch policy | First live source, A | Founder selects first permitted career URL, access evidence, scan timezone/windows, and repeated-failure threshold. |
| D2 · Catalog evidence | Ingestion LLD, A | Define confidence labels, duplicate identity across sources, material change fields, and evidence or grace period for expiry. |
| D3 · Consent and deletion | Identity LLD, foundation, then deletion gate D | Confirm policy versions, behavior on consent withdrawal, deletion completion window and backup retention, and what the tracker shows when a candidate deletes an attached package. |
| D4 · Upload and export | Resume LLD, B | Choose accepted file types, size limit, and export formats. Supply representative parse and grounding fixtures. |
| D5 · Relevance and costs | Matching and generation LLD, B | Decide hard versus soft preferences, handling of unknown salary or eligibility, notification threshold, evaluation set, and AI budget. |
| D6 · Supported form evidence | Extension and tracker LLD, C–D | Identify tested variants and success-page evidence per ATS, handling for a changed job or package mid-run, and how a candidate records manual edits on the employer form. |
| D7 · Measurement | Before cohort reporting | Define an active user, reporting window, minimum telemetry, acceptable response and queue latency, and how manual preparation time will be sampled. |

## Using this PRD for LLD and Codex tasks

Scope each task to one observable outcome. Cite its requirement IDs, milestone, owning module, upstream dependency, and applicable open decision. Link to the current implementation before proposing a new component. Keep requirement IDs stable when wording changes so tests and PRs remain traceable.

An LLD should name the actor and operation, inputs and validation, owned records, state transitions, public or internal contract, emitted or consumed events, and failure handling. Include privacy and ownership, retries or concurrency, user-visible results, and the tests that demonstrate the acceptance example. Record any proposed values for unresolved policies explicitly.

**First LLD task · Core identity boundary (part of FND-01 and FND-02).** The gateway already authenticates clients and forwards verified Clerk deliveries. Its receiver is the missing dependency for candidate-owned workflows. A coding agent can start with this brief:

> Draft the LLD for the core receiver in `apps/api`. Read FND-01, FND-02, the gateway signer, and the Clerk webhook forwarder. Specify how core verifies an internal user token, distinguishes a webhook delivery from a user request, and processes repeat deliveries of the same lifecycle event once. Describe the minimum owned identity and delivery records, transaction boundary, failure responses, and correlation with the gateway request ID. Show acceptance cases for a valid delivery, wrong audience or scope, duplicate delivery, and a retry after a write failure. Identify dependencies on core bootstrap and migrations. Keep account-deletion policy D3 open. Deliver the design and test plan for this slice.

Use the existing [internal signer](../apps/api-gateway/src/auth/internal-jwt-signer.ts), [webhook route](../apps/api-gateway/src/routes/clerk-webhook-route.ts), [core forwarder](../apps/api-gateway/src/proxy/core-webhook-forwarder.ts), and [repository conventions](context.md) as inputs. For subsequent tasks, replace the slice and evidence with the corresponding module requirement and milestone demonstration.
