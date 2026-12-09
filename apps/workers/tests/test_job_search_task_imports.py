"""Ensure worker task entrypoints resolve the canonical Job Search exports."""

from __future__ import annotations

import sys
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

from hiristai_database.base import Base
from hiristai_database.job_models import Job, JobSource
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from hirest_workers.tasks import jobs


def _sessions():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)


def _unlocked(monkeypatch) -> None:
    @contextmanager
    def lock(_key: str, ttl_seconds: int = 300):
        yield True

    monkeypatch.setattr(jobs, "_distributed_lock", lock)


def test_discovery_task_imports_canonical_job_search_from_worker_layout(monkeypatch) -> None:
    jobs._ensure_api_on_path()
    api_root = str(Path(jobs.__file__).resolve().parents[5] / "apps" / "api")
    assert api_root in sys.path
    from src.modules import job_search
    from src.modules.jobs import ingestion as legacy_ingestion

    engine, sessions = _sessions()
    with sessions.begin() as db:
        db.add(
            JobSource(
                name="Worker import source",
                provider_type="greenhouse",
                board_token_or_url="fixture",
            )
        )

    called: list[str] = []

    def discover(_db, _source):
        called.append("canonical")
        return SimpleNamespace(jobs_created=2)

    monkeypatch.setattr(job_search, "run_source_discovery", discover)
    monkeypatch.setattr(
        legacy_ingestion,
        "run_source_discovery",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("legacy ingestion called")),
    )
    monkeypatch.setattr(jobs, "_get_session_factory", lambda: (engine, sessions))
    _unlocked(monkeypatch)

    result = jobs.discover_all_sources()

    assert called == ["canonical"]
    assert result == {"status": "ok", "sources_processed": 1, "jobs_created": 2}


def test_verification_task_imports_canonical_job_search_from_worker_layout(monkeypatch) -> None:
    jobs._ensure_api_on_path()
    api_root = str(Path(jobs.__file__).resolve().parents[5] / "apps" / "api")
    assert api_root in sys.path
    from src.modules import job_search
    from src.modules.jobs import ingestion as legacy_ingestion

    engine, sessions = _sessions()
    with sessions.begin() as db:
        db.add(
            Job(
                company_name="Worker import source",
                title="Backend Engineer",
                normalized_title="backend engineer",
                canonical_url="https://example.com/jobs/worker-import",
                description_text="Build backend services.",
                content_hash="worker-import",
                fingerprint="worker-import",
                status="active",
                last_verified_at=None,
            )
        )

    called: list[str] = []

    def verify(_db, job):
        called.append("canonical")
        job.verification_status = "verified"
        job.last_verified_at = datetime.now(UTC)
        return SimpleNamespace(outcome="active")

    monkeypatch.setattr(job_search, "verify_job_availability", verify)
    monkeypatch.setattr(
        legacy_ingestion,
        "verify_job_availability",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("legacy verification called")),
    )
    monkeypatch.setattr(jobs, "_get_session_factory", lambda: (engine, sessions))
    _unlocked(monkeypatch)

    result = jobs.verify_stale_jobs()

    assert called == ["canonical"]
    assert result == {"status": "ok", "checked": 1, "expired": 0}

