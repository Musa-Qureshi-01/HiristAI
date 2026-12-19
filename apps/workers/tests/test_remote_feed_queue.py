"""Route all four remote fixture providers through the real Celery queues."""

from importlib import import_module
from types import SimpleNamespace

import pytest
from celery.contrib.testing.worker import start_worker

from hirest_workers.config import WorkerConfig
from hirest_workers.tasks import remote_feeds
from hirest_workers.tasks.jobs import _ensure_api_on_path

_ensure_api_on_path()

from src.modules.job_search.tests.test_remote_execution import storage as storage  # noqa: PLC0414
from src.modules.job_search.tests.test_remote_verification import (
    verified_storage as verified_storage,  # noqa: PLC0414
)


@pytest.mark.parametrize("requested", ("REMOTE_FEED_COLLECTION_ENABLED", "REMOTE_FEED_PUBLICATION_ENABLED"))
def test_live_request_never_activates_worker_or_schedule(monkeypatch, requested):
    monkeypatch.setenv("REMOTE_FEED_OFFLINE_PILOT_ENABLED", "true")
    monkeypatch.setenv(requested, "true")
    monkeypatch.setattr(remote_feeds, "_get_session_factory", lambda: pytest.fail("Database accessed"))
    assert remote_feeds.run_fixture_page.run({}) == {"status": "disabled"}
    assert remote_feeds.verify_fixture.run({}) == {"status": "disabled"}
    assert remote_feeds.dispatch_fixture_pilot.run([]) == {"status": "disabled", "dispatched": 0}
    module = import_module("hirest_workers.celery_app")
    app = module.create_celery_app(WorkerConfig())
    assert all("remote_feeds" not in entry["task"] for entry in app.conf.beat_schedule.values())


def test_queues_stage_verify_and_preview_all_four_sources(verified_storage, monkeypatch):
    from datetime import UTC, datetime

    from src.modules.job_search import security
    from src.modules.job_search.catalog.remote_feeds import search_fixture_catalog
    from src.modules.job_search.discovery.remote_execution import RemoteFeedExecution
    from src.modules.job_search.tests.test_remote_execution import assert_no_catalog_writes
    from src.modules.job_search.tests.test_remote_pilot import SOURCES, page_for, verification_for

    _, sessions = verified_storage
    monkeypatch.setenv("REMOTE_FEED_OFFLINE_PILOT_ENABLED", "true")
    monkeypatch.setenv("REMOTE_FEED_COLLECTION_ENABLED", "false")
    monkeypatch.setenv("REMOTE_FEED_PUBLICATION_ENABLED", "false")
    monkeypatch.setattr(security, "_resolve_host_ips", lambda *_: pytest.fail("Network DNS attempted"))
    monkeypatch.setattr(remote_feeds, "_get_session_factory", lambda: (SimpleNamespace(dispose=lambda: None), sessions))
    execution = RemoteFeedExecution(sessions)
    for source in SOURCES:
        assert execution.configure(source, enabled=True, expected_version=0) == 1
    # The dispatch task admits at most one due fixture per invocation.
    with monkeypatch.context() as dispatch_patch:
        queued = []
        dispatch_patch.setattr(remote_feeds.run_fixture_page, "apply_async", lambda **kwargs: queued.append(kwargs))
        dispatch = remote_feeds.dispatch_fixture_pilot.run([page_for(source).model_dump(mode="json") for source in SOURCES])
        assert dispatch["status"] == "dispatched" and dispatch["dispatched"] == 1
        assert len(queued) == 1 and queued[0]["args"][0]["source_id"] == dispatch["source_id"]
        assert queued[0]["expires"] == 120
    module = import_module("hirest_workers.celery_app")
    app = module.create_celery_app()
    app.conf.update(broker_url="memory://", result_backend="cache+memory://")
    assert all("remote_feeds" not in entry["task"] for entry in app.conf.beat_schedule.values())
    for name, queue in (
        ("dispatch_fixture_pilot", "discovery"), ("run_fixture_page", "discovery"), ("verify_fixture", "verification"),
    ):
        task = f"hirest_workers.tasks.remote_feeds.{name}"
        assert app.amqp.router.route({}, task)["queue"].name == queue
    with start_worker(app, queues=["discovery", "verification"], perform_ping_check=False, shutdown_timeout=15):
        for source in SOURCES:
            staged = app.send_task("hirest_workers.tasks.remote_feeds.run_fixture_page",
                                   args=[page_for(source).model_dump(mode="json")]).get(timeout=25)
            assert staged["status"] == "committed"
            verified = app.send_task("hirest_workers.tasks.remote_feeds.verify_fixture",
                                     args=[verification_for(sessions, source).model_dump(mode="json")]).get(timeout=25)
            assert verified["status"] == "recorded"
    with sessions() as db:
        assert search_fixture_catalog(db, datetime.now(UTC)).total == 1
        assert_no_catalog_writes(db)
