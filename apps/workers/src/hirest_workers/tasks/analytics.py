"""Celery tasks for Career Analytics cache warming & aggregation (TASK-09D)."""

from __future__ import annotations

from celery import shared_task

from hirest_workers.contracts import TaskResult


@shared_task(name="hirest_workers.tasks.analytics.refresh_active_analytics")
def refresh_active_analytics(batch_limit: int = 50) -> dict:
    """Warm 30d analytics overview & dashboard caches for recently active candidates."""
    import os

    from hiristai_database.config import database_url
    from hiristai_database.engine import application_engine, make_sessions
    from hiristai_database.models import Profile
    from sqlalchemy import desc, select
    from src.modules.analytics.application.analytics_service import (
        get_analytics_overview,
        get_application_funnel,
        get_dashboard_overview,
    )

    eng = application_engine(database_url(os.environ))
    sessions = make_sessions(eng)
    refreshed = 0
    try:
        with sessions.begin() as db:
            clerk_ids = list(
                db.scalars(
                    select(Profile.clerk_id)
                    .order_by(desc(Profile.updated_at))
                    .limit(max(1, min(batch_limit, 200)))
                ).all()
            )
            for cid in clerk_ids:
                get_analytics_overview(db, cid, window="30d")
                get_application_funnel(db, cid, window="30d")
                get_dashboard_overview(db, cid)
                refreshed += 1
        return TaskResult(
            task_id="analytics:refresh",
            status="ok",
            detail=f"refreshed_profiles={refreshed}",
        ).model_dump()
    finally:
        eng.dispose()
