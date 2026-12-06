"""Celery tasks for Application Form Inspection and Isolated Browser Submission."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from uuid import UUID

from celery import shared_task


def _ensure_api_on_path() -> None:
    api_root = Path(__file__).resolve().parents[4] / "apps" / "api"
    if str(api_root) not in sys.path:
        sys.path.insert(0, str(api_root))


@shared_task(name="hirest_workers.tasks.applications.prepare_application_task")
def prepare_application_task(clerk_id: str, app_id: str) -> dict:
    """Inspect employer application form read-only and draft screening answers."""
    _ensure_api_on_path()
    from hiristai_database.config import database_url
    from hiristai_database.engine import application_engine, make_sessions
    from src.modules.applications.application.application_service import prepare_application

    engine = application_engine(database_url(os.environ))
    sessions = make_sessions(engine)
    try:
        with sessions.begin() as db:
            app_view, run_view = prepare_application(db, clerk_id, UUID(app_id))
            return {"status": app_view.status, "run_id": str(run_view.id)}
    finally:
        engine.dispose()


@shared_task(name="hirest_workers.tasks.applications.submit_application_task")
def submit_application_task(clerk_id: str, app_id: str, dry_run: bool = False) -> dict:
    """Execute an explicitly approved application in an isolated Playwright context."""
    _ensure_api_on_path()
    from hiristai_database.config import database_url
    from hiristai_database.engine import application_engine, make_sessions
    from src.modules.applications.application.application_service import submit_application
    from src.modules.applications.schemas import SubmitRequest

    engine = application_engine(database_url(os.environ))
    sessions = make_sessions(engine)
    try:
        with sessions.begin() as db:
            app_view, run_view = submit_application(
                db, clerk_id, UUID(app_id), SubmitRequest(dry_run=dry_run)
            )
            return {"status": app_view.status, "run_id": str(run_view.id)}
    finally:
        engine.dispose()
