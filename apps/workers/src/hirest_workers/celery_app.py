"""Celery application instance, reliability settings, and Beat schedules."""

from __future__ import annotations

import logging
import os

from celery import Celery, signals
from celery.schedules import crontab
from dotenv import load_dotenv

from hirest_workers.base import HirestTask
from hirest_workers.config import WorkerConfig, validate_resume_settings
from hirest_workers.jobspy_health import validate_jobspy_package
from hirest_workers.queues import CELERY_QUEUES, TASK_ROUTES, QueueName


@signals.worker_init.connect
def check_jobspy_worker_package(sender, **kwargs) -> None:
    if sender.app.main != "hirest_workers":
        return
    if QueueName.DISCOVERY.value not in sender.app.amqp.queues.consume_from:
        return
    try:
        validate_jobspy_package()
    except RuntimeError as exc:
        # The offline pilot has no registered tasks. Existing ATS queues can still start.
        logging.getLogger(__name__).warning("%s", exc)


@signals.worker_init.connect
def check_resume_worker_settings(sender, **kwargs) -> None:
    if sender.app.main != "hirest_workers":
        return
    queues = sender.app.amqp.queues.consume_from
    reads_storage = QueueName.RESUME.value in queues
    if not reads_storage and QueueName.MAINTENANCE.value not in queues:
        return
    load_dotenv(".env")
    try:
        validate_resume_settings(os.environ, reads_storage=reads_storage)
    except RuntimeError as exc:
        # Celery logs and swallows Exception in signal handlers. Exit before consuming.
        raise SystemExit(str(exc)) from None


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
            "hirest_workers.tasks.jobs",
            "hirest_workers.tasks.remote_feeds",
            "hirest_workers.tasks.matching",
            "hirest_workers.tasks.resumes",
            "hirest_workers.tasks.applications",
            "hirest_workers.tasks.integrations",
            "hirest_workers.tasks.tracking",
            "hirest_workers.tasks.calendar_sync",
            "hirest_workers.tasks.notifications",
            "hirest_workers.tasks.analytics",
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
    if cfg.company_dispatch_enabled:
        app.conf.beat_schedule["company-source-dispatch"] = {
            "task": "hirest_workers.tasks.jobs.dispatch_due_company_sources",
            "schedule": 60,
            "options": {"expires": 60},
        }
    if cfg.jobspy_enabled:
        app.conf.beat_schedule["jobspy-pilot-dispatch"] = {
            "task": "hirest_workers.tasks.jobs.dispatch_jobspy_pilot",
            "schedule": crontab(minute="0,30"),
            "options": {"expires": 120},
        }
    if cfg.jobspy_publication_enabled:
        for board, minute in (("naukri", 10), ("indeed", 20), ("glassdoor", 40), ("bayt", 50)):
            if board not in {part.strip() for part in cfg.jobspy_publish_boards.split(",")}:
                continue
            app.conf.beat_schedule[f"jobspy-verify-{board}"] = {
                "task": "hirest_workers.tasks.jobs.verify_jobspy_board",
                "schedule": crontab(minute=minute),
                "args": (board,),
                "options": {"expires": 120},
            }
    if cfg.remote_feed_collection_enabled and not cfg.remote_feed_offline_pilot_enabled:
        for source_id, minute in (("himalayas", "5,35"), ("jobicy", "15,35,55"), ("remoteok", 25), ("weworkremotely", 35)):
            app.conf.beat_schedule[f"remote-feed-{source_id}"] = {
                "task": "hirest_workers.tasks.remote_feeds.collect_live",
                "schedule": crontab(minute=minute),
                "args": (source_id,),
                "kwargs": {"india_targeted": source_id in {"himalayas", "jobicy"}},
                "options": {"expires": 180},
            }
    return app


celery_app = create_celery_app()
