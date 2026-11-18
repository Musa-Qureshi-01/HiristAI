"""Base Celery task class with retry, logging, and error tracking."""
from __future__ import annotations

import random
import uuid

import sentry_sdk
import structlog
from celery import Task

logger = structlog.get_logger(__name__)


class BaseTask(Task):
    """
    Abstract base for all HiristAI Celery tasks.

    Features:
    - Automatic exponential-backoff retry with jitter.
    - Structured logging bound with task_id and correlation_id.
    - Sentry error capture on permanent failure.
    """

    abstract = True
    max_retries = 3
    default_retry_delay = 60  # seconds

    # ------------------------------------------------------------------ #
    # Lifecycle hooks                                                       #
    # ------------------------------------------------------------------ #

    def on_retry(self, exc: Exception, task_id: str, args, kwargs, einfo) -> None:  # type: ignore[override]
        log = self._bound_logger(task_id)
        log.warning(
            "task.retry",
            exc=str(exc),
            retries=self.request.retries,
            max_retries=self.max_retries,
        )

    def on_failure(self, exc: Exception, task_id: str, args, kwargs, einfo) -> None:  # type: ignore[override]
        log = self._bound_logger(task_id)
        log.error("task.failure", exc=str(exc), exc_type=type(exc).__name__)
        sentry_sdk.capture_exception(exc)

    def on_success(self, retval, task_id: str, args, kwargs) -> None:  # type: ignore[override]
        log = self._bound_logger(task_id)
        log.info("task.success")

    # ------------------------------------------------------------------ #
    # Helpers                                                               #
    # ------------------------------------------------------------------ #

    def _bound_logger(self, task_id: str) -> structlog.BoundLogger:
        correlation_id = self.request.headers.get("correlation_id", str(uuid.uuid4()))
        return logger.bind(
            task_id=task_id,
            task_name=self.name,
            correlation_id=correlation_id,
        )

    def retry_with_backoff(
        self,
        exc: Exception,
        base_delay: int = 60,
        max_delay: int = 3600,
    ) -> None:
        """
        Retry with exponential backoff + uniform jitter.

        Raises self.retry() (which propagates as Retry exception internally).
        """
        delay = min(
            base_delay * (2 ** self.request.retries) + random.uniform(0, 10),
            max_delay,
        )
        log = self._bound_logger(self.request.id or "unknown")
        log.info("task.retry_scheduled", countdown=delay, exc=str(exc))
        raise self.retry(exc=exc, countdown=delay)
