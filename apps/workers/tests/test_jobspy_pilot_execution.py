"""Database and worker integration tests for the offline pilot."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from importlib import import_module
from threading import Barrier
from uuid import uuid4

import pandas as pd
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from hiristai_database.job_models import Job, OutboxEvent
from hiristai_database.jobspy_models import JobSpyBoardState, JobSpyObservation, JobSpyPilotRun
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.orm import sessionmaker

from hirest_workers.tasks.jobs import _ensure_api_on_path, run_jobspy_pilot_fixture

_ensure_api_on_path()

from src.modules.job_search.discovery.jobspy_execution import (
    LEASE,
    RETRY_DELAYS,
    JobSpyPilotExecution,
)
from src.modules.job_search.providers.jobspy_provider import fetch_pilot_fixture

BOARDS = ("naukri", "indeed", "linkedin")
QUERY = "backend engineer"


@pytest.fixture
def database(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'pilot.sqlite3'}")
    migration = import_module("hiristai_database.migrations.versions.0016_jobspy_offline_pilot")
    with engine.begin() as connection:
        # Apply the real additive migration. Canonical tables serve as write sentinels.
        Job.__table__.metadata.tables["companies"].create(connection)
        Job.__table__.create(connection)
        OutboxEvent.__table__.create(connection)
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
    yield engine, sessionmaker(engine)
    engine.dispose()


def _frame(indices, board="naukri", *, partial=False):
    rows = [
        {
            "site": board, "id": f"job-{i}", "title": "Backend Engineer",
            "company": "Example employer", "job_url": f"https://{board}.example/jobs/{i}",
        }
        for i in indices
    ]
    frame = pd.DataFrame(rows, columns=["site", "id", "title", "company", "job_url"])
    if partial:
        frame.attrs["errors"] = {board: "response status code 429"}
    return frame


def _result(indices, board="naukri", *, partial=False):
    return fetch_pilot_fixture(
        board, QUERY, fixture_scrape=lambda **_: _frame(indices, board, partial=partial)
    )


@pytest.mark.parametrize(("board", "listing"), [
    ("glassdoor", "https://www.glassdoor.co.in/job-listing/j?jl=123"),
    ("bayt", "https://www.bayt.com/en/india/jobs/backend-engineer-123/"),
])
def test_approved_feed_resumes_past_previous_offset_and_preserves_progress(database, monkeypatch, board, listing):
    from urllib.parse import parse_qs, urlsplit

    import httpx
    from hiristai_database.jobspy_models import JobSpyFeedCheckpoint
    from src.modules.job_search.providers import jobspy_feed

    engine, sessions = database
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        import_module("hiristai_database.migrations.versions.0017_jobspy_offline_verify").upgrade()
        import_module("hiristai_database.migrations.versions.0018_jobspy_india_boards").upgrade()
    execution = JobSpyPilotExecution(sessions)
    with sessions() as db:
        assert not db.get(JobSpyBoardState, board).offline_enabled
    assert execution.configure(board, enabled=True, expected_version=0) == 1
    requests = []
    blocked = False

    def fetch(url, **options):
        assert options["allowed_hosts"] == frozenset({"feed.example"})
        cursor = parse_qs(urlsplit(url).query).get("cursor", ["0"])[0]
        requests.append(cursor)
        if blocked:
            return httpx.Response(429)
        start = int(cursor)
        jobs = [{
            "external_id": str(start + i), "title": "Backend Engineer",
            "company_name": "Example", "source_url": listing, "country": "India",
        } for i in range(20)]
        return httpx.Response(200, json={"jobs": jobs, "next_cursor": str(start + 20)})

    monkeypatch.setattr(jobspy_feed, "safe_http_get", fetch)

    def run():
        return execution.run_live(
            board, None, uuid4(), expected_version=1, recurring=True,
            config={"feed_url": "https://feed.example/approved"},
        )

    for _ in range(11):
        assert run() == "success"
    assert requests[-1] == "200"
    blocked = True
    assert run() == "blocked"
    assert run() == "not_claimed"
    with sessions() as db:
        assert db.get(JobSpyFeedCheckpoint, board).cursor == "220"
        assert db.scalar(select(func.count()).select_from(JobSpyObservation)) == 220
        assert db.scalar(select(func.count()).select_from(Job)) == 0


@pytest.mark.parametrize("board", BOARDS)
def test_worker_only_writes_observations_after_offline_admission(database, board):
    _, sessions = database
    run_id = uuid4()
    calls = []

    def scrape(**_):
        calls.append(True)
        with sessions() as db:
            assert db.get(JobSpyPilotRun, run_id).status == "running"
        return _frame(range(2), board)

    def run(version):
        return run_jobspy_pilot_fixture(
            sessions, board, QUERY, run_id, expected_version=version, fixture_scrape=scrape,
        )

    assert run(0) == "not_claimed"
    assert not calls
    execution = JobSpyPilotExecution(sessions)
    assert execution.configure(board, enabled=True, expected_version=0) == 1
    assert run(1) == "success"
    assert run(1) == "not_claimed"
    assert calls == [True]
    with sessions() as db:
        assert db.get(JobSpyPilotRun, run_id).configuration_version == 1
        assert db.scalar(select(func.count()).select_from(JobSpyObservation)) == 2
        assert db.scalar(select(func.count()).select_from(Job)) == 0
        assert db.scalar(select(func.count()).select_from(OutboxEvent)) == 0


def test_partial_retry_and_replay_preserve_ids_and_unseen_rows(database):
    _, sessions = database
    time = datetime(2026, 12, 11, tzinfo=UTC)
    execution = JobSpyPilotExecution(sessions, clock=lambda: time)
    assert execution.configure("naukri", enabled=True, expected_version=0) == 1

    def claim(run_id):
        return execution.claim("naukri", QUERY, run_id, expected_version=1)

    original, partial, retry, extra = (uuid4() for _ in range(4))
    assert claim(original)
    assert execution.finish("naukri", original, _result(range(20)))
    with sessions() as db:
        before = {row.external_id: row.id for row in db.scalars(select(JobSpyObservation))}
    time += timedelta(minutes=1)
    assert claim(partial)
    assert execution.finish("naukri", partial, _result(range(10), partial=True))
    assert not claim(retry)
    with sessions() as db:
        unseen = db.get(JobSpyObservation, before["job-19"])
        assert unseen.last_run_id == original
        assert db.get(JobSpyBoardState, "naukri").attempts == 1
        assert db.get(JobSpyPilotRun, partial).evidence["diagnostics"] == ["provider_blocked"]
    time += RETRY_DELAYS[0]
    assert claim(retry)
    assert execution.finish("naukri", retry, _result(range(20)))
    assert not execution.finish("naukri", retry, _result(range(20)))
    # The adapter cap is 20 rows, so the five extra observations use another batch.
    assert claim(extra)
    assert execution.finish("naukri", extra, _result(range(15, 25)))
    with sessions() as db:
        after = {row.external_id: row.id for row in db.scalars(select(JobSpyObservation))}
        assert len(after) == 25
        assert all(after[key] == value for key, value in before.items())
        assert db.get(JobSpyPilotRun, retry).evidence["new_observations"] == 0
        assert db.get(JobSpyPilotRun, extra).evidence["new_observations"] == 5
        assert db.scalar(select(func.count()).select_from(OutboxEvent)) == 0


def test_lease_expiry_replacement_and_disable_fence(database):
    _, sessions = database
    time = datetime(2026, 12, 11, tzinfo=UTC)
    execution = JobSpyPilotExecution(sessions, clock=lambda: time)
    assert execution.configure("naukri", enabled=True, expected_version=0) == 1
    old, replacement, pending = (uuid4() for _ in range(3))

    def claim(run_id):
        return execution.claim("naukri", QUERY, run_id, expected_version=1)

    assert claim(old)
    time += LEASE
    assert not claim(replacement)
    assert not execution.finish("naukri", old, _result([9]))
    time += RETRY_DELAYS[0]
    assert claim(replacement)
    assert execution.finish("naukri", replacement, _result([1]))
    assert claim(pending)
    assert execution.configure("naukri", enabled=False, expected_version=1) == 2
    assert execution.configure("naukri", enabled=True, expected_version=1) is None
    assert execution.configure("naukri", enabled=True, expected_version=2) == 3
    assert not claim(uuid4())
    assert not execution.finish("naukri", pending, _result([2]))
    assert not execution.finish("naukri", old, _result([9]))
    with sessions() as db:
        assert db.get(JobSpyPilotRun, old).evidence["reason"] == "lease_expired"
        assert db.get(JobSpyPilotRun, pending).evidence["reason"] == "disabled"
        assert db.scalar(select(JobSpyObservation)).last_run_id == replacement
    engine, _ = database
    migration = import_module("hiristai_database.migrations.versions.0016_jobspy_offline_pilot")
    with (
        engine.begin() as connection,
        Operations.context(MigrationContext.configure(connection)),
        pytest.raises(RuntimeError, match="history exists"),
    ):
        migration.downgrade()


def test_retry_exhaustion_and_concurrent_claims(database):
    _, sessions = database
    time = datetime(2026, 12, 11, tzinfo=UTC)
    execution = JobSpyPilotExecution(sessions, clock=lambda: time)
    assert execution.configure("naukri", enabled=True, expected_version=0) == 1
    barrier = Barrier(2)
    run_ids = [uuid4(), uuid4()]

    def claim(run_id):
        return execution.claim("naukri", QUERY, run_id, expected_version=1)

    def race(run_id):
        barrier.wait(timeout=5)
        return claim(run_id)

    with ThreadPoolExecutor(max_workers=2) as pool:
        winners = list(pool.map(race, run_ids))
    assert winners.count(True) == 1
    blocked = _result([], partial=True)
    assert execution.finish("naukri", run_ids[winners.index(True)], blocked)
    for delay in RETRY_DELAYS:
        time += delay
        run_id = uuid4()
        assert claim(run_id)
        assert execution.finish("naukri", run_id, blocked)
    with sessions() as db:
        assert db.get(JobSpyPilotRun, run_id).evidence["retry_exhausted"] is True
    time += timedelta(days=1)
    assert not claim(uuid4())
    assert execution.configure("indeed", enabled=True, expected_version=0) == 1
    assert execution.claim("indeed", QUERY, uuid4(), expected_version=1)


def test_recurring_query_respects_cooldown_then_releases_previous_query(database):
    _, sessions = database
    time = datetime(2026, 12, 13, tzinfo=UTC)
    execution = JobSpyPilotExecution(sessions, clock=lambda: time)
    assert execution.configure("naukri", enabled=True, expected_version=0) == 1
    first = uuid4()
    assert execution.claim("naukri", QUERY, first, expected_version=1)
    assert execution.finish("naukri", first, _result([], partial=True))
    second = uuid4()
    assert not execution.claim("naukri", "data science", second, expected_version=1, recurring=True)
    time += timedelta(minutes=30)
    assert execution.claim("naukri", "data science", second, expected_version=1, recurring=True)
    with sessions() as db:
        assert db.get(JobSpyPilotRun, second).attempt == 1


def test_technical_scan_filters_and_advances_by_raw_batch(database, monkeypatch):
    from src.modules.job_search.discovery.jobspy_execution import TECHNICAL_SCAN
    from src.modules.job_search.providers.jobspy_provider import JobSpyProvider

    _, sessions = database
    execution = JobSpyPilotExecution(sessions)
    assert execution.configure("naukri", enabled=True, expected_version=0) == 1
    base = _result(range(5))
    examples = [
        ("Mechanical Engineer", "Minimum qualification: B.Tech in Mechanical Engineering"),
        ("Data Scientist", "Education: Bachelor's degree in Computer Science"),
        ("Sales Executive", "B.Tech required"),
        ("DevOps Engineer", "B.Tech preferred"),
        ("Embedded Systems Engineer", "Three years of relevant experience"),
    ]
    for posting, (title, description) in zip(base.jobs, examples, strict=True):
        posting.title = title
        posting.description_html_or_text = description
    base.diagnostics["raw_count"] = 5
    offsets = []

    def fetch(self, query, *, config):
        assert query == ""
        assert config["fetch_description"] is True
        assert config["results_wanted"] == 5
        offsets.append(config["offset"])
        return base.model_copy(deep=True)

    monkeypatch.setattr(JobSpyProvider, "fetch_jobs", fetch)
    for _ in range(2):
        assert execution.run_live(
            "naukri", None, uuid4(), expected_version=1, config={}, recurring=True,
        ) == "success"
    assert offsets == [0, 5]
    with sessions() as db:
        assert set(db.scalars(select(JobSpyPilotRun.query))) == {TECHNICAL_SCAN}
        observations = db.scalars(select(JobSpyObservation))
        assert {
            row.external_id: row.payload["raw_metadata"]["degree_requirement"]
            for row in observations
        } == {
            "job-0": "btech_or_equivalent_listed",
            "job-1": "btech_or_equivalent_listed",
            "job-3": "unknown",
            "job-4": "unknown",
        }


@pytest.mark.parametrize(("title", "description", "expected"), [
    ("IT Support Specialist", "", "unknown"),
    ("SOC Analyst", "", "unknown"),
    ("CNC Operator", "Qualification: B.Tech in Mechanical Engineering", "btech_or_equivalent_listed"),
    ("Production Supervisor/Production Incharge", "Troubleshoot and repair PLC controls", "unknown"),
    ("Production Supervisor/Production Incharge", "Manage shift schedules and attendance", None),
    ("Hiring for Chat Support Customer Support", "Help customers via chat", None),
    ("Assistant Manager - Warehousing & Customer Service", "", None),
])
def test_technical_scan_handles_nonengineering_titles(title, description, expected):
    from src.modules.job_search.discovery.jobspy_technical import technical_degree_requirement

    posting = _result([1]).jobs[0]
    posting.title = title
    posting.description_html_or_text = description
    assert technical_degree_requirement(posting) == expected


def test_disable_during_fixture_fetch_blocks_finalize(database):
    _, sessions = database
    execution = JobSpyPilotExecution(sessions)
    assert execution.configure("linkedin", enabled=True, expected_version=0) == 1
    run_id = uuid4()

    def scrape(**_):
        assert execution.configure("linkedin", enabled=False, expected_version=1) == 2
        return _frame([1], "linkedin")

    assert run_jobspy_pilot_fixture(
        sessions, "linkedin", QUERY, run_id, expected_version=1, fixture_scrape=scrape,
    ) == "stale"
    with sessions() as db:
        assert db.get(JobSpyPilotRun, run_id).evidence == {"reason": "disabled"}
        assert db.scalar(select(func.count()).select_from(JobSpyObservation)) == 0


def test_empty_migration_can_downgrade(database):
    engine, _ = database
    migration = import_module("hiristai_database.migrations.versions.0016_jobspy_offline_pilot")
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        migration.downgrade()
        assert all(not name.startswith("jobspy_") for name in inspect(connection).get_table_names())
