# `apps/workers` — Hirest AI Celery Workers & Beat Scheduler

Asynchronous task execution layer connecting `apps/api`, `packages/documents` (Docling), and `packages/ai` (LiteLLM) via **Celery + Redis/Valkey**.

## Worker Pools & Queues (Blueprint p. 6)
| Pool | Queues |
| :--- | :--- |
| `ingestion` | `discovery`, `verification` |
| `intelligence` | `enrichment`, `ai` |
| `workflow` | `matching`, `application`, `tracking` |
| `document` | `resume` |
| `browser` | `browser` |
| `operations` | `notifications`, `analytics`, `maintenance` |

## Local Setup

```powershell
# 1. Start local Redis broker (noeviction)
docker compose -f apps/workers/docker-compose.redis.yml up -d

# 2. Create venv and install workers and their local packages
uv venv apps/workers/.venv --python 3.12
uv pip install --python apps/workers/.venv/Scripts/python.exe -e "apps/workers[dev]" -e apps/api -e packages/database -e packages/documents -e packages/ai -e packages/browser-automation -e packages/integrations
```

Apply the [database migration and grants](../../packages/database/README.md) and
configure `apps/workers/.env` from the example. The worker needs read access to
the private resume bucket. Use the same Redis broker address for Beat and the worker.

The development Compose broker listens on `127.0.0.1`. For a shared deployment,
use a private Redis endpoint and provide `REDIS_BROKER_URL` and
`REDIS_RESULT_BACKEND` as secrets. Each URL must use `rediss://`, include the
Redis password, and set `ssl_cert_reqs=required`.

From `apps/workers`, use the worker virtual environment to run one Beat process
and a worker that subscribes to both queues. In Linux, install the same packages
with `apps/workers/.venv/bin/python` from the repository root and use prefork for
runtime time limits.

```sh
celery -A hirest_workers.celery_app:celery_app beat --loglevel=info
celery -A hirest_workers.celery_app:celery_app worker -Q maintenance,resume --pool=prefork --concurrency=2 --loglevel=info
```

For a Windows smoke check, use `$PWD/.venv/Scripts/celery.exe` and run the
worker with `--pool=solo`. Verify time limits in the Linux runtime.

Core queues new uploads durably in PostgreSQL. Beat dispatches ready records
through Redis. The worker reads the original from storage and saves the Docling
result for the upload. Keep the existing upload cleanup command scheduled to
remove old files and their parse records.

Workers that consume `maintenance` or `resume` validate their database
settings before consuming tasks. The `resume` consumer also checks the bucket
settings. Run the queue check from `apps/workers`
with the worker's Python interpreter, including when Beat or Redis is down:

```sh
python -m hirest_workers.resume_health
```

The check reports active résumé jobs that have been eligible for parsing for at
least two minutes and are still pending. It exits with 0 when there are none,
1 when jobs are overdue, and 2 when the database check fails. Run it periodically
from the same host scheduler used for database maintenance and capture the exit
status and JSON output. Once Beat and the worker recover, they process pending
uploads automatically.
