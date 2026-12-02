"""Base Celery task with bounded retries, jitter, and structured logging."""

from __future__ import annotations

import logging

from celery import Task

logger = logging.getLogger(__name__)


class HirestTask(Task):
    """Shared base task enforcing bounded retries with exponential backoff + jitter."""

    autoretry_for = (ConnectionError, TimeoutError, OSError)
    retry_backoff = True
    retry_backoff_max = 300
    retry_jitter = True
    max_retries = 3
    acks_late = True

    def on_failure(self, exc: Exception, task_id: str, args: tuple, kwargs: dict, einfo: object) -> None:
        logger.error("Task %s (%s) failed: %s", self.name, task_id, type(exc).__name__)
        super().on_failure(exc, task_id, args, kwargs, einfo)
