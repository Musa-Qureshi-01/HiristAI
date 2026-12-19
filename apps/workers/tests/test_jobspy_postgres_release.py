"""Opt-in rehearsal against a new disposable loopback PostgreSQL cluster."""

import os
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pandas as pd
import pytest
from alembic import command
from hiristai_database.jobspy_models import (
    JobSpyBoardState,
    JobSpyObservation,
    JobSpyVerificationEpoch,
)
from hiristai_database.migration import migration_config
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from hirest_workers.tasks.jobs import _ensure_api_on_path

BASELINE = "0015_company_listing_lifecycle"
PILOT_HEAD = "0017_jobspy_offline_verify"
BOARDS = ("naukri", "indeed", "linkedin")


@pytest.fixture
def postgres(tmp_path):
    pgbin = os.environ.get("JOBSPY_TEST_PGBIN")
    if not pgbin:
        pytest.skip("Set JOBSPY_TEST_PGBIN to rehearse the pilot on disposable PostgreSQL.")
    cluster = tmp_path / "pgdata"
    password_file = tmp_path / "password"
    password = uuid4().hex
    password_file.write_text(password, encoding="ascii")
    ctl = str(Path(pgbin) / "pg_ctl")
    try:
        subprocess.run(
            [str(Path(pgbin) / "initdb"), "-D", str(cluster), "-U", "tester",
             "-A", "scram-sha-256", "--pwfile", str(password_file), "--no-locale", "-E", "UTF8"],
            check=True, capture_output=True, timeout=50,
        )
    finally:
        password_file.unlink(missing_ok=True)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    try:
        subprocess.run(
            [ctl, "-D", str(cluster), "-l", str(tmp_path / "postgres.log"),
             "-o", f"-h 127.0.0.1 -p {port}", "-w", "-t", "20", "start"],
            check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=25,
        )
        yield URL.create(
            "postgresql+psycopg", username="tester", password=password,
            host="127.0.0.1", port=port, database="postgres",
        )
    finally:
        stopped = subprocess.run(
            [ctl, "-D", str(cluster), "-w", "-t", "15", "-m", "fast", "stop"],
            check=False, capture_output=True, timeout=20,
        )
        if (cluster / "postmaster.pid").exists() and stopped.returncode:
            pytest.fail("Disposable PostgreSQL cluster did not stop.")


def test_postgres_upgrade_and_board_rollback(postgres):
    _ensure_api_on_path()
    from src.modules.job_search.discovery.jobspy_execution import JobSpyPilotExecution
    from src.modules.job_search.providers.jobspy_provider import fetch_pilot_fixture
    from src.modules.job_search.verification.jobspy_evidence import Verification
    from src.modules.job_search.verification.jobspy_pilot import JobSpyPilotVerification

    engine = create_engine(postgres)
    config = migration_config()
    config.attributes["url"] = postgres
    sessions = sessionmaker(engine)
    try:
        # The pilot revisions are standalone additions after 0015. This target
        # deliberately needs no pgvector installation or prior migration replay.
        command.stamp(config, BASELINE)
        with engine.begin() as db:
            db.execute(text("CREATE TABLE pre_pilot_sentinel (id integer PRIMARY KEY)"))
            db.execute(text("INSERT INTO pre_pilot_sentinel VALUES (42)"))
        command.upgrade(config, PILOT_HEAD)
        with engine.connect() as db:
            inspector = inspect(db)
            assert inspector.get_unique_constraints("jobspy_observations")[0]["column_names"] == [
                "board", "external_id",
            ]
            assert inspector.get_foreign_keys("jobspy_apply_paths")
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == PILOT_HEAD
        command.downgrade(config, BASELINE)
        with engine.connect() as db:
            assert not inspect(db).has_table("jobspy_board_states")
            assert db.scalar(text("SELECT id FROM pre_pilot_sentinel")) == 42
        command.upgrade(config, PILOT_HEAD)
        with sessions() as db:
            assert {(row.board, row.offline_enabled) for row in db.scalars(
                select(JobSpyBoardState),
            )} == {(board, False) for board in BOARDS}
            assert db.get(JobSpyVerificationEpoch, 1).revision == 0
        execution = JobSpyPilotExecution(sessions)
        verifier = JobSpyPilotVerification(sessions)
        for board in BOARDS:
            assert execution.configure(board, enabled=True, expected_version=0) == 1
            frame = pd.DataFrame([{
                "site": board, "id": "fixture-posting", "title": "Backend Engineer",
                "company": "Fixture employer", "job_url": "https://employer.example/jobs/1",
            }])
            result = fetch_pilot_fixture(board, "fixture engineer", fixture_scrape=lambda frame=frame, **_: frame)
            seed = uuid4()
            assert execution.claim(board, "fixture engineer", seed, expected_version=1)
            assert execution.finish(board, seed, result)
            with sessions() as db:
                observation = db.scalar(select(JobSpyObservation).where(JobSpyObservation.board == board))
                ticket = verifier.begin(observation.id)
            assert ticket is not None
            barrier = Barrier(2)
            run_ids = (uuid4(), uuid4())

            def claim(run_id, board=board, barrier=barrier):
                barrier.wait(timeout=5)
                return execution.claim(board, "fixture engineer", run_id, expected_version=1)

            with ThreadPoolExecutor(max_workers=2) as pool:
                claimed = list(pool.map(claim, run_ids))
            assert claimed.count(True) == 1
            assert execution.configure(board, enabled=False, expected_version=1) == 2
            assert not execution.claim(board, "fixture engineer", uuid4(), expected_version=1)
            assert not execution.finish(board, run_ids[claimed.index(True)], result)
            assert verifier.finish(ticket, Verification("temporarily_failed", "no_response")) is None
        with engine.connect() as db:
            assert db.scalar(text("SELECT count(*) FROM jobspy_pilot_runs WHERE status = 'cancelled'")) == 3
            assert db.scalar(text("SELECT count(*) FROM jobspy_observations")) == 3
            assert db.scalar(text("SELECT count(*) FROM jobspy_verification_checks")) == 0
            assert db.scalar(text("SELECT id FROM pre_pilot_sentinel")) == 42
        with pytest.raises(RuntimeError, match="JobSpy history exists"):
            command.downgrade(config, BASELINE)
        assert execution.configure("naukri", enabled=True, expected_version=2) == 3
        run_id = uuid4()
        frame["site"] = "naukri"
        staged = fetch_pilot_fixture("naukri", "fixture engineer", fixture_scrape=lambda **_: frame)
        assert execution.claim("naukri", "fixture engineer", run_id, expected_version=3)
        assert execution.finish("naukri", run_id, staged)
        with sessions() as db:
            observation_id = db.scalar(select(JobSpyObservation.id).where(
                JobSpyObservation.board == "naukri",
            ))
        ticket = verifier.begin(observation_id)
        assert ticket is not None
        verifier.finish(ticket, Verification("temporarily_failed", "no_response"))
        with pytest.raises(RuntimeError, match="JobSpy verification history exists"):
            command.downgrade(config, "0016_jobspy_offline_pilot")
        with engine.connect() as db:
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == PILOT_HEAD
        assert execution.configure("naukri", enabled=False, expected_version=3) == 4
    finally:
        engine.dispose()
