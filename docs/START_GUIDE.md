# HiristAI local development start guide

This guide starts the complete local development stack: the Next.js web app,
API Gateway, FastAPI Core API, Redis, Celery worker, and Celery Beat scheduler.
It is written for Windows PowerShell, but the service commands are also usable
from macOS/Linux with the corresponding virtual-environment path.

## Runtime topology

| Service | Local address/process | Role |
| --- | --- | --- |
| Web | `http://localhost:3000` | Next.js frontend and Clerk client |
| API Gateway | `http://localhost:4000` | Clerk session boundary, internal JWT minting, proxy |
| Core API | `http://localhost:4001` | FastAPI domain API, database and storage access |
| Redis | `127.0.0.1:6379` | Celery broker and result backend |
| Celery worker | terminal process | Executes resume, discovery, matching, AI and maintenance tasks |
| Celery Beat | terminal process | Publishes scheduled tasks to Redis |
| PostgreSQL | configured remote URL | Persistent database; normally a Neon development branch |
| S3-compatible storage | configured in `apps/api/.env` | Private resume and artifact storage |

The browser should use the Gateway URL, not the Core API directly. The normal
request path is `Web → Gateway:4000 → Core:4001 → PostgreSQL/S3`, with
background work flowing through Redis to Celery.

## Prerequisites

Install and make these commands available in PowerShell:

- Node.js 24 or newer and npm 11.5 or newer
- Python 3.12
- `uv`
- Docker Desktop with Docker Compose
- Git

The repository uses npm workspaces for TypeScript and separate `uv` projects for
the Python applications and packages. Do not use the old `make setup` or
`make dev` instructions from the historical README; there is no Makefile in the
current repository.

## First-time setup

Run these commands from the repository root:

```powershell
npm install

uv sync --project apps/api --locked
uv sync --project packages/database --locked

Copy-Item apps/api/.env.example apps/api/.env
Copy-Item apps/api-gateway/.env.example apps/api-gateway/.env
Copy-Item apps/web/.env.example apps/web/.env
Copy-Item apps/workers/.env.example apps/workers/.env
Copy-Item packages/ai/.env.example packages/ai/.env
```

The worker project has no checked-in lock file. Create its virtual environment
and install it with its local Python packages:

```powershell
uv venv apps/workers/.venv --python 3.12
uv pip install --python apps/workers/.venv/Scripts/python.exe `
  -e "apps/workers[dev]" `
  -e apps/api `
  -e packages/database `
  -e packages/documents `
  -e packages/ai `
  -e packages/browser-automation `
  -e packages/integrations
```

If `uv sync` or the worker install needs to download packages, allow the
package manager to access npm/PyPI. Re-run the same command after dependency
changes.

## Configure environment files

Never commit the copied `.env` files. Fill in the values required by the
service before starting it.

### `apps/api/.env`

Set:

- `DATABASE_URL`: pooled PostgreSQL runtime URL
- `DATABASE_URL_UNPOOLED`: direct PostgreSQL migration URL
- `INTERNAL_JWKS_URL=http://127.0.0.1:4000/.well-known/hiristai-internal-jwks.json`
- `INTERNAL_JWT_ISSUER=hiristai-api-gateway`
- `INTERNAL_JWT_AUDIENCE=hiristai-core-api`
- `AWS_ENDPOINT_URL_S3`, `AWS_REGION`, `AWS_ACCESS_KEY_ID`,
  `AWS_SECRET_ACCESS_KEY`, and `RESUME_BUCKET`

Keep the four `JOB_SEARCH_COMPANY_*_ENABLED` flags `false` until the relevant
source, access, and security gates have been approved.

### `apps/api-gateway/.env`

Set the Clerk values, the Ed25519 signing key, and the local URLs:

```dotenv
PORT=4000
CORE_API_URL=http://localhost:4001
CLERK_AUTHORIZED_PARTIES=http://localhost:3000
```

The gateway requires `CLERK_SECRET_KEY`, `CLERK_PUBLISHABLE_KEY`, and
`INTERNAL_JWT_ED25519_PRIVATE_KEY_BASE64`. Keep `READINESS_TOKEN` as a random
local secret. `AI_SERVICE_URLS` can remain `{}` when AI runs in the Core API;
the gateway only uses it for separately routed AI services.

### `apps/web/.env`

Set the Clerk browser credentials and keep the local service URLs:

```dotenv
APP_ORIGIN=http://localhost:3000
NEXT_PUBLIC_GATEWAY_URL=http://localhost:4000
```

`CLERK_ACCOUNT_PORTAL_ORIGIN` must be the HTTPS Account Portal origin from the
Clerk Dashboard.

### `apps/workers/.env`

Use the same database and private storage settings as Core and point both
Celery settings at the local Redis instance:

```dotenv
REDIS_BROKER_URL=redis://localhost:6379/0
REDIS_RESULT_BACKEND=redis://localhost:6379/1
```

The worker needs `DATABASE_URL`, `RESUME_BUCKET`, and the S3 settings to run
the resume and maintenance queues.

To enable the controlled live JobSpy pilot, add these values to the worker
environment. Keep the real proxy URL only in `apps/workers/.env`; never commit
it or print it in logs:

```dotenv
JOBSPY_ENABLED=true
JOBSPY_PROXY=https://<authorized-proxy>
JOBSPY_BOARDS=naukri,indeed
JOBSPY_HOURS_OLD=72
```

The default is safe-off (`JOBSPY_ENABLED=false`). At each half-hour slot,
Beat starts a keyword-free India scan on each enabled board. HiristAI stages
technical listings and records whether they list a BTech, BE, or equivalent.
Missing, unclear, or preferred-only degree requirements are marked unknown.
Each board resumes from its prior offset and starts a fresh sweep after its
results end or the scan reaches its bounded depth. Naukri uses smaller batches
because degree evidence requires listing details. The proxy setting is used
only if LinkedIn is included in `JOBSPY_BOARDS`.

For boards approved for candidate display, set `JOBSPY_PUBLICATION_ENABLED=true`
in both `apps/api/.env` and `apps/workers/.env`. The Jobs page has a
**Job boards** source view. It shows listings with fresh listing
and Apply verification. A provider access denial pauses that board's checks
for six hours. The switch defaults to false.

For temporary candidate browsing, set `JOBSPY_SHOW_UNVERIFIED=true` in
`apps/api/.env` and restart Core. The **Job boards** view then also shows
Naukri, Indeed India, and LinkedIn India listings collected in the last seven days.
Include `linkedin` in the Core `JOBSPY_PUBLISH_BOARDS` list to display saved
LinkedIn listings. Candidates
can open the original board posting when the link is available. These listings
carry an unverified label and have no verified Apply action. Set the flag to
`false` to return to verified-only display.

Glassdoor India and Bayt India start disabled. Apply migration `0018_jobspy_india_boards`
before piloting either board. For an approved HTTPS feed, set
`JOBSPY_GLASSDOOR_FEED_URL` or `JOBSPY_BAYT_FEED_URL` in the worker environment
and include that board in `JOBSPY_BOARDS`. The approved endpoint or relay must
accept `country=IN`, `limit` (20), and an optional opaque `cursor`. Each response
must be JSON with a `jobs` array and a `next_cursor` string or null at the end.
Jobs include `external_id`, `title`, `company_name`, `source_url`, and either
`country` or explicit `india_eligible`. An endpoint requiring authentication
needs an approved relay that handles credentials separately.

The worker saves continuation with the observations and resumes on the next
half-hour run. After the pilot passes, add the board to
`JOBSPY_PUBLISH_BOARDS` in both the API and worker environments.
`JOBSPY_EMPLOYER_HOSTS` can list explicitly approved employer hosts for listings
that link to and corroborate the same employer opening. To roll back, remove
the board from both allowlists and keep the database history.

### `packages/ai/.env`

Add at least one supported provider key when using AI-backed flows, for example
`GROQ_API_KEY` or `GEMINI_API_KEY`. The package loads this file for local AI
operations; model tier variables are optional overrides.

## Apply database migrations

Use the direct migration URL from `apps/api/.env` and run this from the root:

```powershell
uv run --project packages/database --locked --env-file apps/api/.env `
  alembic -c packages/database/alembic.ini upgrade head
```

Use a development database branch. The Core and worker runtime roles should be
separate from the migration owner, with the grants described in
[`packages/database/README.md`](../packages/database/README.md).

## Start every service

Open six PowerShell terminals, keep each process running, and run one command
per terminal from the repository root.

### Terminal 1: Redis

```powershell
docker compose -f apps/workers/docker-compose.redis.yml up -d
docker compose -f apps/workers/docker-compose.redis.yml ps
```

### Terminal 2: Core API

```powershell
Push-Location apps/api
try {
  uv run --locked uvicorn src.main:app `
    --host 127.0.0.1 --port 4001 --reload
} finally { Pop-Location }
```

### Terminal 3: API Gateway

```powershell
npm run dev --workspace=api-gateway
```

### Terminal 4: Celery worker

```powershell
Push-Location apps/workers
try {
  .\.venv\Scripts\celery.exe -A hirest_workers.celery_app:celery_app worker `
    -Q discovery,verification,enrichment,ai,matching,resume,application,tracking,browser,notifications,analytics,maintenance `
    --pool=solo --loglevel=info
} finally { Pop-Location }
```

`--pool=solo` is the reliable Windows development mode. Use `--pool=prefork`
on Linux or in the production runtime, with concurrency configured for that
host.

### Terminal 5: Celery Beat

```powershell
Push-Location apps/workers
try {
  .\.venv\Scripts\celery.exe -A hirest_workers.celery_app:celery_app beat `
    --loglevel=info
} finally { Pop-Location }
```

Run exactly one Beat process for a local environment. It schedules resume
dispatch, discovery, verification, matching, tracking, notification,
analytics, and maintenance tasks.

### Terminal 6: Web

```powershell
npm run dev --workspace=web
```

Open [`http://localhost:3000`](http://localhost:3000) after all required
processes are running.

There is no separate local scheduler or browser-automation server to start.
Scheduling is Celery Beat, and browser/document/integration code is loaded by
the Core API or worker processes as required.

## Verify the stack

Run these read-only checks from a seventh terminal:

```powershell
Invoke-RestMethod http://localhost:4001/health
Invoke-RestMethod http://localhost:4001/ready
Invoke-WebRequest http://localhost:4000/health -UseBasicParsing
Invoke-WebRequest http://localhost:3000 -UseBasicParsing
docker compose -f apps/workers/docker-compose.redis.yml exec redis-broker redis-cli ping
```

Expected results are Core `{"status":"ok"}`, a successful Core readiness
response, HTTP success from Gateway and Web, and Redis `PONG`. Core `/ready`
also confirms that the database schema is at the installed migration head.

For the resume pipeline, run the worker health check from `apps/workers`:

```powershell
Push-Location apps/workers
try { .\.venv\Scripts\python.exe -m hirest_workers.resume_health }
finally { Pop-Location }
```

Exit code `0` means no overdue pending resume jobs, `1` means overdue jobs
exist, and `2` means the database check failed.

## Useful service URLs

- Web: [`http://localhost:3000`](http://localhost:3000)
- Gateway liveness: [`http://localhost:4000/health`](http://localhost:4000/health)
- Gateway JWKS: [`http://localhost:4000/.well-known/hiristai-internal-jwks.json`](http://localhost:4000/.well-known/hiristai-internal-jwks.json)
- Core liveness: [`http://localhost:4001/health`](http://localhost:4001/health)
- Core readiness: [`http://localhost:4001/ready`](http://localhost:4001/ready)

The browser-facing API base is `http://localhost:4000/api/v1`. Authenticated
requests must originate from Clerk; do not call Core directly from the web app.

## Stop the stack

Stop the Web, Gateway, Core, worker, and Beat terminals with `Ctrl+C`, then
stop Redis:

```powershell
docker compose -f apps/workers/docker-compose.redis.yml down
```

Use `down -v` only when you intentionally want to remove Docker-managed Redis
volumes. The PostgreSQL database and S3-compatible storage are external and are
not removed by this command.

## Common failures

| Symptom | Check |
| --- | --- |
| Core fails during startup | `apps/api/.env`, database URLs, and the migration command |
| Core `/ready` returns 503 | Database connectivity or migration head; inspect `alembic_version` |
| Gateway cannot start | Clerk settings and non-empty Ed25519 private key |
| Web loads but API calls fail | `NEXT_PUBLIC_GATEWAY_URL`, Clerk authorized party, Gateway on port 4000 |
| Worker exits immediately | `apps/workers/.env`, Redis, database/storage settings, and the Windows `solo` pool |
| Resume tasks remain pending | Beat and worker are both running and share Redis/database/storage settings |
| Port already in use | Stop the old process or change the corresponding configured port consistently |

## Related documentation

- [Project context](context.md)
- [Architecture](architecture.md)
- [API workflows](project-context/API_WORKFLOWS.md)
- [Worker operations](../apps/workers/README.md)
- [Database and migrations](../packages/database/README.md)
