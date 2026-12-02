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

# 2. Create venv and install workers + local packages
uv venv apps/workers/.venv --python 3.12
uv pip install --python apps/workers/.venv/Scripts/python.exe -e "apps/workers[dev]" -e packages/ai

# 3. Run a worker pool (e.g. document + intelligence)
apps/workers/.venv/Scripts/celery.exe -A hirest_workers.celery_app:celery_app worker -Q resume,ai,enrichment --loglevel=info

# 4. Run the singleton Celery Beat scheduler
apps/workers/.venv/Scripts/celery.exe -A hirest_workers.celery_app:celery_app beat --loglevel=info
```
