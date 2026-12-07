"""Celery tasks for Notification Engine, Job Alerts, Reminders, Follow-ups, and Digests (TASK-09C)."""

from __future__ import annotations

from celery import shared_task

from hirest_workers.contracts import TaskResult


@shared_task(name="hirest_workers.tasks.notifications.dispatch_due_work")
def dispatch_due_work(batch_size: int = 50) -> dict:
    """Claim due reminders, retry deferred emails, and evaluate immediate job alerts."""
    import os

    from hiristai_database.config import database_url
    from hiristai_database.engine import application_engine, make_sessions
    from src.modules.job_alerts.application.alert_service import evaluate_jobs_for_alerts
    from src.modules.notifications.application.notification_service import (
        process_pending_email_deliveries,
    )
    from src.modules.scheduling.application.reminder_service import claim_and_dispatch_due_schedules

    eng = application_engine(database_url(os.environ))
    sessions = make_sessions(eng)
    try:
        with sessions.begin() as db:
            rem_res = claim_and_dispatch_due_schedules(db, batch_size=batch_size)
            email_res = process_pending_email_deliveries(db, batch_size=batch_size)
            alert_res = evaluate_jobs_for_alerts(db, batch_limit=batch_size)
        return TaskResult(
            task_id="notifications:dispatch",
            status="ok",
            detail=f"reminders={rem_res['dispatched']}, emails={email_res['delivered']}, alerts={alert_res['matches_created']}",
        ).model_dump()
    finally:
        eng.dispose()


@shared_task(name="hirest_workers.tasks.notifications.run_digests")
def run_digests(frequency: str = "daily") -> dict:
    """Generate and deliver daily/weekly digests for eligible candidates."""
    import os

    from hiristai_database.config import database_url
    from hiristai_database.engine import application_engine, make_sessions
    from hiristai_database.notification_models import NotificationPreference
    from sqlalchemy import select
    from src.modules.notifications.application.digest_service import generate_and_deliver_digest

    eng = application_engine(database_url(os.environ))
    sessions = make_sessions(eng)
    generated = 0
    try:
        with sessions.begin() as db:
            prefs = list(
                db.scalars(
                    select(NotificationPreference).where(
                        NotificationPreference.digest_frequency == frequency
                    )
                )
            )
            for p in prefs:
                run = generate_and_deliver_digest(db, profile_id=p.profile_id, frequency=frequency)
                if run is not None:
                    generated += 1
        return TaskResult(
            task_id=f"notifications:digest:{frequency}",
            status="ok",
            detail=f"processed={generated}",
        ).model_dump()
    finally:
        eng.dispose()
