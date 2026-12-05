# TASK-05 Open-Source Feasibility Audit

## Summary of Decisions

| Component | License | Stack Fit | Decision | Rationale |
| :--- | :--- | :--- | :--- | :--- |
| **Greenhouse Job Board API** | Public API | Python / `httpx` | **Adopt** | Official unauthenticated public JSON feed (`boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true`), clean provenance, zero scraping fragility. |
| **Lever Postings API** | Public API (MIT SDKs) | Python / `httpx` | **Adopt** | Official public JSON feed (`api.lever.co/v0/postings/{company}?mode=json`) with structured location, commitment, and lists. |
| **Ashby Job Postings API** | Public API | Python / `httpx` | **Adopt** | Official public JSON feed (`api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true`) with compensation and remote flags. |
| **`HTTPX`** | BSD-3-Clause | Python 3.12 | **Adopt** | Already in workspace; supports strict timeouts, redirect disabling/validation, and streaming size caps for SSRF safety. |
| **`RapidFuzz`** | MIT | Python 3.12 | **Adopt** | Fast C++/pure-Python fuzzy matching for cross-source company/title deduplication and skill alias normalization. |
| **`pgvector`** | PostgreSQL License | Postgres + SQLAlchemy | **Adopt (Postgres)** | In-database vector column without a separate vector DB; optional/nullable so SQLite unit tests remain fast. |
| **`python-jobspy` (`speedyapply/JobSpy`)** | MIT | Python 3.12 | **Adopt (Isolated Adapter)** | Broad job-board coverage (Indeed, LinkedIn, Glassdoor, ZipRecruiter, Google, Naukri, etc.). Isolated behind `JobSpyAdapter` with strict rate/budget limits; note `pandas`/`numpy` native DLLs may require Linux/Docker on WDAC-restricted Windows hosts. |
| **`strelov1/freehire`** | MIT | Go / Fiber / Meilisearch | **Pattern Reuse Only** | Reject Go/Meilisearch stack to preserve HiristAI's Python/FastAPI/PostgreSQL monolith. Reuse its `fetch -> normalize -> dedup -> upsert -> enrich -> serve` pipeline, deterministic dictionary normalization, and strict provenance rules. |
| **`ever-co/ever-jobs`** | MIT | TypeScript / NestJS | **Reject Runtime** | Stack mismatch with FastAPI core; no unique capability beyond our modular monolith. |
| **`Firecrawl`** | AGPL-3.0 / Paid SaaS | Optional HTTP adapter | **Defer / Disabled by Default** | Only for permitted career pages lacking structured APIs; requires paid key/self-host and AGPL review. Disabled by default. |
| **Apify VC Portfolio Scraper** | Paid SaaS | External Actor | **Defer / Disabled by Default** | Requires paid Apify token and actor permissions; disabled by default. |
| **`career-ops`, `ai-job-search`, `Jobs_Applier_AI_Agent`** | Various | Reference | **Out of Scope** | Deferred to subsequent personalization and application-submission tasks. |
