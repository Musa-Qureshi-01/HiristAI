"""Task registry — introspect and list all registered Celery tasks."""
from __future__ import annotations

from typing import Any

import structlog

logger = structlog.get_logger(__name__)


class TaskRegistry:
    """
    Thin wrapper around Celery's built-in task registry.

    Usage::

        from app.task_registry import TaskRegistry
        from app.celery_app import celery_app

        registry = TaskRegistry(celery_app)
        all_tasks = registry.list_tasks()
    """

    def __init__(self, celery_app: Any) -> None:
        self._app = celery_app

    def list_tasks(self, exclude_internal: bool = True) -> list[str]:
        """Return sorted list of registered task names."""
        tasks = list(self._app.tasks.keys())
        if exclude_internal:
            tasks = [t for t in tasks if not t.startswith("celery.")]
        return sorted(tasks)

    def get_task(self, name: str) -> Any | None:
        """Look up a task by name; returns None if not found."""
        return self._app.tasks.get(name)

    def task_info(self, name: str) -> dict[str, Any]:
        """Return metadata dict for a registered task."""
        task = self.get_task(name)
        if task is None:
            return {"error": f"Task '{name}' not registered"}
        return {
            "name": task.name,
            "max_retries": task.max_retries,
            "default_retry_delay": task.default_retry_delay,
            "time_limit": task.time_limit,
            "soft_time_limit": task.soft_time_limit,
        }

    def log_all(self) -> None:
        """Log the full task roster at INFO level."""
        for name in self.list_tasks():
            logger.info("task.registered", task=name)
