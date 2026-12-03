from threading import Event

import pytest
from hiristai_database.engine import application_engine
from hiristai_database.migration import expected_revisions
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError, TimeoutError
from src import main


def test_readiness_recovers_and_liveness_stays_up(client, database):
    engine = create_engine(
        database.replace("postgresql://", "postgresql+psycopg://", 1)
    )
    try:
        assert client.get("/ready").status_code == 200
        with engine.begin() as conn:
            conn.execute(text("LOCK TABLE alembic_version IN ACCESS EXCLUSIVE MODE"))
            assert client.get("/ready").status_code == 503
            assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200
        with engine.begin() as conn:
            conn.execute(text("UPDATE alembic_version SET version_num = 'unexpected'"))
        try:
            assert client.get("/ready").status_code == 503
        finally:
            with engine.begin() as conn:
                conn.execute(
                    text("UPDATE alembic_version SET version_num = :revision"),
                    {"revision": next(iter(expected_revisions()))},
                )
        assert client.get("/ready").status_code == 200
    finally:
        engine.dispose()


def test_readiness_keeps_only_one_worker_after_deadline(client, monkeypatch):
    started = Event()
    release = Event()
    calls = []

    def wait_for_provider():
        calls.append(1)
        started.set()
        return release.wait(5)

    with monkeypatch.context() as patch:
        patch.setattr(main, "READINESS_DEADLINE", 0.1)
        patch.setattr(client.app.state.readiness, "check", wait_for_provider)
        try:
            assert client.get("/ready").status_code == 503
            assert started.is_set()
            assert client.get("/ready").status_code == 503
            assert len(calls) == 1
            assert client.get("/health").status_code == 200
        finally:
            release.set()
            client.app.state.readiness_job.result(timeout=2)
    assert client.get("/ready").status_code == 200


def test_application_pool_is_bounded_and_replaces_stale_connection(database):
    url = database.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = application_engine(url)
    admin = create_engine(url)
    try:
        assert engine.pool.size() == 3
        assert engine.pool.timeout() == 10
        with engine.connect() as idle:
            old_pid = idle.scalar(text("SELECT pg_backend_pid()"))
        with admin.begin() as conn:
            assert conn.scalar(
                text("SELECT pg_terminate_backend(:pid)"), {"pid": old_pid}
            )
        with (
            engine.connect() as one,
            engine.connect() as two,
            engine.connect() as three,
        ):
            pids = {
                conn.scalar(text("SELECT pg_backend_pid()"))
                for conn in (one, two, three)
            }
            assert old_pid not in pids
            assert len(pids) == 3
            with pytest.raises(TimeoutError):
                engine.connect()
        assert engine.pool.checkedout() == 0
        engine.dispose()
        assert engine.pool.checkedin() == 0
    finally:
        admin.dispose()
        engine.dispose()


def test_restricted_runtime_permissions(database):
    engine = create_engine(
        database.replace("postgresql://", "postgresql+psycopg://", 1)
    )
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE ROLE hiristai_runtime_test"))
            conn.execute(text("GRANT USAGE ON SCHEMA public TO hiristai_runtime_test"))
            conn.execute(
                text(
                    "GRANT SELECT, INSERT, UPDATE ON candidate_profiles TO hiristai_runtime_test"
                )
            )
            conn.execute(
                text(
                    "GRANT SELECT, INSERT, DELETE ON candidate_uploads TO hiristai_runtime_test"
                )
            )
            conn.execute(
                text(
                    "GRANT UPDATE (write_token, write_expires_at) ON candidate_uploads "
                    "TO hiristai_runtime_test"
                )
            )
            conn.execute(
                text("GRANT SELECT ON alembic_version TO hiristai_runtime_test")
            )
            conn.execute(
                text("GRANT SELECT, INSERT ON resume_parses TO hiristai_runtime_test")
            )
            conn.execute(text("SET LOCAL ROLE hiristai_runtime_test"))
            assert (
                conn.scalar(text("SELECT version_num FROM alembic_version"))
                in expected_revisions()
            )
            conn.execute(text("SELECT id FROM candidate_profiles FOR UPDATE"))
            conn.execute(
                text(
                    "UPDATE candidate_uploads SET write_token = NULL, write_expires_at = NULL WHERE false"
                )
            )
            with pytest.raises(ProgrammingError), conn.begin_nested():
                conn.execute(
                    text("UPDATE candidate_uploads SET filename = 'other' WHERE false")
                )
            with pytest.raises(ProgrammingError), conn.begin_nested():
                conn.execute(text("CREATE TABLE forbidden (id int)"))
            conn.execute(text("RESET ROLE"))
            conn.execute(text("DROP OWNED BY hiristai_runtime_test"))
            conn.execute(text("DROP ROLE hiristai_runtime_test"))
    finally:
        engine.dispose()
