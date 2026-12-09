## Finalized functional requirements

- Extend the existing canonical `job_search` module within HiristAI's modular monolithic architecture.
- Reuse the existing company registry and 24-company seed. Progressively expand to 50–100 validated companies.
- Implement hybrid company sourcing through curated companies and automated discovery from permitted sources, including YC-funded startups.
- Discover and monitor official employer career pages. Do not introduce direct YC Jobs ingestion in this scope.
- Collect company career-page openings once per rolling 24-hour interval for each eligible source using the existing Celery, Redis and single Beat scheduler. Stagger the first due times across the 24-hour window.
- Preserve the existing general-source schedules and provider integrations.
- Normalize and classify discovered postings. Persist only technical and approved adjacent roles from the new company-centric ingestion workflow.
- Support worldwide opportunities, including remote and relocation roles.
- Extract evidence-based India applicant eligibility as eligible, ineligible or unknown. Preserve source evidence and distinguish location, remote restrictions, work authorization, visa sponsorship and relocation support.
- Never fabricate eligibility or infer it solely from remote-work status. Unknown eligibility must not exclude an otherwise valid posting.
- Use deterministic classification and extraction first, with bounded AI-assisted fallback through the existing AI Gateway.
- Maintain stable job IDs, source provenance, deduplication, verification and job lifecycle management.
- Close missing source listings only after the configured number of complete authoritative absences, defaulting to three.
- Preserve existing APIs, database relationships, event contracts and downstream compatibility.
- Backend ingestion only. Job Matching, Job Application, resumes, recommendations and frontend development remain excluded.