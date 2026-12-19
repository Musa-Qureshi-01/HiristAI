"""Transactional offline staging and migration tests for all four remote feeds."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from importlib import import_module
from threading import Barrier
from uuid import uuid4

import httpx
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from hiristai_database.job_models import Job, JobSourceMapping, OutboxEvent
from hiristai_database.matching_models import Recommendation
from hiristai_database.models import Base
from hiristai_database.remote_feed_models import (
    RemoteFeedCheckpoint,
    RemoteFeedObservation,
    RemoteFeedRun,
    RemoteFeedSource,
)
from sqlalchemy import create_engine, event, func, inspect, select
from sqlalchemy.orm import sessionmaker
from src.modules.job_search import security
from src.modules.job_search.discovery.remote_execution import LEASE, RemoteFeedExecution
from src.modules.job_search.providers.registry import get_remote_feed_provider
from src.modules.job_search.tests.test_remote_providers import (
    HIMALAYAS,
    JOBICY,
    REMOTEOK,
    REMOTEOK_NOTICE,
    himalayas_page,
    jobicy_page,
    rss,
    rss_item,
)

MIGRATION = import_module("hiristai_database.migrations.versions.0019_remote_feed_staging")
SOURCE_IDS = {"himalayas", "jobicy", "remoteok", "weworkremotely"}


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 19, tzinfo=UTC)

    def __call__(self):
        return self.now

    def advance(self, delta):
        self.now += delta


@pytest.fixture
def storage(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'remote.sqlite'}")
    # Use the actual new migration alongside existing ORM tables.
    Base.metadata.create_all(
        engine, tables=[table for table in Base.metadata.sorted_tables if not table.name.startswith("remote_feed_")],
    )
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        MIGRATION.upgrade()
    yield engine, sessionmaker(engine)
    engine.dispose()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture(autouse=True)
def offline_dns(monkeypatch):
    monkeypatch.setattr(security, "_resolve_host_ips", lambda _host, _port: ("93.184.216.34",))


def transport(payload, *, status=200, headers=None):
    def handler(_request):
        if isinstance(payload, str):
            return httpx.Response(status, text=payload, headers=headers or {"Content-Type": "application/rss+xml"})
        return httpx.Response(status, json=payload, headers=headers)
    return httpx.MockTransport(handler)


def fixture_result(source, payload, cursor=None):
    adapter = get_remote_feed_provider(source, fixture_transport=transport(payload))
    return adapter.fetch_jobs(adapter.endpoint, config={"cursor": cursor, "max_pages": 1})


def execute(execution, source, payload, version=1, *, run_id=None, status=200, headers=None):
    return execution.run_fixture_page(
        source, run_id or uuid4(), expected_version=version,
        fixture_transport=transport(payload, status=status, headers=headers),
    )


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def assert_no_catalog_writes(db):
    for model in (Job, JobSourceMapping, Recommendation, OutboxEvent):
        assert count(db, model) == 0


def test_migration_seed_and_empty_rollback(storage):
    engine, sessions = storage
    with sessions() as db:
        sources = list(db.scalars(select(RemoteFeedSource)))
        assert {item.source_id for item in sources} == SOURCE_IDS
        assert all(not item.offline_enabled and item.configuration_version == 0 for item in sources)
        assert all(item.permission_metadata["approved_use"] == "offline_fixture_only" for item in sources)
        assert all(item.permission_metadata["live_release_review_required"] for item in sources)
        assert count(db, RemoteFeedCheckpoint) == count(db, RemoteFeedRun) == count(db, RemoteFeedObservation) == 0
        assert_no_catalog_writes(db)
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        MIGRATION.downgrade()
        assert not inspect(connection).has_table("remote_feed_sources")
        assert inspect(connection).has_table("jobs")
        assert inspect(connection).has_table("jobspy_board_states")
        MIGRATION.upgrade()
        assert inspect(connection).has_table("remote_feed_observations")


@pytest.mark.parametrize("source,payload,external_id", [
    ("himalayas", himalayas_page(HIMALAYAS), HIMALAYAS["guid"]),
    ("jobicy", jobicy_page(JOBICY), str(JOBICY["id"])),
    ("remoteok", [REMOTEOK_NOTICE, REMOTEOK], REMOTEOK["id"]),
    ("weworkremotely", rss(rss_item()), "https://weworkremotely.com/remote-jobs/example-software-engineer"),
])
def test_all_four_fixture_only_sources_stage_without_publication(storage, clock, source, payload, external_id):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    assert execute(execution, source, payload, version=0) == "not_claimed"
    assert execution.configure(source, enabled=True, expected_version=0) == 1
    assert execute(execution, source, payload) == "committed"
    with sessions() as db:
        observation = db.scalar(select(RemoteFeedObservation))
        assert observation.source_id == source
        assert observation.external_id == external_id
        assert observation.payload["raw_metadata"]["application_verification"] == "unverified"
        assert db.get(RemoteFeedCheckpoint, source).pages_committed == 1
        assert db.get(RemoteFeedCheckpoint, source).completed_at is not None
        assert db.get(RemoteFeedSource, source).active_run_id is None
        assert count(db, RemoteFeedRun) == 1
        assert_no_catalog_writes(db)


@pytest.mark.parametrize("source,page,first,second", [
    ("himalayas", himalayas_page, HIMALAYAS, dict(HIMALAYAS, guid="h-002")),
    ("jobicy", jobicy_page, JOBICY, dict(JOBICY, id=123457, url="https://jobicy.com/jobs/123457-next")),
])
def test_atomic_page_checkpoint_survives_restart(storage, clock, source, page, first, second):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure(source, enabled=True, expected_version=0)
    assert execute(execution, source, page(first, cursor="next")) == "committed"
    with sessions() as db:
        checkpoint = db.get(RemoteFeedCheckpoint, source)
        traversal = checkpoint.traversal_id
        assert checkpoint.cursor == "next"
        assert checkpoint.pages_committed == 1
        assert count(db, RemoteFeedObservation) == 1

    # New execution instance after a process restart sees exactly the committed cursor.
    execution = RemoteFeedExecution(sessions, clock=clock)
    calls = []

    def handler(request):
        calls.append(request.url.params["cursor"])
        return httpx.Response(200, json=page(second))

    assert execution.run_fixture_page(
        source, uuid4(), expected_version=1, fixture_transport=httpx.MockTransport(handler),
    ) == "committed"
    assert calls == ["next"]
    with sessions() as db:
        checkpoint = db.get(RemoteFeedCheckpoint, source)
        assert checkpoint.traversal_id == traversal
        assert checkpoint.pages_committed == 2 and checkpoint.cursor is None
        assert checkpoint.completed_at is not None
        assert count(db, RemoteFeedObservation) == 2
        assert_no_catalog_writes(db)


def test_crash_after_claim_and_stale_finisher_cannot_commit(storage, clock):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("jobicy", enabled=True, expected_version=0)
    first = execution.claim("jobicy", uuid4(), expected_version=1)
    assert first is not None
    assert execution.claim("jobicy", uuid4(), expected_version=1) is None
    clock.advance(LEASE + timedelta(seconds=1))
    second = execution.claim("jobicy", uuid4(), expected_version=1)
    assert second.cursor == first.cursor and second.traversal_id == first.traversal_id
    result = fixture_result("jobicy", jobicy_page(JOBICY))
    assert execution.finish(first, result) == "stale"
    assert execution.finish(second, result) == "committed"
    assert execution.finish(second, result) == "stale"
    with sessions() as db:
        assert db.get(RemoteFeedRun, first.run_id).status == "cancelled"
        assert count(db, RemoteFeedObservation) == 1
        assert_no_catalog_writes(db)


def test_database_write_failure_rolls_back_observations_and_checkpoint(storage, clock):
    engine, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("jobicy", enabled=True, expected_version=0)
    claim = execution.claim("jobicy", uuid4(), expected_version=1)
    result = fixture_result("jobicy", jobicy_page(JOBICY, cursor="resume"))

    def fail_insert(_connection, _cursor, statement, _parameters, _context, _executemany):
        if "INSERT INTO remote_feed_observations" in statement:
            raise RuntimeError("fixture write interrupted")

    event.listen(engine, "before_cursor_execute", fail_insert)
    try:
        with pytest.raises(RuntimeError, match="fixture write interrupted"):
            execution.finish(claim, result)
    finally:
        event.remove(engine, "before_cursor_execute", fail_insert)
    with sessions() as db:
        checkpoint = db.get(RemoteFeedCheckpoint, "jobicy")
        assert checkpoint.cursor is None and checkpoint.pages_committed == 0
        assert db.get(RemoteFeedRun, claim.run_id).status == "running"
        assert count(db, RemoteFeedObservation) == 0
    assert execution.finish(claim, result) == "committed"
    with sessions() as db:
        assert db.get(RemoteFeedCheckpoint, "jobicy").cursor == "resume"
        assert count(db, RemoteFeedObservation) == 1


def test_concurrent_claims_have_exactly_one_winner(storage, clock):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("himalayas", enabled=True, expected_version=0)
    barrier = Barrier(2)

    def claim():
        barrier.wait(timeout=5)
        return execution.claim("himalayas", uuid4(), expected_version=1)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [future.result(timeout=10) for future in (pool.submit(claim), pool.submit(claim))]
    assert sum(result is not None for result in results) == 1
    with sessions() as db:
        assert count(db, RemoteFeedRun) == 1


def test_blocked_retry_preserves_cursor_and_honors_retry_after(storage, clock):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("jobicy", enabled=True, expected_version=0)
    assert execute(execution, "jobicy", jobicy_page(JOBICY, cursor="resume")) == "committed"
    assert execute(execution, "jobicy", {}, status=429, headers={"Retry-After": "7200"}) == "blocked"
    with sessions() as db:
        checkpoint = db.get(RemoteFeedCheckpoint, "jobicy")
        assert checkpoint.cursor == "resume" and checkpoint.pages_committed == 1
        assert count(db, RemoteFeedObservation) == 1
        assert db.get(RemoteFeedSource, "jobicy").consecutive_failures == 1
    assert execution.claim("jobicy", uuid4(), expected_version=1) is None
    clock.advance(timedelta(hours=1, minutes=59))
    assert execution.claim("jobicy", uuid4(), expected_version=1) is None
    clock.advance(timedelta(minutes=1))
    second = dict(JOBICY, id=123457, url="https://jobicy.com/jobs/123457-next")
    assert execute(execution, "jobicy", jobicy_page(second)) == "committed"
    with sessions() as db:
        assert count(db, RemoteFeedObservation) == 2
        assert db.get(RemoteFeedSource, "jobicy").consecutive_failures == 0
        assert_no_catalog_writes(db)


def test_incomplete_page_is_atomic_and_retryable(storage, clock):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("himalayas", enabled=True, expected_version=0)
    assert execute(execution, "himalayas", himalayas_page(HIMALAYAS, cursor="next")) == "committed"
    second = dict(HIMALAYAS, guid="h-002")
    # M1 returns a valid row plus an invalid row. Neither advances this page.
    assert execute(execution, "himalayas", himalayas_page(second, dict(HIMALAYAS, guid="bad", title=None))) == "failed"
    with sessions() as db:
        assert count(db, RemoteFeedObservation) == 1
        checkpoint = db.get(RemoteFeedCheckpoint, "himalayas")
        assert checkpoint.cursor == "next" and checkpoint.completed_at is None
        assert checkpoint.pages_committed == 1
    clock.advance(timedelta(minutes=1))
    assert execute(execution, "himalayas", himalayas_page(second)) == "committed"
    with sessions() as db:
        assert count(db, RemoteFeedObservation) == 2
        assert db.get(RemoteFeedCheckpoint, "himalayas").completed_at is not None


def test_repeated_cursor_from_earlier_committed_page_is_rejected(storage, clock):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("himalayas", enabled=True, expected_version=0)
    assert execute(execution, "himalayas", himalayas_page(HIMALAYAS, cursor="one")) == "committed"
    assert execute(execution, "himalayas", himalayas_page(dict(HIMALAYAS, guid="h-002"), cursor="two")) == "committed"
    assert execute(execution, "himalayas", himalayas_page(dict(HIMALAYAS, guid="h-003"), cursor="one")) == "failed"
    with sessions() as db:
        checkpoint = db.get(RemoteFeedCheckpoint, "himalayas")
        assert checkpoint.cursor == "two" and checkpoint.pages_committed == 2
        assert count(db, RemoteFeedObservation) == 2
        assert db.scalar(select(RemoteFeedRun).where(RemoteFeedRun.status == "failed")).evidence["reason"] == "repeated_cursor"


def test_repeated_listing_across_pages_is_inconclusive(storage, clock):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("jobicy", enabled=True, expected_version=0)
    assert execute(execution, "jobicy", jobicy_page(JOBICY, cursor="one")) == "committed"
    assert execute(execution, "jobicy", jobicy_page(JOBICY, cursor="two")) == "failed"
    with sessions() as db:
        assert db.get(RemoteFeedCheckpoint, "jobicy").cursor == "one"
        assert count(db, RemoteFeedObservation) == 1


def test_jobicy_expired_cursor_resumes_from_first_page_without_closing_observations(storage, clock):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("jobicy", enabled=True, expected_version=0)
    first_run_id = uuid4()
    assert execute(execution, "jobicy", jobicy_page(JOBICY, cursor="expired"), run_id=first_run_id) == "committed"
    with sessions() as db:
        prior_traversal = db.get(RemoteFeedCheckpoint, "jobicy").traversal_id
    clock.advance(timedelta(hours=24))
    claim = execution.claim("jobicy", uuid4(), expected_version=1)
    assert claim.cursor is None and claim.page_number == 1
    assert claim.traversal_id != prior_traversal
    assert execution.finish(claim, fixture_result("jobicy", jobicy_page())) == "committed"
    with sessions() as db:
        assert count(db, RemoteFeedObservation) == 1
        observation = db.scalar(select(RemoteFeedObservation))
        assert observation.last_run_id == first_run_id


def test_disable_fences_active_claim_and_retains_checkpoint(storage, clock):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("himalayas", enabled=True, expected_version=0)
    assert execute(execution, "himalayas", himalayas_page(HIMALAYAS, cursor="resume")) == "committed"
    leased = execution.claim("himalayas", uuid4(), expected_version=1)
    assert execution.configure("himalayas", enabled=False, expected_version=1) == 2
    assert execution.configure("himalayas", enabled=True, expected_version=1) is None
    assert execution.finish(leased, fixture_result("himalayas", himalayas_page())) == "stale"
    assert execution.claim("himalayas", uuid4(), expected_version=2) is None
    assert execution.configure("himalayas", enabled=True, expected_version=2) == 3
    claim = execution.claim("himalayas", uuid4(), expected_version=3)
    assert claim.cursor == "resume" and claim.page_number == 2
    with sessions() as db:
        assert count(db, RemoteFeedObservation) == 1
        assert db.get(RemoteFeedRun, leased.run_id).status == "cancelled"


def test_completed_feed_cadence_and_upsert_across_traversals(storage, clock):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("remoteok", enabled=True, expected_version=0)
    assert execute(execution, "remoteok", [REMOTEOK_NOTICE, REMOTEOK]) == "committed"
    with sessions() as db:
        observation = db.scalar(select(RemoteFeedObservation))
        observation_id = observation.id
        first_seen = observation.first_seen_at
    assert execute(execution, "remoteok", [REMOTEOK_NOTICE]) == "not_claimed"
    clock.advance(timedelta(hours=6))
    assert execute(execution, "remoteok", [REMOTEOK_NOTICE, dict(REMOTEOK, position="Senior Engineer")]) == "committed"
    with sessions() as db:
        observation = db.scalar(select(RemoteFeedObservation))
        assert observation.id == observation_id and observation.first_seen_at == first_seen
        assert observation.payload["title"] == "Senior Engineer"
        assert observation.last_seen_at > first_seen
        assert count(db, RemoteFeedObservation) == 1
    clock.advance(timedelta(hours=6))
    assert execute(execution, "remoteok", [REMOTEOK_NOTICE]) == "committed"
    with sessions() as db:
        assert count(db, RemoteFeedObservation) == 1
        assert_no_catalog_writes(db)


def test_restart_preserves_history_and_cooldown(storage, clock):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("himalayas", enabled=True, expected_version=0)
    assert execute(execution, "himalayas", himalayas_page(HIMALAYAS, cursor="resume")) == "committed"
    assert execute(execution, "himalayas", {}, status=403) == "blocked"
    assert execution.restart_traversal("himalayas", expected_version=1)
    assert execution.claim("himalayas", uuid4(), expected_version=1) is None
    clock.advance(timedelta(hours=1))
    claim = execution.claim("himalayas", uuid4(), expected_version=1)
    assert claim.cursor is None and claim.page_number == 1
    with sessions() as db:
        assert count(db, RemoteFeedObservation) == 1
        assert count(db, RemoteFeedRun) == 3


def test_restart_does_not_allow_new_jobicy_traversal_before_poll_interval(storage, clock):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("jobicy", enabled=True, expected_version=0)
    assert execute(execution, "jobicy", jobicy_page(JOBICY, cursor="resume")) == "committed"
    assert execution.restart_traversal("jobicy", expected_version=1)
    assert execution.claim("jobicy", uuid4(), expected_version=1) is None
    clock.advance(timedelta(hours=1))
    claim = execution.claim("jobicy", uuid4(), expected_version=1)
    assert claim.cursor is None and claim.page_number == 1


def test_mismatched_result_and_catalog_verified_metadata_rejected(storage, clock):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("jobicy", enabled=True, expected_version=0)
    claim = execution.claim("jobicy", uuid4(), expected_version=1)
    result = fixture_result("himalayas", himalayas_page(HIMALAYAS))
    assert execution.finish(claim, result) == "failed"
    clock.advance(timedelta(minutes=1))
    claim = execution.claim("jobicy", uuid4(), expected_version=1)
    result = fixture_result("jobicy", jobicy_page(JOBICY))
    result.jobs[0].raw_metadata["application_verification"] = "verified"
    assert execution.finish(claim, result) == "failed"
    with sessions() as db:
        assert count(db, RemoteFeedObservation) == 0
        assert db.get(RemoteFeedCheckpoint, "jobicy").pages_committed == 0
        assert_no_catalog_writes(db)


def test_same_external_id_from_different_sources_is_staged_separately(storage, clock):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("jobicy", enabled=True, expected_version=0)
    execution.configure("remoteok", enabled=True, expected_version=0)
    row = dict(REMOTEOK, id=str(JOBICY["id"]), url=f"https://remoteok.com/remote-jobs/example-{JOBICY['id']}")
    assert execute(execution, "jobicy", jobicy_page(JOBICY)) == "committed"
    assert execute(execution, "remoteok", [REMOTEOK_NOTICE, row]) == "committed"
    with sessions() as db:
        assert {item.source_id for item in db.scalars(select(RemoteFeedObservation))} == {"jobicy", "remoteok"}
        assert count(db, RemoteFeedObservation) == 2


def test_tampered_source_url_is_rejected_without_advancing(storage, clock):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("jobicy", enabled=True, expected_version=0)
    claim = execution.claim("jobicy", uuid4(), expected_version=1)
    result = fixture_result("jobicy", jobicy_page(JOBICY))
    result.jobs[0].source_url = "https://127.0.0.1/private"
    assert execution.finish(claim, result) == "failed"
    with sessions() as db:
        assert count(db, RemoteFeedObservation) == 0
        assert db.get(RemoteFeedCheckpoint, "jobicy").pages_committed == 0


def test_empty_rollback_requires_offline_sources_disabled(storage, clock):
    engine, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("jobicy", enabled=True, expected_version=0)
    with (
        engine.begin() as connection, Operations.context(MigrationContext.configure(connection)),
        pytest.raises(RuntimeError, match="Disable offline remote feed sources"),
    ):
        MIGRATION.downgrade()
    assert execution.configure("jobicy", enabled=False, expected_version=1) == 2
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        MIGRATION.downgrade()
        assert not inspect(connection).has_table("remote_feed_sources")


def test_no_real_transport_or_unknown_source_can_run(storage, clock):
    _, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    with httpx.HTTPTransport() as real_transport, pytest.raises(TypeError, match="offline fixture"):
        execution.run_fixture_page("jobicy", uuid4(), expected_version=0, fixture_transport=real_transport)
    with pytest.raises(ValueError, match="Unsupported"):
        execution.configure("other", enabled=True, expected_version=0)
    with sessions() as db:
        assert count(db, RemoteFeedRun) == 0


def test_downgrade_refuses_to_delete_staging_history(storage, clock):
    engine, sessions = storage
    execution = RemoteFeedExecution(sessions, clock=clock)
    execution.configure("jobicy", enabled=True, expected_version=0)
    assert execute(execution, "jobicy", jobicy_page(JOBICY)) == "committed"
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        with pytest.raises(RuntimeError, match="staging history exists"):
            MIGRATION.downgrade()
        assert inspect(connection).has_table("remote_feed_observations")

