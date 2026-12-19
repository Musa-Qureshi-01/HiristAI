"""Rehearse remote-feed migrations and fenced staging on disposable PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from uuid import uuid4

import httpx
import pytest
from alembic import command
from hiristai_database.jobspy_models import JobSpyBoardState
from hiristai_database.migration import migration_config
from hiristai_database.remote_feed_models import (
    RemoteFeedCheckpoint,
    RemoteFeedObservation,
    RemoteFeedOpening,
    RemoteFeedRun,
    RemoteFeedSource,
    RemoteFeedVerificationCheck,
)
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.orm import sessionmaker
from test_jobspy_postgres_release import postgres as postgres  # noqa: PLC0414 - pytest fixture reuse

from hirest_workers.tasks.jobs import _ensure_api_on_path

BASELINE = "0015_company_listing_lifecycle"
PRIOR_HEAD = "0018_jobspy_india_boards"
HEAD = "0019_remote_feed_staging"


def test_postgres_remote_feed_migration_and_leases(postgres, monkeypatch):
    _ensure_api_on_path()
    from src.modules.job_search import security
    from src.modules.job_search.discovery.remote_execution import RemoteFeedExecution
    from src.modules.job_search.providers.registry import get_remote_feed_provider
    from src.modules.job_search.tests.test_remote_providers import HIMALAYAS, himalayas_page

    monkeypatch.setattr(security, "_resolve_host_ips", lambda _host, _port: ("93.184.216.34",))
    engine = create_engine(postgres)
    config = migration_config()
    config.attributes["url"] = postgres
    sessions = sessionmaker(engine)
    try:
        # The prior additive JobSpy revisions are exercised along with M2.
        # Earlier application revisions require pgvector, which is out of scope.
        command.stamp(config, BASELINE)
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE pre_remote_sentinel (id integer PRIMARY KEY)"))
            connection.execute(text("INSERT INTO pre_remote_sentinel VALUES (42)"))
        command.upgrade(config, PRIOR_HEAD)
        command.upgrade(config, HEAD)
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == HEAD
            inspector = inspect(connection)
            assert inspector.get_unique_constraints("remote_feed_observations")[0]["column_names"] == [
                "source_id", "external_id",
            ]
            assert inspector.has_table("jobspy_observations")
        with sessions() as db:
            assert len(list(db.scalars(select(RemoteFeedSource)))) == 4
            assert not any(source.offline_enabled for source in db.scalars(select(RemoteFeedSource)))
            assert len(list(db.scalars(select(JobSpyBoardState)))) == 5
        command.downgrade(config, PRIOR_HEAD)
        with engine.connect() as connection:
            assert not inspect(connection).has_table("remote_feed_sources")
            assert inspect(connection).has_table("jobspy_board_states")
            assert connection.scalar(text("SELECT id FROM pre_remote_sentinel")) == 42
        command.upgrade(config, HEAD)

        now = datetime(2026, 12, 19, tzinfo=UTC)
        execution = RemoteFeedExecution(sessions, clock=lambda: now)
        assert execution.configure("himalayas", enabled=True, expected_version=0) == 1
        barrier = Barrier(2)

        def claim():
            barrier.wait(timeout=5)
            return execution.claim("himalayas", uuid4(), expected_version=1)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [future.result(timeout=10) for future in (pool.submit(claim), pool.submit(claim))]
        winner = next(claim for claim in results if claim is not None)
        assert sum(claim is not None for claim in results) == 1

        def handler(_request):
            return httpx.Response(200, json=himalayas_page(HIMALAYAS, cursor="resume"))

        adapter = get_remote_feed_provider("himalayas", fixture_transport=httpx.MockTransport(handler))
        assert execution.finish(winner, adapter.fetch_jobs(adapter.endpoint)) == "committed"
        with sessions() as db:
            checkpoint = db.get(RemoteFeedCheckpoint, "himalayas")
            assert checkpoint.cursor == "resume"
            assert checkpoint.pages_committed == 1
            assert db.scalar(select(func.count()).select_from(RemoteFeedRun)) == 1
            assert db.scalar(select(func.count()).select_from(RemoteFeedObservation)) == 1
        with pytest.raises(RuntimeError, match="staging history exists"):
            command.downgrade(config, PRIOR_HEAD)
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == HEAD
            assert connection.scalar(text("SELECT id FROM pre_remote_sentinel")) == 42
    finally:
        engine.dispose()


def test_postgres_remote_verification_migration_and_concurrent_identity(postgres, monkeypatch):
    _ensure_api_on_path()
    from src.modules.job_search import security
    from src.modules.job_search.tests.test_remote_execution import Clock
    from src.modules.job_search.tests.test_remote_verification import fixture_pages, stage
    from src.modules.job_search.verification.remote_verification import (
        RemoteFeedVerification,
        offline_selection,
    )

    monkeypatch.setattr(security, "_resolve_host_ips", lambda _host, _port: ("93.184.216.34",))
    m3_head = "0020_remote_feed_verification"
    engine = create_engine(postgres)
    config = migration_config()
    config.attributes["url"] = postgres
    sessions = sessionmaker(engine)
    try:
        command.stamp(config, BASELINE)
        command.upgrade(config, HEAD)
        command.upgrade(config, m3_head)
        command.downgrade(config, HEAD)
        with engine.connect() as connection:
            assert inspect(connection).has_table("remote_feed_observations")
            assert not inspect(connection).has_table("remote_feed_verification_checks")
        command.upgrade(config, m3_head)
        clock = Clock()
        service = RemoteFeedVerification(sessions, clock=clock)
        first, raw1 = stage(sessions, clock, "himalayas")
        second, raw2 = stage(sessions, clock, "jobicy")
        ticket1, ticket2 = service.begin(first), service.begin(second)
        barrier = Barrier(2)

        def finish(source, ticket, raw):
            barrier.wait(timeout=5)
            return service.finish_fixture(ticket, **fixture_pages(source, raw))

        with ThreadPoolExecutor(max_workers=2) as pool:
            first_future = pool.submit(finish, "himalayas", ticket1, raw1)
            second_future = pool.submit(finish, "jobicy", ticket2, raw2)
            checks = [first_future.result(timeout=10), second_future.result(timeout=10)]
        assert all(check is not None for check in checks)
        with sessions() as db:
            observations = list(db.scalars(select(RemoteFeedObservation)))
            evidence = list(db.scalars(select(RemoteFeedVerificationCheck)))
            assert len(observations) == len(evidence) == 2
            assert db.scalar(select(func.count()).select_from(RemoteFeedOpening)) == 1
            assert evidence[0].opening_id == evidence[1].opening_id
            assert offline_selection(db, evidence[0].opening_id, now=clock()) is not None
        with pytest.raises(RuntimeError, match="verification history exists"):
            command.downgrade(config, HEAD)
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == m3_head
            assert inspect(connection).has_table("remote_feed_verification_checks")
    finally:
        engine.dispose()

