"""Celery tasks for Job Discovery, Verification, Outbox Relay, and Reconciliation."""

from __future__ import annotations

import logging
import os
import sys
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import redis
from celery import shared_task

logger = logging.getLogger(__name__)


def _ensure_api_on_path() -> None:
    api_root = Path(__file__).resolve().parents[4] / "apps" / "api"
    if str(api_root) not in sys.path:
        sys.path.insert(0, str(api_root))


@contextmanager
def _distributed_lock(lock_key: str, ttl_seconds: int = 300):
    """Best-effort Redis distributed lock to prevent concurrent Beat overlaps."""
    broker_url = os.getenv("REDIS_BROKER_URL", "redis://localhost:6379/0")
    token = str(uuid4())
    client = None
    acquired = False
    try:
        client = redis.Redis.from_url(broker_url, socket_connect_timeout=1, socket_timeout=1)
        acquired = bool(client.set(lock_key, token, nx=True, ex=ttl_seconds))
    except (OSError, redis.RedisError) as exc:
        logger.debug("Redis distributed lock unavailable (%s); continuing.", type(exc).__name__)
        acquired = True
    try:
        yield acquired
    finally:
        if client is not None and acquired:
            try:
                if client.get(lock_key) == token.encode():
                    client.delete(lock_key)
            except (OSError, redis.RedisError) as exc:
                logger.debug("Redis lock release skipped: %s", type(exc).__name__)


def _get_session_factory():
    from hiristai_database.config import database_url
    from hiristai_database.engine import application_engine, make_sessions

    url = database_url(os.environ)
    engine = application_engine(url)
    return engine, make_sessions(engine)


@shared_task(name="hirest_workers.tasks.jobs.discover_all_sources")
def discover_all_sources() -> dict:
    """Discover jobs across all enabled JobSources with distributed lock & circuit breakers."""
    _ensure_api_on_path()
    with _distributed_lock("lock:jobs:discover_all", ttl_seconds=600) as acquired:
        if not acquired:
            return {"status": "skipped", "reason": "lock_held"}

        from hiristai_database.job_models import JobSource
        from sqlalchemy import select
        from src.modules.jobs.ingestion import run_source_discovery

        engine, sessions = _get_session_factory()
        runs = 0
        created = 0
        try:
            with sessions.begin() as db:
                sources = db.scalars(select(JobSource).where(JobSource.enabled.is_(True))).all()
                for source in sources:
                    run = run_source_discovery(db, source)
                    runs += 1
                    created += run.jobs_created
            return {"status": "ok", "sources_processed": runs, "jobs_created": created}
        finally:
            engine.dispose()


@shared_task(name="hirest_workers.tasks.jobs.verify_stale_jobs")
def verify_stale_jobs(batch_size: int = 25) -> dict:
    """Verify oldest-checked active jobs without closing on transient failures."""
    _ensure_api_on_path()
    with _distributed_lock("lock:jobs:verify_stale", ttl_seconds=600) as acquired:
        if not acquired:
            return {"status": "skipped", "reason": "lock_held"}

        from hiristai_database.job_models import Job
        from sqlalchemy import select
        from src.modules.jobs.ingestion import verify_job_availability

        engine, sessions = _get_session_factory()
        checked = 0
        expired = 0
        try:
            with sessions.begin() as db:
                jobs = db.scalars(
                    select(Job)
                    .where(Job.status == "active")
                    .order_by(Job.last_verified_at.asc().nullsfirst())
                    .limit(batch_size)
                ).all()
                for job in jobs:
                    log = verify_job_availability(db, job)
                    checked += 1
                    if log.outcome == "expired":
                        expired += 1
            return {"status": "ok", "checked": checked, "expired": expired}
        finally:
            engine.dispose()


@shared_task(name="hirest_workers.tasks.jobs.reconcile_outbox")
def reconcile_outbox(batch_size: int = 50) -> dict:
    """Reclaim expired outbox claims and mark stale pending events for retry."""
    from hiristai_database.job_models import OutboxEvent
    from sqlalchemy import select

    now = datetime.now(UTC)
    engine, sessions = _get_session_factory()
    reclaimed = 0
    processed = 0
    try:
        with sessions.begin() as db:
            stalled = db.scalars(
                select(OutboxEvent)
                .where(
                    OutboxEvent.status == "dispatched",
                    OutboxEvent.claim_expires_at < now,
                )
                .limit(batch_size)
            ).all()
            for ev in stalled:
                ev.status = "pending"
                ev.claim_token = None
                ev.claim_expires_at = None
                ev.next_attempt_at = now + timedelta(seconds=30)
                reclaimed += 1

            pending = db.scalars(
                select(OutboxEvent)
                .where(
                    OutboxEvent.status == "pending",
                    OutboxEvent.next_attempt_at <= now,
                )
                .limit(batch_size)
            ).all()
            for ev in pending:
                ev.attempts += 1
                try:
                    if ev.event_type in ("matching.refresh_requested", "resume.parsed"):
                        clerk_id = (ev.payload or {}).get("clerk_id")
                        if clerk_id:
                            from hirest_workers.tasks.matching import refresh_candidate_matching

                            refresh_candidate_matching.apply_async(
                                args=(clerk_id, False), queue="matching"
                            )
                    elif ev.event_type == "job.discovered":
                        from hirest_workers.tasks.matching import embed_new_jobs

                        embed_new_jobs.apply_async(args=(20,), queue="enrichment")
                    try:
                        from src.modules.notifications.application.event_consumer import (
                            consume_outbox_event,
                        )

                        consume_outbox_event(
                            db,
                            event_id=str(ev.id),
                            event_type=ev.event_type,
                            payload=ev.payload or {},
                        )
                    except ImportError:
                        pass
                    ev.status = "completed"
                    processed += 1
                except (ImportError, OSError, RuntimeError) as exc:
                    ev.last_error = str(exc)[:500]
                    if ev.attempts >= 5:
                        ev.status = "failed"
                    else:
                        ev.next_attempt_at = now + timedelta(seconds=min(300, 15 * ev.attempts))
        return {"status": "ok", "reclaimed": reclaimed, "processed": processed}
    finally:
        engine.dispose()
