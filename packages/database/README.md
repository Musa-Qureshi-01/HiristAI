# HiristAI database

Core uses this Python package for PostgreSQL, Alembic and Neon Object Storage. Install dependencies with uv. The npm workspace exposes the same tasks to Turborepo.

## Configure a Neon branch

Use a development branch for setup. Set `DATABASE_URL` to the pooled TLS connection URL for the runtime role and `DATABASE_URL_UNPOOLED` to the direct TLS URL for the migration role. Both URLs should identify the same database. Set `NEON_BRANCH_ID` for usage reports. Keep the Neon management API key in the operator environment.

Set the branch's `AWS_ENDPOINT_URL_S3`, `AWS_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and `RESUME_BUCKET` in the Core environment. Use the existing private `resume` bucket after confirming its exact name and branch in Neon Console. Before changing bucket or endpoint, check every active upload key with a signed `HeadObject` on the destination. Get the keys by joining `candidate_profiles.resume_id` to `candidate_uploads.id` and using `profiles/{profile_id}/{upload_id}`. Resolve any missing keys before cutover. [Neon bucket management](https://neon.com/docs/storage/buckets) · [Storage credentials](https://neon.com/docs/storage/authentication)

From the repository root, apply migrations explicitly with the intended environment file.

```sh
uv run --project packages/database --locked --env-file apps/api/.env alembic -c packages/database/alembic.ini upgrade head
```

Apply through `0003_upload_write_claim` before starting the updated Core or workers. Create dedicated login roles outside administrative roles. Run the following as the migration owner, replacing the role names with the Core and worker login roles. Grant both CONNECT on the application database and keep CREATE privileges with the migration role.

```sql
GRANT USAGE ON SCHEMA public TO hiristai_runtime;
GRANT SELECT, INSERT, UPDATE ON public.candidate_profiles TO hiristai_runtime;
GRANT SELECT, INSERT, DELETE ON public.candidate_uploads TO hiristai_runtime;
GRANT UPDATE (write_token, write_expires_at) ON public.candidate_uploads TO hiristai_runtime;
GRANT SELECT, INSERT ON public.resume_parses TO hiristai_runtime;
GRANT SELECT ON public.alembic_version TO hiristai_runtime;

GRANT USAGE ON SCHEMA public TO hiristai_worker;
GRANT SELECT ON public.candidate_profiles, public.candidate_uploads TO hiristai_worker;
GRANT UPDATE (resume_id) ON public.candidate_profiles TO hiristai_worker;
GRANT SELECT, UPDATE ON public.resume_parses TO hiristai_worker;
```

The worker's column grant allows it to lock the profile before claiming or
saving a parse. The worker updates only `resume_parses`.

Core exposes liveness at `/health` and checks the installed migration revision at `/ready`. Each process uses a three-connection application pool and at most one separate readiness connection.

## Maintenance

Schedule the following two commands hourly with the existing host scheduler and capture their output. Run each from the repository root with the intended runtime configuration. A failed cleanup exits nonzero and the next run retries retained rows.

```sh
uv run --directory apps/api --locked python -m src.modules.user.cleanup
uv run --project packages/database --locked --env-file apps/api/.env python -m hiristai_database.usage
```

The usage report covers the selected database and bucket. It warns at 80% and marks 90% as urgent against 1 GB PostgreSQL and 5 GB object storage. Use Neon Console for project totals. At the 5 MiB limit, 1,000 active files would occupy about 5.243 decimal GB before temporary uploads. [Neon plan limits](https://neon.com/docs/introduction/plans)

## Verification

```sh
npm run test --workspace @hiristai/database
npm run test:integration --workspace @hiristai/database
npm run test:neon --workspace @hiristai/database
```

The integration suite starts a disposable Docker PostgreSQL 18 container by default. Set `TEST_POSTGRES_IMAGE=postgres:<major>` to match the selected Neon branch's major version.

The Neon test skips until `NEON_TEST_ENABLED=1`. Supply a dedicated, migrated child branch and a private test bucket using these environment variables.

- `NEON_TEST_API_KEY`, `NEON_TEST_PROJECT_ID`, `NEON_TEST_BRANCH_ID`, `NEON_TEST_ENDPOINT_ID`
- `NEON_TEST_DATABASE_URL`, `NEON_TEST_DATABASE_URL_UNPOOLED`
- `NEON_TEST_AWS_ENDPOINT_URL_S3`, `NEON_TEST_AWS_REGION`, `NEON_TEST_AWS_ACCESS_KEY_ID`, `NEON_TEST_AWS_SECRET_ACCESS_KEY`, `NEON_TEST_RESUME_BUCKET`

The test confirms target ownership and bucket privacy using Neon's management API, rolls back synthetic database rows and deletes its own temporary object. [Neon branch API](https://neon.com/docs/reference/api/branches/get-project-branch) · [Neon bucket API](https://neon.com/docs/reference/api/buckets/list-project-branch-buckets)
