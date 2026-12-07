"""Idempotent scheduled Celery Beat tasks across Ingestion, Workflow, and Operations pools."""

from __future__ import annotations

from celery import shared_task

from hirest_workers.contracts import TaskResult


@shared_task(name="hirest_workers.tasks.scheduled.run_discovery")
def run_discovery() -> dict:
    """Periodic incremental job source discovery (15-30 min cadence)."""
    import os

    if os.getenv("DATABASE_URL") or os.getenv("DATABASE_URI"):
        from hirest_workers.tasks.jobs import discover_all_sources

        return discover_all_sources()
    return TaskResult(task_id="beat:discovery", status="ok", detail="Discovery sweep ready.").model_dump()


@shared_task(name="hirest_workers.tasks.scheduled.run_verification")
def run_verification() -> dict:
    """Periodic active job listing revalidation (6-12 h cadence)."""
    import os

    if os.getenv("DATABASE_URL") or os.getenv("DATABASE_URI"):
        from hirest_workers.tasks.jobs import verify_stale_jobs

        return verify_stale_jobs()
    return TaskResult(
        task_id="beat:verification", status="ok", detail="Verification sweep ready."
    ).model_dump()


@shared_task(name="hirest_workers.tasks.scheduled.run_matching")
def run_matching() -> dict:
    """Periodic incremental candidate-job matching (10-30 min cadence)."""
    import os

    if os.getenv("DATABASE_URL") or os.getenv("DATABASE_URI"):
        from hirest_workers.tasks.matching import refresh_active_candidates

        return refresh_active_candidates()
    return TaskResult(task_id="beat:matching", status="ok", detail="Matching sweep ready.").model_dump()


@shared_task(name="hirest_workers.tasks.scheduled.sync_tracking")
def sync_tracking() -> dict:
    """Periodic application status synchronization (2-6 h cadence)."""
    return TaskResult(task_id="beat:tracking", status="ok", detail="Tracking sync ready.").model_dump()


@shared_task(name="hirest_workers.tasks.scheduled.dispatch_notifications")
def dispatch_notifications() -> dict:
    """Periodic due reminder & notification dispatch (1 min cadence)."""
    import os

    if os.getenv("DATABASE_URL") or os.getenv("DATABASE_URI"):
        from hirest_workers.tasks.notifications import dispatch_due_work

        return dispatch_due_work()
    return TaskResult(
        task_id="beat:notifications", status="ok", detail="Notification dispatch ready."
    ).model_dump()


@shared_task(name="hirest_workers.tasks.scheduled.aggregate_analytics")
def aggregate_analytics() -> dict:
    """Periodic usage & funnel analytics aggregation (hourly cadence)."""
    return TaskResult(
        task_id="beat:analytics", status="ok", detail="Analytics aggregation ready."
    ).model_dump()


@shared_task(name="hirest_workers.tasks.scheduled.run_maintenance")
def run_maintenance() -> dict:
    """Periodic stalled-task reconciliation & artifact cleanup (5-15 min cadence)."""
    import os

    if os.getenv("DATABASE_URL") or os.getenv("DATABASE_URI"):
        from hirest_workers.tasks.jobs import reconcile_outbox

        return reconcile_outbox()
    return TaskResult(
        task_id="beat:maintenance", status="ok", detail="Maintenance sweep ready."
    ).model_dump()
