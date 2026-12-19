"""Celery tasks for Job Discovery, Verification, Outbox Relay, and Reconciliation."""

from __future__ import annotations

import logging
import os
import sys
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import redis
from celery import shared_task

logger = logging.getLogger(__name__)


def _ensure_api_on_path() -> None:
    api_root = Path(__file__).resolve().parents[5] / "apps" / "api"
    if str(api_root) not in sys.path:
        sys.path.insert(0, str(api_root))


def collect_jobspy_pilot_fixture(board, query, *, fixture_scrape):
    """Offline smoke entrypoint. This is deliberately absent from the Celery registry."""
    _ensure_api_on_path()
    from src.modules.job_search.providers.jobspy_provider import fetch_pilot_fixture

    return fetch_pilot_fixture(board, query, fixture_scrape=fixture_scrape)


def run_jobspy_pilot_fixture(sessions, board, query, run_id, *, expected_version, fixture_scrape):
    """Run a fixture against the caller's test database without registering a task."""
    _ensure_api_on_path()
    from src.modules.job_search.discovery.jobspy_execution import JobSpyPilotExecution

    return JobSpyPilotExecution(sessions).run_fixture(
        board, query, run_id, expected_version=expected_version, fixture_scrape=fixture_scrape
    )


@shared_task(name="hirest_workers.tasks.jobs.run_jobspy_board", soft_time_limit=150, time_limit=180)
def run_jobspy_board(board: str, query: str | None = None, *, recurring: bool = False) -> dict:
    """Collect and persist one live JobSpy board when the safe-off flag is enabled."""
    _ensure_api_on_path()
    from src.modules.job_search.discovery.jobspy_execution import JobSpyPilotExecution
    from src.modules.job_search.providers.jobspy_provider import FEED_BOARDS, PILOT_BOARDS

    from hirest_workers.config import WorkerConfig

    cfg = WorkerConfig()
    boards = {item.strip() for item in cfg.jobspy_boards.split(",") if item.strip()}
    if not cfg.jobspy_enabled or board not in boards or board not in PILOT_BOARDS:
        return {"status": "disabled", "board": board}
    if board == "linkedin" and not cfg.jobspy_proxy:
        return {"status": "proxy_required", "board": board}
    feed_url = {
        "glassdoor": cfg.jobspy_glassdoor_feed_url, "bayt": cfg.jobspy_bayt_feed_url,
    }.get(board)
    if board in FEED_BOARDS and not feed_url:
        return {"status": "feed_required", "board": board}
    engine, sessions = _get_session_factory()
    execution = JobSpyPilotExecution(sessions)
    try:
        version = execution.ensure_enabled(board)
        run_id = uuid4()
        result = execution.run_live(
            board, query, run_id, expected_version=version,
            recurring=recurring,
            config={
                "location": "India",
                "country_indeed": "India",
                "hours_old": cfg.jobspy_hours_old,
                "proxy": cfg.jobspy_proxy if board == "linkedin" else None,
                "feed_url": feed_url,
            },
        )
        return {"status": result, "board": board, "run_id": str(run_id)}
    finally:
        engine.dispose()


@shared_task(name="hirest_workers.tasks.jobs.dispatch_jobspy_pilot")
def dispatch_jobspy_pilot() -> dict:
    """Publish independent live JobSpy collection tasks for configured boards."""
    _ensure_api_on_path()
    from hirest_workers.config import WorkerConfig

    cfg = WorkerConfig()
    if not cfg.jobspy_enabled:
        return {"status": "disabled", "published": 0}
    boards = [item.strip() for item in cfg.jobspy_boards.split(",") if item.strip()]
    published = 0
    for board in boards:
        run_jobspy_board.apply_async(
            args=(board,), kwargs={"recurring": True},
            queue="discovery", expires=120,
        )
        published += 1
    return {"status": "ok", "published": published, "boards": boards}


@shared_task(name="hirest_workers.tasks.jobs.verify_jobspy_board", soft_time_limit=100, time_limit=110)
def verify_jobspy_board(board: str) -> dict:
    """Verify a small batch on one approved board."""
    _ensure_api_on_path()
    from src.modules.job_search.verification.jobspy_live import DISPLAY_BOARDS, verify_saved_board

    from hirest_workers.config import WorkerConfig

    cfg = WorkerConfig()
    boards = {part.strip() for part in cfg.jobspy_boards.split(",")}
    publish = {part.strip() for part in cfg.jobspy_publish_boards.split(",")}
    if not cfg.jobspy_publication_enabled or board not in boards & publish or board not in DISPLAY_BOARDS:
        return {"status": "disabled", "board": board}
    engine, sessions = _get_session_factory()
    try:
        employer_hosts = frozenset(
            host.strip().lower() for host in cfg.jobspy_employer_hosts.split(",") if host.strip()
        )
        return verify_saved_board(sessions, board, employer_hosts=employer_hosts)
    finally:
        engine.dispose()


@contextmanager
def _distributed_lock(lock_key: str, ttl_seconds: int = 300):
    """Best-effort Redis distributed lock to prevent concurrent Beat overlaps."""
    from hirest_workers.config import WorkerConfig

    broker_url = WorkerConfig().redis_broker_url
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
        from src.modules.job_search import run_source_discovery

        engine, sessions = _get_session_factory()
        runs = 0
        created = 0
        try:
            with sessions.begin() as db:
                sources = db.scalars(select(JobSource).where(
                    JobSource.enabled.is_(True), JobSource.source_kind == "general",
                )).all()
                for source in sources:
                    run = run_source_discovery(db, source)
                    runs += 1
                    created += run.jobs_created
            return {"status": "ok", "sources_processed": runs, "jobs_created": created}
        finally:
            engine.dispose()


def _company_collection_enabled() -> bool:
    from hirest_workers.config import WorkerConfig

    cfg = WorkerConfig()
    return cfg.company_dispatch_enabled and cfg.company_collection_enabled


@shared_task(name="hirest_workers.tasks.jobs.dispatch_due_company_sources")
def dispatch_due_company_sources() -> dict:
    _ensure_api_on_path()
    from src.modules.job_search.discovery.company_execution import (
        PUBLICATION_LEASE,
        CompanyExecution,
    )

    if not _company_collection_enabled():
        return {"status": "disabled", "published": 0, "publish_failures": 0}

    def publish(claim):
        app = run_company_source.app
        options = {
            **app.conf.broker_transport_options,
            "socket_connect_timeout": 2,
            "socket_timeout": 3,
            "retry_on_timeout": False,
        }
        with app.connection_for_write(transport_options=options) as connection:
            run_company_source.apply_async(
                args=(str(claim.source_id), str(claim.run_id), claim.fence),
                expires=int(PUBLICATION_LEASE.total_seconds()), retry=False, connection=connection,
            )

    engine, sessions = _get_session_factory()
    try:
        return CompanyExecution(sessions, enabled=_company_collection_enabled).dispatch(publish)
    finally:
        engine.dispose()


@shared_task(name="hirest_workers.tasks.jobs.run_company_source", soft_time_limit=150, time_limit=180)
def run_company_source(source_id: str, run_id: str, fence: int) -> dict:
    _ensure_api_on_path()
    from src.modules.job_search.discovery.company_execution import Claim, CompanyExecution

    if not _company_collection_enabled():
        return {"status": "disabled", "run_id": run_id}
    engine, sessions = _get_session_factory()
    try:
        status = CompanyExecution(sessions, enabled=_company_collection_enabled).execute(Claim(UUID(source_id), UUID(run_id), fence))
        return {"status": status, "run_id": run_id}
    finally:
        engine.dispose()


@shared_task(name="hirest_workers.tasks.jobs.revoke_company_claims")
def revoke_company_claims() -> dict:
    _ensure_api_on_path()
    from src.modules.job_search.discovery.company_execution import CompanyExecution

    engine, sessions = _get_session_factory()
    try:
        return {"status": "ok", "revoked": CompanyExecution(sessions, enabled=_company_collection_enabled).revoke_claims()}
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
        from src.modules.job_search import verify_job_availability

        engine, sessions = _get_session_factory()
        checked = 0
        expired = 0
        try:
            with sessions.begin() as db:
                job_ids = db.scalars(
                    select(Job.id)
                    .where(Job.status == "active")
                    .order_by(Job.last_verified_at.asc().nullsfirst())
                    .limit(batch_size)
                ).all()
            for job_id in job_ids:
                with sessions.begin() as db:
                    job = db.get(Job, job_id)
                    if job is None or job.status != "active":
                        continue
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
