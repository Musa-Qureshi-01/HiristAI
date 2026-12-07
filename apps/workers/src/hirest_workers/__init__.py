"""Public exports for Hirest Celery workers."""

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[4]
for _sub in ("apps/api", "packages/integrations/src", "packages/mcp-tools/src"):
    _p = str(_REPO_ROOT / _sub)
    if Path(_p).exists() and _p not in sys.path:
        sys.path.append(_p)

from hirest_workers.celery_app import celery_app, create_celery_app
from hirest_workers.config import WorkerConfig
from hirest_workers.queues import POOL_QUEUES, QueueName, WorkerPool

__all__ = [
    "POOL_QUEUES",
    "QueueName",
    "WorkerConfig",
    "WorkerPool",
    "celery_app",
    "create_celery_app",
]
