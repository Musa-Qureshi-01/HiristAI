# HiristAI Beta Architecture

**Status:** Approved planning baseline  
**Audience:** Product and engineering  
**Scope:** India-first private beta, up to 100 active job seekers

## 1. Architecture goals

HiristAI helps an individual job seeker discover suitable openings, tailor truthful application material, and prepare an application without taking away the final submission decision. The beta must be inexpensive to run, straightforward for one founder to operate, and safe with sensitive candidate data.

The architecture optimizes for these outcomes:

- A complete, observable path from a company career page to a user-submitted application.
- Direct company career pages as the primary job source, supplemented by vetted free platforms with a visible source-confidence label.
- A Chrome extension that fills supported application forms but never clicks the final Submit control.
- AI used only where it adds value: profile extraction, matching, tailoring, and ambiguous form-field assistance.
- Managed infrastructure and actionable alerts rather than a complex operations stack.

## 2. Scope boundaries

### Included in beta

- Responsive web app and Chrome extension.
- Resume/CV upload, structured candidate profile, saved filters, and target-company list.
- AI-recommended companies, job matching, and source-confidence labels.
- Career-page monitoring twice each weekday and once per weekend day.
- Tailored resume and cover-note drafts requiring user approval.
- Application tracking and notifications when an approved application is ready.
- Auto-fill for Greenhouse, Lever, Workday, and explicitly tested company-specific forms.

### Excluded from beta

- Native iOS or Android clients.
- Fully autonomous application submission.
- A promise to support every custom application form.
- Unapproved scraping, login bypasses, CAPTCHA bypasses, or integrations that violate a source's terms.
- A credential vault as a required beta feature. Users log in in their own browser by default.

## 3. Recommended system shape

Use the existing TypeScript monorepo as a TypeScript-first modular system. This minimizes context switching and operating overhead for the founder while allowing services to be separated later if load or reliability demands it.

```text
                         ┌──────────────────────────────────┐
                         │            Web app               │
                         │ Next.js: profile, jobs, review,  │
                         │ tracker, company preferences     │
                         └──────────────┬───────────────────┘
                                        │ HTTPS / session
                         ┌──────────────▼───────────────────┐
                         │       Application API layer      │
                         │ Next.js route handlers + domain  │
                         │ services + authorization         │
                         └───────┬───────────┬──────────────┘
                                 │           │
                 ┌───────────────▼───┐   ┌───▼────────────────┐
                 │ Managed Postgres   │   │ Object storage      │
                 │ users, jobs,      │   │ encrypted resumes & │
                 │ applications      │   │ generated documents │
                 └───────┬───────────┘   └─────────────────────┘
                         │
              ┌──────────▼──────────┐      ┌────────────────────┐
              │ Queue + scheduler   │─────▶│ Source adapters     │
              │ retryable background│      │ careers pages and   │
              │ work                │      │ permitted platforms │
              └───────┬─────────────┘      └────────────────────┘
                      │
          ┌───────────▼───────────┐       ┌─────────────────────┐
          │ AI orchestration       │       │ Notifications       │
          │ structured outputs,    │──────▶│ email + web push    │
          │ budget and evaluation  │       └─────────────────────┘
          └───────────┬───────────┘
                      │
          ┌───────────▼───────────────────────────────────────┐
          │ Chrome extension                                   │
          │ reads active job page; opens/fills supported form; │
          │ displays completion state; user clicks Submit      │
          └───────────────────────────────────────────────────┘
```

### Component responsibilities

**Web app (`apps/web`)**

- Candidate onboarding, profile, target companies, filters, jobs feed, material review, tracker, and account deletion.
- Communicates only with authenticated API endpoints; never handles third-party job-site passwords.

**Application API and domain services**

- Owns user authorization, validation, job deduplication, application state transitions, notifications, usage limits, and audit events.
- Starts background work through a queue; request handlers do not crawl pages or wait on long AI calls.

**Background worker and scheduler**

- Runs source checks on the agreed cadence, respects per-source policies, compares content hashes, extracts jobs, and enqueues matching.
- Retries transient work with bounded attempts and sends failures to an operator-visible dead-letter view.

**AI orchestration layer**

- Converts resumes into structured facts, scores fit against job requirements, drafts tailored content, and answers form questions from approved profile facts.
- Uses structured outputs and provenance links. It must refuse to invent qualifications, jobs, dates, credentials, or answers that cannot be supported by user data.
- Enforces per-user and global budget caps before model calls. New or changed job content is the only trigger for automatic matching work.

**Chrome extension**

- Receives the user-approved candidate profile and application package through authenticated, short-lived access.
- Contains adapters for Greenhouse, Lever, Workday, and each tested custom form. An adapter maps known fields deterministically; an assisted mode proposes answers for unknown fields.
- Stops at the final submit action. It never bypasses CAPTCHA, one-time-password, identity checks, assessments, or employer restrictions.

## 4. Core user and data flows

### 4.1 Discovery and matching

1. The scheduler selects companies and permitted sources due for checking.
2. A source adapter fetches the page or feed, records the fetch result, and calculates a normalized content hash.
3. Only new or materially changed postings are parsed, deduplicated, and stored.
4. Rules filter on location, experience, salary, work mode, skills, and job type before an AI match score is requested.
5. The feed shows match score, source confidence, original source URL, discovery time, and why the role matched.
6. The user saves, dismisses, or starts preparing an application.

### 4.2 Material approval and application preparation

1. A user chooses a job and requests a tailored package.
2. AI creates a change-set against the source resume plus a cover-note draft; every generated claim is traceable to candidate profile facts or source resume text.
3. The user reviews and approves the exact resume version and cover note.
4. The application package becomes immutable and is linked to the job and its source snapshot.
5. The extension opens the job application in the user's browser, where the user is already logged in, and fills supported fields.
6. The extension notifies the user that preparation is complete and waits for the user's final Submit click.
7. The extension records a completion signal; the tracker marks the application as submitted only after a user confirmation or detectable success page.

### 4.3 Failure flow

1. Every scheduled fetch, AI task, and extension run has a correlation ID and structured event log.
2. Retryable errors use exponential backoff and a bounded retry count.
3. Repeated failures are moved to a review queue and alert the operator through managed error tracking and uptime/task monitors.
4. Users see a clear state: `ready`, `needs attention`, `unsupported`, `failed`, or `submitted`; silent failures are prohibited.

## 5. Data model

The schema should begin with these bounded aggregates:

- `User` and `AccountSettings`: identity, notification preferences, privacy consent, deletion status, and usage limits.
- `CandidateProfile`: normalized, user-editable facts for contact details, work history, education, skills, preferences, notice period, and salary expectations.
- `ResumeAsset` and `ResumeVersion`: encrypted source file metadata, extracted text, generated output, approval status, and provenance.
- `Company` and `CompanySource`: user-selected or recommended companies; careers URLs, source policies, health state, and fetch cadence.
- `JobPosting` and `JobSnapshot`: normalized vacancy, source URL, company, timestamps, confidence, raw-source reference, hash, and change history.
- `Match`: user-to-job score, rule filters passed, explanatory reasons, and model/version metadata.
- `ApplicationPackage`: a user-approved resume version, cover note, saved question answers, and package status.
- `Application`: target job, package, extension run reference, lifecycle status, user confirmation, and timestamps.
- `AutomationRun` and `AuditEvent`: adapter name/version, correlation ID, result, field-level non-sensitive diagnostics, and failure reason.

Keep raw resume files and generated documents in private object storage. Keep only object identifiers, metadata, and access policy references in Postgres. Encrypt data in transit and at rest, scope all queries by authenticated user, and make deletion an asynchronous, auditable workflow that removes storage objects and derived records.

## 6. Trust, safety, and compliance controls

- The user makes the final application submission and retains control over each tailored document.
- Show source provenance and confidence; never label a third-party listing as employer-verified unless the evidence supports it.
- Maintain a source registry containing access method, allowed cadence, terms review date, failure policy, and owner.
- Do not store job-site credentials in the initial beta. If a later opt-in vault is approved, require encryption-key separation, access logging, secrets rotation, a threat model, and an external security review before enabling it.
- Never send candidate resumes or job data to an AI provider without a documented data-processing review and user-facing disclosure.
- Redact secrets, credentials, and unnecessary personal data from logs and error reports.
- Provide account and data deletion, including deletion of generated documents and derived profile data.

## 7. Operational design

Use managed Postgres, managed object storage, managed queue/scheduler, transactional email/web push, error tracking, and uptime/task monitoring. Start with one deployable API/web application and one worker deployment. Scale workers independently only when crawl or AI queues show sustained lag.

The beta service objective is best-effort availability with monitored failures and next-business-day recovery. Publish internal runbooks for source outage, queue backlog, failed AI generation, extension adapter regression, and user data deletion.

## 8. Architecture decisions

### ADR-001: Build a vertical slice before broad coverage

**Decision:** Ship discovery, matching, tailoring, auto-fill, and user submit as one narrow end-to-end path before adding source or form breadth.  
**Alternatives considered:** Discovery-first; automation-first.  
**Why:** It validates the product's core promise with the lowest scope and operating risk.

### ADR-002: Use a TypeScript-first modular monorepo for beta

**Decision:** Extend the existing Next.js/Turborepo foundation with TypeScript domain services, a worker, and a Chrome extension.  
**Alternatives considered:** Split FastAPI/Celery backend from day one; independent microservices.  
**Why:** A single language and deployable shape reduces founder maintenance. Clear module boundaries preserve a future migration path.

### ADR-003: Company career pages are the primary source

**Decision:** Monitor user-selected and recommended company career pages first; add only permitted supplemental platforms with confidence labels.  
**Alternatives considered:** Depend on one major job board; aggregate every available listing immediately.  
**Why:** It prioritizes source trust and control while reducing dependency on a single third party.

### ADR-004: Human approval gates are mandatory

**Decision:** Require approval of tailored material and the final application submission.  
**Alternatives considered:** Fully autonomous submission.  
**Why:** It protects user agency, limits incorrect applications, and reduces compliance risk.

### ADR-005: Direct browser login is the beta default

**Decision:** The extension uses the user's existing authenticated browser session; credential storage is deferred.  
**Alternatives considered:** Store encrypted job-site passwords from day one.  
**Why:** It removes the largest secrets-management risk while retaining the core auto-fill experience.

### ADR-006: AI runs only after deterministic filtering and change detection

**Decision:** Use rules and content hashes before LLM calls, structured outputs during calls, and usage caps around calls.  
**Alternatives considered:** Re-process every listing for every user on every scan.  
**Why:** This protects quality, latency, and beta operating costs.
