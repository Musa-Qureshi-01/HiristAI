"""Celery application instance, reliability settings, and Beat schedules."""

from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from hirest_workers.base import HirestTask
from hirest_workers.config import WorkerConfig
from hirest_workers.queues import CELERY_QUEUES, TASK_ROUTES


def create_celery_app(config: WorkerConfig | None = None) -> Celery:
    """Build and configure the shared Celery app for all worker pools and Beat."""
    cfg = config or WorkerConfig()
    app = Celery(
        "hirest_workers",
        broker=cfg.redis_broker_url,
        backend=cfg.redis_result_backend,
        task_cls=HirestTask,
        include=[
            "hirest_workers.tasks.resume",
            "hirest_workers.tasks.ai",
            "hirest_workers.tasks.scheduled",
        ],
    )
    app.conf.update(
        task_queues=CELERY_QUEUES,
        task_routes=TASK_ROUTES,
        task_default_queue="maintenance",
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        task_soft_time_limit=cfg.task_soft_time_limit,
        task_time_limit=cfg.task_time_limit,
        broker_connection_retry_on_startup=True,
        beat_schedule={
            "resume-dispatch": {
                "task": "hirest_workers.tasks.resume.dispatch_pending_resumes",
                "schedule": 15,
                "options": {"expires": 15},
            },
            "discovery-incremental": {
                "task": "hirest_workers.tasks.scheduled.run_discovery",
                "schedule": 20 * 60,
            },
            "verification-active-listings": {
                "task": "hirest_workers.tasks.scheduled.run_verification",
                "schedule": 6 * 3600,
            },
            "matching-incremental": {
                "task": "hirest_workers.tasks.scheduled.run_matching",
                "schedule": 15 * 60,
            },
            "tracking-status-sync": {
                "task": "hirest_workers.tasks.scheduled.sync_tracking",
                "schedule": 4 * 3600,
            },
            "notifications-due-reminders": {
                "task": "hirest_workers.tasks.scheduled.dispatch_notifications",
                "schedule": 60,
            },
            "analytics-hourly": {
                "task": "hirest_workers.tasks.scheduled.aggregate_analytics",
                "schedule": crontab(minute=0),
            },
            "maintenance-stalled-tasks": {
                "task": "hirest_workers.tasks.scheduled.run_maintenance",
                "schedule": 10 * 60,
            },
        },
    )
    return app


celery_app = create_celery_app()
