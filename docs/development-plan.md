# HiristAI Development Plan

**Status:** Approved planning baseline  
**Product:** India-first autonomous job-application copilot  
**Initial release:** Private beta for up to 100 active individual job seekers

## Product outcome

HiristAI will reduce the work required to apply for relevant jobs without removing user control. It will find suitable openings from company career pages and vetted supplemental sources, help the user tailor truthful application materials, auto-fill supported applications in Chrome, and stop for the user's final Submit click.

The beta succeeds when users can reliably prepare and submit a meaningful number of high-quality applications with little repetitive work. It is not a fully autonomous job-submission bot.

## Principles

- **Trust before volume.** Show source, confidence, and original link for every job.
- **User control at consequential steps.** Approval is required for tailored material and submission.
- **Truthful AI.** Generated content may reframe user-provided experience but must not invent it.
- **Cost-aware automation.** Detect change cheaply; run AI only on new or changed jobs that pass deterministic filters.
- **Narrow compatibility first.** Label unsupported forms instead of promising universal auto-fill.
- **Founder-operable by default.** Prefer managed services, visible failures, and small runbooks.

## Delivery approach

The beta follows a vertical-slice approach. Each phase leaves behind a demonstrable user outcome and production-quality telemetry, rather than building isolated technical layers for months.

```text
Foundation → Candidate profile → Trusted discovery → Tailored package
     → Extension auto-fill → Private-beta hardening → Measured expansion
```

## Phase 0 — Product and operational foundation

**Goal:** Establish decision records, legal boundaries, delivery environments, and measurable beta success criteria before handling real user data.

**Work**

- Create a source registry for each career site or supplemental source: access method, terms review, allowed cadence, contact/owner, and fallback behavior.
- Select managed services for authentication, Postgres, object storage, queue/scheduler, email/web push, error tracking, and uptime monitoring.
- Define the event taxonomy and product metrics: source fetch success, new jobs found, match quality, tailoring approval rate, fill completion rate, submit confirmation rate, queue age, AI cost, and user-reported defects.
- Establish data retention, deletion, AI-provider data processing, and incident-response policies.
- Create development, staging, and production environments with secret management and least-privilege access.

**Exit criteria**

- Architecture decision records are approved.
- Each initial source has an approved, documented access approach.
- A test account can be created and its data deleted end-to-end in a non-production environment.
- Alerts reach the founder for an uptime failure, queue failure, and unhandled application error.

## Phase 1 — Candidate identity, profile, and document foundation

**Goal:** A user can securely create a searchable application profile from a resume and explicit preferences.

**Work**

- Implement authentication, account settings, consent, notification preferences, and self-service deletion request.
- Build onboarding for resume/CV upload plus role, location, experience, salary, work mode, job type, and skills preferences.
- Extract resume text into a reviewable structured profile; require user correction/approval of extracted facts.
- Store source documents privately and implement versioned resume assets.
- Build target-company list management and an initial AI-recommended-company workflow with transparent rationale.
- Add baseline audit events and user-scoped authorization tests.

**Exit criteria**

- A user can complete onboarding and edit every extracted profile fact.
- Uploaded and generated files are inaccessible without the owning user's authorization.
- Account deletion removes test data and storage artifacts according to the policy.
- The system can produce a structured candidate profile without inventing facts.

## Phase 2 — Trusted job discovery and matching

**Goal:** Users receive a small, trustworthy feed of relevant open roles.

**Work**

- Implement `Company`, `CompanySource`, `JobPosting`, `JobSnapshot`, and deduplication models.
- Build source adapters for a small approved set of company careers pages and an adapter contract that isolates site-specific logic.
- Schedule scans twice daily on weekdays and once daily on weekends; use content hashes and conditional requests where supported.
- Add deterministic filters before matching: location, work mode, experience, salary, role keywords, and job type.
- Add AI match scoring and a plain-language explanation only for filtered-in, new, or changed jobs.
- Display source, confidence label, discovery date, original URL, match reasons, and unsupported/expired state.
- Add email and web-push notifications for high-confidence matching jobs, with per-user frequency controls.

**Exit criteria**

- The scheduler completes the agreed cadence without duplicate notifications.
- New and changed jobs are processed; unchanged content does not consume matching-model budget.
- Users can save, dismiss, and open a matching job from the feed.
- Source or parser failures appear in the operator queue and alerting system.

## Phase 3 — Tailored materials with approval

**Goal:** Users can create a truthful, job-specific application package and explicitly approve it.

**Work**

- Create a job snapshot and immutable application-package workflow.
- Generate a tailored resume change-set and cover note from approved profile facts and the job description.
- Show a clear comparison of source resume versus proposed version, along with rationale for each material change.
- Block unsupported claims, missing information, and low-confidence answers; ask the user to supply or approve them.
- Export approved resume versions in the formats supported by the first extension adapters.
- Save the approved package and its provenance in the application tracker.

**Exit criteria**

- A user can accept, edit, or reject each generated change before approval.
- Generated outputs pass a fact-grounding evaluation suite and manual review sample.
- An approved package can be retrieved by the extension using short-lived, user-authorized access.

## Phase 4 — Chrome extension and supported form auto-fill

**Goal:** The extension prepares a real supported application without submitting it.

**Work**

- Create the Chrome extension with secure authentication, side-panel/popup user interface, and permission-minimized content scripts.
- Implement a common form-adapter interface and build adapters in this sequence: Greenhouse, Lever, Workday, then explicitly tested custom company forms.
- Fill deterministic fields from the approved package: contact details, work history, education, work authorization, notice period, salary, resume attachment, and cover note.
- Add a review state for ambiguous questions and unsupported form controls. Never guess at eligibility, demographic, legal, assessment, CAPTCHA, or identity-verification responses.
- Detect multi-page forms, surface progress, log non-sensitive diagnostics, and send an in-app notification when the application is ready.
- Stop before final Submit. After user action, detect a success page where possible and ask for manual confirmation otherwise.

**Exit criteria**

- Test accounts complete supported Greenhouse, Lever, and Workday flows without the extension pressing Submit.
- The extension fails visibly and safely for unsupported forms.
- A submitted application is tracked only after explicit user confirmation or verified success detection.
- Adapter regression tests cover representative forms and field mappings.

## Phase 5 — Private beta hardening and launch

**Goal:** Safely onboard a small group and learn from actual use.

**Work**

- Invite a controlled cohort and provide feedback, support, and issue-reporting workflows.
- Add rate limits, per-user AI budget caps, global budget alerts, and graceful quota messaging.
- Build founder dashboards for source health, queue age, task failures, AI cost, extension outcomes, and user funnel conversion.
- Conduct threat modeling for document access, extension tokens, AI data sharing, and any planned credential-vault work.
- Run end-to-end tests against staging fixtures and permitted test applications; perform accessibility and privacy reviews.
- Publish user-facing product limitations, supported-platform list, privacy policy, and data-deletion instructions.

**Exit criteria**

- Monitoring covers web availability, worker health, queue backlog, source adapter failure, and AI-provider failure.
- An operator can diagnose a failed job fetch, tailoring task, and extension run using correlation IDs.
- The beta has a documented support and next-business-day recovery runbook.
- Pilot users complete the core flow and feedback is triaged weekly.

## Post-beta expansion sequence

Only expand after the vertical slice meets its reliability and user-effort goals.

1. Improve adapter quality and add additional company form patterns.
2. Add permitted, high-quality supplemental India-focused sources with clearly differentiated confidence.
3. Improve company recommendations, match explanations, and digest controls.
4. Add application-status enrichment and interview-preparation workflows.
5. Assess an opt-in credential vault only after the required security controls and review are complete.
6. Prepare localization, source policy, compliance, and support changes for global expansion.

## Quality strategy

- **Unit tests:** Matching rules, permissions, source normalization, deduplication, state transitions, budget controls, and adapter field maps.
- **Integration tests:** Authenticated API, storage authorization, queue processing, notifications, and deletion workflow.
- **Extension tests:** Fixture-based DOM tests per supported platform plus browser end-to-end tests against permitted test forms.
- **AI evaluations:** Grounded-fact checks, prohibited-claim checks, structured-output validity, match ranking comparisons, and sampled human review.
- **Operational tests:** Synthetic source failures, queue delays, provider outages, and alert-routing checks.

## Beta metrics and review cadence

Review these weekly during private beta:

- Median time from a source detecting a job to it appearing in a matched user's feed.
- Percentage of source scans completed successfully and percentage of source adapters in degraded state.
- Match save rate and dismissal rate, segmented by source and confidence label.
- Tailored-package approval rate and edit/rejection reasons.
- Auto-fill completion rate by application platform and unsupported-form rate.
- User-confirmed submission count per active user.
- AI cost per active user and per approved application package.
- Unhandled-error count, retry exhaustion count, and recovery time.

Set numerical targets only after baseline telemetry from an internal dogfood period; premature targets would create false precision.

## Key risks and responses

**Source access or terms change**  
Keep sources behind adapters, maintain the source registry, respect policies, and degrade visibly instead of bypassing restrictions.

**Form changes break auto-fill**  
Version adapters, run fixture and browser regression tests, use feature flags, and route unknown forms to a safe manual path.

**Incorrect or fabricated AI output**  
Ground all generations in approved candidate facts, show changes for review, block unsupported answers, and maintain an evaluation set.

**Unexpected model or crawl costs**  
Use rule filtering, change detection, batching, model routing, per-user/global caps, and cost alerts.

**Sensitive-data exposure**  
Use private storage, scoped access, short-lived extension tokens, redacted logs, deletion workflows, and direct browser login in beta.

**Founder support overload**  
Limit initial sources and forms, make failure states legible, prioritize self-service fixes, and use a weekly support/triage cadence.

## Decision log

1. **Individual job seekers are the initial audience.** Recruiter and coach workflows are deferred.
2. **India is the initial market.** Global expansion begins after the MVP learns from beta users.
3. **Company career pages are the primary source.** User target-company lists and AI-recommended companies define the discovery universe.
4. **Supplemental sources remain visible with confidence labels.** They are not treated as employer-verified without evidence.
5. **Onboarding combines resume upload with explicit job preferences.** These inputs power saved filters and matching.
6. **Tailored resumes and cover notes require approval.** AI drafts are proposals, not automatic submissions.
7. **The Chrome extension prepares but does not submit applications.** The user makes the final Submit click.
8. **Greenhouse, Lever, Workday, and selected custom forms are beta targets.** Unsupported forms are labeled clearly.
9. **Monitoring follows a cost-aware cadence.** Source checks occur twice on weekdays and once per weekend day; AI runs only for new or changed roles.
10. **The beta targets up to 100 active users.** It is best-effort, monitored, and recoverable by the next business day.
11. **Responsive web plus Chrome extension is the beta surface.** Native mobile is out of scope.
12. **Direct browser login is the beta default.** Credential storage is postponed until its security cost is justified and independently reviewed.
