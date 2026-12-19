"""Logical queues, worker pools, and Celery task routing (Blueprint p. 6)."""

from __future__ import annotations

from enum import StrEnum

from kombu import Queue


class QueueName(StrEnum):
    """Twelve logical queues defined in the Hirest AI architecture."""

    DISCOVERY = "discovery"
    VERIFICATION = "verification"
    ENRICHMENT = "enrichment"
    AI = "ai"
    MATCHING = "matching"
    APPLICATION = "application"
    TRACKING = "tracking"
    RESUME = "resume"
    BROWSER = "browser"
    NOTIFICATIONS = "notifications"
    ANALYTICS = "analytics"
    MAINTENANCE = "maintenance"


class WorkerPool(StrEnum):
    """Six initial worker pools grouping the twelve logical queues."""

    INGESTION = "ingestion"
    INTELLIGENCE = "intelligence"
    WORKFLOW = "workflow"
    DOCUMENT = "document"
    BROWSER = "browser"
    OPERATIONS = "operations"


POOL_QUEUES: dict[WorkerPool, tuple[QueueName, ...]] = {
    WorkerPool.INGESTION: (QueueName.DISCOVERY, QueueName.VERIFICATION),
    WorkerPool.INTELLIGENCE: (QueueName.ENRICHMENT, QueueName.AI),
    WorkerPool.WORKFLOW: (QueueName.MATCHING, QueueName.APPLICATION, QueueName.TRACKING),
    WorkerPool.DOCUMENT: (QueueName.RESUME,),
    WorkerPool.BROWSER: (QueueName.BROWSER,),
    WorkerPool.OPERATIONS: (
        QueueName.NOTIFICATIONS,
        QueueName.ANALYTICS,
        QueueName.MAINTENANCE,
    ),
}

CELERY_QUEUES: tuple[Queue, ...] = tuple(Queue(q.value) for q in QueueName)

TASK_ROUTES: dict[str, dict[str, str]] = {
    "hirest_workers.tasks.resume.dispatch_pending_resumes": {"queue": QueueName.MAINTENANCE.value},
    "hirest_workers.tasks.resume.*": {"queue": QueueName.RESUME.value},
    "hirest_workers.tasks.ai.extract_resume_evidence": {"queue": QueueName.AI.value},
    "hirest_workers.tasks.ai.enrich_job_listing": {"queue": QueueName.ENRICHMENT.value},
    "hirest_workers.tasks.scheduled.run_discovery": {"queue": QueueName.DISCOVERY.value},
    "hirest_workers.tasks.jobs.dispatch_due_company_sources": {"queue": QueueName.DISCOVERY.value},
    "hirest_workers.tasks.jobs.run_company_source": {"queue": QueueName.DISCOVERY.value},
    "hirest_workers.tasks.jobs.revoke_company_claims": {"queue": QueueName.DISCOVERY.value},
    "hirest_workers.tasks.jobs.run_jobspy_board": {"queue": QueueName.DISCOVERY.value},
    "hirest_workers.tasks.jobs.dispatch_jobspy_pilot": {"queue": QueueName.DISCOVERY.value},
    "hirest_workers.tasks.jobs.verify_jobspy_board": {"queue": QueueName.VERIFICATION.value},
    "hirest_workers.tasks.remote_feeds.dispatch_fixture_pilot": {"queue": QueueName.DISCOVERY.value},
    "hirest_workers.tasks.remote_feeds.run_fixture_page": {"queue": QueueName.DISCOVERY.value},
    "hirest_workers.tasks.remote_feeds.verify_fixture": {"queue": QueueName.VERIFICATION.value},
    "hirest_workers.tasks.remote_feeds.collect_live": {"queue": QueueName.DISCOVERY.value},
    "hirest_workers.tasks.scheduled.run_verification": {"queue": QueueName.VERIFICATION.value},
    "hirest_workers.tasks.scheduled.run_matching": {"queue": QueueName.MATCHING.value},
    "hirest_workers.tasks.matching.*": {"queue": QueueName.MATCHING.value},
    "hirest_workers.tasks.scheduled.sync_tracking": {"queue": QueueName.TRACKING.value},
    "hirest_workers.tasks.scheduled.dispatch_notifications": {
        "queue": QueueName.NOTIFICATIONS.value
    },
    "hirest_workers.tasks.scheduled.aggregate_analytics": {"queue": QueueName.ANALYTICS.value},
    "hirest_workers.tasks.analytics.*": {"queue": QueueName.ANALYTICS.value},
    "hirest_workers.tasks.scheduled.run_maintenance": {"queue": QueueName.MAINTENANCE.value},
}
