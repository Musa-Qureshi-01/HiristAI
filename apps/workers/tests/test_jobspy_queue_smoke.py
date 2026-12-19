"""Deliver synthetic tasks to the same queues the ingestion worker consumes."""

import os
from datetime import timedelta
from importlib import import_module
from unittest.mock import patch
from urllib.parse import urlsplit

import pandas as pd
from celery.contrib.testing.worker import start_worker

from hirest_workers.tasks.jobs import collect_jobspy_pilot_fixture

DISCOVERY = "hirest_workers.tasks.scheduled.run_discovery"
VERIFICATION = "hirest_workers.tasks.scheduled.run_verification"


def test_offline_worker_receives_discovery_and_verification_queues():
    module = import_module("hirest_workers.celery_app")
    app = module.create_celery_app()
    if os.environ.get("JOBSPY_SMOKE_BROKER") == "redis":
        broker, backend = map(urlsplit, (app.conf.broker_url, app.conf.result_backend))
        assert broker.scheme == backend.scheme == "redis"
        assert broker.hostname == backend.hostname == "127.0.0.1"
        assert broker.port == backend.port and (broker.path, backend.path) == ("/0", "/1")
    else:
        app.conf.update(broker_url="memory://", result_backend="cache+memory://")
    assert app.conf.task_serializer == app.conf.result_serializer == "json"
    app.conf.result_expires = timedelta(seconds=30)
    assert all("jobspy" not in entry["task"] for entry in app.conf.beat_schedule.values())

    @app.task(name="jobspy_offline_smoke.probe", bind=True)
    def probe(self, board: str):
        frame = pd.DataFrame(columns=["site", "id", "title", "company", "job_url"])
        result = collect_jobspy_pilot_fixture(board, "engineer", fixture_scrape=lambda **_: frame)
        return self.request.delivery_info["routing_key"], result.board_outcome

    with (
        patch.object(module, "validate_jobspy_package", wraps=module.validate_jobspy_package) as check,
        start_worker(
            app, queues=["discovery", "verification"], perform_ping_check=False, shutdown_timeout=8,
        ),
    ):
        check.assert_called_once()
        assert "hirest_workers.tasks.jobs.run_jobspy_board" in app.tasks
        assert "hirest_workers.tasks.jobs.dispatch_jobspy_pilot" in app.tasks
        assert "jobspy-pilot-dispatch" not in app.conf.beat_schedule
        assert DISCOVERY in app.tasks and VERIFICATION in app.tasks
        for name, expected, board in (
            (DISCOVERY, "discovery", "naukri"),
            (DISCOVERY, "discovery", "indeed"),
            (VERIFICATION, "verification", "linkedin"),
        ):
            queue = app.amqp.router.route({}, name)["queue"].name
            assert queue == expected
            assert probe.apply_async(args=(board,), queue=queue).get(timeout=10) == [queue, "empty"]
