"""Exercise offline JobSpy responses at the worker boundary."""

from __future__ import annotations

import sys
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest

from hirest_workers.celery_app import celery_app, check_jobspy_worker_package
from hirest_workers.jobspy_health import validate_jobspy_package
from hirest_workers.tasks.jobs import collect_jobspy_pilot_fixture, run_jobspy_board


def _frame(board="naukri", count=1):
    return pd.DataFrame(
        [
            {
                "id": f"{board}-{i}",
                "site": board,
                "title": "Backend Engineer",
                "company": "Fixture employer",
                "job_url": f"https://{board}.example/jobs/{i}",
                "job_url_direct": float("nan"),
                "location": pd.NA,
                "date_posted": pd.NaT,
                "is_remote": float("nan"),
            }
            for i in range(count)
        ]
    )


@pytest.mark.parametrize("board", ["naukri", "indeed", "linkedin"])
def test_one_india_board_per_run(board):
    def scrape(**kwargs):
        assert kwargs == {
            "site_name": [board], "search_term": "engineer", "location": "India",
            "country_indeed": "India", "results_wanted": 20, "hours_old": 72,
        }
        return _frame(board)

    result = collect_jobspy_pilot_fixture(board, " engineer ", fixture_scrape=scrape)
    assert result.board_outcome == "success"
    assert result.completeness == "partial"
    assert result.observed_ids == {f"{board}-0"}
    job = result.jobs[0]
    assert job.raw_metadata == {"site": board}
    assert job.apply_url is job.location_raw is job.posted_at is job.remote_hint is None


@pytest.mark.parametrize(
    ("case", "outcome", "rows"),
    [("empty", "empty", 0), ("blocked", "blocked", 0), ("partial", "partial", 1),
     ("malformed", "malformed", 0), ("oversized", "partial", 20),
     ("missing_site", "malformed", 0)],
)
def test_response_outcomes(case, outcome, rows):
    frame = _frame(count=22 if case == "oversized" else 1)
    if case in {"blocked", "empty"}:
        frame = frame.iloc[:0].copy()
    if case in {"blocked", "partial"}:
        frame.attrs["errors"] = {
            "naukri": "response status code 429 https://fixture.example/?token=secret"
        }
    if case == "malformed":
        frame = {"unexpected": True}
    if case == "missing_site":
        frame["site"] = pd.NA
    result = collect_jobspy_pilot_fixture("naukri", "engineer", fixture_scrape=lambda **_: frame)
    assert result.board_outcome == outcome
    assert len(result.jobs) == rows
    assert "secret" not in result.model_dump_json()
    assert result.completeness != "complete"


def test_live_pilot_tasks_are_registered_but_beat_is_safe_off_by_default():
    assert "hirest_workers.tasks.jobs.run_jobspy_board" in celery_app.tasks
    assert "hirest_workers.tasks.jobs.dispatch_jobspy_pilot" in celery_app.tasks
    assert "jobspy-pilot-dispatch" not in celery_app.conf.beat_schedule


def test_live_linkedin_task_requires_proxy(monkeypatch):
    monkeypatch.setenv("JOBSPY_ENABLED", "true")
    monkeypatch.setenv("JOBSPY_BOARDS", "linkedin")
    monkeypatch.delenv("JOBSPY_PROXY", raising=False)
    assert run_jobspy_board.run("linkedin", "engineer") == {
        "status": "proxy_required", "board": "linkedin",
    }


def test_worker_startup_checks_packaged_import():
    validate_jobspy_package()
    sender = SimpleNamespace(
        app=SimpleNamespace(
            main="hirest_workers",
            amqp=SimpleNamespace(queues=SimpleNamespace(consume_from={"discovery": None})),
        ),
    )
    check_jobspy_worker_package(sender)


def test_missing_package_disables_pilot_without_breaking_existing_worker(monkeypatch):
    monkeypatch.setitem(sys.modules, "jobspy", None)
    with pytest.raises(RuntimeError, match="JobSpy pilot unavailable"):
        validate_jobspy_package()
    sender = SimpleNamespace(
        app=SimpleNamespace(
            main="hirest_workers",
            amqp=SimpleNamespace(queues=SimpleNamespace(consume_from={"discovery": None})),
        ),
    )
    logger = Mock()
    worker_module = import_module("hirest_workers.celery_app")
    monkeypatch.setattr(worker_module, "logging", SimpleNamespace(getLogger=lambda _: logger))
    check_jobspy_worker_package(sender)
    logger.warning.assert_called_once()
    assert "JobSpy pilot unavailable" in str(logger.warning.call_args.args[1])
