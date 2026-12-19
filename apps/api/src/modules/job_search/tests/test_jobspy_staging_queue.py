"""Opt-in fixture rehearsal using a packaged worker, Redis and disposable PostgreSQL."""

import os
from importlib import import_module
from threading import Event
from unittest.mock import patch
from uuid import UUID, uuid4

import pandas as pd
import pytest
from alembic import command
from hiristai_database.job_models import Job, OutboxEvent
from hiristai_database.jobspy_models import (
    JobSpyBoardState,
    JobSpyObservation,
    JobSpyPilotRun,
    JobSpyVerificationCheck,
)
from hiristai_database.migration import migration_config
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker
from src.modules.job_search.discovery.jobspy_execution import JobSpyPilotExecution
from src.modules.job_search.tests.test_jobspy_verification import SITES, pages
from src.modules.job_search.verification.jobspy_evidence import verify_fixture
from src.modules.job_search.verification.jobspy_pilot import JobSpyPilotVerification

pytestmark = pytest.mark.skipif(
    os.environ.get("JOBSPY_STAGING_REHEARSAL") != "1",
    reason="Run with the isolated JobSpy staging Compose project.",
)


@pytest.fixture
def staging_sessions():
    url = URL.create(
        "postgresql+psycopg", username="rehearsal", password="disposable-fixture-password",
        host="127.0.0.1", port=5432, database="jobspy_staging_rehearsal",
    )
    engine = create_engine(url, connect_args={"connect_timeout": 5}, hide_parameters=True)
    try:
        with engine.connect() as db:
            assert db.scalar(text("SELECT current_database()")) == "jobspy_staging_rehearsal"
            assert not inspect(db).get_table_names(), "Rehearsal database must be empty."
        config = migration_config()
        config.attributes["url"] = url
        command.upgrade(config, "head")
        yield sessionmaker(engine)
    finally:
        engine.dispose()


def test_staging_worker_queues_and_per_board_rollback(staging_sessions):
    from celery.contrib.testing.worker import start_worker
    from hirest_workers.tasks.jobs import run_jobspy_pilot_fixture

    sessions = staging_sessions
    execution = JobSpyPilotExecution(sessions)
    verifier = JobSpyPilotVerification(sessions)
    module = import_module("hirest_workers.celery_app")
    app = module.create_celery_app()
    assert app.conf.broker_url == "redis://127.0.0.1:6379/0"
    assert app.conf.result_backend == "redis://127.0.0.1:6379/1"
    assert all("jobspy" not in entry["task"] for entry in app.conf.beat_schedule.values())
    entered_verification = Event()
    release_verification = Event()

    @app.task(name="jobspy_offline_staging.collect", shared=False)
    def collect(board, run_id, version):
        frame = pd.DataFrame([{
            "site": board, "id": "fixture-staging-job", "title": "Backend Engineer",
            "company": "Example", "job_url": SITES[board],
        }])
        return run_jobspy_pilot_fixture(
            sessions, board, "engineer", UUID(run_id), expected_version=version,
            fixture_scrape=lambda **_: frame,
        )

    @app.task(name="jobspy_offline_staging.verify", shared=False)
    def verify(observation_id, *, hold=False):
        ticket = verifier.begin(UUID(observation_id))
        if ticket is None:
            return "not_admitted"
        fixture = pages(ticket.board, apply="closed" if hold else "company")
        result = verify_fixture(ticket.board, ticket.posting, **fixture)
        if hold:
            entered_verification.set()
            if not release_verification.wait(timeout=20):
                raise RuntimeError("Timed out waiting for fixture rollback.")
        opening = verifier.finish(ticket, result)
        return str(opening) if opening else "stale"

    discovery = app.amqp.router.route({}, "hirest_workers.tasks.scheduled.run_discovery")["queue"].name
    verification = app.amqp.router.route({}, "hirest_workers.tasks.scheduled.run_verification")["queue"].name
    assert (discovery, verification) == ("discovery", "verification")
    with sessions() as db:
        assert {(row.board, row.offline_enabled) for row in db.scalars(
            select(JobSpyBoardState),
        )} == {(board, False) for board in SITES}

    with (
        patch.object(module, "validate_jobspy_package", wraps=module.validate_jobspy_package) as health,
        start_worker(app, queues=[discovery, verification], perform_ping_check=False, shutdown_timeout=10),
    ):
        health.assert_called_once()
        assert all("jobspy_pilot" not in task for task in app.tasks)
        openings = set()
        observation_ids = {}
        for board in SITES:
            assert execution.configure(board, enabled=True, expected_version=0) == 1
            result = collect.apply_async(args=(board, str(uuid4()), 1), queue=discovery)
            assert result.get(timeout=10) == "success"
            with sessions() as db:
                observation_ids[board] = db.scalar(select(JobSpyObservation.id).where(
                    JobSpyObservation.board == board,
                ))
            result = verify.apply_async(args=(str(observation_ids[board]),), queue=verification)
            openings.add(UUID(result.get(timeout=10)))
        assert len(openings) == 1

        for board, observation_id in observation_ids.items():
            entered_verification.clear()
            release_verification.clear()
            held = verify.apply_async(args=(str(observation_id),), kwargs={"hold": True}, queue=verification)
            try:
                assert entered_verification.wait(timeout=10)
                queued = collect.apply_async(args=(board, str(uuid4()), 1), queue=discovery)
                assert execution.configure(board, enabled=False, expected_version=1) == 2
            finally:
                release_verification.set()
            assert held.get(timeout=10) == "stale"
            assert queued.get(timeout=10) == "not_claimed"
            with sessions() as db:
                other = next(
                    (row.board for row in db.scalars(select(JobSpyBoardState))
                     if row.board != board and row.offline_enabled),
                    None,
                )
            if other:
                healthy = collect.apply_async(args=(other, str(uuid4()), 1), queue=discovery)
                assert healthy.get(timeout=10) == "success"

    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(JobSpyObservation)) == 3
        assert db.scalar(select(func.count()).select_from(JobSpyPilotRun)) == 5
        assert db.scalar(select(func.count()).select_from(JobSpyVerificationCheck)) == 3
        assert db.scalar(select(func.count()).select_from(Job)) == 0
        assert db.scalar(select(func.count()).select_from(OutboxEvent)) == 0
        assert not db.scalars(select(JobSpyBoardState).where(JobSpyBoardState.offline_enabled)).all()
