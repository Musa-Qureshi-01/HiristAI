# Career-page pilot

The first company-career collection pilot covers four approved official pages:

| Company | Official career page | Collection state |
| --- | --- | --- |
| Infosys | https://www.infosys.com/careers/ | Configure and validate |
| Zoho | https://careers.zohocorp.com/jobs/careers | Configure and validate |
| Oracle | https://www.oracle.com/in/careers/opportunities/engineering-development/ | Configure and validate |
| Flipkart | https://www.flipkartcareers.com/jobslist | Configure and validate |

The earlier HCLTech record must not use the Infosys URL. Direct YC Jobs ingestion is outside this pilot.

## Pilot policy

- Candidate catalog reads expose active jobs only after `verification_status=verified`.
- Deterministic ATS, HTTP, XHR, JSON-LD and HTML strategies run first.
- Read-only browser extraction may run when a validated source configuration requires it.
- AI recovery remains disabled: `JOB_SEARCH_COMPANY_AI_ENABLED=false`.
- Company dispatch and collection remain disabled until the target database, Redis, worker queues, permissions and source evidence pass the release checks.

## Source onboarding

For each company, an operator must save the official domain and career URL in the admin company directory, provide an auditable domain reference and collection permission reference, verify the source, then enable the validated source. Generic pages also require a reviewed declarative extraction configuration; the verifier must prove the configured strategy before activation.
